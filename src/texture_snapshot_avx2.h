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

// Two alternating cleared textures occur in the live recorder. Only cache
// zeroes in the private copy. Every call must still read the live bytes.
// Invalidate before every shadow write and clear on storage reuse.
class ClearedTexturePair
{
public:
  static constexpr std::size_t bytes = 16 * 1024;

  // The tracker numbers writable pages relative to the first page.
  // Leave mixed or fully protected ranges to its ordinary comparison.
  static constexpr bool Eligible(std::size_t offset, std::size_t size,
                                 std::uint64_t writable_pages, bool avx2_available)
  {
    constexpr std::size_t page = 4096;
    const auto pages = bytes / page + (offset % page != 0);
    return avx2_available && size == bytes && writable_pages == ((std::uint64_t{1} << pages) - 1);
  }

  void Clear() { *this = {}; }

  void Invalidate(std::size_t offset, std::size_t size)
  {
    if (!size)
      return;
    for (auto& entry : m_entries)
    {
      if (entry.shadow && (offset < entry.offset ? entry.offset - offset < size :
                                                  offset - entry.offset < bytes))
        entry.shadow = nullptr;
    }
  }

  bool Equal(const std::uint8_t* shadow, std::size_t offset, const std::uint8_t* live,
             bool avx2_available)
  {
    if (avx2_available)
    {
      for (const auto& entry : m_entries)
        if (entry.shadow == shadow && entry.offset == offset)
          return AllZeroAvx2(live, bytes);
      if (AllZeroAvx2(shadow + offset, bytes))
      {
        const auto slot = !m_entries[0].shadow ? 0 : !m_entries[1].shadow ? 1 : m_next;
        m_entries[slot] = {shadow, offset};
        m_next = 1 - slot;
        return AllZeroAvx2(live, bytes);
      }
    }
    return EqualLiveTexture(shadow + offset, live, bytes, avx2_available);
  }

private:
  struct Entry
  {
    const std::uint8_t* shadow = nullptr;
    std::size_t offset = 0;
  };
  Entry m_entries[2]{};
  unsigned m_next = 0;
};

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
