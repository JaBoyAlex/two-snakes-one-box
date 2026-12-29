#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <emmintrin.h>

namespace CapturedVertexIndices
{
// Triangles can use the same adjacent index scan as longer primitives.
// Display-list replay and detailed profiling need the per-component visitor.
constexpr bool CanGroupPrimitive(unsigned count, unsigned stride, unsigned layout_stride,
                                 bool replay_bounds, bool profiling)
{
  return count >= 3 && stride != 0 && stride == layout_stride && !replay_bounds && !profiling;
}

struct Bounds
{
  std::uint16_t minimum;
  std::uint16_t maximum;
};

struct AdjacentGroup
{
  std::uint8_t lanes;
  bool merged;
};

// Plan this once for a vertex layout. The recorder still checks that each
// primitive uses the cached stride and can take the grouped scan.
template <typename Components, typename Format>
constexpr AdjacentGroup PlanAdjacentGroup(const Components& components, unsigned first,
                                         unsigned count, unsigned stride, Format index16,
                                         bool combine_narrow)
{
  const auto count_adjacent = [&](unsigned start) {
    const auto& component = components[start];
    const unsigned limit = stride >= component.offset + 16 ? 8 : 4;
    unsigned lanes = 1;
    if (component.format == index16)
    {
      while (start + lanes < count && lanes < limit &&
             components[start + lanes].format == index16 &&
             components[start + lanes].offset == component.offset + 2 * lanes &&
             component.offset + 2 * (lanes + 1) <= stride)
        ++lanes;
    }
    return lanes;
  };

  unsigned lanes = count_adjacent(first);
  if (combine_narrow && lanes == 4 && first + lanes < count)
  {
    const unsigned offset = components[first].offset;
    const auto& next = components[first + lanes];
    if (stride - offset < 16 && next.format == index16 && next.offset == offset + 8)
      return {static_cast<std::uint8_t>(lanes + count_adjacent(first + lanes)), true};
  }
  return {static_cast<std::uint8_t>(lanes), false};
}

// Three contiguous 8-bit indices per vertex. A full load covers five
// vertices plus one byte. End the final load at the last vertex and shift
// out the extra leading byte. Overlap is harmless for min and max.
inline bool ScanByteTriples(const std::uint8_t* vertices, unsigned count, Bounds* out)
{
  if (count < 6)
    return false;

  const auto one = _mm_set1_epi8(1);
  const auto* end = vertices + std::size_t{count} * 3;
  auto low = _mm_srli_si128(_mm_loadu_si128(reinterpret_cast<const __m128i*>(end - 16)), 1);
  // Adding one wraps the skip value to zero, below every real index.
  auto high = _mm_add_epi8(low, one);
  for (const auto* p = vertices; p < end - 15; p += 15)
  {
    const auto values = _mm_loadu_si128(reinterpret_cast<const __m128i*>(p));
    low = _mm_min_epu8(low, values);
    high = _mm_max_epu8(high, _mm_add_epi8(values, one));
  }

  // Reduce the first four triples, then fold in the fifth. Byte 15
  // belongs to the next vertex and must never enter the result.
  const auto low_pair = _mm_min_epu8(low, _mm_srli_si128(low, 6));
  const auto high_pair = _mm_max_epu8(high, _mm_srli_si128(high, 6));
  low = _mm_min_epu8(_mm_min_epu8(low_pair, _mm_srli_si128(low_pair, 3)), _mm_srli_si128(low, 12));
  high = _mm_max_epu8(_mm_max_epu8(high_pair, _mm_srli_si128(high_pair, 3)), _mm_srli_si128(high, 12));

  // Extend a skipped minimum to 0xffff and preserve a zero maximum
  // for all-skipped lanes, matching the scalar reader.
  const auto mins = _mm_unpacklo_epi8(low, _mm_cmpeq_epi8(low, _mm_set1_epi8(-1)));
  const auto maxs = _mm_unpacklo_epi8(_mm_subs_epu8(high, one), _mm_setzero_si128());
  const auto bounds = _mm_unpacklo_epi16(mins, maxs);
  std::memcpy(out, &bounds, 3 * sizeof(Bounds));
  return true;
}

// For already scanned, contiguous index groups only. The recorder still
// observes each component in order, even when two arrays share a base.
template <typename Components, typename Arrays, typename Visit>
inline void VisitRanges(const Components& components, const Arrays& arrays,
                        const Bounds* bounds, unsigned lanes, Visit visit)
{
  for (unsigned lane = 0; lane < lanes; ++lane)
  {
    const auto& c = components[lane];
    const auto [minimum, maximum] = bounds[lane];
    // A completely skipped lane retains the recorder's element-zero read.
    const std::uint32_t first = minimum <= maximum ? minimum : 0;
    const std::uint32_t stride = arrays.array_strides[c.array];
    const std::uint32_t start = arrays.array_bases[c.array] + c.array_offset + stride * first;
    const std::uint32_t size = stride * (maximum - first) + c.size;
    visit(start, size);
  }
}

// One table per recorder, cleared each frame. A missed page proof can only
// select a fresh byte comparison, never establish that RAM is unchanged.
class PageProbeMisses
{
public:
  void Clear() { std::memset(m_pages, 0, sizeof(m_pages)); }

