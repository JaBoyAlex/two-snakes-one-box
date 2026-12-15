// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include <vulkan/vulkan_core.h>

struct DlssProbeContext;
struct DlssProbeImage
{
  VkImage image;
  VkImageView view;
  VkFormat format;
  VkExtent2D size;
};

struct DlssProbeFrame
{
  VkCommandBuffer commands;
  DlssProbeImage color, depth, motion, output;
  float jitter_x, jitter_y;
  float elapsed_ms;
  VkBool32 reset;
};

struct DlssProbeApi
{
  bool (*device_extensions)(VkInstance, VkPhysicalDevice, const wchar_t*, uint32_t*,
                            const VkExtensionProperties**);
  DlssProbeContext* (*create)(VkInstance, VkPhysicalDevice, VkDevice, PFN_vkGetInstanceProcAddr,
                              PFN_vkGetDeviceProcAddr, const wchar_t*);
  bool (*evaluate)(DlssProbeContext*, const DlssProbeFrame*);
  void (*destroy)(DlssProbeContext*);
};

using GetDlssProbeApi = const DlssProbeApi* (*)();
