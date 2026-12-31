#pragma once
#include <new>
#include <system_error>

namespace
{
struct CaptureCost
{
  u64 scan_cycles{};
  u64 fifo_copy_cycles{};
  u64 enqueue_cycles{};
  u64 memory_cycles{};
  u64 memory_calls{};
  u64 bytes_inspected{};
  u64 bytes_changed{};
  u64 vertex_cycles{};
  u64 write_cache_cycles{};
  u64 vertex_calls{};
  u64 command_calls{};
  u64 copy_batches{};
};

thread_local CaptureCost s_capture_cost;

bool ProfileCapture()
{
  static const bool enabled = std::getenv("TSB_TEST_FIFO_CAPTURE_PROFILE") != nullptr;
  return enabled;
}

struct SectionCost
{
  explicit SectionCost(u64& total) : m_total(total), m_started(ProfileCapture() ? __rdtsc() : 0) {}
  ~SectionCost()
  {
    if (m_started)
      m_total += __rdtsc() - m_started;
  }
  u64& m_total;
  u64 m_started;
};

enum class VertexCacheMode
{
  Off,
  Audit,
  Trial
};

VertexCacheMode GetVertexCacheMode()
{
  static const VertexCacheMode mode = []
  {
    const char* value = std::getenv("TSB_TEST_FIFO_VERTEX_REUSE");
    if (!value)
      return VertexCacheMode::Off;
    if (std::strcmp(value, "audit") == 0)
      return VertexCacheMode::Audit;
    if (std::strcmp(value, "trial") == 0)
      return VertexCacheMode::Trial;
    return VertexCacheMode::Off;
  }();
  return mode;
}

struct VertexCacheEntry
{
  u32 address{};
  u32 size{};
  u32 frame{};
};

struct VertexReuse
{
  static constexpr size_t SlotCount = 8192;
  std::unique_ptr<std::array<VertexCacheEntry, SlotCount>> entries;
  u32 frame = 1;
  u64 checks{};
  u64 hits{};
  u64 presumed_saved_bytes{};
  u64 changed_on_hit{};

  bool Visit(u32 address, u32 size)
  {
    if (!entries)
      entries = std::make_unique<std::array<VertexCacheEntry, SlotCount>>();
    const u32 key = (address * 0x9e3779b1u) ^ (size * 0x85ebca77u);
    const u32 index = (key ^ (key >> 16)) & (SlotCount - 1);
    auto& entry = (*entries)[index];
    ++checks;
    if (entry.frame == frame && entry.address == address && entry.size == size)
    {
      ++hits;
      presumed_saved_bytes += size;
      return true;
    }
    entry = {address, size, frame};
    return false;
  }

  void Next()
  {
    const auto mode = GetVertexCacheMode();
    if (mode == VertexCacheMode::Off)
      return;
    std::fprintf(stderr,
                 "[gx vertex reuse] frame=%u checks=%llu hits=%llu bytes=%llu changed=%llu\n",
                 frame, checks, hits, presumed_saved_bytes, changed_on_hit);
    if (++frame == 0)
    {
      entries.reset();
      frame = 1;
    }
    checks = hits = presumed_saved_bytes = changed_on_hit = 0;
  }
};

thread_local VertexReuse s_vertex_reuse;

struct VertexPageAudit
{
  static constexpr u32 PAGE_SIZE = 4096;
  enum class PageResult : u8
  {
    Unknown,
    Equal,
    Changed
  };
  std::vector<PageResult> pages;
  u64 filled{};
  u64 charged_bytes{};
  u64 skipped_bytes{};
  u64 cache_hits{};
  u64 changed_on_hit{};

  bool CanReuse(u32 offset, u32 size, const u8* live, const u8* shadow, u32 ram_size)
  {
    if (size < 128 || size > ram_size || offset > ram_size - size)
      return false;
    if (pages.size() != ram_size / PAGE_SIZE)
      pages.assign(ram_size / PAGE_SIZE, PageResult::Unknown);
    const u32 first = offset / PAGE_SIZE;
    const u32 last = (offset + size - 1) / PAGE_SIZE;
    if (last >= pages.size())
      return false;
    for (u32 index = first; index <= last; ++index)
    {
      auto& status = pages[index];
      if (status == PageResult::Unknown)
      {
        const u32 base = index * PAGE_SIZE;
        charged_bytes += PAGE_SIZE;
        ++filled;
        status = std::memcmp(live + base, shadow + base, PAGE_SIZE) == 0 ? PageResult::Equal
                                                                         : PageResult::Changed;
      }
      if (status != PageResult::Equal)
        return false;
    }
    ++cache_hits;
    skipped_bytes += size;
    return true;
  }

  void Next()
  {
    if (pages.empty())
      return;
    std::fprintf(stderr,
                 "[gx vertex pages] checked_pages=%llu checked_bytes=%llu hits=%llu "
                 "skipped_bytes=%llu changed=%llu\n",
                 filled, charged_bytes, cache_hits, skipped_bytes, changed_on_hit);
    std::fill(pages.begin(), pages.end(), PageResult::Unknown);
    filled = charged_bytes = skipped_bytes = cache_hits = changed_on_hit = 0;
  }
};

VertexCacheMode GetPageCacheMode()
{
  static const VertexCacheMode mode = []
  {
    const char* value = std::getenv("TSB_TEST_FIFO_VERTEX_PAGES");
    if (value && std::strcmp(value, "audit") == 0)
      return VertexCacheMode::Audit;
    if (value && std::strcmp(value, "trial") == 0)
      return VertexCacheMode::Trial;
    return VertexCacheMode::Off;
  }();
  return mode;
}

thread_local VertexPageAudit s_page_cache;

constexpr u32 BoundaryPageSize = 4096;
constexpr u32 SampleAtHandoff = std::numeric_limits<u32>::max();

struct PendingRead
{
  static constexpr u32 SizeBits = 27;
  static constexpr u32 SizeMask = (1u << SizeBits) - 1;
  static constexpr u32 DynamicMask = 1u << 31;
  static_assert(BoundaryRamSize < SizeMask);
  static_assert(static_cast<u32>(MemoryUpdate::Type::TextureMap) <= 0xf);
  static_assert(static_cast<u32>(MemoryUpdate::Type::XFData) <= 0xf);
  static_assert(static_cast<u32>(MemoryUpdate::Type::VertexStream) <= 0xf);
  static_assert(static_cast<u32>(MemoryUpdate::Type::TMEM) <= 0xf);

  PendingRead(u32 address_, u32 size, u32 position_, u32 immediate_offset_, MemoryUpdate::Type type,
              bool dynamic)
      : address(address_), position(position_), immediate_offset(immediate_offset_),
        // Values too large to encode remain outside main RAM and fail the usual bounds check.
        m_size_and_flags(std::min(size, SizeMask) | (static_cast<u32>(type) << SizeBits) |
                         (dynamic ? DynamicMask : 0))
  {
  }

  u32 Size() const { return m_size_and_flags & SizeMask; }
  MemoryUpdate::Type Type() const
  {
    return static_cast<MemoryUpdate::Type>((m_size_and_flags & ~DynamicMask) >> SizeBits);
  }
  bool Dynamic() const { return (m_size_and_flags & DynamicMask) != 0; }

  u32 address;
  u32 position;
  u32 immediate_offset;

private:
  u32 m_size_and_flags;
};
static_assert(sizeof(PendingRead) == 4 * sizeof(u32));

struct VertexBounds
{
  u32 command_offset;
  u32 component_offset;
  u32 vertex_stride;
  u16 vertices;
  u8 format;
  u16 minimum;
  u16 maximum;
};

struct DisplayListBounds
{
  struct Entry
  {
    u32 address{};
    std::vector<u8> commands;
    std::vector<VertexBounds> bounds;
  };
  static constexpr size_t SlotCount = 512;
  static constexpr size_t MaxListSize = 64 * 1024;
  std::array<Entry, SlotCount> slots;
  Entry* active{};
  const u8* source{};
  size_t next_component{};
  u64 hits{};
  u64 misses{};
  u64 audits{};

  ~DisplayListBounds()
  {
    if (hits || misses)
      std::fprintf(stderr, "[display-list bounds totals] hits=%llu misses=%llu audits=%llu\n",
                   static_cast<unsigned long long>(hits), static_cast<unsigned long long>(misses),
                   static_cast<unsigned long long>(audits));
  }
};

thread_local DisplayListBounds s_index_bounds;

std::atomic<u64> s_snapshot_committed{};
std::atomic<u64> s_snapshot_peak{};

void AddSnapshotCommit(u64 bytes)
{
  const u64 committed = s_snapshot_committed.fetch_add(bytes, std::memory_order_relaxed) + bytes;
  // The producer is the sole writer of the peak. The publisher can release pages.
  s_snapshot_peak.store(std::max(s_snapshot_peak.load(std::memory_order_relaxed), committed),
                        std::memory_order_relaxed);
}

struct ReleaseBoundarySnapshot
{
  bool reserved{};
  u32 bytes{};

