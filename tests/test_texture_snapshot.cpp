#include "../src/texture_snapshot_avx2.h"

#include <windows.h>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <vector>

static_assert(ClearedTexturePair::Eligible(4096, 16384, 15, true));
static_assert(ClearedTexturePair::Eligible(4097, 16384, 31, true));
static_assert(!ClearedTexturePair::Eligible(4097, 16384, 15, true));
static_assert(!ClearedTexturePair::Eligible(4097, 16384, 29, true));
static_assert(!ClearedTexturePair::Eligible(4096, 16383, 15, true));
static_assert(!ClearedTexturePair::Eligible(4096, 16384, 15, false));

bool CheckClearedPair(bool avx2)
{
  constexpr auto bytes = ClearedTexturePair::bytes;
  constexpr std::size_t first = 7, second = first + bytes;
  std::vector<std::uint8_t> shadow(3 * bytes + first), other(shadow), live(bytes);
  ClearedTexturePair pair;
  const auto equal = [&](std::size_t offset) {
    return pair.Equal(shadow.data(), offset, live.data(), avx2);
  };
  for (auto offset : {first, second, first, second})
  {
    if (!equal(offset))
      return false;
    for (std::size_t i : {0u, 127u, 8192u, 16383u})
    {
      live[i] = 1;
      if (equal(offset))
        return false;
      live[i] = 0;
    }
  }
  // A single write can overlap both entries.
  pair.Invalidate(second - 1, 2);
  shadow[second - 1] = shadow[second] = 1;
  if (equal(first) || equal(second))
    return false;
  pair.Invalidate(second - 1, 2);
  shadow[second - 1] = shadow[second] = 0;
  if (!equal(first) || !equal(second) || !equal(second + bytes) || !equal(first))
    return false;
  other[first] = 1;
  if (pair.Equal(other.data(), first, live.data(), avx2))
    return false;
  pair.Clear();
  shadow[first] = 1;
  return !equal(first);
}

bool CheckShadow(bool avx2)
{
  constexpr std::size_t size = 448 * 1024;
  constexpr std::size_t offset = 17;
  std::vector<std::uint8_t> a(size + offset + 1), b(a), live(size);
  TextureShadow shadow;
  const auto equal = [&] {
    return shadow.Equal(a.data(), offset, live.data(), size, avx2);
  };
  if (!equal())
    return false;
  // Changing the live bytes must be visible even on repeated shadow hits.
  for (std::size_t i : {0u, 31u, 127u, 128u, 256u * 1024, 448u * 1024 - 1})
  {
    live[i] = 1;
    if (equal())
      return false;
    live[i] = 0;
  }
  b.back() = 1;
  if (shadow.Equal(b.data(), offset + 1, live.data(), size, avx2))
    return false;
  b[offset] = 1;
  if (shadow.Equal(b.data(), offset, live.data(), size, avx2))
    return false;
  for (std::size_t i : {offset, offset + size / 2, offset + size - 1})
  {
    if (!equal())
      return false;
    shadow.Invalidate(i - 1, 2);
    a[i] = 1;
    if (equal())
      return false;
    shadow.Invalidate(i, 1);
    a[i] = 0;
  }
  if (!equal())
    return false;
  shadow.Clear();
  a[offset] = 1;
  return !equal();
}

bool CheckDynamicUpdates(bool avx2)
{
  constexpr std::size_t half = 448 * 1024, size = 2 * half, offset = 17;
  std::vector<std::uint8_t> ram(offset + 2 * size + 1), live(size);
  TextureShadow shadow;
  const auto cleared = [&](std::size_t base) {
    return shadow.ClearedUpdate(ram.data(), base, live.data(), size, avx2);
  };
  for (const auto base : {offset, offset + size, offset, offset + size})
  {
    if (cleared(base) != avx2 ||
        !shadow.Equal(ram.data(), base + half, live.data(), half, avx2))
      return false;
    live.back() = 1;
    if (cleared(base) || shadow.Equal(ram.data(), base + half, live.data() + half, half, avx2))
      return false;
    live.back() = 0;
  }
  // A one-byte overhang must be read even when the rest is cached.
  ram.back() = 1;
  if (shadow.Equal(ram.data(), offset + size + half + 1, live.data(), half, avx2))
    return false;
  shadow.Invalidate(offset + size - 1, 2);
  ram[offset + size - 1] = ram[offset + size] = 1;
  if (cleared(offset) || cleared(offset + size))
    return false;
  live[0] = 1;
  return !cleared(offset + size) &&
         shadow.Equal(ram.data(), offset + size, live.data(), size, avx2);
}

