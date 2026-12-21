#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

// The caller must check OS and CPU AVX2 support before entering this unit.
bool AllZeroAvx2(const std::uint8_t* data, std::size_t size);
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

// One entry per recorder. Only the private shadow is cached. The caller must
// invalidate before every shadow write and clear on reset or storage reuse.
class TextureShadow
{
public:
  void Clear() { m_size = 0; }

  void Invalidate(std::size_t offset, std::size_t size)
  {
    if (!size || !m_size)
      return;
    // Compare distances so neither range needs a potentially wrapping end.
    if (offset < m_offset ? m_offset - offset < size : offset - m_offset < m_size)
      Clear();
  }

  bool Equal(const std::uint8_t* shadow, std::size_t offset, const std::uint8_t* live,
             std::size_t size, bool avx2_available)
  {
    const auto* captured = shadow + offset;
    if (avx2_available && size >= 256 * 1024)
    {
      if (m_size == size && m_offset == offset && m_shadow == shadow)
        return AllZeroAvx2(live, size);
      if (AllZeroAvx2(captured, size))
      {
        m_shadow = shadow;
        m_offset = offset;
        m_size = size;
        return AllZeroAvx2(live, size);
      }
    }
    return EqualLiveTexture(captured, live, size, avx2_available);
  }

private:
  const std::uint8_t* m_shadow = nullptr;
  std::size_t m_offset = 0;
  std::size_t m_size = 0;
};