  void operator()(u8* base) const
  {
    if (reserved)
      VirtualFree(base, 0, MEM_RELEASE);
    else
      delete[] base;
    s_snapshot_committed.fetch_sub(bytes, std::memory_order_relaxed);
  }
};

using BoundarySnapshot = std::unique_ptr<u8[], ReleaseBoundarySnapshot>;

BoundarySnapshot AllocateBoundarySnapshot()
{
  static const bool reserved = std::getenv("TSOB_TEST_RESERVE_BOUNDARY_MEMORY") &&
                               std::getenv("TSB_TEST_FIFO_SPARSE_BOUNDARY");
  if (reserved)
  {
    return BoundarySnapshot(
        static_cast<u8*>(VirtualAlloc(nullptr, BoundaryRamSize, MEM_RESERVE, PAGE_NOACCESS)),
        ReleaseBoundarySnapshot{true, 0});
  }
  auto storage = std::make_unique_for_overwrite<u8[]>(BoundaryRamSize);
  AddSnapshotCommit(BoundaryRamSize);
  return BoundarySnapshot(storage.release(), ReleaseBoundarySnapshot{false, BoundaryRamSize});
}

using BoundaryPageMap = std::array<u64, BoundaryRamSize / BoundaryPageSize / 64>;

bool KeepSnapshotPages()
{
  static const bool enabled = std::getenv("TSOB_KEEP_SNAPSHOT_PAGES") != nullptr;
  return enabled;
}

u64 SnapshotBudgetBytes()
{
  static const u64 budget =
      std::getenv("TSOB_TEST_WIDE_SNAPSHOT_BUDGET") ? 48 * 1024 * 1024 : 16 * 1024 * 1024;
  return budget;
}

template <size_t Words, typename Visit>
bool VisitBoundarySpans(const std::array<u64, Words>& map, Visit&& visit)
{
  for (u32 word = 0; word < map.size(); ++word)
  {
    u64 pages = map[word];
    while (pages)
    {
      const u32 first = std::countr_zero(pages);
      const u32 count = std::countr_one(pages >> first);
      if (!visit((word * 64 + first) * BoundaryPageSize, count * BoundaryPageSize))
        return false;
      if (first + count == 64)
        break;
      pages &= ~((u64{1} << (first + count)) - 1);
    }
  }
  return true;
}

// The direct recorder owns this shadow. It only writes it from the two RAM-copy paths below.
// A restart of another capture mode clears the whole shadow before handing it to that mode.
constexpr u32 RecorderShadowLimit = twin_snakes::CaptureShadowWarmup::capacity;
constexpr u32 PagesPerWord = 64;
std::array<u64, RecorderShadowLimit / BoundaryPageSize / PagesPerWord> s_written_shadow_pages{};
const u8* s_tracked_shadow{};
size_t s_tracked_shadow_size{};

enum class ShadowResetMode
{
  Off,
  Full,
  Sparse,
  Audit
};

ShadowResetMode RecorderShadowResetMode()
{
  static const auto selected = []
  {
    const auto* env = std::getenv("TSOB_TEST_RECORDER_SHADOW_RESET");
    if (!env)
      return ShadowResetMode::Off;
    const std::string_view value(env);
    if (value == "full")
      return ShadowResetMode::Full;
    if (value == "audit")
      return ShadowResetMode::Audit;
    return value == "sparse" ? ShadowResetMode::Sparse : ShadowResetMode::Off;
  }();
  return selected;
}

static TextureShadow s_texture_shadow;
void MarkRecorderShadowWrite(u32 address, u32 ram_mask, u32 size)
{
  if (!(address & 0x10000000))
  {
    s_texture_shadow.Invalidate(address & ram_mask, size);
    cleared_pair.Invalidate(address & ram_mask, size);
  }
  if (!s_tracked_shadow || !size || (address & 0x10000000))
    return;
  const u32 first_byte = address & ram_mask;
  if (first_byte >= s_tracked_shadow_size || size > s_tracked_shadow_size - first_byte)
  {
    // The next reset uses the ordinary full clear if the write cannot be tracked.
    s_tracked_shadow = nullptr;
    return;
  }
  const u32 first = first_byte / BoundaryPageSize;
  const u32 last = (first_byte + size - 1) / BoundaryPageSize;
  const u32 first_word = first / PagesPerWord;
  const u32 last_word = last / PagesPerWord;
  const u64 low = ~u64{0} << (first % PagesPerWord);
  const u64 high = ~u64{0} >> (PagesPerWord - 1 - (last % PagesPerWord));
  if (first_word == last_word)
  {
    s_written_shadow_pages[first_word] |= low & high;
    return;
  }
  s_written_shadow_pages[first_word] |= low;
  std::fill(s_written_shadow_pages.begin() + first_word + 1,
            s_written_shadow_pages.begin() + last_word, ~u64{0});
  s_written_shadow_pages[last_word] |= high;
}

void ResetRecorderShadow(std::vector<u8>& ram, size_t requested, bool direct_capture)
{
  const auto mode = RecorderShadowResetMode();
  const bool track = (mode == ShadowResetMode::Sparse || mode == ShadowResetMode::Audit) &&
                     direct_capture && requested && requested <= RecorderShadowLimit &&
                     requested % BoundaryPageSize == 0;
  const auto started = mode == ShadowResetMode::Off ? 0 : TrialFifoStream::Timestamp();
  size_t cleared = 0;
  const auto prepared = s_shadow_warmup.Take(ram, track ? requested : 0);
  const bool sparse = !prepared && twin_snakes::ResetCaptureShadow(
      ram, requested, track ? s_tracked_shadow : nullptr, s_tracked_shadow_size,
      [&]()
      {
        VisitBoundarySpans(s_written_shadow_pages,
                           [&](u32 offset, u32 size)
                           {
                             std::memset(ram.data() + offset, 0, size);
                             cleared += size;
                             return true;
                           });
      });
  if (!sparse)
    cleared = ram.size() - prepared;
  if (mode != ShadowResetMode::Off)
  {
    const auto elapsed = TrialFifoStream::Timestamp() - started;
    if (prepared)
      std::fprintf(stderr, "[gx recorder shadow warmup] prepared=%zu\n", prepared);
    std::fprintf(
        stderr,
        "[gx recorder shadow reset] original=%u sparse=%u bytes=%zu total=%zu clear_us=%llu\n",
        TrialSplitCapture::last_original, sparse, cleared, ram.size(),
        static_cast<unsigned long long>(elapsed));
  }
  if (track && mode == ShadowResetMode::Audit)
  {
    const std::array<u8, BoundaryPageSize> zero{};
    for (size_t offset = 0; offset < ram.size(); offset += zero.size())
    {
      if (std::memcmp(ram.data() + offset, zero.data(), zero.size()) != 0)
      {
        std::fprintf(stderr, "[gx recorder shadow audit] nonzero page=%zu\n", offset / zero.size());
        std::abort();
      }
    }
    std::fprintf(stderr, "[gx recorder shadow audit] zero_bytes=%zu\n", ram.size());
  }
  if (track)
    s_written_shadow_pages.fill(0);
  s_tracked_shadow = track ? ram.data() : nullptr;
  s_tracked_shadow_size = track ? ram.size() : 0;
}

struct BoundaryReads
{
  std::vector<PendingRead> ranges;
  std::vector<u8> immediate;
  BoundarySnapshot boundary;
  BoundaryPageMap resident_pages{};
};

void ClearBoundaryPages(BoundaryReads& capture)
{
  auto& storage = capture.boundary.get_deleter();
  if (!capture.boundary || !storage.reserved || !storage.bytes)
    return;
  if (VirtualFree(capture.boundary.get(), BoundaryRamSize, MEM_DECOMMIT))
  {
    s_snapshot_committed.fetch_sub(storage.bytes, std::memory_order_relaxed);
    storage.bytes = 0;
  }
  else
  {
    capture.boundary.reset();
  }
  capture.resident_pages.fill(0);
}

thread_local bool s_defer_capture;
thread_local BoundaryReads s_deferred;

struct TextureSnapshotCache
{
  struct Entry
  {
    u64 key{};
    u32 generation{};
    u32 immediate_offset{};
  };
  static constexpr size_t Slots = 4096;
  std::array<Entry, Slots> entries{};
  u32 generation = 1;
  u64 reused_bytes{};
  u64 copied_bytes{};
  u64 compared_ranges{};
  u64 sampled_ranges{};
  u64 sampled_bytes{};
  u64 sampled_us{};
  u64 growths{};
  size_t high_water{};

  void Advance()
  {
    if (++generation == 0)
    {
      entries.fill({});
      generation = 1;
    }
  }
};

thread_local TextureSnapshotCache s_texture_snapshots;

struct IndexedReadCache
{
  struct Entry
  {
    u64 range{};
    u32 generation{};
  };
  static constexpr size_t Entries = 4096;
  std::array<Entry, Entries> entries{};
  u32 generation{1};
  u64 skipped{};

  void Invalidate()
  {
    if (++generation == 0)
    {
      entries.fill({});
      generation = 1;
    }
  }

  bool AlreadyRecorded(u32 offset, u32 size)
  {
    const u64 range = (u64(offset) << 32) | size;
    const u32 hash = (offset * 0x9e3779b1u) ^ (size * 0x85ebca77u);
    Entry& entry = entries[(hash ^ (hash >> 16)) & (Entries - 1)];
    if (entry.generation == generation && entry.range == range)
    {
      ++skipped;
      return true;
    }
    entry = {range, generation};
    return false;
  }
};

thread_local IndexedReadCache s_indexed_read_cache;

bool ReuseIndexedSnapshotReads()
{
  static const bool enabled = std::getenv("TSB_TEST_BOUNDARY_DEDUPLICATE_XF") != nullptr;
  return enabled;
}

bool UseBoundaryMemory()
{
  static const bool enabled = std::getenv("TSB_TEST_FIFO_BOUNDARY_MEMORY") &&
                              std::getenv("TSB_TEST_FIFO_SUSTAINED_CAPTURE") &&
                              std::getenv("TSB_TEST_FIFO_LIVE_MAPPING") &&
                              std::getenv("TSB_TEST_FIFO_STREAM_TRANSFER");
  return enabled;
}

enum class PayloadReuseMode
{
  Off,
  Count,
  Reuse
};

PayloadReuseMode RecorderPayloadReuseMode()
{
  static const auto selected = []
  {
    const auto* option = std::getenv("TSOB_TEST_RECYCLE_RECORDER_PAYLOADS");
    if (!option || !std::getenv("TSB_TEST_FIFO_STREAM_TRANSFER"))
      return PayloadReuseMode::Off;
    const std::string_view value(option);
    if (value == "reuse")
      return PayloadReuseMode::Reuse;
    return value == "count" ? PayloadReuseMode::Count : PayloadReuseMode::Off;
  }();
  return selected;
}

struct RecorderPayloadCounts
{
  u64 requested{};
  u64 requested_bytes{};
  u64 reused{};
  u64 reused_bytes{};

  void Add(RecorderPayloadCounts other)
  {
    requested += other.requested;
    requested_bytes += other.requested_bytes;
    reused += other.reused;
    reused_bytes += other.reused_bytes;
  }
};

using twin_snakes::RestartStorage;

bool PoolRestartStorage()
{
  static const bool enabled = std::getenv("TSOB_QA_POOL_RESTART") != nullptr;
  return enabled;
}

std::mutex s_restart_mutex;
std::unique_ptr<RestartStorage> s_ready_storage;
thread_local std::unique_ptr<RestartStorage> s_restart_storage;

void KeepRestartStorage(std::vector<MemoryUpdate>& updates)
{
  std::unique_ptr<RestartStorage> storage;
  try
  {
    storage = RestartStorage::Collect(updates);
  }
  catch (const std::bad_alloc&)
  {
    // The packet has already been published. A failed optional cache
    // allocation must not terminate the writer or invalidate the packet.
    return;
  }
  if (!storage)
    return;
  std::lock_guard guard(s_restart_mutex);
  storage.swap(s_ready_storage);
}

void AcquireRestartStorage()
{
  if (PoolRestartStorage())
  {
    std::lock_guard guard(s_restart_mutex);
    s_restart_storage = std::move(s_ready_storage);
  }
}

struct RecorderPayloadPool
{
  std::vector<MemoryUpdate> updates;
  size_t next{};
  RecorderPayloadCounts counts{};

