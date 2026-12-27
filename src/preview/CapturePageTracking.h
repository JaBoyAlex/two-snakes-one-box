#pragma once
#include <chrono>
#include "capture_page_group.h"
#include "protected_texture_hashes.h"
#include <memory>

#include <windows.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <mutex>
#include <vector>

#include "Core/HW/Memmap.h"
#include "Core/PowerPC/MMU.h"

namespace TrialVertexWriteTracking
{
constexpr u32 PageSize = 4096;
enum class Mode
{
  Off,
  Audit,
  Reuse
};
enum class Mutation
{
  Other,
  DBAT,
  PageTable
};

inline Mode ReadMode()
{
  static const auto mode = []
  {
    const char* option = std::getenv("TSB_TEST_FIFO_WRITE_TRACKING");
    if (option && std::strcmp(option, "audit") == 0)
      return Mode::Audit;
    if (option && std::strcmp(option, "reuse") == 0)
      return Mode::Reuse;
    return Mode::Off;
  }();
  return mode;
}

struct View
{
  uintptr_t start;
  u32 offset;
  u32 size;
};

enum class PageState : u8
{
  Unknown,
  WaitUntilNextFrame,
  Protected,
  Dirty
};

struct Stats
{
  u64 protected_pages{};
  u64 write_faults{};
  u64 rearm_attempts{};
  u64 candidates{};
  u64 reuse_bytes{};
  u64 reused{};
  u64 changed{};
  u64 restored{};
  u64 analyzed_bytes{};
  u64 compared_bytes{};
  u64 verified_partial{};
  u64 partial_mismatches{};
  bool probe_observed{};
};

struct Tracker
{
  std::recursive_mutex mutex;
  std::vector<View> views;
  std::vector<PageState> pages;
  std::vector<u32> retry_pages;
  std::vector<bool> was_protected;
  const u8* source{};
  u32 ram_size{};
  bool tracking{};
  bool non_bat_possible{};
  bool ran_probe{};
  void* handler{};
  Stats stats{};
};

inline Tracker& State()
{
  static Tracker tracker;
  return tracker;
}

inline bool InView(const View& view, u32 offset)
{
  return offset >= view.offset && offset - view.offset < view.size;
}

inline bool ChangeProtection(void* page, DWORD type)
{
  DWORD previous{};
  return VirtualProtect(page, PageSize, type, &previous) != FALSE;
}

inline bool RestorePage(Tracker& tracking, u32 offset)
{
  bool restored = true;
  for (const auto& view : tracking.views)
  {
    if (InView(view, offset))
    {
      auto* alias = reinterpret_cast<void*>(view.start + offset - view.offset);
      restored &= ChangeProtection(alias, PAGE_READWRITE);
    }
  }
  if (restored)
    ++tracking.stats.restored;
  return restored;
}

inline std::atomic<u64> g_range_epoch{1};

inline void InvalidateRangePlans()
{
  g_range_epoch.fetch_add(1, std::memory_order_release);
}

// Every classified mutation runs under Tracker::mutex and publishes its epoch
// before restoring write permissions. Any unclassified epoch expires all proofs.
inline constexpr u32 ProofPageCount = 32 * 1024 * 1024 / PageSize;
inline constexpr u32 WholeProof = ProofPageCount;
inline constexpr u32 PreserveProofs = WholeProof + 1;
inline std::array<std::atomic<u64>, ProofPageCount> g_page_epoch{};
inline std::atomic<u64> g_proof_floor{1};
inline std::atomic<u64> g_classified_epoch{1};

enum class PageProofMode
{
  Off,
  Audit,
  Reuse
};

inline PageProofMode PageProofOption()
{
  static const auto mode = []
  {
    const char* option = std::getenv("TSOB_QA_PAGE_GENERATIONS");
    if (option && std::strcmp(option, "audit") == 0)
      return PageProofMode::Audit;
    if (option && std::strcmp(option, "reuse") == 0)
      return PageProofMode::Reuse;
    return PageProofMode::Off;
  }();
  return mode;
}

inline void InvalidateProofs(u32 page)
{
  const u64 previous = g_range_epoch.fetch_add(1, std::memory_order_release);
  if (PageProofOption() == PageProofMode::Off)
    return;

  const u64 epoch = previous + 1;
  if (g_classified_epoch.load(std::memory_order_relaxed) != previous || page == WholeProof)
    g_proof_floor.store(epoch, std::memory_order_relaxed);
  if (page < ProofPageCount)
    g_page_epoch[page].store(epoch, std::memory_order_relaxed);
  g_classified_epoch.store(epoch, std::memory_order_release);
}

inline bool RetryWrittenPages()
{
  static const bool enable = std::getenv("TSB_TEST_FIFO_REARM_WRITTEN_PAGES") != nullptr;
  return enable;
}

inline LONG CALLBACK WatchWrite(EXCEPTION_POINTERS* fault)
{
  const auto* record = fault->ExceptionRecord;
  if (record->ExceptionCode != EXCEPTION_ACCESS_VIOLATION || record->NumberParameters < 2 ||
      record->ExceptionInformation[0] != 1)
    return EXCEPTION_CONTINUE_SEARCH;

  auto& tracking = State();
  const uintptr_t hit = record->ExceptionInformation[1];
  std::lock_guard guard(tracking.mutex);
  for (const auto& view : tracking.views)
  {
    if (hit < view.start || hit - view.start >= view.size)
      continue;
    const u32 page = (view.offset + static_cast<u32>(hit - view.start)) / PageSize;
    const u32 offset = page * PageSize;
    auto& state = tracking.pages[page];
    if (state == PageState::Protected)
    {
      InvalidateProofs(page);
      state = PageState::Dirty;
      ++tracking.stats.write_faults;
      if (RetryWrittenPages())
        tracking.retry_pages.push_back(page);
      return RestorePage(tracking, offset) ? EXCEPTION_CONTINUE_EXECUTION
                                           : EXCEPTION_CONTINUE_SEARCH;
    }
    // Another writer may already have restored protection while this fault waited.
    if (tracking.was_protected[page])
    {
      MEMORY_BASIC_INFORMATION info{};
      if (VirtualQuery(reinterpret_cast<const void*>(hit), &info, sizeof(info)) == sizeof(info) &&
          info.State == MEM_COMMIT && info.Protect == PAGE_READWRITE)
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    break;
  }
  return EXCEPTION_CONTINUE_SEARCH;
}

inline void StopLocked(Tracker& tracking, const char* reason)
{
  if (!tracking.tracking)
    return;
  InvalidateProofs(WholeProof);
  tracking.tracking = false;
  static unsigned shutdown_id{};
  bool grouped = true;
  unsigned runs = 0, combined = 0, individual = 0;
  auto begin = std::chrono::steady_clock::now();
  for (u32 page = 0; page < tracking.pages.size();)
  {
    if (tracking.pages[page] != PageState::Protected)
    {
      ++page;
      continue;
    }
    u32 end = page + 1;
    while (end < tracking.pages.size() && tracking.pages[end] == PageState::Protected)
      ++end;
    if (grouped && end > page + 1 &&
        twin_snakes::RestoreCaptureGroup(tracking.views, tracking.source, tracking.ram_size, page,
                                         end - page))
    {
      ++runs;
      combined += end - page;
      tracking.stats.restored += end - page;
      while (page < end)
        tracking.pages[page++] = PageState::Dirty;
    }
    else
    {
      while (page < end)
      {
        if (!RestorePage(tracking, page * PageSize))
          std::terminate();
        tracking.pages[page++] = PageState::Dirty;
        ++individual;
      }
    }
  }
  auto us = std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now() -
                                                                  begin)
                .count();
  std::fprintf(stderr, "[release86] mode=%u runs=%u grouped=%u single=%u time_us=%lld\n",
               unsigned(grouped), runs, combined, individual, us);
  const auto& s = tracking.stats;
  std::fprintf(
      stderr,
      "[gx protected cache] stop=%s armed=%llu faults=%llu candidates=%llu reuse_bytes=%llu"
      " reused=%llu changed=%llu restored=%llu probe=%u rearm=%llu\n",
      reason, s.protected_pages, s.write_faults, s.candidates, s.reuse_bytes, s.reused, s.changed,
      s.restored, static_cast<unsigned>(s.probe_observed), s.rearm_attempts);
  if (s.analyzed_bytes)
  {
    std::fprintf(stderr,
                 "[gx mixed compare] requested=%llu compared=%llu verified=%llu mismatches=%llu\n",
                 s.analyzed_bytes, s.compared_bytes, s.verified_partial, s.partial_mismatches);
  }
}

inline void Stop(const char* reason)
{
  if (ReadMode() == Mode::Off)
    return;
  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  StopLocked(tracking, reason);
}

inline std::unique_lock<std::recursive_mutex> BeforeMutation(Mutation kind)
{
  if (ReadMode() == Mode::Off)
    return {};
  auto& tracking = State();
  std::unique_lock guard(tracking.mutex);
  StopLocked(tracking, "mapping change");
  if (kind == Mutation::DBAT)
    tracking.non_bat_possible = false;
  if (kind == Mutation::PageTable)
    tracking.non_bat_possible = true;
  // Mapping changes serialize with capture setup. The prototypes retain the old
  // BAT descriptors until another capture initializes a fresh set.
  return guard;
}

// Forget the last failed check before retrying protection on the next frame.
inline thread_local twin_snakes::UnprotectedPageHint s_unprotected_page;

inline void Start(Memory::MemoryManager& memory)
{
  s_unprotected_page.Reset();
  if (ReadMode() == Mode::Off)
    return;
  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  StopLocked(tracking, "capture replaced");
  if (!memory.GetPhysicalBase() || !memory.GetLogicalBase() ||
      memory.GetHostPageSize() != PageSize || tracking.non_bat_possible)
  {
    std::fprintf(stderr, "[gx protected cache] unavailable fastmem=%u app_pages=%u\n",
                 static_cast<unsigned>(memory.GetPhysicalBase() != nullptr),
                 static_cast<unsigned>(tracking.non_bat_possible));
    return;
  }

  tracking.views.clear();
  tracking.source = memory.GetRAM();
  tracking.ram_size = memory.GetRamSize();
  tracking.views.push_back({reinterpret_cast<uintptr_t>(tracking.source), 0, tracking.ram_size});
  tracking.views.push_back(
      {reinterpret_cast<uintptr_t>(memory.GetPhysicalBase()), 0, tracking.ram_size});
  auto entries = reinterpret_cast<u8* const*>(memory.GetLogicalPageMappingsBase());
  const auto ram = reinterpret_cast<uintptr_t>(tracking.source);
  const auto logical = reinterpret_cast<uintptr_t>(memory.GetLogicalBase());
  for (u32 entry = 0; entry < PowerPC::BAT_PAGE_COUNT; ++entry)
  {
    const auto addr = reinterpret_cast<uintptr_t>(entries[entry]);
    if (addr < ram || addr - ram + PowerPC::BAT_PAGE_SIZE > tracking.ram_size)
      continue;
    const u32 physical = static_cast<u32>(addr - ram);
    const auto alias = logical + u64(entry) * PowerPC::BAT_PAGE_SIZE;
    auto& prior = tracking.views.back();
    if (prior.start + prior.size == alias && prior.offset + prior.size == physical)
      prior.size += PowerPC::BAT_PAGE_SIZE;
    else
      tracking.views.push_back({alias, physical, PowerPC::BAT_PAGE_SIZE});
  }
  if (tracking.views.size() < 3)
    return;
  tracking.pages.assign(tracking.ram_size / PageSize, PageState::Unknown);
  tracking.was_protected.assign(tracking.pages.size(), false);
  tracking.retry_pages.clear();
  tracking.retry_pages.reserve(tracking.pages.size());
  tracking.stats = {};
  tracking.ran_probe = false;
  if (!tracking.handler)
    tracking.handler = AddVectoredExceptionHandler(1, WatchWrite);
  tracking.tracking = tracking.handler != nullptr;
  std::fprintf(stderr, "[gx protected cache] start=%u alias_ranges=%zu\n", tracking.tracking,
               tracking.views.size());
}

inline bool ProtectCleanPage(Tracker& tracking, u32 offset, const u8* shadow)
{
  if (!twin_snakes::ProtectCaptureGroup(tracking.views, tracking.source, shadow, tracking.ram_size,
                                        offset / PageSize, 1, tracking.was_protected))
    return false;
  ++tracking.stats.protected_pages;

  return true;
}

inline void InvalidateShadow(u32 offset, u32 size)
{
  if (ReadMode() == Mode::Off || size == 0)
    return;
  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  if (!tracking.tracking || size > tracking.ram_size || offset > tracking.ram_size - size)
    return;
  const u32 first = offset / PageSize;
  const u32 last = (offset + size - 1) / PageSize;
  for (u32 page = first; page <= last; ++page)
  {
    if (tracking.pages[page] == PageState::Protected)
    {
      InvalidateProofs(page);
      tracking.pages[page] = PageState::Dirty;
      RestorePage(tracking, page * PageSize);
      std::fprintf(stderr, "[gx consumed XF] invalidated cached vertex page\n");
    }
  }
}

inline void NextFrame()
{
  s_unprotected_page.Reset();
  if (ReadMode() == Mode::Off)
    return;
  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  // A retry can only promote a writable page to protected. Keep existing
  // writable spans conservative until the next write invalidates the cache.
  static const bool keep_plans = std::getenv("TSB_TEST_FIFO_RANGE_KEEP_ON_RETRY") != nullptr;
  if (!keep_plans && !tracking.retry_pages.empty())
    InvalidateProofs(PreserveProofs);
  for (const u32 page : tracking.retry_pages)
  {
    auto& state = tracking.pages[page];
    if (state == PageState::Dirty && RetryWrittenPages())
    {
      state = PageState::Unknown;
      ++tracking.stats.rearm_attempts;
    }
    else if (state == PageState::WaitUntilNextFrame)
    {
      state = PageState::Unknown;
    }
  }
  tracking.retry_pages.clear();
}

inline bool CleanCandidate(const Tracker& tracking, u32 page, const u8* shadow)
{
  const u32 aligned = page * PageSize;
  return tracking.pages[page] == PageState::Unknown &&
         std::memcmp(tracking.source + aligned, shadow + aligned, PageSize) == 0;
}

inline bool CheckPageProtection(Tracker& tracking, u32 page, const u8* shadow, bool clean)
{
  auto& state = tracking.pages[page];
  const u32 aligned = page * PageSize;
  if (state == PageState::Unknown)
  {
    // Pages containing uncaptured bytes fall back to the exact comparisons.
    if (!clean)
    {
      state = PageState::WaitUntilNextFrame;
      tracking.retry_pages.push_back(page);
      return false;
    }
    state = ProtectCleanPage(tracking, aligned, shadow) ? PageState::Protected : PageState::Dirty;
  }
  if (state != PageState::Protected)
    return false;
  static const bool test_write_probe = std::getenv("TSB_TEST_FIFO_WRITE_PROBE") != nullptr;
  if (test_write_probe && !tracking.ran_probe)
  {
    tracking.ran_probe = true;
    for (size_t v = 2; v < tracking.views.size(); ++v)
    {
      const auto& view = tracking.views[v];
      if (!InView(view, aligned))
        continue;
      auto* alias = reinterpret_cast<volatile u8*>(view.start + aligned - view.offset);
      const u8 value = *alias;
      *alias = value;
      tracking.stats.probe_observed = state == PageState::Dirty;
      break;
    }
    if (state != PageState::Protected)
      return false;
  }
  return true;
}

inline bool PageIsProtected(Tracker& tracking, u32 page, const u8* shadow)
{
  return CheckPageProtection(tracking, page, shadow, CleanCandidate(tracking, page, shadow));
}

enum class RangeComparison
{
  UseOriginal,
  Equal,
  Changed
};

inline bool UseMixedComparison()
{
  static const bool enabled = std::getenv("TSB_TEST_FIFO_MIXED_COMPARE") != nullptr;
  return enabled;
}

inline RangeComparison CompareMixedRange(u32 offset, u32 size, const u8* shadow)
{
  const auto mode = ReadMode();
  if (mode == Mode::Off || size < 128)
    return RangeComparison::UseOriginal;

  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  if (!tracking.tracking || size > tracking.ram_size || offset > tracking.ram_size - size)
    return RangeComparison::UseOriginal;

  const u32 end = offset + size;
  const auto compare = [&](u32 first, u32 last)
  {
    tracking.stats.compared_bytes += last - first;
    return std::memcmp(tracking.source + first, shadow + first, last - first) != 0;
  };
  tracking.stats.analyzed_bytes += size;
  u32 unprotected_begin = offset;
  bool changed = false;
  for (u32 page = offset / PageSize; page <= (end - 1) / PageSize; ++page)
  {
    if (!PageIsProtected(tracking, page, shadow))
      continue;

    const u32 page_begin = std::max(offset, page * PageSize);
    if (unprotected_begin < page_begin && compare(unprotected_begin, page_begin))
    {
      changed = true;
      break;
    }
    unprotected_begin = std::min(end, (page + 1) * PageSize);
  }
  if (!changed && unprotected_begin < end)
    changed = compare(unprotected_begin, end);

  if (mode == Mode::Audit && !changed)
  {
    ++tracking.stats.verified_partial;
    if (std::memcmp(tracking.source + offset, shadow + offset, size) != 0)
    {
      ++tracking.stats.partial_mismatches;
      StopLocked(tracking, "mixed range audit mismatch");
    }
  }
  // Let the original recorder make the decision in audit mode.
  if (mode == Mode::Audit)
    return RangeComparison::UseOriginal;
  return changed ? RangeComparison::Changed : RangeComparison::Equal;
}

inline bool UseRangePlans()
{
  static const bool enabled = std::getenv("TSB_TEST_FIFO_RANGE_PLANS") != nullptr;
  return enabled;
}

struct RangePlan
{
  u32 offset{};
  u32 size{};
  u64 epoch{};
  u64 writable_pages{};
};

struct RangePlanCounters
{
  u64 hits{};
  u64 misses{};
  u64 retries{};
  u64 audit_equal{};
  u64 audit_mismatches{};
};

inline thread_local RangePlanCounters s_range_plan_counters;

inline void ReportRangePlans()
{
  if (!UseRangePlans())
    return;
  const auto& stats = s_range_plan_counters;
  std::fprintf(
      stderr, "[gx range plans] hits=%llu misses=%llu retries=%llu verified=%llu mismatches=%llu\n",
      stats.hits, stats.misses, stats.retries, stats.audit_equal, stats.audit_mismatches);
  s_range_plan_counters = {};
}

inline bool PlanShowsChange(const RangePlan& plan, const u8* live, const u8* shadow)
{
  const u32 first_page = plan.offset / PageSize;
  const u32 end = plan.offset + plan.size;
  u64 writable = plan.writable_pages;
  while (writable)
  {
    const u32 first_bit = std::countr_zero(writable);
    const u32 past_bit = first_bit + std::countr_one(writable >> first_bit);
    const u32 first = std::max(plan.offset, (first_page + first_bit) * PageSize) - plan.offset;
    const u32 last = std::min(end, (first_page + past_bit) * PageSize) - plan.offset;
    if (std::memcmp(live + first, shadow + first, last - first) != 0)
      return true;
    if (past_bit == 64)
      break;
    writable &= ~((u64{1} << past_bit) - 1);
  }
  return false;
}

inline thread_local u64 protected_groups{}, group_pages{}, verified_groups{}, failed_groups{};
inline thread_local unsigned audit_frame{};

inline bool ProtectCleanGroup(Tracker& tracking, u32 first, u32 count, const u8* shadow)
{
  static_assert(PageSize == 4096);
  if (!twin_snakes::ProtectCaptureGroup(tracking.views, tracking.source, shadow, tracking.ram_size,
                                        first, count, tracking.was_protected))
    return false;
  ++protected_groups;
  group_pages += count;
  tracking.stats.protected_pages += count;
  for (u32 i = first; i < first + count; ++i)
  {
    tracking.pages[i] = PageState::Protected;
  }
  return true;
}
inline RangeComparison GroupedCompareRangePlan(u32 offset, u32 size, const u8* live,
                                               const u8* shadow)
{
  const auto mode = ReadMode();
  if (mode == Mode::Off || size < 128 || size > std::numeric_limits<u32>::max() - offset)
    return RangeComparison::UseOriginal;
  const u32 first = offset / PageSize;
  const u32 last = (offset + size - 1) / PageSize;
  if (last - first >= 64)
    return RangeComparison::UseOriginal;

  constexpr size_t Slots = 8192;
  thread_local auto plans = std::make_unique<std::array<RangePlan, Slots>>();
  const u32 key = (offset * 0x9e3779b1u) ^ (size * 0x85ebca77u);
  auto& cached = (*plans)[(key ^ (key >> 16)) & (Slots - 1)];
  auto& stats = s_range_plan_counters;
  const u64 epoch = g_range_epoch.load(std::memory_order_acquire);
  RangePlan plan = cached;
  if (plan.epoch != epoch || plan.offset != offset || plan.size != size)
  {
    ++stats.misses;
    auto& tracking = State();
    std::lock_guard guard(tracking.mutex);
    if (!tracking.tracking || size > tracking.ram_size || offset > tracking.ram_size - size ||
        tracking.source + offset != live)
      return RangeComparison::UseOriginal;
    bool retry = false;
    const u64 writable = twin_snakes::CaptureWritableMask(
        first, last - first + 1,
        [&](u32 page) { return CleanCandidate(tracking, page, shadow); },
        [&](u32 page, u32 count) { return ProtectCleanGroup(tracking, page, count, shadow); },
        [&](u32 page, bool clean) {
          // A cold shadow is filled by the caller after a changed result. Compare
          // these pages exactly now and retry protection on the next lookup.
          if (twin_snakes::RetryCaptureInterior(size, first, last, page, clean,
                                               tracking.pages[page] == PageState::Unknown))
          {
            retry = true;
            return false;
          }
          return CheckPageProtection(tracking, page, shadow, clean);
        });
    plan = {offset, size, g_range_epoch.load(std::memory_order_relaxed), writable};
    if (!retry)
      cached = plan;
  }
  else
  {
    ++stats.hits;
  }

  static const bool wide_pair = std::getenv("TSOB_TEST_TEXTURE_SIMD") &&
                                !std::getenv("TSOB_TEST_TEXTURE_SIMD_DISABLE_AVX2") &&
                                IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE);
  const bool eligible = ClearedTexturePair::Eligible(offset, size, plan.writable_pages, wide_pair);
  bool changed;
  if (eligible)
  {
    changed = !cleared_pair.Equal(shadow, offset, live, wide_pair);
  }
  else
    changed = PlanShowsChange(plan, live, shadow + offset);
  // The addresses above are the recorder's ordinary stable physical RAM views. A write
  // fault or alias reconfiguration may still invalidate a page fact during comparison.
  if (plan.epoch != g_range_epoch.load(std::memory_order_acquire))
  {
    ++stats.retries;
    return RangeComparison::UseOriginal;
  }
  if (mode == Mode::Audit)
  {
    if (!changed)
    {
      const bool bytewise = std::memcmp(live, shadow + offset, size) != 0;
      if (plan.epoch == g_range_epoch.load(std::memory_order_acquire))
      {
        ++stats.audit_equal;
        stats.audit_mismatches += static_cast<u64>(bytewise);
      }
    }
    return RangeComparison::UseOriginal;
  }
  if (!changed && !plan.writable_pages && size >= 65536)
    twin_snakes::protected_texture_hashes.Offer(live, size, plan.epoch, g_range_epoch);
  static const bool verify_groups = std::getenv("TSOB_QA_VERIFY43") != nullptr;
  if (verify_groups && audit_frame < 12)
  {
    bool ref = std::memcmp(live, shadow + offset, size) != 0;
    if (plan.epoch != g_range_epoch.load(std::memory_order_acquire))
      return RangeComparison::UseOriginal;
    ++verified_groups;
    failed_groups += ref != changed;
    return ref ? RangeComparison::Changed : RangeComparison::Equal;
  }
  return changed ? RangeComparison::Changed : RangeComparison::Equal;
}

inline bool CanSkip(u32 offset, u32 size, const u8* shadow)
{
  if (ReadMode() == Mode::Off || size < 128)
    return false;
  if (s_unprotected_page.Overlaps(offset, size))
    return false;
  auto& tracking = State();
  std::lock_guard guard(tracking.mutex);
  if (!tracking.tracking || size > tracking.ram_size || offset > tracking.ram_size - size)
    return false;
  const u32 first = offset / PageSize;
  const u32 last = (offset + size - 1) / PageSize;
  for (u32 page = first; page <= last; ++page)
  {
    if (!PageIsProtected(tracking, page, shadow))
    {
      s_unprotected_page.Remember(page);
      return false;
    }
  }
  ++tracking.stats.candidates;
  tracking.stats.reuse_bytes += size;
  if (ReadMode() == Mode::Audit)
  {
    if (std::memcmp(tracking.source + offset, shadow + offset, size) != 0)
    {
      ++tracking.stats.changed;
      StopLocked(tracking, "audit mismatch");
    }
    return false;
  }
  ++tracking.stats.reused;
  return true;
}
} // namespace TrialVertexWriteTracking
