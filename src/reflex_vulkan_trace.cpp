// SPDX-License-Identifier: GPL-3.0-or-later
#include "reflex_vulkan_trace.h"

#include <algorithm>
#include <cstdio>
#include <tuple>
#include <utility>

namespace ReflexTrace
{
namespace
{
struct Driver
{
  VkDevice device{};
  VkSwapchainKHR swapchain{};
  PFN_vkSetLatencyMarkerNV marker{};
  PFN_vkGetLatencyTimingsNV timings{};
  PFN_vkSetLatencySleepModeNV mode{};
  std::vector<VkLatencyTimingsFrameReportNV> previous_reports;
  unsigned marked_presents{};
  unsigned report_queries{};
  unsigned new_reports{};
};
Driver driver;

using FrameLatency::Counter;
unsigned long long Log(Counter value)
{
  return value;
}

auto TimingValues(const VkLatencyTimingsFrameReportNV& report)
{
  return std::tie(report.renderSubmitStartTimeUs, report.renderSubmitEndTimeUs,
                  report.presentStartTimeUs, report.presentEndTimeUs, report.gpuRenderStartTimeUs,
                  report.gpuRenderEndTimeUs, report.inputSampleTimeUs, report.simStartTimeUs,
                  report.simEndTimeUs, report.driverStartTimeUs, report.driverEndTimeUs,
                  report.osRenderQueueStartTimeUs, report.osRenderQueueEndTimeUs);
}

void ReadDriverReports(VkSwapchainKHR swapchain)
{
  ++driver.report_queries;
  VkGetLatencyMarkerInfoNV info{VK_STRUCTURE_TYPE_GET_LATENCY_MARKER_INFO_NV};
  driver.timings(driver.device, swapchain, &info);
  if (!info.timingCount)
    return;
  std::vector<VkLatencyTimingsFrameReportNV> reports(
      info.timingCount, {VK_STRUCTURE_TYPE_LATENCY_TIMINGS_FRAME_REPORT_NV});
  info.pTimings = reports.data();
  driver.timings(driver.device, swapchain, &info);
  reports.resize(std::min<std::size_t>(reports.size(), info.timingCount));
  for (const auto& report : reports)
  {
    if (!report.presentID)
      continue;
    const auto previous = std::ranges::find(driver.previous_reports, report.presentID,
                                            &VkLatencyTimingsFrameReportNV::presentID);
    if (previous != driver.previous_reports.end() && TimingValues(*previous) == TimingValues(report))
      continue;
    ++driver.new_reports;
    std::fprintf(stderr, "[reflex driver snapshot] id=%llu submit=%llu/%llu present=%llu/%llu "
                         "gpu=%llu/%llu input=%llu simulation=%llu/%llu driver=%llu/%llu os_queue=%llu/%llu\n",
                 Log(report.presentID), Log(report.renderSubmitStartTimeUs), Log(report.renderSubmitEndTimeUs),
                 Log(report.presentStartTimeUs), Log(report.presentEndTimeUs), Log(report.gpuRenderStartTimeUs),
                 Log(report.gpuRenderEndTimeUs), Log(report.inputSampleTimeUs), Log(report.simStartTimeUs),
                 Log(report.simEndTimeUs), Log(report.driverStartTimeUs), Log(report.driverEndTimeUs),
                 Log(report.osRenderQueueStartTimeUs), Log(report.osRenderQueueEndTimeUs));
  }
  driver.previous_reports = std::move(reports);
}
}

bool SelectDevice(VkInstance instance, VkPhysicalDevice adapter, uint32_t api_version,
                  const std::vector<VkExtensionProperties>& available, std::vector<std::string>& enabled)
{
  if (!FrameLatency::Enabled() || api_version < VK_API_VERSION_1_2)
    return false;
  const auto extension_version = [&](std::string_view name) {
    const auto found = std::ranges::find_if(available, [&](const auto& properties) {
      return std::string_view(properties.extensionName) == name;
    });
    return found == available.end() ? 0u : found->specVersion;
  };
  const auto revision = extension_version(VK_NV_LOW_LATENCY_2_EXTENSION_NAME);
  if (revision < 3 || !extension_version(VK_KHR_PRESENT_ID_EXTENSION_NAME))
    return false;

  auto features_proc = reinterpret_cast<PFN_vkGetPhysicalDeviceFeatures2>(
      vkGetInstanceProcAddr(instance, "vkGetPhysicalDeviceFeatures2"));
  if (!features_proc)
    return false;
  VkPhysicalDevicePresentIdFeaturesKHR present_id{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PRESENT_ID_FEATURES_KHR};
  VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
  features.pNext = &present_id;
  features_proc(adapter, &features);
  if (!present_id.presentId)
    return false;

  const auto properties_proc = reinterpret_cast<PFN_vkGetPhysicalDeviceProperties2>(
      vkGetInstanceProcAddr(instance, "vkGetPhysicalDeviceProperties2"));
  if (properties_proc)
  {
    VkPhysicalDeviceIDProperties ids{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES};
    VkPhysicalDeviceProperties2 properties{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2};
    properties.pNext = &ids;
    properties_proc(adapter, &properties);
    constexpr char hex[] = "0123456789abcdef";
    char uuid[VK_UUID_SIZE * 2 + 1]{};
    char* digit = uuid;
    for (const auto byte : ids.deviceUUID)
    {
      *digit++ = hex[byte >> 4];
      *digit++ = hex[byte & 0xf];
    }
    std::fprintf(stderr, "[reflex adapter] uuid=%s\n", uuid);
  }

  enabled.emplace_back(VK_KHR_PRESENT_ID_EXTENSION_NAME);
  enabled.emplace_back(VK_NV_LOW_LATENCY_2_EXTENSION_NAME);
  std::fprintf(stderr, "[reflex probe] Vulkan low latency revision=%u, scheduling mode=Off\n", revision);
  return true;
}

void SetupDevice(VkDevice device, bool driver_enabled)
{
  driver = {};
  if (!driver_enabled)
    return;
  driver.device = device;
  driver.marker = reinterpret_cast<PFN_vkSetLatencyMarkerNV>(vkGetDeviceProcAddr(device, "vkSetLatencyMarkerNV"));
  driver.timings = reinterpret_cast<PFN_vkGetLatencyTimingsNV>(vkGetDeviceProcAddr(device, "vkGetLatencyTimingsNV"));
  driver.mode = reinterpret_cast<PFN_vkSetLatencySleepModeNV>(vkGetDeviceProcAddr(device, "vkSetLatencySleepModeNV"));
}

bool DriverEnabled()
{
  return driver.marker && driver.timings && driver.mode;
}

void ConfigureSwapchain(VkSwapchainKHR swapchain)
{
  if (!DriverEnabled())
    return;
  // RecompCore drains its submission worker before replacing a swapchain.
  driver.swapchain = swapchain;
  driver.previous_reports.clear();
  driver.marked_presents = 0;
  driver.report_queries = 0;
  driver.new_reports = 0;
  const VkLatencySleepModeInfoNV off{VK_STRUCTURE_TYPE_LATENCY_SLEEP_MODE_INFO_NV, nullptr,
                                     VK_FALSE, VK_FALSE, 0};
  const auto result = driver.mode(driver.device, swapchain, &off);
  std::fprintf(stderr, "[reflex probe] set Off result=%d\n", result);
  if (result != VK_SUCCESS)
    driver.swapchain = VK_NULL_HANDLE;
}

bool CanMark(VkSwapchainKHR swapchain)
{
  return swapchain && swapchain == driver.swapchain;
}

void FinishSwapchain(VkSwapchainKHR swapchain)
{
  if (!CanMark(swapchain))
    return;
  if (driver.marked_presents)
    ReadDriverReports(swapchain);
  std::fprintf(stderr, "[reflex swapchain] presents=%u queries=%u reports=%u\n",
               driver.marked_presents, driver.report_queries, driver.new_reports);
  driver.swapchain = VK_NULL_HANDLE;
}

void SetMarker(VkSwapchainKHR swapchain, Counter id, VkLatencyMarkerNV marker)
{
  if (id && CanMark(swapchain))
  {
    const VkSetLatencyMarkerInfoNV info{VK_STRUCTURE_TYPE_SET_LATENCY_MARKER_INFO_NV, nullptr, id, marker};
    driver.marker(driver.device, swapchain, &info);
  }
}

void Write(const FrameLatency::Submission& frame, Counter submit_begin, Counter submit_end,
           VkResult submit_result, Counter present_begin, Counter present_end, VkResult present_result,
           VkSwapchainKHR swapchain)
{
  const auto& original = frame.original;
  const auto& poll = original.input;
  std::fprintf(stderr,
               "[reflex host] id=%llu xfb=%llu fence=%llu guest_tick=%llu poll=%llu poll_tick=%llu "
               "poll_us=%llu copy_us=%llu queue_us=%llu submit=%llu/%llu result=%d present=%llu/%llu result=%d "
               "generation=%llu\n",
               Log(frame.id), Log(original.xfb), Log(frame.fence), Log(original.guest_tick), Log(poll.sequence),
               Log(poll.guest_tick), Log(poll.time_us), Log(original.copy_us), Log(frame.queued_us),
               Log(submit_begin), Log(submit_end), submit_result, Log(present_begin), Log(present_end),
               present_result, Log(original.state_generation));
  const auto& change = original.button_change;
  if (change.poll.sequence)
  {
    std::fprintf(stderr,
                 "[reflex input] id=%llu poll=%llu tick=%llu sampled_us=%llu before=%u after=%u\n",
                 Log(frame.id), Log(change.poll.sequence), Log(change.poll.guest_tick),
                 Log(change.poll.time_us), static_cast<unsigned>(change.before),
                 static_cast<unsigned>(change.after));
  }
  const auto& stick = original.stick_change;
  if (stick.poll.sequence)
  {
    std::fprintf(stderr, "[reflex stick] id=%llu poll=%llu tick=%llu sampled_us=%llu x=%d y=%d\n",
                 Log(frame.id), Log(stick.poll.sequence), Log(stick.poll.guest_tick),
                 Log(stick.poll.time_us), stick.direction[0], stick.direction[1]);
  }
  if (CanMark(swapchain) && present_begin &&
      (present_result == VK_SUCCESS || present_result == VK_SUBOPTIMAL_KHR) &&
      ++driver.marked_presents % 16 == 0)
    ReadDriverReports(swapchain);
}
}
