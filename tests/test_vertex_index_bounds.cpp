#include "../src/vertex_index_bounds.h"

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <random>
#include <utility>
#include <vector>
#include <windows.h>

using CapturedVertexIndices::Bounds;

void Check(bool condition, const char* description)
{
  if (!condition)
  {
    std::fprintf(stderr, "Failed: %s\n", description);
    std::abort();
  }
}

void CheckAdjacentGroupPlanning()
{
  enum class Format { Index8, Index16 };
  struct Component
  {
    Format format;
    unsigned offset;
  };
  std::array<Component, 8> components{};
  for (unsigned index = 0; index < components.size(); ++index)
    components[index] = {Format::Index16, 2 + 2 * index};

  const auto check = [&](unsigned first, unsigned count, unsigned stride, bool combine_narrow,
                         unsigned lanes, bool merged) {
    const auto group = CapturedVertexIndices::PlanAdjacentGroup(
        components, first, count, stride, Format::Index16, combine_narrow);
    Check(group.lanes == lanes && group.merged == merged, "adjacent group plan");
  };
  check(0, 8, 18, true, 8, false);   // Eight indices fit in a full load.
  check(0, 7, 17, true, 7, true);    // Seven indices fit in a narrow group.
  check(0, 7, 17, false, 4, false);  // Matching layout with merging disabled.
  check(4, 7, 17, false, 3, false);  // The unmerged remainder starts at lane four.
  check(0, 6, 14, true, 6, true);    // Exact-width tail stays in bounds.
  check(0, 4, 10, true, 4, false);   // No successor group.

  components[5].offset += 1;
  check(0, 7, 17, true, 5, true);    // Merge only the contiguous successor.
  components[4].offset += 1;
  check(0, 7, 17, true, 4, false);   // A gap prevents the merge.
  components[4] = {Format::Index8, 10};
  check(0, 7, 17, true, 4, false);   // A different index width prevents it too.
  check(4, 7, 17, true, 1, false);
}

std::uint64_t Compare(const std::uint8_t* data, unsigned stride, unsigned offset,
                      unsigned count, unsigned lanes)
{
  std::array<Bounds, 9> result{};
  result.fill({0x1234, 0xabcd});
  CapturedVertexIndices::ScanGroup(data, stride, offset, count, lanes, result.data());
  for (unsigned lane = 0; lane < lanes; ++lane)
  {
    std::uint16_t minimum = 65535;
    std::uint16_t maximum = 0;
    for (unsigned vertex = 0; vertex < count; ++vertex)
    {
      const auto* bytes = data + vertex * stride + offset + lane * 2;
      const auto index = static_cast<std::uint16_t>((unsigned(bytes[0]) << 8) | bytes[1]);
      if (index != 65535)
      {
        minimum = std::min(minimum, index);
        maximum = std::max(maximum, index);
      }
    }
    Check(result[lane].minimum == minimum && result[lane].maximum == maximum, "scalar bounds");
  }
  for (unsigned i = lanes; i < result.size(); ++i)
    Check(result[i].minimum == 0x1234 && result[i].maximum == 0xabcd, "output extent");
  return lanes;
}