  template <typename Probe>
  bool Verify(std::uint32_t offset, std::uint32_t size, Probe probe)
  {
    if (!size || offset >= window || size > window - offset)
      return probe(offset, size);
    const auto first = offset / page_size;
    const auto count = (offset + size - 1) / page_size - first + 1;
    auto& missed = m_pages[first];
    // A larger span with the same first page includes the failed span.
    if (missed && count >= missed)
      return false;
    if (probe(offset, size))
      return true;
    if (count <= 255)
      missed = static_cast<std::uint8_t>(count);
    return false;
  }

private:
  static constexpr std::uint32_t page_size = 4096;
  static constexpr std::uint32_t window = 32 * 1024 * 1024;
  std::uint8_t m_pages[window / page_size]{};
};

// After a whole-range proof misses, compare mixed protected and writable
// pages in address order. Both pointers already point at the first byte of
// a bounded, non-wrapping range. Never carry a proof across fragments.
template <typename Verified, typename Equal>
inline bool CompareVertexPages(const std::uint8_t* live, const std::uint8_t* shadow,
                               std::uint32_t offset, std::uint32_t size,
                               Verified verified, Equal equal)
{
  constexpr std::uint32_t page = 4096;
  auto chunk = page - offset % page;
  if (size < 2048 || size >= 8192 || chunk >= size)
    return equal(live, shadow, size);

  while (size)
  {
    if (chunk > size)
      chunk = size;
    if ((chunk < 512 || !verified(offset, chunk)) && !equal(live, shadow, chunk))
      return false;
    live += chunk;
    shadow += chunk;
    offset += chunk;
    size -= chunk;
    chunk = page;
  }
  return true;
}

// Handle short unaligned streams without calling a variable-length memcmp.
// The two ends may overlap, but every load stays inside the request.
inline bool EqualShortRange(const std::uint8_t* a, const std::uint8_t* b, std::size_t size)
{
  if (size == 3)
    return ((a[0] ^ b[0]) | (a[1] ^ b[1]) | (a[2] ^ b[2])) == 0;
  if (size >= 16 && size <= 128)
  {
    const auto diff = [&](std::size_t i) {
      return _mm_xor_si128(_mm_loadu_si128(reinterpret_cast<const __m128i*>(a + i)),
                           _mm_loadu_si128(reinterpret_cast<const __m128i*>(b + i)));
    };
    auto bits = _mm_or_si128(diff(0), diff(size - 16));
    if (size > 32)
      bits = _mm_or_si128(bits, _mm_or_si128(diff(16), diff(size - 32)));
    if (size > 64)
    {
      const auto left = _mm_or_si128(diff(32), diff(48));
      const auto right = _mm_or_si128(diff(size - 64), diff(size - 48));
      bits = _mm_or_si128(bits, _mm_or_si128(left, right));
    }
    return _mm_movemask_epi8(_mm_cmpeq_epi8(bits, _mm_setzero_si128())) == 0xffff;
  }
  return size == 0 || std::memcmp(a, b, size) == 0;
}

struct CompareBytes
{
  bool operator()(const std::uint8_t* a, const std::uint8_t* b, std::size_t size) const
  {
    return EqualShortRange(a, b, size);
  }
};

// For bounded reads below 512 bytes, comparing directly costs less than
// probing the page tracker on Mantis. Keep both buffers valid for ram_size
// bytes throughout the group. Compare in order since recording a mismatch
// may update overlapping shadow bytes before the next request.
template <typename Components, typename Arrays, typename Verified, typename Record,
          typename Equal = CompareBytes>
inline void VisitImmediateRanges(const Components& components, const Arrays& arrays,
                                 const Bounds* bounds, unsigned lanes, std::uint32_t ram_mask,
                                 Verified verified, Record record, const std::uint8_t* live = nullptr,
                                 const std::uint8_t* shadow = nullptr, std::size_t ram_size = 0,
                                 Equal equal = {})
{
  VisitRanges(components, arrays, bounds, lanes, [&](std::uint32_t start, std::uint32_t size) {
    const auto offset = start & ram_mask;
    if ((start & 0x10000000u) || !size || size - 1 > ram_mask - offset)
    {
      record(start, size);
      return;
    }
    const bool bounded = live && shadow && offset < ram_size && size <= ram_size - offset;
    // Without buffers, preserve the tracker's original 128-byte minimum.
    if (size >= (bounded ? 512u : 128u) && verified(offset, size))
      return;
    // A writable page cannot prove equality. An exact comparison here
    // avoids repeating the page lookup in the recorder for unchanged data.
    if (!bounded || !equal(live + offset, shadow + offset, size))
      record(start, size);
  });
}

// Immediate indexed XF loads only. Let the caller record dirty shadow pages
// before copying, then emit the shadow bytes at the current command position.
// Returning false leaves the entire operation to the ordinary recorder.
template <typename Mark, typename Emit>
inline bool CaptureTransform(std::uint32_t address, unsigned words, std::uint32_t ram_mask,
                             const std::uint8_t* live, std::uint8_t* shadow, std::size_t ram_size,
                             Mark mark, Emit emit)
{
  if ((address & 0x10000000u) || !live || !shadow || (words != 9 && words != 12))
    return false;
  const auto offset = address & ram_mask;
  const unsigned bytes = words * 4;
  if (offset >= ram_size || bytes > ram_size - offset || bytes - 1 > ram_mask - offset)
    return false;

  // Retain the exact bytes compared. The game can update the live matrix
  // while mark() invalidates page tracking for the recorder's shadow.
  const auto capture = [&](unsigned size) {
    std::uint8_t sample[48];
    std::memcpy(sample, live + offset, size);
    if (std::memcmp(shadow + offset, sample, size) != 0)
    {
      mark(address, size);
      std::memcpy(shadow + offset, sample, size);
      emit(address, shadow + offset, size);
    }
  };
  if (words == 9)
    capture(36);
  else
    capture(48);
  return true;
}

// Deferred vertex reads all use one command position and the same frame
// snapshot. Preserve each request, including duplicates and extended-memory reads.
// The recorder must invalidate its indexed-read cache for the latter.
template <typename Components, typename Arrays, typename Queue, typename Type>
[[nodiscard]] inline bool AppendDeferredRanges(
    const Components& components, const Arrays& arrays, const Bounds* bounds, unsigned lanes,
    Queue& queue, std::uint32_t position, std::uint32_t snapshot, Type vertex_type)
{
  std::uint32_t addresses = 0;
  VisitRanges(components, arrays, bounds, lanes, [&](std::uint32_t start, std::uint32_t size) {
    addresses |= start;
    queue.emplace_back(start, size, position, snapshot, vertex_type, false);
  });
  return (addresses & 0x10000000u) != 0;
}

template <unsigned Bytes, bool IncludeLast = false, bool Paired = false, bool SeedFromTail = false>
void Scan(const std::uint8_t* vertices, unsigned stride, unsigned offset, unsigned count,
          unsigned lanes, Bounds* out, __m128i last = {})
{
  const auto sign = _mm_set1_epi16(-32768);
  const auto max_bias = _mm_set1_epi16(-32767);
  auto low = _mm_set1_epi16(32767);
  auto high = max_bias;
  const auto swap_bytes = [](__m128i values) {
    return _mm_or_si128(_mm_slli_epi16(values, 8), _mm_srli_epi16(values, 8));
  };
  const auto accumulate = [&](__m128i values) {
    const auto indices = swap_bytes(values);
    // A sign-bit bias maps unsigned ordering to SSE2's signed min and max.
    // For max, shift one further so 0xffff wraps below every valid index.
    // Starting at biased zero preserves max = 0 when all vertices are skipped.
    low = _mm_min_epi16(low, _mm_xor_si128(indices, sign));
    high = _mm_max_epi16(high, _mm_add_epi16(indices, max_bias));
  };
  if constexpr (SeedFromTail)
  {
    static_assert(IncludeLast);
    // The narrow tail supplies the first sample. Clamp max after scanning,
    // since a lane can contain only skip indices.
    const auto indices = swap_bytes(last);
    low = _mm_xor_si128(indices, sign);
    high = _mm_add_epi16(indices, max_bias);
  }
  else if constexpr (IncludeLast)
    accumulate(last);

  unsigned i = 0;
  if constexpr (Paired)
  {
    // Process two vertices in independent halves of the SSE2 register. For
    // six-byte records, leave the final vertex for the exact-width load below.
    constexpr unsigned tail = Bytes == 6 ? 1 : 0;
    static_assert(Bytes == 6 || Bytes == 8);
    for (; i < count - 1 - tail; i += 2)
    {
      const auto* pair = vertices + std::size_t{i} * stride + offset;
      const auto a = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(pair));
      const auto b = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(pair + stride));
      accumulate(_mm_unpacklo_epi64(a, b));
    }
    low = _mm_min_epi16(low, _mm_srli_si128(low, 8));
    high = _mm_max_epi16(high, _mm_srli_si128(high, 8));
  }
  for (; i < count; ++i)
  {
    const auto* vertex = vertices + std::size_t{i} * stride + offset;
    __m128i values;
    if constexpr (Bytes == 16)
    {
      values = _mm_loadu_si128(reinterpret_cast<const __m128i*>(vertex));
    }
    else if constexpr (Bytes == 8)
    {
      values = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(vertex));
    }
    else
    {
      std::int32_t first;
      std::memcpy(&first, vertex, sizeof(first));
      values = _mm_cvtsi32_si128(first);
      if constexpr (Bytes == 6)
      {
        std::uint16_t third;
        std::memcpy(&third, vertex + sizeof(first), sizeof(third));
        values = _mm_insert_epi16(values, third, 2);
      }
    }
    accumulate(values);
  }
  if constexpr (SeedFromTail)
    high = _mm_max_epi16(high, max_bias);
  low = _mm_xor_si128(low, sign);
  high = _mm_sub_epi16(high, max_bias);
  static_assert(sizeof(Bounds) == 4);
  const auto first = _mm_unpacklo_epi16(low, high);
  if (lanes <= 4)
  {
    // Keep the common two-to-four lane stores inline and leave the
    // first unused output untouched even when the caller has spare space.
    if (lanes == 4)
      std::memcpy(out, &first, sizeof(first));
    else if (lanes == 3)
      std::memcpy(out, &first, 3 * sizeof(Bounds));
    else
      std::memcpy(out, &first, 2 * sizeof(Bounds));
    return;
  }
  const auto second = _mm_unpackhi_epi16(low, high);
  std::memcpy(out, &first, sizeof(first));
  std::memcpy(out + 4, &second, (lanes - 4) * sizeof(Bounds));
}

