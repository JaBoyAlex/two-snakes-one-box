#include "../src/capture_page_group.h"
#include "../src/protected_texture_hashes.h"

#include <array>
#include <cstdio>
#include <cstdlib>
#include <thread>

namespace
{
constexpr unsigned page = 4096;
constexpr unsigned size = 4 * page;

constexpr bool TestUnprotectedPageHint()
{
  twin_snakes::UnprotectedPageHint hint;
  if (hint.Overlaps(0, size))
    return false;
  hint.Remember(1);
  if (hint.Overlaps(0, page) || hint.Overlaps(page, 0) || hint.Overlaps(2 * page, 1) ||
      !hint.Overlaps(page - 1, 2) || !hint.Overlaps(2 * page - 1, 1) ||
      !hint.Overlaps(0, 3 * page))
    return false;
  hint.Remember(0);
  if (hint.Overlaps(page, page) || !hint.Overlaps(0, 1) || hint.Overlaps(0xffffffffu, 2))
    return false;
  hint.Reset();
  return !hint.Overlaps(0, size);
}
static_assert(TestUnprotectedPageHint());

constexpr bool TestColdRangeRetry()
{
  using twin_snakes::RetryCaptureInterior;
  constexpr unsigned bytes = 16 * page;
  if (RetryCaptureInterior(bytes - 1, 3, 19, 4, false, true) ||
      RetryCaptureInterior(bytes, 3, 19, 4, false, false))
    return false;
  unsigned deferred = 0, queued = 0;
  auto scan = [&](bool filled) {
    return twin_snakes::CaptureWritableMask(
        3, 17, [&](unsigned p) { return filled && p > 3 && p < 19; },
        [](unsigned p, unsigned count) { return p == 4 && count == 15; },
        [&](unsigned p, bool clean) {
          if (RetryCaptureInterior(bytes, 3, 19, p, clean, !filled))
            ++deferred;
          else
            ++queued;
          return false;
        });
  };
  // All bytes are checked on the first miss. Only the two edge pages
  // remain writable after the middle group is successfully verified.
  return scan(false) == 0x1ffff && deferred == 15 && queued == 2 &&
         scan(true) == 0x10001 && deferred == 15 && queued == 4;
}
static_assert(TestColdRangeRetry());

constexpr bool TestCaptureWritableMask()
{
  // One singleton, a failed group with a concurrent change, then a successful
  // group. Non-candidates include an already protected page and a dirty page.
  unsigned scans = 0, singles = 0, groups = 0;
  bool valid = true;
  const auto mask = twin_snakes::CaptureWritableMask(
      10, 9,
      [&](unsigned p) {
        valid &= p == 10 + scans++;
        return p != 11 && p != 15;
      },
      [&](unsigned p, unsigned n) {
        valid &= p == (groups++ ? 16u : 12u) && n == 3;
        return p == 16;
      },
      [&](unsigned p, bool clean) {
        valid &= p == 10 + singles++ && clean == (p != 11 && p != 15);
        return p != 13 && p != 15;
      });
  return valid && scans == 9 && singles == 6 && groups == 2 && mask == 0x28;
}
static_assert(TestCaptureWritableMask());

constexpr bool TestFullMask()
{
  unsigned scans = 0, singles = 0, groups = 0;
  const auto mask = twin_snakes::CaptureWritableMask(
      17, 64, [&](unsigned) { ++scans; return true; },
      [&](unsigned, unsigned) { ++groups; return false; },
      [&](unsigned p, bool) { ++singles; return p != 17 && p != 80; });
  return scans == 64 && groups == 1 && singles == 64 && mask == 0x8000000000000001ull;
}
static_assert(TestFullMask());

struct View
{
  std::uintptr_t start;
  unsigned offset;
  unsigned size;
};

void Check(bool ok, const char* message)
{
  if (!ok)
  {
    std::fprintf(stderr, "Failed: %s\n", message);
    std::abort();
  }
}

void TestProtectedHashes()
{
  twin_snakes::ProtectedTextureHashes cache;
  std::atomic<std::uint64_t> epoch{1};
  std::array<std::uint8_t, 65537> bytes{};
  auto* data = bytes.data();
  unsigned calls = 0;
  const auto hash = [&](const auto* p, unsigned n, unsigned samples) {
    ++calls;
    return std::uint64_t{p[n - 1]} + samples;
  };
  const auto offer = [&] { cache.Offer(data, 65536, epoch.load(), epoch); };
  const auto read = [&] { return cache.Compute(data, 65536, 0, hash); };
  offer();
  Check(read() == 0 && calls == 1, "seed a protected texture");
  offer();
  Check(read() == 0 && calls == 1, "reuse a confirmed zero checksum");
  Check(read() == 0 && calls == 2, "consume proof once");
  offer();
  cache.Begin();
  Check(read() == 0 && calls == 3, "new draw discards an unused proof");
  offer();
  Check(cache.Compute(data, 65536, 3, hash) == 3 && calls == 4, "different sample count");
  offer();
  Check(cache.Compute(data, 65536, 3, hash) == 3 && calls == 4, "same sample count");
  offer();
  Check(cache.Compute(data + 1, 65536, 0, hash) == 0 && calls == 5, "different address");
  offer();
  Check(cache.Compute(data, 65535, 0, hash) == 0 && calls == 6, "different size");
  offer();
  ++epoch;
  bytes[65535] = 7;
  Check(read() == 7 && calls == 7, "write after proof");
  offer();
  cache.Compute(data, 65536, 0, [&](const auto*, unsigned, unsigned) {
    ++epoch;
    return std::uint64_t{99};
  });
  offer();
  Check(read() == 7 && calls == 8, "write during checksum");
  offer();
  Check(read() == 7 && calls == 8, "reuse after reacquiring protection");
  offer();
  Check(cache.Compute(data, 65537, 0, hash) == 0 && calls == 9, "proof too short");
  cache.Offer(data, 65537, epoch.load(), epoch);
  Check(cache.Compute(data, 65537, 0, hash) == 0 && calls == 10, "size participates in key");
  cache.Offer(data, 65535, epoch.load(), epoch);
  Check(cache.Compute(data, 65535, 0, hash) == 0 && calls == 11, "small range bypass");
  offer();
  Check(cache.Compute(data, 65536, 512, hash) == 519 && calls == 12, "preview samples");
  offer();
  Check(cache.Compute(data, 65536, 128, hash) == 135 && calls == 13, "changed sampling");
}

// Only the test writer can enter this handler. Hold the fault until the main
// thread has rolled back the mapping and published its protection history.
thread_local volatile std::uint8_t* write_target{};
HANDLE fault_seen{};
HANDLE rollback_done{};
std::array<bool, 4> history{};

LONG CALLBACK ResumeWriter(EXCEPTION_POINTERS* fault)
{
  const auto* record = fault->ExceptionRecord;
  if (!write_target || record->ExceptionCode != EXCEPTION_ACCESS_VIOLATION ||
      record->NumberParameters < 2 || record->ExceptionInformation[0] != 1 ||
      record->ExceptionInformation[1] != reinterpret_cast<std::uintptr_t>(write_target))
    return EXCEPTION_CONTINUE_SEARCH;
  SetEvent(fault_seen);
  if (WaitForSingleObject(rollback_done, 5000) != WAIT_OBJECT_0 || !history[1])
    return EXCEPTION_CONTINUE_SEARCH;
  MEMORY_BASIC_INFORMATION info{};
  const auto* address = const_cast<const std::uint8_t*>(write_target);
  if (VirtualQuery(address, &info, sizeof(info)) != sizeof(info) || info.Protect != PAGE_READWRITE)
    return EXCEPTION_CONTINUE_SEARCH;
  return EXCEPTION_CONTINUE_EXECUTION;
}

DWORD Protection(const void* address)
{
  MEMORY_BASIC_INFORMATION info{};
  Check(VirtualQuery(address, &info, sizeof(info)) == sizeof(info), "query");
  return info.Protect;
}
}

