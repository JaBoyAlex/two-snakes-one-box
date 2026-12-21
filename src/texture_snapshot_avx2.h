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

// A dynamic framebuffer update may cover several smaller texture reads.
// Cache only verified zeroes in the recorder's private storage. Every hit
// checks the live bytes. Invalidate before writing and clear on storage reuse.
class TextureShadow
{
public:
  void Clear() { *this = {}; }

  void Invalidate(std::size_t offset, std::size_t size)
  {
    if (!size)
      return;
    for (auto& range : m_ranges)
    {
      if (offset < range.offset ? range.offset - offset < size : offset - range.offset < range.size)
        range.size = 0;
    }
  }

  // Dynamic updates only maintain the shadow. Never skip a copy on a
  // nonzero or unsupported range, even if two nonzero samples happen to agree.
  bool ClearedUpdate(const std::uint8_t* shadow, std::size_t offset, const std::uint8_t* live,
                     std::size_t size, bool avx2_available)
  {
    return ClearedShadow(shadow, offset, size, avx2_available) && AllZeroAvx2(live, size);
  }

  bool Equal(const std::uint8_t* shadow, std::size_t offset, const std::uint8_t* live,
             std::size_t size, bool avx2_available)
  {
    if (ClearedShadow(shadow, offset, size, avx2_available))
      return AllZeroAvx2(live, size);
    return EqualLiveTexture(shadow + offset, live, size, avx2_available);
  }

private:
  struct Range
  {
    std::size_t offset = 0;
    std::size_t size = 0;
  };

  bool ClearedShadow(const std::uint8_t* shadow, std::size_t offset, std::size_t size,
                     bool avx2_available)
  {
    if (!avx2_available || size < 256 * 1024)
      return false;
    if (m_shadow != shadow)
    {
      Clear();
      m_shadow = shadow;
    }
    for (const auto& range : m_ranges)
      if (offset >= range.offset && size <= range.size && offset - range.offset <= range.size - size)
        return true;
    if (!AllZeroAvx2(shadow + offset, size))
      return false;

    // Replace any smaller spans subsumed by the new proof first.
    for (auto& range : m_ranges)
      if (range.offset >= offset && range.size <= size && range.offset - offset <= size - range.size)
        range.size = 0;
    auto slot = m_next;
    if (!m_ranges[0].size)
      slot = 0;
    else if (!m_ranges[1].size)
      slot = 1;
    m_ranges[slot] = {offset, size};
    m_next = 1 - slot;
    return true;
  }

  const std::uint8_t* m_shadow = nullptr;
  Range m_ranges[2]{};
  unsigned m_next = 0;
};