  void Prepare(MemoryUpdate& update, u32 size)
  {
    if (s_restart_storage && s_restart_storage->Take(update.data, size))
      return;
    const auto mode = RecorderPayloadReuseMode();
    if (mode == PayloadReuseMode::Off || !size)
      return;
    ++counts.requested;
    counts.requested_bytes += size;
    if (mode != PayloadReuseMode::Reuse || next == updates.size())
      return;
    auto& previous = updates[next++].data;
    if (previous.capacity() >= size)
    {
      update.data.swap(previous);
      ++counts.reused;
      counts.reused_bytes += size;
    }
  }
};

thread_local RecorderPayloadPool s_payload_pool;

bool RetainRecorderPayloads(const std::vector<MemoryUpdate>& updates)
{
  // Retain at most one recent frame per writer and one on the video thread.
  constexpr size_t max_payloads = 4096;
  constexpr size_t max_bytes = 4 * 1024 * 1024;
  if (updates.empty() || updates.capacity() > max_payloads)
    return false;
  size_t remaining = max_bytes;
  for (const auto& update : updates)
  {
    if (update.data.capacity() > remaining)
      return false;
    remaining -= update.data.capacity();
  }
  return true;
}

struct RecorderPayloadReport
{
  RecorderPayloadCounts counts{};
  ~RecorderPayloadReport()
  {
    if (counts.requested)
      std::fprintf(
          stderr,
          "[gx recorder payload reuse] requested=%llu bytes=%llu reused=%llu reused_bytes=%llu\n",
          counts.requested, counts.requested_bytes, counts.reused, counts.reused_bytes);
  }
};

bool RecycleCapturedCommands()
{
  static const bool enabled =
      std::getenv("TSB_TEST_FIFO_RECYCLE_COMMANDS") && std::getenv("TSB_TEST_FIFO_STREAM_TRANSFER");
  return enabled;
}

// Immediate writes use the bytes already copied into the recorder's shadow.
// Offsets keep them valid when the frame buffer grows or moves to the writer.
struct PackedMemoryUpdates
{
  std::unique_ptr<u8[]> storage;
  size_t capacity{};
  size_t used{};
  u32 count{};
  u32 last_position{};
  bool overflow{};

  void Append(u32 position, u32 address, MemoryUpdate::Type type, std::span<const u8> source)
  {
    constexpr size_t header_size = 4 * sizeof(u32);
    constexpr size_t limit = TrialFifoStream::PacketCapacity;
    if (overflow)
      return;
    if (count >= TrialFifoStream::MAX_UPDATES || used > limit - header_size ||
        source.size() > limit - header_size - used)
    {
      overflow = true;
      return;
    }
    const size_t needed = used + header_size + source.size();
    if (needed > capacity)
    {
      const size_t next_capacity = std::min(limit, std::max({needed, capacity * 2, size_t{4096}}));
      auto next = std::make_unique_for_overwrite<u8[]>(next_capacity);
      if (used != 0)
        std::memcpy(next.get(), storage.get(), used);
      storage = std::move(next);
      capacity = next_capacity;
    }
    const std::array<u32, 4> fields{position, address, static_cast<u32>(type),
                                    static_cast<u32>(source.size())};
    std::memcpy(storage.get() + used, fields.data(), header_size);
    if (!source.empty())
      std::memcpy(storage.get() + used + header_size, source.data(), source.size());
    used = needed;
    last_position = std::max(last_position, position);
    ++count;
  }

  void Clear()
  {
    used = 0;
    count = 0;
    last_position = 0;
    overflow = false;
  }

  std::span<const u8> Encoded() const { return {storage.get(), used}; }
};

struct ContiguousMemoryUpdates
{
  std::vector<PendingRead> ranges;
  std::vector<u8> bytes;
  PackedMemoryUpdates packed;
  bool overflow{};
  bool encode{};

  void Append(u32 position, u32 address, MemoryUpdate::Type type, std::span<const u8> source)
  {
    if (encode)
    {
      packed.Append(position, address, type, source);
      return;
    }
    if (overflow)
      return;
    if (source.size() > TrialFifoStream::PacketCapacity - bytes.size() ||
        ranges.size() >= TrialFifoStream::MAX_UPDATES)
    {
      overflow = true;
      return;
    }
    const u32 offset = static_cast<u32>(bytes.size());
    bytes.insert(bytes.end(), source.begin(), source.end());
    ranges.emplace_back(address, static_cast<u32>(source.size()), position, offset, type, false);
  }

  void Clear()
  {
    ranges.clear();
    bytes.clear();
    packed.Clear();
    overflow = false;
  }

  template <typename Emit> bool EmitUpdates(const Emit& emit) const
  {
    if (overflow)
      return false;
    for (const auto& range : ranges)
    {
      const auto source = std::span<const u8>(bytes).subspan(range.immediate_offset, range.Size());
      if (!emit(range.position, range.address, range.Type(), source))
        return false;
    }
    return true;
  }

  bool Failed() const { return encode ? packed.overflow : overflow; }
  u32 Count() const { return encode ? packed.count : static_cast<u32>(ranges.size()); }
  size_t PayloadBytes() const
  {
    return encode ? packed.used - size_t(packed.count) * 16 : bytes.size();
  }
  bool HasStorage() const { return encode ? packed.capacity != 0 : bytes.capacity() != 0; }

  bool CanRecycle() const
  {
    constexpr size_t max_bytes = 4 * 1024 * 1024;
    return encode ? packed.capacity <= max_bytes
                  : bytes.capacity() <= max_bytes && ranges.capacity() <= 65536;
  }
};

thread_local ContiguousMemoryUpdates s_contiguous_updates;
thread_local bool s_use_contiguous_updates{};
thread_local bool s_audit_contiguous_updates{};

struct ContiguousCaptureReport
{
  u64 frames{};
  u64 updates{};
  u64 bytes{};
  u64 reuses{};
  u64 audited{};
  ~ContiguousCaptureReport()
  {
    if (frames)
      std::fprintf(
          stderr,
          "[gx contiguous updates] frames=%llu updates=%llu bytes=%llu reuses=%llu audited=%llu\n",
          frames, updates, bytes, reuses, audited);
  }
};

struct StreamFrame
{
  std::optional<twin_snakes::PoseSegmentStart> segment_start;
  std::unique_ptr<FifoDataFile> bootstrap;
  std::unique_ptr<FifoDataFile> bootstrap_reference;
  std::unique_ptr<RestartStorage> unused_storage;
  std::optional<FifoFrameInfo> bootstrap_frame_reference;
  bool separate_bootstrap_payload{};
  FifoFrameInfo frame;
  u64 source_us{};
  u32 sequence{};
  bool last{};
  BoundaryReads deferred;
  ContiguousMemoryUpdates contiguous;
  bool audit_contiguous{};
  std::unique_ptr<u8[]> initial_shadow;
};

bool SameRecordedFrame(const FifoFrameInfo& left, const FifoFrameInfo& right)
{
  return left.fifoStart == right.fifoStart && left.fifoEnd == right.fifoEnd &&
         left.fifoData == right.fifoData &&
         std::ranges::equal(left.memoryUpdates, right.memoryUpdates,
                            [](const MemoryUpdate& x, const MemoryUpdate& y)
                            {
                              return x.fifoPosition == y.fifoPosition && x.address == y.address &&
                                     x.type == y.type && x.data == y.data;
                            });
}

u64 RecordedPayloadBytes(const FifoFrameInfo& frame)
{
  u64 bytes = frame.fifoData.size();
  for (const auto& update : frame.memoryUpdates)
    bytes += update.data.size();
  return bytes;
}

bool SameRecordedBootstrap(FifoDataFile& a, FifoDataFile& b)
{
  if (a.GetIsWii() != b.GetIsWii() || a.HasBrokenEFBCopies() != b.HasBrokenEFBCopies() ||
      a.GetGameId() != b.GetGameId() || a.GetRamSizeReal() != b.GetRamSizeReal() ||
      a.GetExRamSizeReal() != b.GetExRamSizeReal() || a.GetFrameCount() != b.GetFrameCount())
    return false;
  if (std::memcmp(a.GetBPMem(), b.GetBPMem(), FifoDataFile::BP_MEM_SIZE * sizeof(u32)) != 0 ||
      std::memcmp(a.GetCPMem(), b.GetCPMem(), FifoDataFile::CP_MEM_SIZE * sizeof(u32)) != 0 ||
      std::memcmp(a.GetXFMem(), b.GetXFMem(), FifoDataFile::XF_MEM_SIZE * sizeof(u32)) != 0 ||
      std::memcmp(a.GetXFRegs(), b.GetXFRegs(), FifoDataFile::XF_REGS_SIZE * sizeof(u32)) != 0 ||
      std::memcmp(a.GetTexMem(), b.GetTexMem(), FifoDataFile::TEX_MEM_SIZE) != 0)
    return false;
  for (u32 i = 0; i < a.GetFrameCount(); ++i)
  {
    if (!SameRecordedFrame(a.GetFrame(i), b.GetFrame(i)))
      return false;
  }
  return true;
}

u64 BootstrapDataBytes(const FifoDataFile& file)
{
  u64 bytes = (FifoDataFile::BP_MEM_SIZE + FifoDataFile::CP_MEM_SIZE + FifoDataFile::XF_MEM_SIZE +
               FifoDataFile::XF_REGS_SIZE) *
                  sizeof(u32) +
              FifoDataFile::TEX_MEM_SIZE;
  for (u32 i = 0; i < file.GetFrameCount(); ++i)
    bytes += RecordedPayloadBytes(file.GetFrame(i));
  return bytes;
}

static thread_local unsigned packet_copies = 0;
class LiveWriter
{
public:
  explicit LiveWriter(std::filesystem::path root, const char* mapping, bool late)
      : m_root(std::move(root)), m_mapping(mapping ? mapping : ""), m_late(late),
        m_fault_frame(FaultFrame(late)), m_shared(OpenCommandMapping()),
        m_restart_signal(m_mapping.c_str()),
        m_worker(
            [this](std::stop_token stop)
            {
              WriteLoop(stop);
              m_finished.store(true, std::memory_order_release);
            })
  {
  }

  ~LiveWriter()
  {
    m_worker.request_stop();
    if (m_worker.joinable())
      m_worker.join();
    ReportDrain();
  }

  static bool StopFailedCapture()
  {
    static const bool enabled = std::getenv("TSOB_TEST_STOP_FAILED_CAPTURE") != nullptr;
    return enabled;
  }

  u64 SnapshotBytes() const { return m_snapshot_bytes; }

  bool Finished() const { return m_finished.load(std::memory_order_acquire); }

