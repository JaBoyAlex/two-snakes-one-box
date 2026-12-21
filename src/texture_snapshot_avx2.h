#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

// The caller must check OS and CPU AVX2 support before entering this unit.
bool EqualTextureAvx2(const std::uint8_t* captured, const std::uint8_t* live, std::size_t size);

// Live reads must compare every byte even when the previous lookup used the
// same address. The baseline caller supplies the OS-checked capability.
inline bool EqualLiveTexture(const std::uint8_t* captured, const std::uint8_t* live,
                             std::size_t size, bool avx2_available)
{
  if (avx2_available && size >= 256)
    return EqualTextureAvx2(captured, live, size);
  return size == 0 || std::memcmp(captured, live, size) == 0;
}