void CheckRanges()
{
  struct Arrays
  {
    std::uint32_t array_bases[3];
    std::uint8_t array_strides[3];
  } arrays{{0x1000, 0x2000, 0x1000}, {8, 0, 12}};
  struct Component
  {
    unsigned array, array_offset, size;
  };
  const Component components[] = {{2, 4, 8}, {0, 0, 4}, {1, 2, 2}, {0, 4, 4}, {2, 0, 12}};
  const Bounds bounds[] = {{3, 5}, {65535, 0}, {7, 20}, {0, 65534}, {4, 4}};
  const unsigned expected[][2] = {
      {0x1028, 32}, {0x1000, 4}, {0x2002, 2}, {0x1004, 524276}, {0x1030, 12}};
  unsigned seen = 0;
  CapturedVertexIndices::VisitRanges(components, arrays, bounds, 5,
                                     [&](std::uint32_t start, std::uint32_t size) {
    Check(seen < 5 && start == expected[seen][0] && size == expected[seen][1],
          "ordered ranges including shared bases, skips and zero strides");
    ++seen;
  });
  Check(seen == 5, "visit every component");

  struct Request
  {
    std::uint32_t address, size, position, snapshot, type;
    bool dynamic;
    Request(std::uint32_t a, std::uint32_t n, std::uint32_t p, std::uint32_t s, std::uint32_t t,
            bool d) : address(a), size(n), position(p), snapshot(s), type(t), dynamic(d)
    {
    }
  };
  std::vector<Request> reads;
  reads.emplace_back(1, 2, 3, 4, 5, true);
  const auto append = [&](unsigned lanes) {
    return CapturedVertexIndices::AppendDeferredRanges(components, arrays, bounds, lanes,
                                                       reads, 123, 0xffffffffu, 7u);
  };
  Check(!append(0) && reads.size() == 1, "empty group leaves the queue intact");
  Check(!append(5) && reads.size() == 6 && reads.front().dynamic, "append after prior reads");
  for (unsigned i = 0; i < 5; ++i)
  {
    const auto& r = reads[i + 1];
    Check(r.address == expected[i][0] && r.size == expected[i][1] && r.position == 123 &&
              r.snapshot == 0xffffffffu && r.type == 7 && !r.dynamic,
          "deferred metadata and component order");
  }
  arrays.array_bases[1] |= 0x10000000;
  Check(append(5) && reads.size() == 11 && reads[8].address == 0x10002002,
        "indexed reads invalidated even for an interior extended-memory request");
  Check(!append(2) && reads.size() == 13, "invalidation does not leak to subsequent groups");
  Check(reads[11].address == reads[6].address && reads[11].size == reads[6].size &&
            reads[12].address == reads[7].address && reads[12].size == reads[7].size,
        "identical requests remain in the stream");
}

void CheckShortRanges(std::uint8_t* guarded, unsigned page_size)
{
  using CapturedVertexIndices::EqualShortRange;
  Check(EqualShortRange(nullptr, nullptr, 0), "empty comparison");
  std::array<std::uint8_t, 145> storage{};
  for (unsigned size = 1; size <= 129; ++size)
  {
    auto* tail = guarded + page_size - size;
    for (unsigned i = 0; i < size; ++i)
      tail[i] = static_cast<std::uint8_t>(i * 37 + size);
    for (unsigned offset = 0; offset < 16; ++offset)
    {
      auto* other = storage.data() + offset;
      std::memcpy(other, tail, size);
      Check(EqualShortRange(other, tail, size), "equal unaligned vertex data");
      for (unsigned i = 0; i < size; ++i)
      {
        other[i] ^= 0x80;
        Check(!EqualShortRange(other, tail, size), "high-bit mismatch before guard page");
        other[i] ^= 0x80;
      }
    }
    std::fill_n(tail, size, 0);
  }
}

