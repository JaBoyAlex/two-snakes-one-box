#pragma once

#include <array>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>

// Private preview diagnostic. Keep the audio callback free of file I/O,
// allocation and locks. Never retain sample values or game data.
namespace PreviewMixerTrace
{
struct Sample
{
  long long us;
  unsigned limit;
  unsigned depth;
  bool dma;
};

inline std::array<Sample, 65536> samples{};
inline std::atomic_uint count{0};
static_assert(std::atomic_uint::is_always_lock_free);

inline void Dump()
{
  const char* path = std::getenv("TSOB_MIXER_TRACE");
  std::FILE* file{};
  if (!path || fopen_s(&file, path, "wb"))
    return;
  const unsigned total = count.load(std::memory_order_relaxed);
  std::fprintf(file, "count,%u,capacity,%zu\n", total, samples.size());
  std::fprintf(file, "us,queue,limit,depth\n");
  for (unsigned i = 0; i < total && i < samples.size(); ++i)
  {
    const auto& s = samples[i];
    std::fprintf(file, "%lld,%s,%u,%u\n", s.us, s.dma ? "dma" : "stream", s.limit, s.depth);
  }
  std::fclose(file);
}

inline const bool enabled = std::getenv("TSOB_MIXER_TRACE") && std::atexit(Dump) == 0;

inline void Record(bool dma, std::size_t limit, std::size_t depth)
{
  using namespace std::chrono;
  const auto i = count.fetch_add(1, std::memory_order_relaxed);
  if (i < samples.size())
    samples[i] = {duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count(),
                  static_cast<unsigned>(limit), static_cast<unsigned>(depth), dma};
}
}  // namespace PreviewMixerTrace

// Record callback sizes and queue publication times without copying PCM.
namespace PreviewAudioSourceTrace
{
enum class Kind
{
  Callback,
  CallbackDone,
  Dma,
  Stream,
  DmaFull,
  StreamFull,
};

struct Event
{
  long long us;
  Kind kind;
  unsigned value;
};

inline std::array<Event, 131072> events{};
inline std::atomic_uint count{};
inline long long Stamp()
{
  using namespace std::chrono;
  return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
inline void Dump()
{
  const char* path = std::getenv("TSOB_AUDIO_SOURCE_TRACE");
  std::FILE* file{};
  if (!path || fopen_s(&file, path, "wb") != 0)
    return;
  const unsigned total = count.load(std::memory_order_relaxed);
  std::fprintf(file, "count,%u,capacity,%zu\nus,kind,value\n", total, events.size());
  constexpr const char* names[]{"callback", "callback_done", "dma", "stream", "dma_full",
                                "stream_full"};
  for (unsigned i = 0; i < total && i < events.size(); ++i)
  {
    const auto& e = events[i];
    std::fprintf(file, "%lld,%s,%u\n", e.us, names[static_cast<unsigned>(e.kind)], e.value);
  }
  std::fclose(file);
}
inline const bool enabled = std::getenv("TSOB_AUDIO_SOURCE_TRACE") && std::atexit(Dump) == 0;
inline void Record(Kind kind, unsigned value)
{
  const auto us = Stamp();
  const auto i = count.fetch_add(1, std::memory_order_relaxed);
  if (i < events.size())
    events[i] = {us, kind, value};
}
}  // namespace PreviewAudioSourceTrace
