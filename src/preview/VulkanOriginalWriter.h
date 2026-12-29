#pragma once

#include "VideoBackends/Vulkan/CommandBufferManager.h"
#include "VideoBackends/Vulkan/StateTracker.h"
#include "VideoBackends/Vulkan/VKTexture.h"
#include "VideoBackends/Vulkan/VulkanContext.h"
#include "VideoCommon/AbstractStagingTexture.h"
#include "VideoCommon/AbstractGfx.h"

#include "PoseGpuBus.h"
#include "VulkanPreviewSync.h"

#include <array>
#include <cstdio>
#include <cstring>

namespace TwinSnakesVkHandoff
{
inline unsigned long long AuditSource(const Vulkan::VKTexture* texture)
{
  auto description = texture->GetConfig();
  description.levels = description.layers = 1;
  description.flags = 0;
  auto staging = g_gfx->CreateStagingTexture(StagingTextureType::Readback, description);
  if (!staging)
    return 0;

  staging->CopyFromTexture(texture);
  staging->Flush();
  if (!staging->Map())
    return 0;
  const auto* bytes = reinterpret_cast<const unsigned char*>(staging->GetMappedPointer());
  const auto row_pitch = staging->GetMappedStride();
  if (!bytes || row_pitch < description.width * 4)
  {
    staging->Unmap();
    return 0;
  }
  auto digest = 14695981039346656037ull;
  for (unsigned y = 0; y < description.height; ++y)
    for (unsigned x = 0; x < description.width * 4; ++x)
      digest = (digest ^ bytes[y * row_pitch + x]) * 1099511628211ull;
  staging->Unmap();
  return digest;
}

struct Surface
{
  VkImage image = VK_NULL_HANDLE;
  VkDeviceMemory memory = VK_NULL_HANDLE;
  bool written = false;
};

class OriginalWriter
{
public:
  explicit OriginalWriter(const char* name) : m_bus(name, false)
  {
    if (!enabled || !m_bus.data ||
        InterlockedCompareExchange(&m_bus.data->ready, 0, 0) != 1 ||
        !vkGetPhysicalDeviceProperties2)
      return;

    VkPhysicalDeviceIDProperties id{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES};
    VkPhysicalDeviceProperties2 properties{VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, &id};
    vkGetPhysicalDeviceProperties2(Vulkan::g_vulkan_context->GetPhysicalDevice(), &properties);
    if (!id.deviceLUIDValid || std::memcmp(id.deviceLUID, &m_bus.data->adapter, VK_LUID_SIZE))
      return;

    HANDLE consumer = OpenProcess(PROCESS_DUP_HANDLE, FALSE, m_bus.data->consumer);
    if (!consumer)
      return;
    for (size_t i = 0; i < m_surfaces.size(); ++i)
    {
      HANDLE duplicate{};
      const auto handle = reinterpret_cast<HANDLE>(m_bus.data->lanes[0][i].texture);
      if (!DuplicateHandle(consumer, handle, GetCurrentProcess(), &duplicate, 0, FALSE,
                           DUPLICATE_SAME_ACCESS))
        break;
      m_surfaces[i] = ImportHandle(duplicate, PoseGpu::Width, PoseGpu::Height);
      CloseHandle(duplicate);
      if (!m_surfaces[i].memory)
        break;
    }
    CloseHandle(consumer);
    m_valid = m_surfaces.back().memory != VK_NULL_HANDLE;
    if (m_valid)
      std::fprintf(stderr, "[pose gpu] imported lane=1 slots=%u api=Vulkan\n", PoseGpu::SlotsPerLane);
  }

  ~OriginalWriter()
  {
    if (!m_surfaces.front().memory)
      return;
    const auto device = Vulkan::g_vulkan_context->GetDevice();
    Vulkan::g_command_buffer_mgr->WaitForWorkerThreadIdle();
    vkDeviceWaitIdle(device);
    for (const auto& surface : m_surfaces)
    {
      if (!surface.memory)
        break;
      vkDestroyImage(device, surface.image, nullptr);
      vkFreeMemory(device, surface.memory, nullptr);
    }
  }

  OriginalWriter(const OriginalWriter&) = delete;
  OriginalWriter& operator=(const OriginalWriter&) = delete;

