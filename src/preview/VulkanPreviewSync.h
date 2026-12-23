#pragma once

#include "VideoBackends/Vulkan/VulkanContext.h"

#include <map>
#include <mutex>

namespace TwinSnakesVkHandoff
{
// The capture thread queues one shared image per command buffer. The
// submission thread must consume its keyed mutex exactly once.
inline bool enabled = false;
inline std::mutex pending_mutex;
inline std::map<VkCommandBuffer, VkDeviceMemory> pending;

inline VkDeviceMemory TakePending(VkCommandBuffer buffer)
{
  if (!enabled)
    return VK_NULL_HANDLE;
  std::lock_guard lock(pending_mutex);
  auto found = pending.find(buffer);
  if (found == pending.end())
    return VK_NULL_HANDLE;
  const auto memory = found->second;
  pending.erase(found);
  return memory;
}
}  // namespace TwinSnakesVkHandoff
