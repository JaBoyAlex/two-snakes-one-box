#include "../src/texture_snapshot_avx2.h"

#include <windows.h>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <vector>

int main()
{
  const bool avx2 = IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE) != FALSE;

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
