#pragma once

#include "PoseGpuWriter.h"
#include "TrialDisplayBus.h"
#include "VulkanOriginalWriter.h"

#include <memory>
#include <vector>

namespace TrialSplitCapture
{
inline thread_local std::uint32_t last_original{};
inline thread_local std::uint64_t last_original_tick{};
}

void ReportTwinSnakesTrialPaletteInterval(u32 destination);
void PublishTrialOriginal(u32 sequence, const u8* ram);

namespace
{
std::unique_ptr<TwinSnakesVkHandoff::OriginalWriter> s_vulkan_writer;
std::unique_ptr<PoseGpu::Writer> s_d3d_writer;
std::unique_ptr<AbstractStagingTexture> s_readback;
std::vector<u8> s_pixels;
u64 s_fetch_start = 0;

bool ShareOriginal(const AbstractTexture* texture, u32 sequence)
{
  static const char* name = std::getenv("TSOB_POSE_GPU_BUS");
  static const bool share = std::getenv("TSOB_SHARE_ORIGINALS") != nullptr;
  static const char* force = std::getenv("TSOB_FORCE_ORIGINAL_CPU_FRAME");
  if (!share || !name || (force && sequence == std::strtoul(force, nullptr, 10)))
    return false;

  const auto start = TrialLongDisplayBus::Microseconds();
  if (g_backend_info.api_type == APIType::Vulkan && TwinSnakesVkHandoff::enabled)
  {
    if (!s_vulkan_writer)
      s_vulkan_writer = std::make_unique<TwinSnakesVkHandoff::OriginalWriter>(
          (std::string(name) + "-originals").c_str());
    return s_vulkan_writer->Offer(texture, sequence, start);
  }
  if (g_backend_info.api_type == APIType::D3D)
  {
    if (!s_d3d_writer)
      s_d3d_writer = std::make_unique<PoseGpu::Writer>((std::string(name) + "-originals").c_str(),
                                                       1, APIType::D3D);
    return s_d3d_writer->Offer(texture, sequence, start);
  }
  return false;
}

bool ReadOriginal(const AbstractTexture* texture, const MathUtil::Rectangle<int>& rect, u64 ticks)
{
  TextureConfig config{};
  config.width = rect.GetWidth();
  config.height = rect.GetHeight();
  if (!s_readback || s_readback->GetConfig() != config)
    s_readback = g_gfx->CreateStagingTexture(StagingTextureType::Readback, config);
  if (!s_readback)
    return false;

  const u32 stride = config.width * 4;
  s_pixels.resize(size_t(stride) * config.height);
  s_readback->CopyFromTexture(texture, rect, 0, 0, config.GetRect());
  s_readback->Flush();
  if (!s_readback->Map())
    return false;
  const auto* data = reinterpret_cast<const u8*>(s_readback->GetMappedPointer());
  const auto pitch = s_readback->GetMappedStride();
  const bool valid = data && pitch >= stride;
  if (valid)
  {
    for (u32 y = 0; y < config.height; ++y)
      std::memcpy(s_pixels.data() + y * stride, data + size_t(y) * pitch, stride);
    TrialLongDisplayBus::Remember(s_pixels.data(), config.width, config.height, stride, ticks,
                                  TrialLongDisplayBus::PixelFormat::Rgba8);
  }
  s_readback->Unmap();
  return valid;
}
}  // namespace

bool TrialUsesPresentedXfb()
{
  static const bool enabled = std::getenv("TSOB_TEST_CAPTURE_PRESENTED_XFB") &&
                              std::getenv("TSOB_SPLIT_NATIVE_ORIGINALS") &&
                              TrialLongDisplayBus::Active();
  return enabled;
}

void ReleaseTrialGpuXfbReadback()
{
  s_vulkan_writer.reset();
  s_d3d_writer.reset();
  s_readback.reset();
  std::vector<u8>().swap(s_pixels);
}

// The legacy recorder also accepts queued readbacks. Presented originals
// are complete when passed to the recorder, so use its synchronous path.
void PrepareTrialOriginalImage(u32) {}
bool EnqueueTrialOriginalReadback(u32, float) { return false; }

void TraceTrialXfbFetch(u64)
{
  static const bool trace = std::getenv("TSOB_QA_XFB_PHASES") != nullptr;
  if (trace)
    s_fetch_start = TrialLongDisplayBus::Microseconds();
}

void PublishTrialPresentedXfb(const AbstractTexture* texture, const MathUtil::Rectangle<int>& rect,
                              u64 ticks)
{
  static u32 sequence = 0;
  if (!texture || sequence >= TrialCaptureLimits::SessionLimit() ||
      texture->GetFormat() != AbstractTextureFormat::RGBA8 || rect.left < 0 || rect.top < 0 ||
      rect.GetWidth() <= 0 || rect.GetHeight() <= 0 ||
      static_cast<u32>(rect.right) > texture->GetWidth() ||
      static_cast<u32>(rect.bottom) > texture->GetHeight())
    return;
  const u32 width = rect.GetWidth();
  const u32 height = rect.GetHeight();
  if (!TrialLongDisplayBus::ValidImage(TrialLongDisplayBus::PixelFormat::Rgba8, width, height,
                                       width * 4))
    return;

  TrialLongDisplayBus::last_xfb = {};
  const bool shared = width == texture->GetWidth() && height == texture->GetHeight() &&
                      ShareOriginal(texture, sequence);
  if (shared)
  {
    // Only timing metadata travels in the CPU queue for a shared image.
    static constexpr u8 marker[] = {16, 128, 16, 128};
    TrialLongDisplayBus::Remember(marker, 2, 1, 4, ticks);
  }
  else if (!ReadOriginal(texture, rect, ticks))
  {
    std::fprintf(stderr, "[original transfer] CPU readback failed frame=%u\n", sequence);
    return;
  }

  TrialSplitCapture::last_original = sequence;
  TrialSplitCapture::last_original_tick = ticks;
  if (s_fetch_start)
    std::fprintf(stderr, "[original transfer] frame=%u shared=%d fetch_us=%llu\n", sequence,
                 shared, TrialLongDisplayBus::Microseconds() - s_fetch_start);
  PublishTrialOriginal(sequence++, Core::System::GetInstance().GetMemory().GetRAM());
}