  bool PrepareForCleanup()
  {
    // Only called by the video thread after Finished() acquires the final state.
    if (m_failed || !m_pending.empty() || m_accepted != m_published)
      return false;
    ReportDrain();
    return true;
  }

  bool RequestRestart(unsigned segment)
  {
    // The compositor must see the planned exit before either worker can reach the terminal packet.
    if (!m_restart_signal.Signal())
      return false;
    // The launcher holds the same manual-reset event for this generation.
    // Keep file publication off the emulation thread except in legacy probes.
    if (std::getenv("TSOB_PREVIEW_RESTART_EVENT"))
      return true;
    const auto pending = m_root / "restart-request.tmp";
    std::ofstream marker(pending);
    marker << segment << '\n';
    marker.close();
    return marker && TrialFifoStream::Publish(pending, m_root / "restart-request");
  }

  bool ScheduleRestart(unsigned segment)
  {
    static const bool enabled = std::getenv("TSOB_TEST_RESUME_POSE_STREAM") != nullptr;
    if (!enabled || segment < 1 || !s_next_pose_stream.empty() || !RequestRestart(segment + 1))
      return false;
    const auto suffix = TrialPoseStream::Suffix(segment + 1);
    s_next_pose_stream = m_root.parent_path() / suffix.substr(1);
    return true;
  }

  void FinishPendingFrames()
  {
    {
      std::lock_guard guard(m_mutex);
      m_draining_end = m_next_sequence;
    }
    m_ready.notify_one();
  }

  bool Enqueue(std::unique_ptr<FifoDataFile>& file, bool transfer_bootstrap,
               bool separate_bootstrap_payload, FifoFrameInfo&& frame, bool last, const u8* ram,
               const u8* shadow, std::vector<u8>& next_commands, bool prepare_contiguous)
  {
    if (s_restart_storage)
    {
      std::fprintf(stderr, "[restart pool] capacity=%llu hits=%llu bytes=%llu\n",
                   s_restart_storage->bytes, s_restart_storage->hits, s_restart_storage->reused);
    }
    const ProducerSpans::Scope trace(ProducerSpans::Kind::Enqueue);
    const u32 sequence = m_next_sequence++;
    const unsigned copies = std::exchange(packet_copies, 0u);
    if (sequence == 0)
      packet_counts = std::make_unique<TrialFrameHistory>(m_mapping.c_str(), "-copy-count");
    if (!packet_counts->Publish(sequence, {TrialSplitCapture::last_original, copies}))
      std::fprintf(stderr, "[copy metadata] failed=%u\n", sequence);
    if (sequence == 0)
      selection = std::make_unique<TrialFrameHistory>(m_mapping.c_str(), "-chosen");
    static const bool trace_selection = std::getenv("TSOB_QA_TRACE_DISPLAY_ORDER") != nullptr;
    u64 chosen_code = 0;
    if (copies == 1)
    {
      const auto copy = Chosen::copies.SingleCopy();
      if (copy && Chosen::tick == TrialSplitCapture::last_original_tick)
        chosen_code = twin_snakes::PresentedPoseCopies::DisplayPair(Chosen::target, *copy);
      if (trace_selection)
        std::fprintf(stderr, "[display order] seq=%u tick=%llu presented=%08x copy=%08x valid=%u\n",
                   TrialSplitCapture::last_original, Chosen::tick, Chosen::target.address,
                   copy ? copy->address : 0u,
                   unsigned(copy && Chosen::tick == TrialSplitCapture::last_original_tick));
    }
    else if (copies > 1)
    {
      auto choice = Chosen::copies.Select(Chosen::target, copies);
      if (Chosen::tick == TrialSplitCapture::last_original_tick)
      {
        chosen_code = choice ? twin_snakes::PresentedPoseCopies::Encode(choice) :
                               Chosen::copies.RepeatedDisplay(Chosen::target, copies);
        if (trace_selection && chosen_code && !choice)
          std::fprintf(stderr, "[repeat display] seq=%u copies=%u\n",
                       TrialSplitCapture::last_original, copies);
      }
      std::fprintf(stderr, "[chosen] seq=%u count=%u choice=%u tick=%u w=%u h=%u stride=%u%c",
                   TrialSplitCapture::last_original, copies, choice ? choice->ordinal : 0,
                   Chosen::tick == TrialSplitCapture::last_original_tick, Chosen::target.width,
                   Chosen::target.height, Chosen::target.stride, 10);
    }
    if (!selection->Publish(sequence, {TrialSplitCapture::last_original, chosen_code}))
      std::fprintf(stderr, "[chosen history failed] seq=%u%c", sequence, 10);
    Chosen::copies = {};
    const auto payload_counts = std::exchange(s_payload_pool.counts, RecorderPayloadCounts{});
    if (s_payload_pool.next == s_payload_pool.updates.size())
    {
      s_payload_pool.updates.clear();
      s_payload_pool.next = 0;
    }
    ProducerSpans::latest_frame = sequence;
    if (!TrialSplitCapture::Enabled())
    {
      PublishTrialOriginal(sequence, ram);
    }
    if (StopFailedCapture())
    {
      std::lock_guard guard(m_mutex);
      if (m_failed)
        return false;
      static const bool watch_reused_readers =
          std::getenv("TSOB_TEST_REUSE_POSE_WORKERS") != nullptr;
      if (watch_reused_readers && TrialSplitCapture::capture_segment >= 2 && m_shared &&
          m_shared->AllReadersDetached())
      {
        std::fprintf(stderr, "[gx no pose readers] segment=%u original=%u\n",
                     TrialSplitCapture::capture_segment, TrialSplitCapture::last_original);
        m_failed = true;
        m_ready.notify_one();
        return false;
      }
    }
    StreamFrame update{};
    if (TrialSplitCapture::Enabled() && sequence == 0)
      update.segment_start = twin_snakes::PoseSegmentStart{TrialSplitCapture::last_original,
                                                           TrialSplitCapture::last_original_tick};
    update.last = last;
    update.sequence = sequence;
    // Destroy unused vectors on the writer, away from the video thread.
    update.unused_storage = std::move(s_restart_storage);
    update.source_us = TrialFifoStream::Timestamp();
    const bool handoff_bootstrap = transfer_bootstrap && sequence == 0;
    u64 bootstrap_bytes = 0;
    u64 duplicate_us = 0;
    u64 payload_bytes = 0;
    u64 payload_copy_us = 0;
    if (sequence == 0)
    {
      if (!file)
      {
        std::fprintf(stderr, "[gx bootstrap] missing recorder state\n");
        std::lock_guard guard(m_mutex);
        m_failed = true;
        m_ready.notify_one();
        return false;
      }
      static const bool audit = std::getenv("TSOB_TEST_MOVE_CAPTURE_BOOTSTRAP_AUDIT") != nullptr;
      if (!handoff_bootstrap || audit)
      {
        const auto started = TrialFifoStream::Timestamp();
        auto copy = std::make_unique<FifoDataFile>(*file);
        duplicate_us = TrialFifoStream::Timestamp() - started;
        if (handoff_bootstrap)
          update.bootstrap_reference = std::move(copy);
        else
          update.bootstrap = std::move(copy);
      }
      bootstrap_bytes = BootstrapDataBytes(*file);
      if (separate_bootstrap_payload)
      {
        payload_bytes = RecordedPayloadBytes(frame);
        bootstrap_bytes += payload_bytes;
        if (audit)
        {
          const auto started = TrialFifoStream::Timestamp();
          update.bootstrap_frame_reference.emplace(frame);
          payload_copy_us = TrialFifoStream::Timestamp() - started;
        }
      }
      if (shadow)
      {
        update.initial_shadow = std::make_unique_for_overwrite<u8[]>(BoundaryRamSize);
        std::memcpy(update.initial_shadow.get(), shadow, BoundaryRamSize);
      }
    }
    else
    {
      update.frame = std::move(frame);
      update.audit_contiguous = s_use_contiguous_updates && s_audit_contiguous_updates;
      if (s_use_contiguous_updates)
        std::swap(update.contiguous, s_contiguous_updates);
      if (s_defer_capture)
      {
        if (!s_deferred.boundary)
        {
          s_deferred.boundary = AllocateBoundarySnapshot();
          s_deferred.resident_pages.fill(0);
        }
        const auto copy_start = TrialFifoStream::Timestamp();
        const auto captured = CopyBoundaryMemory(s_deferred, ram);
        if (!captured)
        {
          std::fprintf(stderr, "[gx snapshot pages] allocation failed at frame %u\n", sequence);
          s_deferred = {};
          s_indexed_read_cache.Invalidate();
          s_texture_snapshots.Advance();
          std::lock_guard guard(m_mutex);
          m_failed = true;
          m_ready.notify_one();
          return false;
        }
        m_snapshot_bytes += *captured;
        m_boundary_us += TrialFifoStream::Timestamp() - copy_start;
        update.deferred = std::move(s_deferred);
      }
    }
    if (ReuseIndexedSnapshotReads())
      s_indexed_read_cache.Invalidate();
    s_texture_snapshots.Advance();
    if (last)
    {
      std::fprintf(stderr,
                   "[texture snapshots] reused=%llu copied=%llu growths=%llu retained_max=%zu\n",
                   static_cast<unsigned long long>(s_texture_snapshots.reused_bytes),
                   static_cast<unsigned long long>(s_texture_snapshots.copied_bytes),
                   static_cast<unsigned long long>(s_texture_snapshots.growths),
                   s_texture_snapshots.high_water);
      if (s_texture_snapshots.sampled_ranges)
      {
        std::fprintf(stderr,
                     "[texture snapshot comparison] ranges=%llu samples=%llu bytes=%llu us=%llu\n",
                     static_cast<unsigned long long>(s_texture_snapshots.compared_ranges),
                     static_cast<unsigned long long>(s_texture_snapshots.sampled_ranges),
                     static_cast<unsigned long long>(s_texture_snapshots.sampled_bytes),
                     static_cast<unsigned long long>(s_texture_snapshots.sampled_us));
      }
    }
    if (last && shadow)
    {
      static const bool observe_pages = std::getenv("TSOB_TEST_LOG_BOUNDARY_MEMORY") != nullptr;
      if (observe_pages)
      {
        std::fprintf(
            stderr, "[gx snapshot pages] mode=%s peak_bytes=%llu\n",
            std::getenv("TSOB_TEST_RESERVE_BOUNDARY_MEMORY") ? "reserved" : "heap",
            static_cast<unsigned long long>(s_snapshot_peak.load(std::memory_order_relaxed)));
      }
      std::fprintf(stderr, "[gx snapshot commitments] commits=%llu reused_pages=%llu\n",
                   static_cast<unsigned long long>(m_snapshot_commit_calls),
                   static_cast<unsigned long long>(m_retained_pages));
      std::fprintf(stderr, "[gx boundary producer] snapshot_us=%llu bytes=%llu skipped_xf=%llu\n",
                   static_cast<unsigned long long>(m_boundary_us),
                   static_cast<unsigned long long>(m_snapshot_bytes),
                   static_cast<unsigned long long>(s_indexed_read_cache.skipped));
    }

    {
      std::lock_guard guard(m_mutex);
      static const size_t pending_limit =
          std::getenv("TSOB_TEST_WIDE_SNAPSHOT_QUEUE") &&
                  std::getenv("TSOB_TEST_RESERVE_BOUNDARY_MEMORY") &&
                  std::getenv("TSB_TEST_FIFO_SPARSE_BOUNDARY")
              ? 32
              : 8;
      static const bool recover_queue = std::getenv("TSOB_TEST_RECOVER_POSE_QUEUE") != nullptr;
      const bool gap = recover_queue && twin_snakes::PosePacketDiscontinuity(
          sequence, m_final_original, TrialSplitCapture::last_original);
      if (recover_queue && !m_failed && sequence != m_fault_frame &&
          (gap || m_pending.size() >= pending_limit) &&
          ScheduleRestart(TrialSplitCapture::capture_segment))
      {
        // Pending packets are an intact prefix ending before the rejected packet.
        m_queue_retired_us = TrialFifoStream::Timestamp();
        m_draining_end = sequence;
        s_queue_restart_pending = true;
        if (m_shared)
          m_shared->BoundRetiredDrain();
        if (gap)
          std::fprintf(stderr, "[gx packet gap] previous=%u original=%u packet=%u\n",
                       m_final_original, TrialSplitCapture::last_original, sequence);
        else
          std::fprintf(stderr, "[gx capture queue retired] original=%u packet=%u pending=%zu\n",
                       TrialSplitCapture::last_original, sequence, m_pending.size());
        m_ready.notify_one();
        return false;
      }
      if (m_failed || gap || m_pending.size() >= pending_limit || sequence == m_fault_frame)
      {
        if (!m_failed && sequence == m_fault_frame)
          std::fprintf(stderr, "[gx capture fault] segment=%s packet=%u\n",
                       m_late ? "late" : "early", sequence);
        else if (!m_failed && gap)
          std::fprintf(stderr, "[gx packet gap] restart unavailable at packet=%u\n", sequence);
        else if (!m_failed)
          std::fprintf(stderr, "[gx stream queue full] sequence=%u pending=%zu\n", sequence,
                       m_pending.size());
        m_failed = true;
        m_ready.notify_one();
        return false;
      }
      if (handoff_bootstrap)
      {
        update.bootstrap = std::move(file);
        if (separate_bootstrap_payload)
        {
          update.frame = std::move(frame);
          update.separate_bootstrap_payload = true;
          std::fprintf(stderr, "[bootstrap first payload] original=%u bytes=%llu copy_us=%llu\n",
                       TrialSplitCapture::last_original,
                       static_cast<unsigned long long>(payload_bytes),
                       static_cast<unsigned long long>(payload_copy_us));
        }
      }
      if (sequence == 0)
        std::fprintf(stderr, "[bootstrap ownership] original=%u moved=%u bytes=%llu copy_us=%llu\n",
                     TrialSplitCapture::last_original, handoff_bootstrap,
                     static_cast<unsigned long long>(bootstrap_bytes),
                     static_cast<unsigned long long>(duplicate_us));
      m_pending.push_back(std::move(update));
      m_accepted = sequence + 1;
      m_final_original = TrialSplitCapture::last_original;
      s_use_contiguous_updates = prepare_contiguous && m_shared && m_shared->Valid() && !last;
      static const bool audit_contiguous =
          std::getenv("TSOB_QA_AUDIT_CONTIGUOUS_FIFO_UPDATES") != nullptr;
      s_audit_contiguous_updates = audit_contiguous && (sequence + 1) % 61 == 1;
      static const bool pack_updates = std::getenv("TSOB_QA_PACK_FIFO_UPDATES") != nullptr;
      if (s_use_contiguous_updates && m_recycled_contiguous.HasStorage())
      {
        std::swap(s_contiguous_updates, m_recycled_contiguous);
        ++m_contiguous_report.reuses;
      }
      s_contiguous_updates.encode = pack_updates;
      m_payload_report.counts.Add(payload_counts);
      if (RecorderPayloadReuseMode() == PayloadReuseMode::Reuse && !m_recycled_payloads.empty() &&
          s_payload_pool.next == s_payload_pool.updates.size())
      {
        s_payload_pool.updates.swap(m_recycled_payloads);
        s_payload_pool.next = 0;
      }
      m_pending_peak = std::max(m_pending_peak, m_pending.size());
      if (last)
        std::fprintf(stderr, "[gx queue peak] pending=%zu limit=%zu\n", m_pending_peak,
                     pending_limit);
      if (RecycleCapturedCommands() && m_recycled_commands.Take(next_commands))
        ++m_reused_commands;
      if (s_defer_capture && !m_recycled.empty())
      {
        s_deferred = std::move(m_recycled.back());
        m_recycled.pop_back();
      }
    }
    m_ready.notify_one();
    return true;
  }

