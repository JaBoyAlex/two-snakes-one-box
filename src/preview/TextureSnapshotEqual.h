#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>

namespace TextureSnapshot
{
inline bool Equal(const std::uint8_t* captured, const std::uint8_t* live, std::size_t size)
{
  while (size >= 64)
  {
    const auto compare = [captured, live](std::size_t offset)
    {
      const auto original = _mm_loadu_si128(reinterpret_cast<const __m128i*>(captured + offset));
      const auto current = _mm_loadu_si128(reinterpret_cast<const __m128i*>(live + offset));
      return _mm_cmpeq_epi8(original, current);
    };
    const auto first = _mm_and_si128(compare(0), compare(16));
    const auto second = _mm_and_si128(compare(32), compare(48));
    if (_mm_movemask_epi8(_mm_and_si128(first, second)) != 0xffff)
      return false;
    captured += 64;
    live += 64;
    size -= 64;
  }
  return size == 0 || std::memcmp(captured, live, size) == 0;
}
} // namespace TextureSnapshot