void CheckImmediateRanges(std::uint8_t* guarded, unsigned page_size)
{
  struct Arrays
  {
    std::uint32_t array_bases[4];
    std::uint8_t array_strides[4];
  } arrays{{0x80001000, 0x10002000, 0x3fc0, 0x3000}, {4, 4, 4, 4}};
  struct Component
  {
    unsigned array, array_offset, size;
  };
  const Component components[] = {{0, 0, 4}, {0, 0, 4}, {1, 0, 4}, {2, 0, 4},
                                  {3, 0, 4}, {3, 0, 4}, {0, 4, 4}};
  const Bounds bounds[] = {{0, 31}, {0, 31}, {0, 31}, {0, 31}, {0, 30}, {65535, 0}, {0, 31}};
  unsigned probes = 0;
  std::vector<std::pair<unsigned, unsigned>> requests;
  CapturedVertexIndices::VisitImmediateRanges(
      components, arrays, bounds, 7, 0x3fff,
      [&](unsigned offset, unsigned size) {
        ++probes;
        Check(size == 128 && offset == (probes == 3 ? 0x1004 : 0x1000), "masked RAM probe");
        return requests.size() == 1;
      },
      [&](unsigned address, unsigned size) { requests.emplace_back(address, size); });
  Check(probes == 3, "do not probe extended memory, wrapped ranges or small requests");
  const std::vector<std::pair<unsigned, unsigned>> expected = {
      {0x80001000, 128}, {0x10002000, 128}, {0x3fc0, 128}, {0x3000, 124}, {0x3000, 4},
      {0x80001004, 128}};
  Check(requests == expected, "only skip live matches and retain fallback order and addresses");

  // A miss only avoids another page lookup. Every read still sees live RAM.
  CapturedVertexIndices::PageProbeMisses misses;
  unsigned lookups = 0, comparisons = 0, changes = 0;
  const auto miss = [&](unsigned, unsigned) {
    ++lookups;
    return false;
  };
  const auto hit = [](unsigned, unsigned) { return true; };
  Check(!misses.Verify(4095, 512, miss), "initial two-page miss");
  Check(!misses.Verify(0, 8193, hit), "larger span repeats a missed page");
  Check(misses.Verify(0, 4096, hit), "shorter span can still be verified");
  Check(misses.Verify(4096, 4096, hit), "different first page");
  Check(misses.Verify(0, 0, hit) && misses.Verify(0, 0xffffffffu, hit),
        "invalid ranges retain caller fallback");
  misses.Clear();
  Check(misses.Verify(4095, 512, hit), "retry on the next frame");
  const Bounds group[] = {{0, 127}};
  std::vector<std::uint8_t> current(0x1200), saved(current);
  const auto visit = [&] {
    CapturedVertexIndices::VisitImmediateRanges(
        components, arrays, group, 1, 0x3fff,
        [&](unsigned offset, unsigned size) { return misses.Verify(offset, size, miss); },
        [&](unsigned start, unsigned size) {
          Check(start == 0x80001000 && size == 512, "preserve changed request");
          ++changes;
          std::copy(current.begin(), current.end(), saved.begin());
        },
        current.data(), saved.data(), current.size(),
        [&](const auto* a, const auto* b, std::size_t size) {
          ++comparisons;
          return std::memcmp(a, b, size) == 0;
        });
  };
  visit();
  current.back() = 5;
  visit();
  visit();
  current[0x1000] = 42;
  visit();
  Check(lookups == 2 && comparisons == 4 && changes == 2, "recheck bytes after page misses");

  // Two aliases at the end of physical RAM. The first fallback refreshes the
  // shadow. The next read must see it, even within the same group.
  std::vector<std::uint8_t> live(0x307c), shadow(live.size());
  live.back() = 42;
  const Component small[] = {{3, 0, 4}, {3, 0, 4}, {3, 1, 4}, {1, 0, 4}, {2, 0, 4}};
  const Bounds short_bounds[] = {{0, 30}, {0, 30}, {0, 30}, {0, 0}, {0, 30}};
  requests.clear();
  CapturedVertexIndices::VisitImmediateRanges(
      small, arrays, short_bounds, 5, 0x3fff,
      [](unsigned, unsigned) { Check(false, "short read reached page tracker"); return false; },
      [&](unsigned address, unsigned size) {
        requests.emplace_back(address, size);
        if (address == 0x3000)
          shadow.back() = live.back();
      },
      live.data(), shadow.data(), live.size());
  const std::vector<std::pair<unsigned, unsigned>> fallback = {
      {0x3000, 124}, {0x3001, 124}, {0x10002000, 4}, {0x3fc0, 124}};
  Check(requests == fallback, "short reads respect physical RAM, aliases and shadow changes");

  // A missed page proof must compare only the requested bytes. Overlapping
  // requests observe the fallback's update before comparing again.
  live.resize(0x3080);
  shadow.resize(live.size());
  live.back() = 17;
  requests.clear();
  const Bounds large_bounds[] = {{0, 31}, {0, 31}, {0, 31}, {0, 31}, {0, 31}};
  CapturedVertexIndices::VisitImmediateRanges(
      small, arrays, large_bounds, 5, 0x3fff,
      [](unsigned, unsigned) { return false; },
      [&](unsigned address, unsigned size) {
        requests.emplace_back(address, size);
        if (address == 0x3000)
          shadow.back() = live.back();
      },
      live.data(), shadow.data(), live.size());
  const std::vector<std::pair<unsigned, unsigned>> large_fallback = {
      {0x3000, 128}, {0x3001, 128}, {0x10002000, 128}, {0x3fc0, 128}};
  Check(requests == large_fallback, "page misses preserve ordered changes and bounds");

  // End each comparison immediately before the inaccessible page. A mismatch
  // at any byte must still send the entire request to the recorder.
  std::uint8_t zeros[512]{};
  const Bounds one[] = {{0, 0}};
  arrays.array_bases[0] = 0x80000000;
  for (unsigned size = 1; size <= sizeof(zeros); ++size)
  {
    auto* bytes = guarded + page_size - size;
    std::fill_n(bytes, size, 0);
    const Component component[] = {{0, 0, size}};
    for (unsigned difference = 0; difference <= size; ++difference)
    {
      if (difference < size)
        bytes[difference] = 1;
      unsigned recorded = 0;
      unsigned range_probes = 0;
      CapturedVertexIndices::VisitImmediateRanges(
          component, arrays, one, 1, 0x3fff, [&](unsigned, unsigned) {
            ++range_probes;
            return false;
          },
          [&](unsigned address, unsigned length) {
            Check(address == 0x80000000 && length == size, "preserve immediate request");
            ++recorded;
          },
          bytes, zeros, size);
      Check(range_probes == unsigned(size >= 512), "bounded page tracker threshold");
      Check(recorded == unsigned(difference < size), "exact immediate comparison");
      if (difference < size)
        bytes[difference] = 0;
    }
  }
}

