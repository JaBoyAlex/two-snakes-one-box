#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>

namespace CapturedVertexIndices
{
struct Bounds
{
  std::uint16_t minimum;
  std::uint16_t maximum;
};

template <unsigned Bytes>
void Scan(const std::uint8_t* vertices, unsigned stride, unsigned offset, unsigned count,
          unsigned lanes, Bounds* out)
{
  const auto sign = _mm_set1_epi16(-32768);
  const auto sentinel = _mm_set1_epi16(-1);
  auto low = _mm_set1_epi16(32767);
  auto high = sign;
  for (unsigned i = 0; i < count; ++i)
  {
    const auto* vertex = vertices + std::size_t{i} * stride + offset;
    __m128i values;
    if constexpr (Bytes == 16)
    {
      values = _mm_loadu_si128(reinterpret_cast<const __m128i*>(vertex));
    }
    else if constexpr (Bytes == 8)
    {
      values = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(vertex));
    }
    else
    {
      std::int32_t first;
      std::memcpy(&first, vertex, sizeof(first));
      values = _mm_cvtsi32_si128(first);
      if constexpr (Bytes == 6)
      {
        std::uint16_t third;
        std::memcpy(&third, vertex + sizeof(first), sizeof(third));
        values = _mm_insert_epi16(values, third, 2);
      }
    }
    const auto indices = _mm_or_si128(_mm_slli_epi16(values, 8), _mm_srli_epi16(values, 8));
    // A sign-bit bias maps unsigned ordering to SSE2's signed min and max.
    // The skip index already acts as +32767 for min. Map it to -32768 for max.
    const auto biased = _mm_xor_si128(indices, sign);
    low = _mm_min_epi16(low, biased);
    high = _mm_max_epi16(high, _mm_xor_si128(biased, _mm_cmpeq_epi16(values, sentinel)));
  }
  std::uint16_t minima[8];
  std::uint16_t maxima[8];
  _mm_storeu_si128(reinterpret_cast<__m128i*>(minima), _mm_xor_si128(low, sign));
  _mm_storeu_si128(reinterpret_cast<__m128i*>(maxima), _mm_xor_si128(high, sign));
  for (unsigned i = 0; i < lanes; ++i)
    out[i] = {minima[i], maxima[i]};
}

// The caller supplies two to eight adjoining big-endian 16-bit indices per
// vertex. The input contains count consecutive vertices of stride bytes each.
inline void ScanGroup(const std::uint8_t* vertices, unsigned stride, unsigned offset,
                      unsigned count, unsigned lanes, Bounds* out)
{
  const unsigned available = stride - offset;
  if (lanes > 4 && available < 16 && count != 0)
  {
    // At least ten bytes belong to the current vertex. Before the last vertex,
    // the remaining bytes of the wide load fall inside the next vertex.
    Scan<16>(vertices, stride, offset, count - 1, lanes, out);
    const auto* last = vertices + std::size_t{count - 1} * stride + offset;
    for (unsigned lane = 0; lane < lanes; ++lane)
    {
      const auto* bytes = last + 2 * lane;
      const auto index = static_cast<std::uint16_t>((unsigned(bytes[0]) << 8) | bytes[1]);
      if (index != 65535)
      {
        out[lane].minimum = std::min(out[lane].minimum, index);
        out[lane].maximum = std::max(out[lane].maximum, index);
      }
    }
  }
  else if (lanes > 4)
    Scan<16>(vertices, stride, offset, count, lanes, out);
  else if (available >= 8)
    Scan<8>(vertices, stride, offset, count, lanes, out);
  else if (lanes == 3)
    Scan<6>(vertices, stride, offset, count, lanes, out);
  else
    Scan<4>(vertices, stride, offset, count, lanes, out);
}
}
