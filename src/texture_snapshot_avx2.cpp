#include "texture_snapshot_avx2.h"

#include <cstring>
#include <immintrin.h>

bool EqualTextureAvx2(const std::uint8_t* captured, const std::uint8_t* live, std::size_t size)
{
  const auto compare = [](const std::uint8_t* a, const std::uint8_t* b) {
    const auto left = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(a));
    const auto right = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(b));
    return _mm256_cmpeq_epi8(left, right);
  };
  // Reuse the prefix check in the first full block. Keep subsequent
  // iterations at the original alignment with one mask test per block.
  if (size >= 32)
  {
    auto prefix = compare(captured, live);
    if (_mm256_movemask_epi8(prefix) != -1)
      return false;
    while (size >= 128)
    {
      const auto first = _mm256_and_si256(prefix, compare(captured + 32, live + 32));
      const auto second = _mm256_and_si256(compare(captured + 64, live + 64),
                                           compare(captured + 96, live + 96));
      if (_mm256_movemask_epi8(_mm256_and_si256(first, second)) != -1)
        return false;
      captured += 128;
      live += 128;
      size -= 128;
      if (size < 128)
        return size == 0 || std::memcmp(captured, live, size) == 0;
      prefix = compare(captured, live);
    }
    captured += 32;
    live += 32;
    size -= 32;
  }
  return size == 0 || std::memcmp(captured, live, size) == 0;
}

bool AllZeroAvx2(const std::uint8_t* data, std::size_t size)
{
  const auto load = [](const std::uint8_t* p) {
    return _mm256_loadu_si256(reinterpret_cast<const __m256i*>(p));
  };
  while (size >= 128)
  {
    const auto a = _mm256_or_si256(load(data), load(data + 32));
    const auto b = _mm256_or_si256(load(data + 64), load(data + 96));
    const auto bits = _mm256_or_si256(a, b);
    if (!_mm256_testz_si256(bits, bits))
      return false;
    size -= 128;
    data += 128;
  }
  for (std::size_t i = 0; i < size; ++i)
    if (data[i])
      return false;
  return true;
}