int main()
{
  TestProtectedHashes();
  HANDLE mapping = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, size, nullptr);
  Check(mapping != nullptr, "anonymous mapping");
  const auto map = [&] {
    return static_cast<std::uint8_t*>(MapViewOfFile(mapping, FILE_MAP_WRITE, 0, 0, size));
  };
  auto* source = map();
  auto* other = map();
  Check(source && other, "map two aliases");
  std::array<std::uint8_t, size> shadow{};
  const View a{reinterpret_cast<std::uintptr_t>(source), 0, size};
  const View b{reinterpret_cast<std::uintptr_t>(other), 0, size};
  const std::array views{a, b};
  constexpr std::array touched{false, true, true, false};
  auto protect = [&](const auto& ranges, unsigned first, unsigned count) {
    return twin_snakes::ProtectCaptureGroup(ranges, source, shadow.data(), size, first, count,
                                           history);
  };
  Check(!protect(views, 1, 0) && !protect(views, 3, 2) && !protect(views, ~0u, 2),
        "invalid ranges");
  Check(!protect(std::array{b}, 1, 2), "missing source mapping");
  Check(!protect(std::array{a, View{b.start, 0, 2 * page}}, 1, 2), "partial alias");
  Check(!protect(std::array{a, View{b.start + 1, 0, size}}, 1, 2), "misaligned alias");
  std::array<bool, 2> short_history{};
  Check(!twin_snakes::ProtectCaptureGroup(views, source, shadow.data(), size, 1, 2, short_history),
        "missing history for last page");
  Check(history == std::array<bool, 4>{}, "preflight leaves history intact");

  // Fail the second alias, the bulk restore and the first single-page attempt.
  // Use real Windows mappings for every successful call.
  unsigned restores = 0;
  auto transient_failure = [&](void* address, SIZE_T bytes, DWORD mode, DWORD* prior) -> BOOL {
    if (mode == PAGE_READONLY && address == other + page)
      return FALSE;
    if (mode == PAGE_READWRITE && ++restores <= 2)
      return FALSE;
    return VirtualProtect(address, bytes, mode, prior);
  };
  Check(!twin_snakes::ProtectCaptureGroup(views, source, shadow.data(), size, 1, 2, history,
                                         transient_failure), "partial setup");
  Check(restores == 4 && history == touched, "retain partial protection history after retry");
  Check(Protection(source + page) == PAGE_READWRITE &&
        Protection(source + 2 * page) == PAGE_READWRITE, "transient rollback recovered");
  history.fill(false);
  fault_seen = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  rollback_done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  auto* handler = AddVectoredExceptionHandler(1, ResumeWriter);
  Check(fault_seen && rollback_done && handler, "install writer test");
  std::thread writer;
  auto interrupted = [&](void* address, SIZE_T bytes, DWORD mode, DWORD* prior) -> BOOL {
    if (mode == PAGE_READONLY && address == other + page)
    {
      writer = std::thread([&] {
        write_target = source + page;
        *write_target = 42;
        write_target = nullptr;
      });
      Check(WaitForSingleObject(fault_seen, 5000) == WAIT_OBJECT_0, "writer reached protected alias");
      return FALSE;
    }
    return VirtualProtect(address, bytes, mode, prior);
  };
  for (unsigned count : {1u, 2u})
  {
    ResetEvent(fault_seen);
    ResetEvent(rollback_done);
    history.fill(false);
    source[page] = 0;
    Check(!twin_snakes::ProtectCaptureGroup(views, source, shadow.data(), size, 1, count, history,
                                           interrupted), "rollback with waiting writer");
    SetEvent(rollback_done);
    writer.join();
    Check(other[page] == 42, "waiting write reached both aliases");
    Check(history == std::array<bool, 4>{false, true, count == 2, false},
          "remember exactly the pages a blocked writer could have touched");
  }
  Check(RemoveVectoredExceptionHandler(handler) != 0, "remove writer test handler");
  CloseHandle(fault_seen);
  CloseHandle(rollback_done);
  history.fill(false);
  source[page] = 0;
  other[3 * page - 1] = 1;
  Check(!protect(views, 1, 2), "changed final byte");
  Check(history == touched, "retain rollback history for a waiting writer");
  history.fill(false);
  for (auto* base : {source, other})
    for (unsigned i = 0; i < 4; ++i)
      Check(Protection(base + i * page) == PAGE_READWRITE, "rollback both aliases");
  source[3 * page - 1] = 0;
  DWORD prior{};
  Check(VirtualProtect(other + 2 * page, page, PAGE_READONLY, &prior), "split mapping");
  Check(!protect(views, 1, 2), "different protection within alias");
  Check(Protection(source + page) == PAGE_READWRITE &&
        Protection(other + 2 * page) == PAGE_READONLY, "preflight leaves protection intact");
  Check(VirtualProtect(other + 2 * page, page, PAGE_READWRITE, &prior), "restore split");
  Check(protect(views, 1, 1), "protect one clean page");
  Check(Protection(other + page) == PAGE_READONLY && Protection(other + 2 * page) == PAGE_READWRITE,
        "single-page protection leaves neighbor writable");
  Check(twin_snakes::RestoreCaptureGroup(views, source, size, 1, 1), "release one clean page");
  Check(protect(views, 1, 2), "protect adjacent clean pages");
  Check(history == touched, "retain successful protection history");
  for (auto* base : {source, other})
  {
    for (unsigned i = 0; i < 4; ++i)
      Check(Protection(base + i * page) == (i == 1 || i == 2 ? PAGE_READONLY : PAGE_READWRITE),
            "protect only requested pages");
  }

  using twin_snakes::RestoreCaptureGroup;
  Check(!RestoreCaptureGroup(views, source, size, 1, 0) &&
        !RestoreCaptureGroup(views, source, size, 3, 2) &&
        !RestoreCaptureGroup(views, source, size, 1, ~0u), "invalid release ranges");
  Check(!RestoreCaptureGroup(std::array{a, View{b.start, 0, 2 * page}}, source, size, 1, 2),
        "partial release alias");
  Check(!RestoreCaptureGroup(views, source, size, 0, 4), "reject mixed permissions");
  Check(Protection(source + page) == PAGE_READONLY && Protection(other + page) == PAGE_READONLY,
        "release preflight leaves aliases intact");
  unsigned calls = 0;
  auto release = [&](void* address, SIZE_T bytes, DWORD mode, DWORD* previous) -> BOOL {
    ++calls;
    Check(bytes == 2 * page && mode == PAGE_READWRITE, "one release per mapped view");
    return VirtualProtect(address, bytes, mode, previous);
  };
  Check(RestoreCaptureGroup(views, source, size, 1, 2, release) && calls == 2, "group release");
  Check(!RestoreCaptureGroup(views, source, size, 1, 2), "reject already writable pages");
  Check(protect(views, 1, 2), "rearm before simulated release failure");
  auto fail_second = [&](void* address, SIZE_T bytes, DWORD mode, DWORD* previous) -> BOOL {
    return address != other + page && VirtualProtect(address, bytes, mode, previous);
  };
  Check(!RestoreCaptureGroup(views, source, size, 1, 2, fail_second), "signal partial release");
  Check(Protection(source + page) == PAGE_READWRITE && Protection(other + page) == PAGE_READONLY,
        "second alias still needs fallback");
  for (auto* base : {source, other})
  {
    for (unsigned i = 1; i <= 2; ++i)
      Check(VirtualProtect(base + i * page, page, PAGE_READWRITE, &prior), "single-page fallback");
    for (unsigned i = 0; i < 4; ++i)
      Check(Protection(base + i * page) == PAGE_READWRITE, "all pages writable after fallback");
    UnmapViewOfFile(base);
  }
  CloseHandle(mapping);
}