// The caller supplies two to eight adjoining big-endian 16-bit indices per
// vertex. The input contains count consecutive vertices of stride bytes each.
inline void ScanGroup(const std::uint8_t* vertices, unsigned stride, unsigned offset,
                      unsigned count, unsigned lanes, Bounds* out)
{
  const unsigned available = stride - offset;
  if (lanes > 4 && available < 16 && count != 0)
  {
    const auto* last = vertices + std::size_t{count - 1} * stride + offset;
    if (count == 1)
    {
      for (unsigned lane = 0; lane < lanes; ++lane)
      {
        const auto* bytes = last + 2 * lane;
        const auto index = static_cast<std::uint16_t>((unsigned(bytes[0]) << 8) | bytes[1]);
        out[lane] = {index, index == 65535 ? std::uint16_t{0} : index};
      }
      return;
    }

    // Earlier loads can cross into the next vertex. The last load ends at the
    // last index and borrows at most six bytes from the preceding vertex.
    const auto tail = _mm_loadu_si128(reinterpret_cast<const __m128i*>(last + 2 * lanes - 16));
    // Constant lane counts let the compiler inline exact-width output stores.
    switch (lanes)
    {
    case 5:
      Scan<16, true, false, true>(vertices, stride, offset, count - 1, 5, out,
                                  _mm_srli_si128(tail, 6));
      return;
    case 6:
      Scan<16, true, false, true>(vertices, stride, offset, count - 1, 6, out,
                                  _mm_srli_si128(tail, 4));
      return;
    default:
      Scan<16, true, false, true>(vertices, stride, offset, count - 1, 7, out,
                                  _mm_srli_si128(tail, 2));
      return;
    }
  }
  else if (lanes > 4)
    Scan<16>(vertices, stride, offset, count, lanes, out);
  // On short primitives the final reduction costs more than pairing saves.
  else if (count >= 16 && available >= 8)
    Scan<8, false, true>(vertices, stride, offset, count, lanes, out);
  else if (count >= 16 && lanes == 3)
    Scan<6, false, true>(vertices, stride, offset, count, lanes, out);
  else if (available >= 8)
    Scan<8>(vertices, stride, offset, count, lanes, out);
  else if (lanes == 3)
    Scan<6>(vertices, stride, offset, count, lanes, out);
  else
    Scan<4>(vertices, stride, offset, count, lanes, out);
}
}