  void ReserveCommandCapacity(std::vector<u8>& commands, size_t needed)
  {
    if (commands.capacity() < needed)
    {
      commands.reserve(twin_snakes::PublishedCommands::NextFrameSize(needed));
      ++m_command_reserves;
    }
  }

private:
  void ReportDrain()
  {
    if (m_drain_reported)
      return;
    m_drain_reported = true;
    if (RecycleCapturedCommands())
      std::fprintf(stderr, "[gx command buffers] reused=%llu reserve_growth=%llu\n",
                   static_cast<unsigned long long>(m_reused_commands),
                   static_cast<unsigned long long>(m_command_reserves));
    std::fprintf(stderr,
                 "[capture drain] original=%u accepted=%u published=%u queued=%zu failed=%u\n",
                 m_final_original, m_accepted, m_published, m_pending.size(), unsigned(m_failed));
  }

  std::optional<u32> CopyBoundaryMemory(BoundaryReads& deferred, const u8* ram)
  {
    if (!deferred.boundary)
      return std::nullopt;
    static const bool sparse = std::getenv("TSB_TEST_FIFO_SPARSE_BOUNDARY") != nullptr;
    if (!sparse)
    {
      std::memcpy(deferred.boundary.get(), ram, BoundaryRamSize);
      return BoundaryRamSize;
    }

    BoundaryPageMap touched{};
    for (const auto& read : deferred.ranges)
    {
      const u32 size = read.Size();
      const u32 offset = read.address & 0x01ffffff;
      if (read.immediate_offset != SampleAtHandoff || !size || (read.address & 0x10000000) ||
          size > BoundaryRamSize || offset > BoundaryRamSize - size)
        continue;
      const u32 first = offset / BoundaryPageSize;
      const u32 last = (offset + size - 1) / BoundaryPageSize;
      const u64 low = ~u64{0} << (first % 64);
      const u64 high = ~u64{0} >> (63 - (last % 64));
      if (first / 64 == last / 64)
      {
        touched[first / 64] |= low & high;
        continue;
      }
      touched[first / 64] |= low;
      std::fill(touched.begin() + first / 64 + 1, touched.begin() + last / 64, ~u64{0});
      touched[last / 64] |= high;
    }

    auto& storage = deferred.boundary.get_deleter();
    u8* const snapshot = deferred.boundary.get();
    const auto commit = [&](u32 offset, u32 bytes)
    {
      if (s_snapshot_committed.load(std::memory_order_relaxed) + bytes > SnapshotBudgetBytes())
      {
        std::fprintf(stderr, "[gx snapshot pages] would exceed committed snapshot budget\n");
        return false;
      }
      if (!VirtualAlloc(snapshot + offset, bytes, MEM_COMMIT, PAGE_READWRITE))
        return false;
      storage.bytes += bytes;
      AddSnapshotCommit(bytes);
      ++m_snapshot_commit_calls;
      return true;
    };
    const bool reuse = storage.reserved && KeepSnapshotPages();
    if (reuse)
    {
      BoundaryPageMap discard{};
      BoundaryPageMap missing{};
      u64 needed = 0;
      for (size_t word = 0; word < touched.size(); ++word)
      {
        discard[word] = deferred.resident_pages[word] & ~touched[word];
        missing[word] = touched[word] & ~deferred.resident_pages[word];
        needed += u64(std::popcount(missing[word])) * BoundaryPageSize;
        m_retained_pages += std::popcount(deferred.resident_pages[word] & touched[word]);
      }
      // Publish only this frame's referenced pages. No in-flight snapshot keeps unrelated pages.
      if (!VisitBoundarySpans(discard,
                              [&](u32 offset, u32 bytes)
                              {
                                if (!VirtualFree(snapshot + offset, bytes, MEM_DECOMMIT))
                                  return false;
                                storage.bytes -= bytes;
                                s_snapshot_committed.fetch_sub(bytes, std::memory_order_relaxed);
                                return true;
                              }))
        return std::nullopt;

      if (s_snapshot_committed.load(std::memory_order_relaxed) + needed > SnapshotBudgetBytes())
      {
        std::lock_guard guard(m_mutex);
        for (auto& spare : m_recycled)
          ClearBoundaryPages(spare);
      }
      if (!VisitBoundarySpans(missing, commit))
        return std::nullopt;
      deferred.resident_pages = touched;
    }

    u32 copied = 0;
    if (!VisitBoundarySpans(touched,
                            [&](u32 offset, u32 bytes)
                            {
                              if (storage.reserved && !reuse && !commit(offset, bytes))
                                return false;
                              std::memcpy(snapshot + offset, ram + offset, bytes);
                              copied += bytes;
                              return true;
                            }))
      return std::nullopt;
    return copied;
  }

  static u64 ChangedBlocks(const u8* shadow, const u8* snapshot)
  {
    if (std::memcmp(shadow, snapshot, BoundaryPageSize) == 0)
      return 0;
    u64 different = 0;
    constexpr u32 block_size = BoundaryPageSize / 64;
    for (u32 index = 0; index < 64; ++index)
    {
      const auto offset = index * block_size;
      different |= u64(std::memcmp(shadow + offset, snapshot + offset, block_size) != 0) << index;
    }
    return different;
  }

  static u64 BlockBits(u32 first, u32 last)
  {
    return (~u64{0} << first) & (~u64{0} >> (63 - last));
  }