void CheckTransforms(std::uint8_t* guarded, unsigned page_size)
{
  using CapturedVertexIndices::CaptureTransform;
  for (unsigned words : {9u, 12u})
  {
    const unsigned bytes = words * 4;
    auto* live = guarded + page_size - bytes;
    std::fill_n(live, bytes, 0);
    std::array<std::uint8_t, 48> shadow{};
    unsigned marked = 0, emitted = 0;
    const auto mark = [&](unsigned address, unsigned size) {
      Check(address == 0x80000000 && size == bytes && marked == emitted &&
                std::memcmp(live, shadow.data(), bytes) != 0,
            "mark the original address before updating the shadow");
      ++marked;
    };
    const auto emit = [&](unsigned address, const std::uint8_t* data, unsigned size) {
      Check(address == 0x80000000 && size == bytes && marked == emitted + 1 &&
                data == shadow.data() && std::memcmp(live, data, bytes) == 0,
            "emit the updated shadow once");
      ++emitted;
    };
    const auto capture = [&](unsigned address, unsigned count, unsigned mask, unsigned limit) {
      return CaptureTransform(address, count, mask, live, shadow.data(), limit, mark, emit);
    };
    for (unsigned i = 0; i < bytes; ++i)
    {
      live[i] = static_cast<std::uint8_t>(i + 1);
      Check(capture(0x80000000, words, 63, bytes) && emitted == i + 1, "record each changed byte");
      Check(capture(0, words, 63, bytes) && emitted == i + 1, "unchanged physical alias");
    }
    Check(!capture(0x10000000, words, 63, bytes) && !capture(0, words, 31, bytes) &&
              !capture(0, words, 63, bytes - 1) && !capture(0, 16, 63, bytes) &&
              !capture(0, 0, 63, bytes) && !capture(1, words, 63, bytes) &&
              marked == bytes && emitted == bytes,
          "unsupported and truncated loads keep the recorder fallback");

    // Simulate a game write during invalidation. A later request must see
    // that write, but it must not change this command's recorded matrix.
    std::fill_n(live, bytes, 0x55);
    unsigned updates = 0;
    for (unsigned pass = 0; pass < 3; ++pass)
    {
      const auto expected = pass == 0 ? 0x55 : 0xaa;
      Check(CaptureTransform(0, words, 63, live, shadow.data(), bytes,
                             [&](unsigned, unsigned) { std::fill_n(live, bytes, 0xaa); },
                             [&](unsigned, const std::uint8_t* data, unsigned size) {
                               Check(size == bytes && std::all_of(data, data + size,
                                     [&](auto value) { return value == expected; }),
                                     "transform retains its compared bytes");
                               ++updates;
                             }),
            "capture while live transform changes");
      Check(updates == std::min(2u, pass + 1), "emit each transform change exactly once");
    }
  }
}

