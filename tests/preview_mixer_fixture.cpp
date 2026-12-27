// Synthetic inputs only. The checker extracts both Mix loops and the stereo
// and granule types from the pinned checkout into temporary include files.
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>

#ifdef _MSC_VER
#define MOCK_NOINLINE __declspec(noinline)
#else
#define MOCK_NOINLINE __attribute__((noinline))
#endif

using s16 = short;
using u32 = unsigned;
using DT_s = std::chrono::duration<double>;

namespace MathUtil
{
template <class T>
T SaturatingCast(long value)
{
  return static_cast<T>(std::clamp(value, -32768L, 32767L));
}
}

struct MixerFixture
{
#include "types.inc"

  static constexpr unsigned MAX_GRANULE_QUEUE_SIZE = 256;
  MixerFixture* m_mixer = this;
  u32 m_output_sample_rate = 48000, m_input_sample_rate_dividend = 48000;
  u32 m_input_sample_rate_divisor = 1, m_current_index = 0;
  float m_config_emulation_speed = 1, m_fade_volume = 1;
  bool m_config_audio_preserve_pitch = false;
  int m_config_audio_buffer_ms = 80;
  std::atomic<unsigned> m_LVolume{256}, m_RVolume{256}, m_granule_queue_size{};
  std::atomic<bool> m_queue_fading{false};
  Granule m_front{}, m_back{}, tone{};
  StereoPair m_quantization_error;
  unsigned calls = 0, mode = 0;

  bool Dequeue(Granule* output)
  {
    ++calls;
    if (mode == 1 || (mode == 2 && calls % 11 == 0))
      *output = tone;
    else
      *output = {};
    return calls % 13 < 2;
  }

#include "baseline.inc"
#include "preview.inc"
};

int main()
{
  MixerFixture a, b;
  std::mt19937 rng(4);
  for (auto& pair : a.tone)
    pair = {float(int(rng() % 65536) - 32768), float(int(rng() % 65536) - 32768)};
  b.tone = a.tone;
  std::array<s16, 2048> x{}, y{};
  long long frames = 0;
  for (unsigned i = 0; i < 12000; ++i)
  {
    const auto count = rng() % 1025;
    if (i % 37 == 0)
    {
      a.mode = b.mode = rng() % 3;
      a.m_input_sample_rate_dividend = b.m_input_sample_rate_dividend =
          std::array<unsigned, 4>{8000, 32000, 44100, 48000}[rng() % 4];
      a.m_output_sample_rate = b.m_output_sample_rate =
          std::array<unsigned, 3>{44100, 48000, 96000}[rng() % 3];
      a.m_current_index = b.m_current_index = rng();
      a.m_LVolume = b.m_LVolume = rng() % 257;
      a.m_RVolume = b.m_RVolume = rng() % 257;
      a.m_queue_fading = b.m_queue_fading = bool(rng() % 2);
      a.m_quantization_error = b.m_quantization_error = {};
      if (i % 2)
        a.m_quantization_error = b.m_quantization_error = {0.5f, -0.5f};
    }
    for (auto& value : x)
      value = s16(rng());
    y = x;
    a.Baseline(x.data(), count);
    b.Preview(y.data(), count);
    if (x != y || a.m_current_index != b.m_current_index || a.calls != b.calls ||
        a.m_fade_volume != b.m_fade_volume || a.m_granule_queue_size != b.m_granule_queue_size ||
        a.m_quantization_error.l != b.m_quantization_error.l ||
        a.m_quantization_error.r != b.m_quantization_error.r ||
        std::memcmp(&a.m_front, &b.m_front, sizeof(a.m_front)) ||
        std::memcmp(&a.m_back, &b.m_back, sizeof(a.m_back)))
    {
      std::printf("Mixer mismatch at callback %u\n", i);
      return 1;
    }
    frames += count;
  }
  std::printf("Matched %lld stereo frames and %u reloads\n", frames, a.calls);
}