  template <typename Emit> bool ResolveBoundaryReads(StreamFrame& item, Emit&& emit)
  {
    static const bool plain_path = std::getenv("TSB_TEST_FIFO_SPECIALIZED_WORKER") &&
                                   !std::getenv("TSB_TEST_BOUNDARY_EXACT_BYTES") &&
                                   !std::getenv("TSB_TEST_BOUNDARY_BLOCK_CACHE") &&
                                   !std::getenv("TSB_TEST_BOUNDARY_RANGE_CACHE");
    if (plain_path)
      return ResolveBoundaryReadsImpl<false>(item, std::forward<Emit>(emit));
    return ResolveBoundaryReadsImpl<true>(item, std::forward<Emit>(emit));
  }

  template <bool EnableOptionalCaches, typename Emit>
  bool ResolveBoundaryReadsImpl(StreamFrame& item, Emit&& emit)
  {
    auto& deferred = item.deferred;
    if (!deferred.boundary)
      return true;
    if (!m_shadow)
      return false;

    const auto resolve_start = TrialFifoStream::Timestamp();
    // A certified page matches the immutable snapshot for the rest of this packet.
    // An immediate read can update overlapping bytes and invalidates that certificate.
    constexpr u32 page_count = BoundaryRamSize / BoundaryPageSize;
    static const bool use_exact =
        EnableOptionalCaches && std::getenv("TSB_TEST_BOUNDARY_EXACT_BYTES") != nullptr;
    using Differences = TrialSnapshotDifferences<page_count>;
    static_assert(Differences::PageSize == BoundaryPageSize);
    thread_local std::unique_ptr<Differences> exact_bytes;
    if (use_exact)
    {
      if (!exact_bytes)
        exact_bytes = std::make_unique_for_overwrite<Differences>();
      exact_bytes->Begin(m_shadow.get(), deferred.boundary.get());
    }
    static const bool blocks =
        EnableOptionalCaches && std::getenv("TSB_TEST_BOUNDARY_BLOCK_CACHE") != nullptr;
    static const bool memo =
        EnableOptionalCaches && std::getenv("TSB_TEST_BOUNDARY_RANGE_CACHE") != nullptr;
    static const bool compare_short = std::getenv("TSB_TEST_BOUNDARY_SHORT_COMPARE") != nullptr;
    static const bool audit_sizes = std::getenv("TSB_TEST_BOUNDARY_SIZE_DISTRIBUTION") != nullptr;
    static const bool preserve_equal_immediates =
        std::getenv("TSOB_PRESERVE_EQUAL_IMMEDIATES") != nullptr;
    static const bool verified_textures = std::getenv("TSOB_VERIFIED_TEXTURE_SHADOW") != nullptr;
    static const bool verify_texture_hits = std::getenv("TSOB_VERIFY_TEXTURE_SHADOW") != nullptr;
    struct VerifiedTexture
    {
      u32 immediate_offset;
      u32 address;
      u32 size;
      u32 verified_at;
    };
    constexpr size_t texture_slots = 512;
    std::array<VerifiedTexture, texture_slots> verified{};
    std::array<u32, page_count> last_shadow_write{};
    u32 write_epoch = 0;
    std::array<u8, page_count> page_state{};
    std::array<u64, page_count> changed_blocks;
    constexpr size_t slots = 8192;
    std::array<u64, slots> equal_ranges{};
    static const bool use_short_page_certificate =
        std::getenv("TSOB_TEST_SHORT_PAGE_CERTIFICATE") != nullptr;
    static const bool use_generation =
        memo && std::getenv("TSB_TEST_BOUNDARY_CACHE_GENERATION") != nullptr;
    constexpr unsigned AddressBits = 25;
    constexpr unsigned GenerationShift = 2 * AddressBits;
    constexpr u32 MaxGeneration = (1u << (64 - GenerationShift)) - 1;
    static_assert(BoundaryRamSize < (1u << AddressBits));
    static const bool contiguous = std::getenv("TSOB_CONTIGUOUS_SNAPSHOT_READS") != nullptr;
    static const bool verify_contiguous = std::getenv("TSOB_VERIFY_CONTIGUOUS_READS") != nullptr;
    u32 verified_start = 0;
    u32 verified_end = 0;
    u32 generation = 1;
    static const bool page_ranges = !memo && !use_exact && !contiguous &&
                                    std::getenv("TSOB_VERIFIED_SHORT_SNAPSHOT_RANGES") != nullptr;
    std::array<u32, page_count> immediate_write_epoch{};
    u32 immediate_writes = 0;
    for (const auto& read : deferred.ranges)
    {
      const u32 size = read.Size();
      const u32 offset = read.address & 0x01ffffff;
      if ((read.address & 0x10000000) || size > BoundaryRamSize ||
          offset > BoundaryRamSize - size || read.position > item.frame.fifoData.size())
      {
        std::fprintf(stderr,
                     "[gx dependency failure] sequence=%u address=%08x size=%u"
                     " position=%u command_bytes=%zu kind=%u immediate=%u\n",
                     item.sequence, read.address, size, read.position, item.frame.fifoData.size(),
                     static_cast<unsigned>(read.Type()), read.immediate_offset);
        return false;
      }
      if (size == 0)
        continue;

      const auto* boundary = deferred.boundary.get();
      const bool deferred_read = read.immediate_offset == SampleAtHandoff;
      if (contiguous)
      {
        const u32 end = offset + size;
        if (deferred_read && !read.Dynamic())
        {
          if (offset >= verified_start && end <= verified_end)
          {
            if (verify_contiguous && (m_range_hits & 255) == 0 &&
                std::memcmp(m_shadow.get() + offset, boundary + offset, size) != 0)
              std::abort();
            ++m_range_hits;
            continue;
          }
          // Successful processing below makes the shadow match the snapshot
          // on this interval. Keep its union with an adjacent known interval.
          if (verified_end != 0 && offset <= verified_end && end >= verified_start)
          {
            verified_start = std::min(offset, verified_start);
            verified_end = std::max(end, verified_end);
          }
          else
          {
            verified_start = offset;
            verified_end = end;
          }
        }
        else if (!deferred_read && offset < verified_end && end > verified_start)
        {
          // An immediate update may replace bytes in the verified interval.
          verified_end = 0;
        }
      }
      const u8* bytes = boundary + offset;
      const u32 first = offset / BoundaryPageSize;
      const u32 last = (offset + size - 1) / BoundaryPageSize;
      u64* known = nullptr;
      u64 range{};
      if (memo && deferred_read)
      {
        range = use_generation
                    ? (u64(generation) << GenerationShift) | (u64(offset) << AddressBits) | size
                    : (u64(offset) << 32) | size;
        const u32 key = (offset * 0x9e3779b1u) ^ (size * 0x85ebca77u);
        known = &equal_ranges[(key ^ (key >> 16)) & (slots - 1)];
        if (*known == range)
        {
          ++m_range_hits;
          continue;
        }
      }
      if (page_ranges && deferred_read && !read.Dynamic() && size < 128 && first == last)
      {
        // The snapshot is immutable. Deferred copies can only make the shadow
        // agree with it. Immediate copies can change a previously verified range.
        range = (u64{immediate_write_epoch[first]} << 32) | (u64{offset} << 7) | size;
        const u32 key = (offset * 0x9e3779b1u) ^ (size * 0x85ebca77u);
        known = &equal_ranges[(key ^ (key >> 16)) & (slots - 1)];
        if (*known == range)
        {
          ++m_range_hits;
          continue;
        }
      }
      if (use_short_page_certificate && deferred_read && !read.Dynamic() && size < 128 &&
          first == last && page_state[first] == 1)
      {
        // Equal pages are certified against this packet's immutable boundary.
        // Immediate writes invalidate the certificate before replacing shadow bytes.
        if (known)
          *known = range;
        ++m_short_page_hits;
        continue;
      }
      if (deferred_read && use_exact)
      {
        ++m_difference_queries;
        if (!exact_bytes->Differs(offset, size))
          continue;
      }
      else if (deferred_read && size >= 128)
      {
        bool all_equal = true;
        for (u32 page = first; page <= last; ++page)
        {
          u8& state = page_state[page];
          const u32 page_offset = page * BoundaryPageSize;
          if (!state)
          {
            ++m_page_comparisons;
            if (blocks)
            {
              const u64 different =
                  ChangedBlocks(m_shadow.get() + page_offset, boundary + page_offset);
              changed_blocks[page] = different;
              state = different ? 2 : 1;
            }
            else
            {
              state = std::memcmp(m_shadow.get() + page_offset, boundary + page_offset,
                                  BoundaryPageSize) == 0
                          ? 1
                          : 2;
            }
          }
          if (state == 1)
            continue;
          if (blocks)
          {
            constexpr u32 block_size = BoundaryPageSize / 64;
            const u32 first_block = (std::max(offset, page_offset) - page_offset) / block_size;
            const u32 last_block =
                (std::min(offset + size, page_offset + BoundaryPageSize) - 1 - page_offset) /
                block_size;
            if (!(changed_blocks[page] & BlockBits(first_block, last_block)))
              continue;
          }
          all_equal = false;
          break;
        }
        if (all_equal)
        {
          if (known)
            *known = range;
          continue;
        }
      }
      else if (!deferred_read)
      {
        if (read.immediate_offset > deferred.immediate.size() ||
            size > deferred.immediate.size() - read.immediate_offset)
        {
          std::fprintf(
              stderr,
              "[gx immediate dependency failure] sequence=%u offset=%u bytes=%u backing=%zu\n",
              item.sequence, read.immediate_offset, size, deferred.immediate.size());
          return false;
        }
        bytes = deferred.immediate.data() + read.immediate_offset;
      }

      auto invalidate_immediate_caches = [&]
      {
        ++m_immediate_invalidations;
        if (use_exact)
          exact_bytes->Invalidate(first, last);
        else
          std::fill(page_state.begin() + first, page_state.begin() + last + 1, 0);
        if (memo)
        {
          // Immediate bytes can replace any overlapping range in the replay shadow.
          // The generation expires all prior entries. Clear only before reusing a generation.
          if (use_generation && generation < MaxGeneration)
          {
            ++generation;
          }
          else
          {
            equal_ranges.fill(0);
            generation = 1;
          }
        }
      };
      if (!deferred_read && !preserve_equal_immediates)
        invalidate_immediate_caches();

      // The frame's immediate bytes are immutable. An entry remains exact until a
      // write can have modified any shadow page covered by the verified texture.
      VerifiedTexture* entry = nullptr;
      if (verified_textures && !deferred_read && !read.Dynamic() &&
          read.Type() == MemoryUpdate::Type::TextureMap && size >= 128)
      {
        const u32 mixed = (read.immediate_offset * 0x9e3779b1u) ^ (offset * 0x85ebca77u);
        entry = &verified[(mixed ^ (mixed >> 16)) & (texture_slots - 1)];
        if (entry->size == size && entry->address == offset &&
            entry->immediate_offset == read.immediate_offset)
        {
          bool still_exact = true;
          for (u32 page = first; page <= last; ++page)
          {
            if (last_shadow_write[page] > entry->verified_at)
            {
              still_exact = false;
              break;
            }
          }
          if (still_exact)
          {
            if (verify_texture_hits && std::memcmp(m_shadow.get() + offset, bytes, size) != 0)
              std::abort();
            ++m_verified_texture_hits;
            m_verified_texture_bytes += size;
            continue;
          }
        }
      }

      const auto mark_shadow_write = [&]
      {
        if (page_ranges && !deferred_read)
          std::fill(immediate_write_epoch.begin() + first, immediate_write_epoch.begin() + last + 1,
                    ++immediate_writes);
        if (verified_textures)
          std::fill(last_shadow_write.begin() + first, last_shadow_write.begin() + last + 1,
                    ++write_epoch);
      };
      u8* const prior = m_shadow.get() + offset;
      if (read.Dynamic())
      {
        if (!deferred_read && preserve_equal_immediates)
          invalidate_immediate_caches();
        mark_shadow_write();
        std::memcpy(prior, bytes, size);
        continue;
      }
      if (known)
        *known = range;
      if (!use_exact || !deferred_read)
      {
        ++m_precise_checks;
        if (audit_sizes)
          ++m_comparison_sizes[std::min(size, 129u)];
        const bool equal = compare_short ? TrialBoundaryCompare::Equal(prior, bytes, size)
                                         : std::memcmp(prior, bytes, size) == 0;
        if (equal)
        {
          if (!deferred_read)
            ++m_equal_immediate_reads;
          if (entry)
            *entry = {read.immediate_offset, offset, size, write_epoch};
          continue;
        }
      }
      if (!deferred_read && preserve_equal_immediates)
        invalidate_immediate_caches();
      mark_shadow_write();
      std::memcpy(prior, bytes, size);
      if (entry)
        *entry = {read.immediate_offset, offset, size, write_epoch};
      if (use_exact && deferred_read)
        exact_bytes->CopiedFromSnapshot(offset, size);
      if (blocks && deferred_read)
      {
        constexpr u32 block_size = BoundaryPageSize / 64;
        for (u32 page = first; page <= last; ++page)
        {
          if (page_state[page] != 2)
            continue;
          const u32 start = page * BoundaryPageSize;
          const u32 first_block = (std::max(offset, start) - start + block_size - 1) / block_size;
          const u32 past_block =
              (std::min(offset + size, start + BoundaryPageSize) - start) / block_size;
          if (first_block < past_block)
            changed_blocks[page] &= ~BlockBits(first_block, past_block - 1);
        }
      }
      if (!emit(read.position, read.address, read.Type(), std::span<const u8>(bytes, size)))
        return false;
    }
    if (use_exact)
      m_difference_pages += exact_bytes->BuiltPages();
    m_resolve_us += TrialFifoStream::Timestamp() - resolve_start;
    return true;
  }

