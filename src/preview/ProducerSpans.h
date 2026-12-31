#pragma once

#include <array>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstdint>

namespace ProducerSpans
{
using Clock = std::chrono::steady_clock;
enum class Kind : unsigned
{
  Lead,
  Flush,
  XfbCopy,
  XfbReadback,
  Enqueue,
  Resolve,
  EfbCopy,
  Draw,
  DrawTexture,
  Pipeline,
  DrawSubmit,
  PipelineConfig,
  PipelineCreate,
  TextureResolve,
  TextureRecord,
  TextureHash,
  TexturePartial,
  TextureReinterpret,
  TexturePalette,
  TextureInvalidate,
  TextureNew,
  TextureAllocate,
  TextureDecodeGpu,
  DecodeShader,
  TextureUpload,
  VulkanSubmitWait,
  VulkanFenceWait,
  VulkanCounterWait,
  FifoOtherWait,
  FifoSwapWait,
  FifoQueryWait,
  FifoBufferWait,
  VulkanReuseWait,
  FifoDecode,
  FifoAsyncRequests,
  PacketSlotWait,
  PacketSlotCommit,
  PacketWrite,
  D3DReadbackMap
};
struct Event
{
  Kind kind;
  std::int64_t begin;
  std::int64_t end;
};
// The 4,608-field pursuit replay records about 33,000 scopes with readback timing.
inline std::array<Event, 65536> events{};
inline std::atomic_size_t count{0};
inline thread_local std::uint32_t latest_frame{};

inline bool Focused()
{
  return (latest_frame >= 47 && latest_frame <= 55) ||
         (latest_frame >= 277 && latest_frame <= 281) ||
         (latest_frame >= 440 && latest_frame <= 444);
}

inline std::int64_t Timestamp(Clock::time_point now)
{
  return std::chrono::duration_cast<std::chrono::microseconds>(now.time_since_epoch()).count();
}

inline void Dump()
{
  const char* path = std::getenv("TSOB_PRODUCER_SPANS");
  std::FILE* stream{};
  if (!path || fopen_s(&stream, path, "wb"))
    return;
  const auto total = count.load(std::memory_order_relaxed);
  std::fprintf(stream, "count,%zu,capacity,%zu\n", total, events.size());
  constexpr const char* tags[]{"lead",
                               "flush",
                               "xfb-copy",
                               "xfb-readback",
                               "enqueue",
                               "resolve",
                               "efb-copy",
                               "draw",
                               "draw-texture",
                               "pipeline",
                               "draw-submit",
                               "pipeline-config",
                               "pipeline-create",
                               "texture-resolve",
                               "texture-record",
                               "texture-hash",
                               "texture-partial",
                               "texture-reinterpret",
                               "texture-palette",
                               "texture-invalidate",
                               "texture-new",
                               "texture-allocate",
                               "texture-decode-gpu",
                               "decode-shader",
                               "texture-upload",
                               "vk-submit-wait",
                               "vk-fence-wait",
                               "vk-counter-wait",
                               "fifo-other-wait",
                               "fifo-swap-wait",
                               "fifo-query-wait",
                               "fifo-buffer-wait",
                               "vk-reuse-wait",
                               "fifo-decode",
                               "fifo-async-requests",
                               "packet-slot-wait",
                               "packet-slot-commit",
                               "packet-write",
                               "d3d-readback-map"};
  static_assert(sizeof(tags) / sizeof(*tags) == static_cast<unsigned>(Kind::D3DReadbackMap) + 1);
  for (std::size_t i = 0; i < total && i < events.size(); ++i)
  {
    const auto& [kind, begin, end] = events[i];
    std::fprintf(stream, "%s,%lld,%lld\n", tags[static_cast<unsigned>(kind)],
                 static_cast<long long>(begin), static_cast<long long>(end));
  }
  std::fclose(stream);
}

inline bool Enabled()
{
  static const bool enabled = std::getenv("TSOB_PRODUCER_SPANS") && std::atexit(Dump) == 0;
  return enabled;
}

inline void Record(Kind kind, Clock::time_point begin)
{
  const auto end = Timestamp(Clock::now());
  const auto start = Timestamp(begin);
  if (end - start < 100)
    return;
  const auto index = count.fetch_add(1, std::memory_order_relaxed);
  if (index < events.size())
    events[index] = {kind, start, end};
}

struct Scope
{
  explicit Scope(Kind kind, bool active = true)
      : kind(kind), start(active && Enabled() ? Clock::now() : Clock::time_point{})
  {
  }

  ~Scope()
  {
    if (start != Clock::time_point{})
      Record(kind, start);
  }

  Kind kind;
  Clock::time_point start;
};
} // namespace ProducerSpans
