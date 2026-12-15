// SPDX-License-Identifier: GPL-3.0-or-later
#include "VideoBackends/Vulkan/VulkanLoader.h"

#include "dlss_probe_runtime.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <stdexcept>
#include <string_view>

#include <Windows.h>

#include "FsrProbeConfig.h"
#include "VideoBackends/Vulkan/CommandBufferManager.h"
#include "VideoBackends/Vulkan/VKGfx.h"
#include "VideoBackends/Vulkan/VKTexture.h"
#include "VideoBackends/Vulkan/VulkanContext.h"

namespace DlssProbe
{
namespace
{
enum class Mode { Fsr, Dlss, Dlaa };

Mode SelectedMode()
{
  static const Mode mode = [] {
    const char* value = std::getenv("TWIN_SNAKES_TEMPORAL_MODE");
    if (!value || !*value || !FsrProbe::OutputDirectory())
      return Mode::Fsr;
    if (std::string_view(value) == "dlss")
      return Mode::Dlss;
    if (std::string_view(value) == "dlaa")
      return Mode::Dlaa;
    if (std::string_view(value) != "fsr")
      std::fprintf(stderr, "[DLSS probe] unknown temporal mode; using FSR\n");
    return Mode::Fsr;
  }();
  return mode;
}

struct ProbeState
{
  HMODULE module{};
  const DlssProbeApi* provider{};
  DlssProbeContext* context{};
  std::filesystem::path logs;
  bool device_ready{};
};

ProbeState state;
constexpr VkImageSubresourceRange range{VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};

const DlssProbeApi* LoadProvider()
{
  if (state.provider)
    return state.provider;
  std::wstring executable(32768, L'\0');
  const auto length = GetModuleFileNameW(nullptr, executable.data(), static_cast<DWORD>(executable.size()));
  if (!length || length == executable.size())
    return nullptr;
  executable.resize(length);
  const auto path = std::filesystem::path(executable).parent_path() / L"tsb-dlss-probe.dll";
  state.module = LoadLibraryExW(path.c_str(), nullptr,
                                LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
  if (!state.module)
    return nullptr;
  const auto get_api = reinterpret_cast<GetDlssProbeApi>(GetProcAddress(state.module, "TsbGetDlssProbeApiV1"));
  if (get_api)
    state.provider = get_api();
  if (!state.provider)
  {
    FreeLibrary(state.module);
    state.module = nullptr;
  }
  return state.provider;
}

void Check(VkResult result, const char* operation)
{
  if (result != VK_SUCCESS)
    throw std::runtime_error(operation);
}

class ImageView
{
public:
  ImageView(VkImage image, VkFormat format, VkExtent2D size)
  {
    m_image = {image, VK_NULL_HANDLE, format, size};
    VkImageViewCreateInfo info{VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO};
    info.image = image;
    info.viewType = VK_IMAGE_VIEW_TYPE_2D;
    info.format = format;
    info.subresourceRange = range;
    Check(vkCreateImageView(Vulkan::g_vulkan_context->GetDevice(), &info, nullptr, &m_image.view),
          "create DLSS image view");
  }

  explicit ImageView(const Vulkan::VKTexture& texture)
      : ImageView(texture.GetImage(), texture.GetVkFormat(), {texture.GetWidth(), texture.GetHeight()})
  {
  }

  ~ImageView()
  {
    Vulkan::g_command_buffer_mgr->DeferImageViewDestruction(m_image.view);
  }

  ImageView(const ImageView&) = delete;
  ImageView& operator=(const ImageView&) = delete;
  const DlssProbeImage& Get() const { return m_image; }

private:
  DlssProbeImage m_image{};
};

class MotionImage
{
public:
  MotionImage(VkCommandBuffer command, Vulkan::VKTexture& input)
  {
    m_size = {input.GetWidth(), input.GetHeight()};
    VkImageCreateInfo info{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO};
    info.imageType = VK_IMAGE_TYPE_2D;
    info.format = VK_FORMAT_R16G16_SFLOAT;
    info.extent = {m_size.width, m_size.height, 1};
    info.mipLevels = 1;
    info.arrayLayers = 1;
    info.samples = VK_SAMPLE_COUNT_1_BIT;
    info.tiling = VK_IMAGE_TILING_OPTIMAL;
    info.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    VmaAllocationCreateInfo memory{};
    memory.usage = VMA_MEMORY_USAGE_AUTO_PREFER_DEVICE;
    Check(vmaCreateImage(Vulkan::g_vulkan_context->GetMemoryAllocator(), &info, &memory,
                        &m_image, &m_memory, nullptr),
          "allocate packed DLSS motion image");

    input.TransitionToLayout(command, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);
    Transition(command, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
               VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
               0, VK_ACCESS_TRANSFER_WRITE_BIT);
    VkImageBlit region{};
    region.srcSubresource = region.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    region.srcOffsets[1] = region.dstOffsets[1] = {
        static_cast<int32_t>(m_size.width), static_cast<int32_t>(m_size.height), 1};
    // Invalid vectors from the motion capture are already zero in R and G.
    vkCmdBlitImage(command, input.GetImage(), VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, m_image,
                   VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &region, VK_FILTER_NEAREST);
    Transition(command, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL,
               VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT,
               VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_SHADER_READ_BIT);
  }

  ~MotionImage()
  {
    Vulkan::g_command_buffer_mgr->DeferImageDestruction(m_image, m_memory);
  }

  MotionImage(const MotionImage&) = delete;
  MotionImage& operator=(const MotionImage&) = delete;
  VkImage GetImage() const { return m_image; }
  VkExtent2D GetSize() const { return m_size; }

private:
  void Transition(VkCommandBuffer command, VkImageLayout from, VkImageLayout to,
                  VkPipelineStageFlags producer, VkPipelineStageFlags consumer,
                  VkAccessFlags source, VkAccessFlags destination)
  {
    VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    barrier.srcAccessMask = source;
    barrier.dstAccessMask = destination;
    barrier.oldLayout = from;
    barrier.newLayout = to;
    barrier.srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    barrier.image = m_image;
    barrier.subresourceRange = range;
    vkCmdPipelineBarrier(command, producer, consumer, 0, 0, nullptr, 0, nullptr, 1, &barrier);
  }

  VkImage m_image{};
  VmaAllocation m_memory{};
  VkExtent2D m_size{};
};

void OpenContext()
{
  if (state.context)
    return;
  auto& vulkan = *Vulkan::g_vulkan_context;
  state.context = state.provider->create(vulkan.GetVulkanInstance(), vulkan.GetPhysicalDevice(),
                                        vulkan.GetDevice(), vkGetInstanceProcAddr, vkGetDeviceProcAddr,
                                        state.logs.c_str());
  if (!state.context)
    throw std::runtime_error("NGX initialization failed");
}
}  // namespace

bool Requested()
{
  return SelectedMode() != Mode::Fsr;
}

unsigned OutputScale()
{
  return SelectedMode() == Mode::Dlaa ? 1 : 2;
}

void SelectDevice(VkInstance instance, VkPhysicalDevice adapter,
                  const std::vector<VkExtensionProperties>& available,
                  std::vector<std::string>& enabled)
{
  state.device_ready = false;
  if (!Requested())
    return;

  VkPhysicalDeviceProperties properties{};
  vkGetPhysicalDeviceProperties(adapter, &properties);
  const auto get_features = reinterpret_cast<PFN_vkGetPhysicalDeviceFeatures2>(
      vkGetInstanceProcAddr(instance, "vkGetPhysicalDeviceFeatures2"));
  if (properties.vendorID != 0x10de || properties.apiVersion < VK_API_VERSION_1_2 || !get_features)
  {
    std::fprintf(stderr, "[DLSS probe] unsupported Vulkan adapter %s\n", properties.deviceName);
    return;
  }

  VkPhysicalDeviceVulkan12Features vulkan12{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES};
  VkPhysicalDeviceFeatures2 features{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2};
  features.pNext = &vulkan12;
  get_features(adapter, &features);

  VkFormatProperties source{}, target{};
  vkGetPhysicalDeviceFormatProperties(adapter, VK_FORMAT_R16G16B16A16_SFLOAT, &source);
  vkGetPhysicalDeviceFormatProperties(adapter, VK_FORMAT_R16G16_SFLOAT, &target);
  const auto required_target = VK_FORMAT_FEATURE_BLIT_DST_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT;
  if (!vulkan12.bufferDeviceAddress || !(source.optimalTilingFeatures & VK_FORMAT_FEATURE_BLIT_SRC_BIT) ||
      (target.optimalTilingFeatures & required_target) != required_target)
  {
    std::fprintf(stderr, "[DLSS probe] required Vulkan device features are unavailable\n");
    return;
  }

  const auto* provider = LoadProvider();
  if (!provider)
  {
    std::fprintf(stderr, "[DLSS probe] optional provider could not be loaded\n");
    return;
  }
  std::error_code error;
  state.logs = std::filesystem::absolute(FsrProbe::OutputDirectory(), error) / L"ngx";
  if (!error)
    std::filesystem::create_directories(state.logs, error);
  if (error)
  {
    std::fprintf(stderr, "[DLSS probe] could not prepare NGX log directory\n");
    return;
  }

  uint32_t count{};
  const VkExtensionProperties* required{};
  if (!provider->device_extensions(instance, adapter, state.logs.c_str(), &count, &required))
    return;
  for (uint32_t i = 0; i < count; ++i)
  {
    if (!std::ranges::any_of(available, [&](const auto& extension) {
          return std::string_view(extension.extensionName) == required[i].extensionName;
        }))
    {
      std::fprintf(stderr, "[DLSS probe] missing Vulkan extension %s\n", required[i].extensionName);
      return;
    }
  }
  for (uint32_t i = 0; i < count; ++i)
  {
    if (std::find(enabled.begin(), enabled.end(), required[i].extensionName) == enabled.end())
      enabled.emplace_back(required[i].extensionName);
  }
  state.device_ready = true;
}

bool DeviceReady()
{
  return state.device_ready;
}

void Evaluate(VkCommandBuffer command, AbstractTexture& color, AbstractTexture& depth,
              AbstractTexture& motion, AbstractTexture& output, std::array<float, 2> jitter,
              float elapsed_ms, bool reset)
{
  if (!DeviceReady())
    throw std::runtime_error("requested NVIDIA provider is unavailable on this device");
  OpenContext();
  auto& vk_color = static_cast<Vulkan::VKTexture&>(color);
  auto& vk_depth = static_cast<Vulkan::VKTexture&>(depth);
  auto& vk_output = static_cast<Vulkan::VKTexture&>(output);
  MotionImage packed_motion(command, static_cast<Vulkan::VKTexture&>(motion));
  ImageView motion_view(packed_motion.GetImage(), VK_FORMAT_R16G16_SFLOAT, packed_motion.GetSize());
  ImageView color_view(vk_color), depth_view(vk_depth), output_view(vk_output);

  vk_color.TransitionToLayout(command, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
  vk_depth.TransitionToLayout(command, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL);
  vk_output.TransitionToLayout(command, Vulkan::VKTexture::ComputeImageLayout::WriteOnly);
  const DlssProbeFrame frame{command, color_view.Get(), depth_view.Get(), motion_view.Get(),
                            output_view.Get(), jitter[0], jitter[1], elapsed_ms, reset};
  if (!state.provider->evaluate(state.context, &frame))
    throw std::runtime_error("NVIDIA temporal dispatch failed");

  // Preset K and DLAA can issue clears as well as compute writes.
  VkMemoryBarrier finished{VK_STRUCTURE_TYPE_MEMORY_BARRIER};
  finished.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT;
  finished.dstAccessMask = VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_TRANSFER_READ_BIT;
  vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT,
                       VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT,
                       0, 1, &finished, 0, nullptr, 0, nullptr);
}

void Shutdown()
{
  if (state.context)
  {
    Vulkan::VKGfx::GetInstance()->ExecuteCommandBuffer(false, true);
    state.provider->destroy(state.context);
    state.context = nullptr;
  }
  state.device_ready = false;
  state.provider = nullptr;
  if (state.module)
  {
    FreeLibrary(state.module);
    state.module = nullptr;
  }
}
}