  static unsigned long FaultFrame(bool late)
  {
    const char* frame = std::getenv("TSOB_TEST_FAULT_STREAM_FRAME");
    const char* segment = std::getenv("TSOB_TEST_FAULT_STREAM_SEGMENT");
    if (!frame || (segment && std::strcmp(segment, late ? "late" : "early") != 0))
      return std::numeric_limits<unsigned long>::max();
    return std::strtoul(frame, nullptr, 10);
  }

  std::unique_ptr<TrialFifoStream::PackedUpdateCommandMapping> OpenCommandMapping() const
  {
    return m_mapping.empty() ? nullptr
                             : std::make_unique<TrialFifoStream::PackedUpdateCommandMapping>(
                                   m_mapping.c_str(), true);
  }

  void Marker(const char* name, u32 count)
  {
    const auto partial = m_root / (std::string(name) + ".tmp");
    std::ofstream marker(partial);
    marker << count << '\n';
    marker.close();
    TrialFifoStream::Publish(partial, m_root / name);
    if (m_shared)
      m_shared->SetTerminal(std::strcmp(name, "complete") == 0 ? static_cast<LONG>(count) : -1);
  }

  void FailStream(u32 sequence, bool slot_wait_timed_out = false)
  {
    std::deque<StreamFrame> discarded;
    std::vector<BoundaryReads> recycled;
    twin_snakes::PublishedCommands commands;
    bool complete_prefix = false;
    {
      std::lock_guard guard(m_mutex);
      // A retired ring can become full before the readers finish their current
      // work. The timed-out packet never reached the ring, so readers can still
      // drain the published prefix and move to the already requested replacement.
      complete_prefix = slot_wait_timed_out && !m_failed && m_queue_retired_us &&
                        m_published != 0 && sequence == m_published;
      m_failed = true;
      if (StopFailedCapture())
      {
        discarded.swap(m_pending);
        recycled.swap(m_recycled);
        std::swap(commands, m_recycled_commands);
      }
    }
    if (complete_prefix)
    {
      std::fprintf(stderr, "[gx retire stalled queue] published=%u\n", sequence);
      Marker("complete", sequence);
    }
    else
    {
      Marker("failed", sequence);
    }
  }

  bool CheckPublishedUpdates(const StreamFrame& update) const
  {
    auto packet = TrialFifoStream::DecodeShared(m_shared->Ready(update.sequence), update.sequence);
    if (!packet || packet->source_us != update.source_us ||
        !std::ranges::equal(packet->commands, update.frame.fifoData) ||
        packet->count != update.frame.memoryUpdates.size())
      return false;
    for (const auto& expected : update.frame.memoryUpdates)
    {
      u32 position, address, type, size;
      if (!packet->updates.ReadValue(position) || !packet->updates.ReadValue(address) ||
          !packet->updates.ReadValue(type) || !packet->updates.ReadValue(size) ||
          position != expected.fifoPosition || address != expected.address ||
          type != static_cast<u32>(expected.type) || size != expected.data.size() ||
          !std::ranges::equal(packet->updates.Take(size), expected.data))
        return false;
    }
    return packet->updates.Remaining().empty();
  }

