// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "VideoBackends/Vulkan/VulkanLoader.h"
#include "frame_latency_trace.h"

#include <string>
#include <vector>

namespace ReflexTrace
{
bool SelectDevice(VkInstance instance, VkPhysicalDevice adapter, uint32_t api_version,
                  const std::vector<VkExtensionProperties>& available, std::vector<std::string>& enabled);
void SetupDevice(VkDevice device, bool driver_enabled);
void ConfigureSwapchain(VkSwapchainKHR swapchain);
void FinishSwapchain(VkSwapchainKHR swapchain);
bool DriverEnabled();
bool CanMark(VkSwapchainKHR swapchain);
void SetMarker(VkSwapchainKHR swapchain, FrameLatency::Counter id, VkLatencyMarkerNV marker);
void Write(const FrameLatency::Submission& frame, FrameLatency::Counter submit_begin,
           FrameLatency::Counter submit_end, VkResult submit_result, FrameLatency::Counter present_begin,
           FrameLatency::Counter present_end, VkResult present_result, VkSwapchainKHR swapchain);
}