  bool Offer(const AbstractTexture* texture, uint32_t sequence, uint64_t source_us)
  {
    if (!m_valid || texture->GetWidth() != PoseGpu::Width || texture->GetHeight() != PoseGpu::Height)
      return false;
    const auto* source = static_cast<const Vulkan::VKTexture*>(texture);
    const bool audit = m_audit && (sequence <= 5 || sequence % 83 == 0);
    const auto digest = audit ? AuditSource(source) : 0;
    if (audit && !digest)
      return false;

    auto& lane = m_bus.data->lanes[0];
    // Spread reuse across the imported surfaces to give prior draws time to finish.
    for (size_t offset = 0; offset < lane.size(); ++offset)
    {
      const size_t i = (m_next_slot + offset) % lane.size();
      auto& slot = lane[i];
      if (InterlockedCompareExchange(&slot.state, PoseGpu::SlotWriting, PoseGpu::SlotFree) !=
          PoseGpu::SlotFree)
        continue;
      if (!Copy(source, m_surfaces[i], PoseGpu::Width, PoseGpu::Height))
      {
        InterlockedExchange(&slot.state, PoseGpu::SlotFree);
        return false;
      }
      // Submit the keyed mutex release before publishing the slot.
      g_gfx->Flush();
      slot.sequence = sequence;
      slot.source_us = source_us;
      slot.producer_us = PoseGpu::Timestamp();
      slot.expected_digest = digest;
      InterlockedExchange(&slot.state, PoseGpu::SlotPending);
      m_next_slot = (i + 1) % lane.size();
      return true;
    }
    return false;
  }

private:
  bool Copy(const Vulkan::VKTexture* source, Surface& surface, unsigned width, unsigned height)
  {
    if (source->GetVkFormat() != VK_FORMAT_R8G8B8A8_UNORM || source->GetConfig().samples != 1)
      return false;

    Vulkan::StateTracker::GetInstance()->EndRenderPass();
    const auto command = Vulkan::g_command_buffer_mgr->GetCurrentCommandBuffer();
    {
      std::lock_guard lock(pending_mutex);
      if (!pending.emplace(command, surface.memory).second)
        return false;  // Publish one external copy per submitted frame.
    }
    const auto previous_layout = source->GetLayout();
    source->TransitionToLayout(command, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL);

    const auto family = Vulkan::g_vulkan_context->GetGraphicsQueueFamilyIndex();
    VkImageMemoryBarrier barrier{VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER};
    barrier.oldLayout = surface.written ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_UNDEFINED;
    barrier.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    barrier.srcQueueFamilyIndex = VK_QUEUE_FAMILY_EXTERNAL;
    barrier.dstQueueFamilyIndex = family;
    barrier.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.image = surface.image;
    barrier.subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                         0, 0, nullptr, 0, nullptr, 1, &barrier);
    VkImageCopy copy{};
    copy.srcSubresource = copy.dstSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
    copy.extent = {width, height, 1};
    vkCmdCopyImage(command, source->GetImage(), VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
                   surface.image, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &copy);
    barrier.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    barrier.dstAccessMask = 0;
    barrier.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    barrier.newLayout = VK_IMAGE_LAYOUT_GENERAL;
    barrier.srcQueueFamilyIndex = family;
    barrier.dstQueueFamilyIndex = VK_QUEUE_FAMILY_EXTERNAL;
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                         0, 0, nullptr, 0, nullptr, 1, &barrier);
    if (previous_layout != VK_IMAGE_LAYOUT_UNDEFINED)
      source->TransitionToLayout(command, previous_layout);
    surface.written = true;
    return true;
  }

  Surface ImportHandle(HANDLE handle, unsigned width, unsigned height)
  {
    constexpr auto type = VK_EXTERNAL_MEMORY_HANDLE_TYPE_D3D11_TEXTURE_BIT;
    const auto device = Vulkan::g_vulkan_context->GetDevice();
    const auto get_properties = reinterpret_cast<PFN_vkGetMemoryWin32HandlePropertiesKHR>(
        vkGetDeviceProcAddr(device, "vkGetMemoryWin32HandlePropertiesKHR"));
    if (!get_properties)
      return {};
    VkMemoryWin32HandlePropertiesKHR imported{VK_STRUCTURE_TYPE_MEMORY_WIN32_HANDLE_PROPERTIES_KHR};
    if (get_properties(device, type, handle, &imported) != VK_SUCCESS)
      return {};

    VkExternalMemoryImageCreateInfo external{VK_STRUCTURE_TYPE_EXTERNAL_MEMORY_IMAGE_CREATE_INFO};
    external.handleTypes = type;
    VkImageCreateInfo info{VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, &external};
    info.imageType = VK_IMAGE_TYPE_2D;
    info.format = VK_FORMAT_R8G8B8A8_UNORM;
    info.extent = {width, height, 1};
    info.mipLevels = info.arrayLayers = 1;
    info.samples = VK_SAMPLE_COUNT_1_BIT;
    info.tiling = VK_IMAGE_TILING_OPTIMAL;
    info.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    info.initialLayout = VK_IMAGE_LAYOUT_UNDEFINED;
    Surface surface{};
    if (vkCreateImage(device, &info, nullptr, &surface.image) != VK_SUCCESS)
      return {};
    VkMemoryRequirements requirements{};
    vkGetImageMemoryRequirements(device, surface.image, &requirements);
    VkPhysicalDeviceMemoryProperties props{};
    vkGetPhysicalDeviceMemoryProperties(Vulkan::g_vulkan_context->GetPhysicalDevice(), &props);
    const auto compatible = requirements.memoryTypeBits & imported.memoryTypeBits;
    unsigned index = 0;
    while (index < props.memoryTypeCount && !(compatible & (1u << index)))
      ++index;
    if (index == props.memoryTypeCount)
    {
      vkDestroyImage(device, surface.image, nullptr);
      return {};
    }

    VkImportMemoryWin32HandleInfoKHR import{VK_STRUCTURE_TYPE_IMPORT_MEMORY_WIN32_HANDLE_INFO_KHR};
    import.handleType = type;
    import.handle = handle;
    VkMemoryDedicatedAllocateInfo dedicated{VK_STRUCTURE_TYPE_MEMORY_DEDICATED_ALLOCATE_INFO, &import};
    dedicated.image = surface.image;
    VkMemoryAllocateInfo allocate{VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, &dedicated};
    allocate.allocationSize = requirements.size;
    allocate.memoryTypeIndex = index;
    if (vkAllocateMemory(device, &allocate, nullptr, &surface.memory) != VK_SUCCESS)
    {
      vkDestroyImage(device, surface.image, nullptr);
      return {};
    }
    if (vkBindImageMemory(device, surface.image, surface.memory, 0) != VK_SUCCESS)
    {
      vkDestroyImage(device, surface.image, nullptr);
      vkFreeMemory(device, surface.memory, nullptr);
      return {};
    }
    return surface;
  }

  PoseGpu::Bus m_bus;
  std::array<Surface, PoseGpu::SlotsPerLane> m_surfaces{};
  const bool m_audit = std::getenv("TSOB_AUDIT_ORIGINAL_RGB") != nullptr;
  size_t m_next_slot = 0;
  bool m_valid = false;
};

}  // namespace TwinSnakesVkHandoff