void CheckVertexPages()
{
  constexpr unsigned page = 4096;
  std::vector<std::uint8_t> live(3 * page), shadow(3 * page);
  for (unsigned offset : {0u, 1u, 1024u, 3584u, 3585u, 4095u})
  {
    for (unsigned size : {2047u, 2048u, 4095u, 4096u, 4097u, 8191u, 8192u})
    {
      const bool split = size >= 2048 && size < 8192 && offset + size > page;
      for (unsigned protected_pages = 0; protected_pages < 8; ++protected_pages)
      {
        unsigned skipped = 0, compared = 0, comparisons = 0;
        const auto verify = [&](unsigned start, unsigned bytes) {
          Check(split && bytes >= 512 && start / page == (start + bytes - 1) / page,
                "verify only eligible single-page spans");
          Check(start == offset + skipped + compared, "ordered page checks");
          if (!(protected_pages & (1u << (start / page))))
            return false;
          skipped += bytes;
          return true;
        };
        const auto equal = [&](const auto* a, const auto* b, unsigned bytes) {
          const unsigned start = offset + skipped + compared;
          Check(a == live.data() + start && b == shadow.data() + start &&
                    start + bytes <= offset + size, "exact unverified span");
          ++comparisons;
          compared += bytes;
          return std::memcmp(a, b, bytes) == 0;
        };
        const auto scan = [&] {
          skipped = compared = comparisons = 0;
          return CapturedVertexIndices::CompareVertexPages(
              live.data() + offset, shadow.data() + offset, offset, size, verify, equal);
        };
        Check(scan() && skipped + compared == size, "cover the entire range");
        if (split && protected_pages == 7)
          Check(skipped > 0, "reuse verified fragments");
        if (!split)
          Check(compared == size && comparisons == 1, "single comparison outside the split range");
        for (unsigned i = offset; i < offset + size;)
        {
          const auto end = std::min(offset + size, (i / page + 1) * page);
          if (!(protected_pages & (1u << (i / page))))
          {
            for (unsigned index : {i, end - 1})
            {
              live[index] = 1;
              Check(!scan(), "observe changes at either edge of a writable page");
              live[index] = 0;
            }
          }
          i = end;
        }
      }
    }
  }
}

void CheckByteTriples(std::uint8_t* guarded, unsigned page_size)
{
  std::array<Bounds, 4> result{};
  result.fill({0x1234, 0xabcd});
  for (unsigned count = 0; count < 6; ++count)
    Check(!CapturedVertexIndices::ScanByteTriples(nullptr, count, result.data()),
          "short triples use scalar path");

  for (unsigned count = 6; count <= 128; ++count)
  {
    auto* data = guarded + page_size - 3 * count;
    for (unsigned position = 0; position < count; ++position)
    {
      std::fill_n(data, 3 * count, 255);
      data[3 * position] = 0;
      data[3 * position + 1] = 254;
      data[3 * (count - 1 - position) + 1] = 127;
      Check(CapturedVertexIndices::ScanByteTriples(data, count, result.data()), "scan triples");
      Check(result[0].minimum == 0 && result[0].maximum == 0, "zero index");
      const unsigned maximum = position == count - 1 - position ? 127 : 254;
      Check(result[1].minimum == 127 && result[1].maximum == maximum, "unsigned triple bounds");
      Check(result[2].minimum == 65535 && result[2].maximum == 0, "all-skipped triple lane");
      Check(result[3].minimum == 0x1234 && result[3].maximum == 0xabcd, "triple output extent");
    }
  }

  // An unaligned maximum-length draw covers all byte values, including skips.
  constexpr unsigned count = 65535;
  std::vector<std::uint8_t> draw(1 + count * 3);
  for (unsigned i = 0; i < draw.size(); ++i)
    draw[i] = static_cast<std::uint8_t>(i);
  Check(CapturedVertexIndices::ScanByteTriples(draw.data() + 1, count, result.data()),
        "long packed draw");
  for (unsigned lane = 0; lane < 3; ++lane)
    Check(result[lane].minimum == 0 && result[lane].maximum == 254, "long triple bounds");
}

