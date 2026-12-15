#pragma once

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

template <unsigned Bytes, bool IncludeLast = false>
void Scan(const std::uint8_t* vertices, unsigned stride, unsigned offset, unsigned count,
          unsigned lanes, Bounds* out, __m128i last = {})
{
  const auto sign = _mm_set1_epi16(-32768);
  const auto sentinel = _mm_set1_epi16(-1);
  auto low = _mm_set1_epi16(32767);
  auto high = sign;
  const auto accumulate = [&](__m128i values) {
    const auto indices = _mm_or_si128(_mm_slli_epi16(values, 8), _mm_srli_epi16(values, 8));
    // A sign-bit bias maps unsigned ordering to SSE2's signed min and max.
    // The skip index already acts as +32767 for min. Map it to -32768 for max.
    const auto biased = _mm_xor_si128(indices, sign);
    low = _mm_min_epi16(low, biased);
    high = _mm_max_epi16(high, _mm_xor_si128(biased, _mm_cmpeq_epi16(values, sentinel)));
  };
  if constexpr (IncludeLast)
    accumulate(last);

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
    accumulate(values);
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
    const auto* last = vertices + std::size_t{count - 1} * stride + offset;
    if (count == 1)
    {
      for (unsigned lane = 0; lane < lanes; ++lane)
      {
        const auto* bytes = last + 2 * lane;
        const auto index = static_cast<std::uint16_t>((unsigned(bytes[0]) << 8) | bytes[1]);
        out[lane] = {index, index == 65535 ? std::uint16_t{0} : index};
      }
      return;
    }

    // Earlier loads can cross into the next vertex. The last load ends at the
    // last index and borrows at most six bytes from the preceding vertex.
    auto tail = _mm_loadu_si128(reinterpret_cast<const __m128i*>(last + 2 * lanes - 16));
    switch (lanes)
    {
    case 5:
      tail = _mm_srli_si128(tail, 6);
      break;
    case 6:
      tail = _mm_srli_si128(tail, 4);
      break;
    default:
      tail = _mm_srli_si128(tail, 2);
      break;
    }
    Scan<16, true>(vertices, stride, offset, count - 1, lanes, out, tail);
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