  void WriteLoop(std::stop_token stop)
  {
    Common::SetCurrentThreadName("GX snapshot worker");
    while (!stop.stop_requested())
    {
      StreamFrame update;
      {
        std::unique_lock guard(m_mutex);
        m_ready.wait(guard, stop,
                     [this] { return m_failed || m_draining_end || !m_pending.empty(); });
        if (m_failed)
        {
          guard.unlock();
          FailStream(0);
          return;
        }
        if (m_pending.empty())
        {
          const auto ending_frame = m_draining_end;
          const auto retired_us = m_queue_retired_us;
          guard.unlock();
          if (ending_frame)
          {
            const auto drained_us = retired_us ? TrialFifoStream::Timestamp() : 0;
            Marker("complete", *ending_frame);
            if (retired_us)
            {
              const auto finished_us = TrialFifoStream::Timestamp();
              std::fprintf(stderr,
                           "[gx queue timing] packet=%u retired_us=%llu drain_us=%llu marker_us=%llu\n",
                           *ending_frame, static_cast<unsigned long long>(retired_us),
                           static_cast<unsigned long long>(drained_us - retired_us),
                           static_cast<unsigned long long>(finished_us - drained_us));
            }
          }
          return;
        }
        update = std::move(m_pending.front());
        m_pending.pop_front();
      }
      if (update.segment_start)
      {
        const auto start = TrialFifoStream::Timestamp();
        if (!update.segment_start->PublishOffset(m_root, [](const auto& from, const auto& to)
                                                 { return TrialFifoStream::Publish(from, to); }))
        {
          std::fprintf(stderr, "[capture segment] cannot publish display offset\n");
          FailStream(update.sequence);
          return;
        }
        std::fprintf(stderr, "[capture segment] offset=%u first_tick=%llu\n",
                     update.segment_start->original,
                     static_cast<unsigned long long>(update.segment_start->guest_tick));
        std::fprintf(stderr, "[writer offset] elapsed_us=%llu\n",
                     static_cast<unsigned long long>(TrialFifoStream::Timestamp() - start));
      }
      bool ok{};
      if (update.bootstrap)
      {
        if (update.bootstrap_reference)
        {
          const bool equal = SameRecordedBootstrap(*update.bootstrap, *update.bootstrap_reference);
          std::fprintf(stderr, "[bootstrap ownership audit] bytes=%llu identical=%u\n",
                       static_cast<unsigned long long>(BootstrapDataBytes(*update.bootstrap)),
                       equal);
          if (!equal)
            std::abort();
          update.bootstrap_reference.reset();
        }
        if (update.bootstrap_frame_reference)
        {
          const auto& stub = update.bootstrap->GetFrame(0);
          const bool equal = update.separate_bootstrap_payload && stub.fifoData.empty() &&
                             stub.memoryUpdates.empty() &&
                             stub.fifoStart == update.frame.fifoStart &&
                             stub.fifoEnd == update.frame.fifoEnd &&
                             SameRecordedFrame(update.frame, *update.bootstrap_frame_reference);
          std::fprintf(stderr, "[bootstrap first payload audit] bytes=%llu identical=%u\n",
                       static_cast<unsigned long long>(RecordedPayloadBytes(update.frame)), equal);
          if (!equal)
            std::abort();
          update.bootstrap_frame_reference.reset();
        }
        m_shadow = std::move(update.initial_shadow);
        const auto started = TrialFifoStream::Timestamp();
        const bool shared_bootstrap = TrialFifoBootstrap::Enabled();
        if (shared_bootstrap)
        {
          TrialFifoBootstrap::Mapping bootstrap(m_mapping.c_str());
          const auto& initial_frame =
              update.separate_bootstrap_payload ? update.frame : update.bootstrap->GetFrame(0);
          ok = m_shared && m_shared->Valid() && bootstrap.Save(*update.bootstrap) &&
               m_shared->Write(0, update.source_us, initial_frame);
          if (ok && update.separate_bootstrap_payload && PoolRestartStorage())
          {
            if (std::getenv("TSOB_QA_AUDIT_RESTART_POOL"))
            {
              ok = CheckPublishedUpdates(update);
              std::fprintf(stderr, "[restart packet] identical=%u\n", ok);
            }
            if (ok)
              KeepRestartStorage(update.frame.memoryUpdates);
          }
        }
        else
        {
          const auto partial = m_root / "initial.dff.tmp";
          ok = (!m_shared || m_shared->Valid()) && update.bootstrap->Save(partial.string()) &&
               TrialFifoStream::Publish(partial, m_root / "initial.dff");
        }
        std::fprintf(
            stderr,
            "[gx bootstrap publish] shared=%u source_us=%llu started_us=%llu published_us=%llu\n",
            shared_bootstrap, static_cast<unsigned long long>(update.source_us),
            static_cast<unsigned long long>(started),
            static_cast<unsigned long long>(TrialFifoStream::Timestamp()));
      }
      else
      {
        static const bool direct = std::getenv("TSB_TEST_BOUNDARY_DIRECT_PACKET") != nullptr;
        const ProducerSpans::Scope trace(ProducerSpans::Kind::Resolve);
        const auto publish_start = TrialFifoStream::Timestamp();
        bool recycle_contiguous = false;
        if (update.contiguous.Failed() || update.contiguous.Count() != 0)
        {
          if (!update.contiguous.Failed() && m_shared &&
              (update.audit_contiguous || update.frame.memoryUpdates.empty()) &&
              !update.deferred.boundary)
          {
            if (update.contiguous.encode)
            {
              const auto& packed = update.contiguous.packed;
              ok = m_shared->WritePackedUpdates(update.sequence, update.source_us,
                                                update.frame.fifoData, packed.Encoded(),
                                                packed.count, packed.last_position);
            }
            else
            {
              ok = m_shared->WriteResolved(update.sequence, update.source_us, update.frame.fifoData,
                                           [&](const auto& emit)
                                           { return update.contiguous.EmitUpdates(emit); });
            }
          }
          if (ok && update.audit_contiguous)
          {
            ok = CheckPublishedUpdates(update);
            if (!ok)
              std::fprintf(stderr, "[gx contiguous audit] inconsistent packet=%u\n",
                           update.sequence);
            else
              ++m_contiguous_report.audited;
          }
          if (ok)
          {
            ++m_contiguous_report.frames;
            m_contiguous_report.updates += update.contiguous.Count();
            m_contiguous_report.bytes += update.contiguous.PayloadBytes();
            if (!update.last && update.contiguous.CanRecycle())
            {
              update.contiguous.Clear();
              recycle_contiguous = true;
            }
          }
        }
        else if (direct && m_shared && update.deferred.boundary)
        {
          ok = m_shared->WriteResolved(update.sequence, update.source_us, update.frame.fifoData,
                                       [&](const auto& emit)
                                       { return ResolveBoundaryReads(update, emit); });
        }
        else
        {
          const auto append =
              [&](u32 position, u32 address, MemoryUpdate::Type kind, std::span<const u8> bytes)
          {
            auto& item = update.frame.memoryUpdates.emplace_back();
            item.address = address;
            item.fifoPosition = position;
            item.type = kind;
            item.data.assign(bytes.begin(), bytes.end());
            return true;
          };
          if (ResolveBoundaryReads(update, append))
          {
            ok = m_shared ? m_shared->Write(update.sequence, update.source_us, update.frame)
                          : TrialFifoStream::SavePacket(m_root, update.sequence, update.source_us,
                                                        update.frame);
          }
        }
        m_publish_us += TrialFifoStream::Timestamp() - publish_start;
        if (ok && !update.last && m_shared && !update.deferred.boundary &&
            RecorderPayloadReuseMode() == PayloadReuseMode::Reuse &&
            RetainRecorderPayloads(update.frame.memoryUpdates))
        {
          std::vector<MemoryUpdate> previous;
          {
            std::lock_guard guard(m_mutex);
            previous.swap(m_recycled_payloads);
            m_recycled_payloads.swap(update.frame.memoryUpdates);
          }
        }
        const bool recycle_commands = ok && !update.last && RecycleCapturedCommands();
        auto& boundary = update.deferred.boundary;
        if (!KeepSnapshotPages() ||
            s_snapshot_committed.load(std::memory_order_relaxed) > SnapshotBudgetBytes() / 2)
          ClearBoundaryPages(update.deferred);
        if (boundary || recycle_commands || recycle_contiguous)
        {
          std::lock_guard guard(m_mutex);
          if (recycle_contiguous)
            std::swap(m_recycled_contiguous, update.contiguous);
          if (boundary)
          {
            update.deferred.ranges.clear();
            update.deferred.immediate.clear();
            m_recycled.push_back(std::move(update.deferred));
          }
          // The packet owns its bytes after publication. Keep at most one
          // spare and release any displaced storage outside the mutex.
          if (recycle_commands)
            m_recycled_commands.Return(update.frame.fifoData);
        }
      }
      if (!ok)
      {
        FailStream(update.sequence, m_shared && m_shared->SlotWaitTimedOut());
        return;
      }
      m_published = update.sequence + 1;
      if (update.last)
      {
        if (m_shadow)
        {
          for (u32 size = 0; size < m_comparison_sizes.size(); ++size)
          {
            if (m_comparison_sizes[size])
              std::fprintf(stderr, "[gx comparison size] bytes=%u visits=%llu\n", size,
                           static_cast<unsigned long long>(m_comparison_sizes[size]));
          }
          std::fprintf(stderr,
                       "[gx boundary worker] resolve_us=%llu range_hits=%llu precise_checks=%llu "
                       "publish_us=%llu diff_queries=%llu diff_pages=%llu\n",
                       static_cast<unsigned long long>(m_resolve_us),
                       static_cast<unsigned long long>(m_range_hits),
                       static_cast<unsigned long long>(m_precise_checks),
                       static_cast<unsigned long long>(m_publish_us),
                       static_cast<unsigned long long>(m_difference_queries),
                       static_cast<unsigned long long>(m_difference_pages));
          std::fprintf(stderr,
                       "[gx shadow cache] pages=%llu invalidations=%llu equal_immediates=%llu\n",
                       static_cast<unsigned long long>(m_page_comparisons),
                       static_cast<unsigned long long>(m_immediate_invalidations),
                       static_cast<unsigned long long>(m_equal_immediate_reads));
          std::fprintf(stderr, "[gx verified textures] hits=%llu bytes=%llu\n",
                       static_cast<unsigned long long>(m_verified_texture_hits),
                       static_cast<unsigned long long>(m_verified_texture_bytes));
          if (m_short_page_hits)
            std::fprintf(stderr, "[gx short page certificate] hits=%llu\n",
                         static_cast<unsigned long long>(m_short_page_hits));
        }
        Marker("complete", update.sequence + 1);
        return;
      }
    }
  }
  std::filesystem::path m_root;
  std::string m_mapping;
  bool m_late;
  unsigned long m_fault_frame;
  std::mutex m_mutex;
  std::condition_variable_any m_ready;
  std::deque<StreamFrame> m_pending;
  size_t m_pending_peak{};
  std::unique_ptr<TrialFrameHistory> packet_counts, selection;
  u32 m_next_sequence{};
  bool m_failed{};
  std::optional<u32> m_draining_end;
  u64 m_queue_retired_us{};  // Protected by m_mutex until the writer takes the final packet.
  std::vector<BoundaryReads> m_recycled;
  twin_snakes::PublishedCommands m_recycled_commands;
  u64 m_reused_commands{};
  u64 m_command_reserves{};
  std::unique_ptr<u8[]> m_shadow;
  u64 m_boundary_us{};
  u64 m_snapshot_bytes{};
  u64 m_snapshot_commit_calls{};
  u64 m_retained_pages{};
  u64 m_resolve_us{};
  u64 m_short_page_hits{};
  u64 m_publish_us{};
  u64 m_difference_queries{};
  u64 m_difference_pages{};
  u64 m_range_hits{};
  u64 m_precise_checks{};
  u64 m_page_comparisons{};
  u64 m_immediate_invalidations{};
  u64 m_equal_immediate_reads{};
  u64 m_verified_texture_hits{};
  u64 m_verified_texture_bytes{};
  std::array<u64, 130> m_comparison_sizes{};
  std::unique_ptr<TrialFifoStream::PackedUpdateCommandMapping> m_shared;
  TrialPoseStream::RestartSignal m_restart_signal;
  std::atomic<bool> m_finished{};
  ContiguousMemoryUpdates m_recycled_contiguous;
  ContiguousCaptureReport m_contiguous_report;
  RecorderPayloadReport m_payload_report;
  std::vector<MemoryUpdate> m_recycled_payloads;
  u32 m_accepted = 0;
  u32 m_published = 0;
  u32 m_final_original = 0;
  bool m_drain_reported{};
  std::jthread m_worker;
};

// Keep at most one completed writer waiting for cleanup. If the helper
// cannot start or is busy, the video thread still destroys the writer.
class CompletedCaptureCleanup
{
public:
  CompletedCaptureCleanup()
  {
    // Deferred boundary reads retain memory charged to the next capture's budget.
    if (UseBoundaryMemory() || !std::getenv("TSOB_TEST_RESUME_POSE_STREAM"))
      return;
    try
    {
      m_worker = std::jthread([this](std::stop_token stop) { Run(stop); });
    }
    catch (const std::system_error&)
    {
      // Background cleanup is optional.
    }
  }

  void Retire(std::unique_ptr<LiveWriter>& writer)
  {
    if (!m_worker.joinable() || !writer->PrepareForCleanup())
      return;
    {
      const std::lock_guard guard(m_mutex);
      if (m_pending)
        return;
      m_pending = std::move(writer);
    }
    m_ready.notify_one();
  }

private:
  void Run(std::stop_token stop)
  {
    Common::SetCurrentThreadName("GX capture cleanup");
    for (;;)
    {
      std::unique_ptr<LiveWriter> writer;
      {
        std::unique_lock lock(m_mutex);
        if (!m_ready.wait(lock, stop, [this] { return bool(m_pending); }))
          return;
        writer = std::move(m_pending);
      }
      // Joining the finished worker and releasing its buffers and views
      // must happen outside the lock.
    }
  }

  std::mutex m_mutex;
  std::condition_variable_any m_ready;
  std::unique_ptr<LiveWriter> m_pending;
  std::jthread m_worker;
};

CompletedCaptureCleanup& CaptureCleanup()
{
  static CompletedCaptureCleanup cleanup;
  return cleanup;
}

auto& CaptureWriters()
{
  // The helper starts with the first capture and outlives the writer registry.
  CaptureCleanup();
  static std::unordered_map<unsigned, std::unique_ptr<LiveWriter>> writers;
  return writers;
}

void ReleaseFinishedCaptures()
{
  auto& writers = CaptureWriters();
  for (auto it = writers.begin(); it != writers.end();)
  {
    if (!it->second->Finished())
    {
      ++it;
      continue;
    }
    // PrepareForCleanup reports the terminal counts before the next capture arms.
    CaptureCleanup().Retire(it->second);
    it = writers.erase(it);
  }
}
} // namespace