int main()
{
  CheckAdjacentGroupPlanning();
  CheckRanges();
  CheckVertexPages();
  SYSTEM_INFO info{};
  GetSystemInfo(&info);
  const auto page_size = info.dwPageSize;
  auto* guarded = static_cast<std::uint8_t*>(VirtualAlloc(nullptr, page_size * 2,
      MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
  Check(guarded != nullptr, "allocate guard page");
  DWORD old{};
  Check(VirtualProtect(guarded + page_size, page_size, PAGE_NOACCESS, &old) != 0, "arm guard page");
  CheckShortRanges(guarded, page_size);
  CheckImmediateRanges(guarded, page_size);
  CheckTransforms(guarded, page_size);
  CheckByteTriples(guarded, page_size);
  std::mt19937 rng(27);
  std::uint64_t compared = Compare(nullptr, 14, 1, 0, 6);
  using CapturedVertexIndices::CanGroupPrimitive;
  static_assert(CanGroupPrimitive(3, 12, 12, false, false));
  static_assert(CanGroupPrimitive(4, 12, 12, false, false));
  static_assert(!CanGroupPrimitive(2, 12, 12, false, false));
  static_assert(!CanGroupPrimitive(3, 0, 0, false, false));
  static_assert(!CanGroupPrimitive(3, 12, 14, false, false));
  static_assert(!CanGroupPrimitive(3, 12, 12, true, false));
  static_assert(!CanGroupPrimitive(3, 12, 12, false, true));

  // Place an unaligned triangle against the guard page. In each lane,
  // rotate the only non-skip index through all three vertices.
  for (unsigned lanes = 2; lanes <= 8; ++lanes)
  {
    const unsigned stride = 1 + 2 * lanes;
    auto* start = guarded + page_size - 3 * stride;
    for (unsigned vertex = 0; vertex < 3; ++vertex)
    {
      std::fill_n(start, 3 * stride, 0xff);
      for (unsigned lane = 0; lane < lanes; ++lane)
      {
        auto* value = start + vertex * stride + 1 + lane * 2;
        value[0] = static_cast<std::uint8_t>(0x7c + lane);
        value[1] = static_cast<std::uint8_t>(0xfe - lane);
      }
      compared += Compare(start, stride, 1, 3, lanes);
    }
  }

  // Six indices after a four-byte prefix. End the fourth record at the
  // guard page and vary the ignored prefix independently of the extrema.
  for (unsigned padding : {0u, 1u})
  {
    auto* quad = guarded + page_size - 64 - padding;
    for (unsigned active = 0; active <= 4; ++active)
    {
      std::fill_n(quad, 64, 0xff);
      for (unsigned i = 0; i < 4; ++i)
      {
        auto* vertex = quad + 16 * i;
        std::fill_n(vertex, 4, static_cast<std::uint8_t>(i * 85));
        if (active == i)
        {
          constexpr std::uint16_t values[] = {0, 1, 0x7fff, 0x8000, 0xfffe, 0xffff};
          for (unsigned lane = 0; lane < 6; ++lane)
          {
            vertex[4 + 2 * lane] = static_cast<std::uint8_t>(values[lane] >> 8);
            vertex[5 + 2 * lane] = static_cast<std::uint8_t>(values[lane]);
          }
        }
      }
      compared += Compare(quad, 16, 4, 4, 6);
    }
  }

  // Exercise every 16-bit value beside a skip, including both bias wrap points.
  // Each active lane has just one real index, so both extrema must equal it.
  for (unsigned index = 0; index <= 65535; ++index)
  {
    const auto hi = static_cast<std::uint8_t>(index >> 8);
    const auto lo = static_cast<std::uint8_t>(index);
    const std::uint8_t pair[] = {hi, lo, 255, 255, 255, 255, hi, lo};
    compared += Compare(pair, 4, 0, 2, 2);
  }
  for (unsigned lanes = 2; lanes <= 8; ++lanes)
  {
    compared += Compare(nullptr, lanes * 2, 0, 0, lanes);
    for (const unsigned count : {1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 15u, 16u, 17u, 18u, 19u})
    {
      const unsigned stride = lanes * 2;
      auto* start = guarded + page_size - count * stride;
      for (unsigned i = 0; i < count * stride; ++i)
        start[i] = static_cast<std::uint8_t>(i);
      start[count * stride - 2] = start[count * stride - 1] = 255;
      compared += Compare(start, stride, 0, count, lanes);
    }
  }
  // The final packed index may be the only valid sample. Check both sides
  // of the former short-scan threshold and leave all other lanes skipped.
  for (unsigned lanes : {5u, 7u})
  {
    const unsigned stride = 1 + 2 * lanes;
    for (unsigned count : {2u, 7u, 8u, 71u})
    {
      auto* start = guarded + page_size - count * stride;
      std::fill_n(start, count * stride, 255);
      start[count * stride - 2] = 0x80;
      start[count * stride - 1] = 0;
      compared += Compare(start, stride, 1, count, lanes);
    }
  }
  // Exercise the packed six-lane tail with an unaligned start, trailing
  // padding, and only one real sample in the final pair of output lanes.
  for (unsigned padding = 0; padding < 4; ++padding)
  {
    const unsigned stride = 1 + 12 + padding;
    for (unsigned count : {2u, 4u, 7u, 8u, 31u, 127u})
    {
      auto* start = guarded + page_size - count * stride;
      std::fill_n(start, count * stride, 255);
      start[9] = 0x80;
      start[10] = 0;
      auto* last = start + (count - 1) * stride;
      last[11] = 0xff;
      last[12] = 0xfe;
      compared += Compare(start, stride, 1, count, 6);
    }
  }
  // Either half can contain the only valid index. Include the exact-width
  // tail, and leave the other lanes entirely skipped.
  for (const unsigned stride : {6u, 8u})
  {
    for (const unsigned count : {16u, 17u})
    {
      auto* start = guarded + page_size - count * stride;
      std::fill_n(start, count * stride, 0xff);
      for (unsigned i = 0; i < count; ++i)
      {
        auto* index = start + i * stride + stride - 2;
        index[1] = 0xfe;
        compared += Compare(start, stride, 0, count, stride / 2);
        index[1] = 0xff;
      }
    }
  }
  for (unsigned pass = 0; pass < 25000; ++pass)
  {
    const unsigned lanes = 2 + rng() % 7;
    const unsigned offset = rng() % 7;
    const unsigned available = lanes * 2;
    const unsigned stride = offset + available + rng() % 11;
    const unsigned count = rng() % 81;
    auto* start = guarded + page_size - (count ? count : 1) * stride;
    for (unsigned i = 0; i < count * stride; ++i)
      start[i] = pass % 7 == 0 ? 255 : static_cast<std::uint8_t>(rng());
    if (count && pass % 3 == 0)
      for (unsigned v = 0; v < count; v += 3)
        start[v * stride + offset] = start[v * stride + offset + 1] = 255;
    compared += Compare(start, stride, offset, count, lanes);
  }
  std::vector<std::uint8_t> long_range(65535 * 17, 0xff);
  long_range[1] = 0;
  long_range[2] = 0;
  long_range[long_range.size() - 1] = 0xfe;
  compared += Compare(long_range.data(), 17, 1, 65535, 8);
  Check(VirtualFree(guarded, 0, MEM_RELEASE) != 0, "free guard pages");
  std::printf("Matched %llu indexed ranges, including guard-page edges and an all-sentinel lane.\n",
              static_cast<unsigned long long>(compared));
}