int main()
{
  const bool avx2 = IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE) != FALSE;

  if (!CheckDynamicUpdates(false) || (avx2 && !CheckDynamicUpdates(true)))
    return 1;
  if (!CheckClearedPair(false) || (avx2 && !CheckClearedPair(true)))
    return 1;
  if (!CheckShadow(false) || (avx2 && !CheckShadow(true)))
    return 1;

  SYSTEM_INFO info{};
  GetSystemInfo(&info);
  const std::size_t page = info.dwPageSize;
  auto* base = static_cast<std::uint8_t*>(
      VirtualAlloc(nullptr, 4 * page, MEM_RESERVE, PAGE_NOACCESS));
  if (!base || !VirtualAlloc(base, page, MEM_COMMIT, PAGE_READWRITE) ||
      !VirtualAlloc(base + 2 * page, page, MEM_COMMIT, PAGE_READWRITE))
    return 1;

  // Both ranges end at inaccessible pages. Also exercise different alignments.
  for (std::size_t offset : {0u, 7u})
  {
    for (std::size_t size = 0; size <= page - offset; ++size)
    {
      auto* a = base + page - size;
      auto* b = base + 3 * page - size - offset;
      if (avx2)
      {
        std::memset(a, 0, size);
        if (!AllZeroAvx2(a, size))
          return 1;
        for (std::size_t i = 0; i < size; ++i)
        {
          a[i] = 0x80;
          if (AllZeroAvx2(a, size))
            return 1;
          a[i] = 0;
        }
      }
      for (std::size_t i = 0; i < size; ++i)
        a[i] = static_cast<std::uint8_t>(i * 37);
      if (size)
        std::memcpy(b, a, size);
      if (!EqualLiveTexture(a, b, size, avx2) || !EqualLiveTexture(a, b, size, false) ||
          (avx2 && size < 256 && !EqualTextureAvx2(a, b, size)))
      {
        std::fprintf(stderr, "Equal ranges rejected at size %zu offset %zu\n", size, offset);
        return 1;
      }
      for (std::size_t i = 0; i < size; ++i)
      {
        b[i] ^= 1;
        if (EqualLiveTexture(a, b, size, avx2) || EqualLiveTexture(a, b, size, false) ||
            (avx2 && size < 256 && EqualTextureAvx2(a, b, size)))
        {
          std::fprintf(stderr, "Missed byte %zu at size %zu offset %zu\n", i, size, offset);
          return 1;
        }
        b[i] ^= 1;
      }
    }
  }
  VirtualFree(base, 0, MEM_RELEASE);
  // Exercise the observed live texture sizes across many pages, with a
  // different alignment on each side and changes in the final block.
  for (std::size_t size : {280u * 1024, 448u * 1024})
  {
    std::vector<std::uint8_t> a(size, 0x55), b(size + 7, 0x55);
    if (!EqualLiveTexture(a.data(), b.data() + 7, size, avx2) ||
        !EqualLiveTexture(a.data(), b.data() + 7, size, false))
      return 1;
    for (std::size_t i = size - 256; i < size; ++i)
    {
      b[i + 7] ^= 0x80;
      if (EqualLiveTexture(a.data(), b.data() + 7, size, avx2) ||
          EqualLiveTexture(a.data(), b.data() + 7, size, false))
        return 1;
      b[i + 7] ^= 0x80;
    }
  }
  return 0;
}
