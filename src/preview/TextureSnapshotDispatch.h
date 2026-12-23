#pragma once

#include "TextureSnapshotEqual.h"
#include <cstddef>
#include <cstdint>
#include <cstring>

bool EqualTextureAvx2(const std::uint8_t* captured, const std::uint8_t* live, std::size_t size);

namespace TextureSnapshot
{
enum class Kernel
{
  Standard,
  Sse2,
  Avx2,
};

constexpr Kernel ChooseKernel(bool enabled, bool avx2_available)
{
  if (!enabled)
    return Kernel::Standard;
  return avx2_available ? Kernel::Avx2 : Kernel::Sse2;
}

inline bool EqualWithKernel(Kernel kernel, const std::uint8_t* captured, const std::uint8_t* live,
                            std::size_t size)
{
  if (size >= 256)
  {
    if (kernel == Kernel::Avx2)
      return EqualTextureAvx2(captured, live, size);
    if (kernel == Kernel::Sse2)
      return Equal(captured, live, size);
  }
  return size == 0 || std::memcmp(captured, live, size) == 0;
}
} // namespace TextureSnapshot
