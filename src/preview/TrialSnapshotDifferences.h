#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>

template <uint32_t PageCount> class TrialSnapshotDifferences
{
public:
  static constexpr uint32_t PageSize = 4096;
  static constexpr uint32_t WordSize = 64;

  void Begin(const uint8_t* shadow, const uint8_t* snapshot)
  {
    m_shadow = shadow;
    m_snapshot = snapshot;
    m_valid.fill(false);
    m_built_pages = 0;
  }

  uint32_t BuiltPages() const { return m_built_pages; }

  bool Differs(uint32_t offset, uint32_t size)
  {
    const uint32_t end = offset + size;
    for (uint32_t page = offset / PageSize; page <= (end - 1) / PageSize; ++page)
    {
      const uint32_t base = page * PageSize;
      if (!m_valid[page])
        Build(page, base);
      const auto& info = m_pages[page];
      if (!info.words)
        continue;
      const auto selection = WithinPage(offset, end, base);
      const uint64_t overlap = info.words & WordBits(selection.first_word, selection.last_word);
      if (!overlap)
        continue;
      if (selection.first_word == selection.last_word)
      {
        if (info.bytes[selection.first_word] & selection.first_bytes & selection.last_bytes)
          return true;
        continue;
      }
      const auto edges =
          (uint64_t{1} << selection.first_word) | (uint64_t{1} << selection.last_word);
      if ((overlap & ~edges) ||
          ((overlap >> selection.first_word) & 1 &&
           (info.bytes[selection.first_word] & selection.first_bytes)) ||
          ((overlap >> selection.last_word) & 1 &&
           (info.bytes[selection.last_word] & selection.last_bytes)))
        return true;
    }
    return false;
  }

  void CopiedFromSnapshot(uint32_t offset, uint32_t size)
  {
    const uint32_t end = offset + size;
    for (uint32_t page = offset / PageSize; page <= (end - 1) / PageSize; ++page)
    {
      if (!m_valid[page])
        continue;
      auto& info = m_pages[page];
      const auto selection = WithinPage(offset, end, page * PageSize);
      uint64_t covered = info.words & WordBits(selection.first_word, selection.last_word);
      while (covered)
      {
        const uint32_t i = std::countr_zero(covered);
        covered &= covered - 1;
        uint64_t mask = ~uint64_t{0};
        if (i == selection.first_word)
          mask &= selection.first_bytes;
        if (i == selection.last_word)
          mask &= selection.last_bytes;
        info.bytes[i] &= ~mask;
        if (!info.bytes[i])
          info.words &= ~(uint64_t{1} << i);
      }
    }
  }

  void Invalidate(uint32_t first, uint32_t last)
  {
    std::fill(m_valid.begin() + first, m_valid.begin() + last + 1, false);
  }

private:
  struct Page
  {
    uint64_t words;
    std::array<uint64_t, PageSize / WordSize> bytes;
  };

  struct Mask
  {
    uint32_t first_word;
    uint32_t last_word;
    uint64_t first_bytes;
    uint64_t last_bytes;
  };

  static uint64_t WordBits(uint32_t first, uint32_t last)
  {
    return (~uint64_t{0} << first) & (~uint64_t{0} >> (63 - last));
  }

  static Mask WithinPage(uint32_t offset, uint32_t end, uint32_t base)
  {
    const uint32_t first = std::max(offset, base) - base;
    const uint32_t last = std::min(end - 1, base + PageSize - 1) - base;
    return {first / WordSize, last / WordSize, ~uint64_t{0} << (first % WordSize),
            ~uint64_t{0} >> (63 - last % WordSize)};
  }

  void Build(uint32_t page, uint32_t base)
  {
    auto& info = m_pages[page];
    info.words = 0;
    m_valid[page] = true;
    ++m_built_pages;
    const uint8_t* old = m_shadow + base;
    const uint8_t* fresh = m_snapshot + base;
    if (std::memcmp(old, fresh, PageSize) == 0)
      return;
    for (uint32_t word = 0; word < PageSize / WordSize; ++word)
    {
      uint64_t equal = 0;
      for (uint32_t part = 0; part < WordSize; part += 16)
      {
        const auto at = word * WordSize + part;
        const auto a = _mm_loadu_si128(reinterpret_cast<const __m128i*>(old + at));
        const auto b = _mm_loadu_si128(reinterpret_cast<const __m128i*>(fresh + at));
        equal |= uint64_t(_mm_movemask_epi8(_mm_cmpeq_epi8(a, b))) << part;
      }
      info.bytes[word] = ~equal;
      info.words |= uint64_t(equal != ~uint64_t{0}) << word;
    }
  }

  std::array<Page, PageCount> m_pages;
  std::array<bool, PageCount> m_valid;
  const uint8_t* m_shadow;
  const uint8_t* m_snapshot;
  uint32_t m_built_pages;
};
