#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <unordered_map>
#include <utility>
#include <vector>
#include <optional>

namespace twin_snakes
{
// Allocate once and touch a bounded prefix on each startup field. Only a
// fresh recorder can take this storage. Later starts use dirty-page tracking.
class CaptureShadowWarmup
{
public:
  static constexpr std::size_t capacity = 32 * 1024 * 1024;
  static constexpr std::size_t chunk = 1024 * 1024;

  void Advance()
  {
    if (m_finished || m_zeroed.size() == capacity)
      return;
    if (m_zeroed.empty())
      m_zeroed.reserve(capacity);
    m_zeroed.resize(m_zeroed.size() + chunk);
  }

  std::size_t Take(std::vector<std::uint8_t>& ram, std::size_t requested)
  {
    m_finished = true;
    const auto prepared = m_zeroed.size();
    if (!prepared || requested != capacity || ram.capacity())
    {
      std::vector<std::uint8_t>().swap(m_zeroed);
      return 0;
    }
    m_zeroed.resize(requested);
    ram.swap(m_zeroed);
    return prepared;
  }

private:
  std::vector<std::uint8_t> m_zeroed;
  bool m_finished = false;
};

// Written pages describe one specific allocation. Resizing invalidates that
// history even if the vector has enough capacity to keep its old address.
// Assign initializes fresh storage directly without copying old bytes or
// zeroing a newly resized buffer a second time.
template <typename ClearWritten>
bool ResetCaptureShadow(std::vector<std::uint8_t>& ram, std::size_t size,
                        const std::uint8_t* tracked, std::size_t tracked_size,
                        ClearWritten clear_written)
{
  if (size && ram.size() == size && tracked_size == size && ram.data() == tracked)
  {
    clear_written();
    return true;
  }
  ram.assign(size, 0);
  return false;
}

// Only take storage after publication. The shared command ring owns a copy.
// Match exact capacities so that a small write cannot consume a large spare.
class RestartStorage
{
  using Buffer = std::vector<std::uint8_t>;
  std::unordered_map<std::size_t, std::vector<Buffer>> bins;

public:
  static constexpr std::size_t limit = 12 * 1024 * 1024;
  std::uint64_t bytes{};
  std::uint64_t reused{};
  std::uint64_t hits{};

  template <typename Updates>
  static std::unique_ptr<RestartStorage> Collect(Updates& updates)
  {
    if (updates.size() > 16384)
      return {};
    std::size_t total = 0;
    for (const auto& update : updates)
    {
      if (update.data.capacity() > limit - total)
        return {};
      total += update.data.capacity();
    }
    if (total < 1024 * 1024)
      return {};
    auto storage = std::make_unique<RestartStorage>();
    storage->bytes = total;
    for (auto& update : updates)
      if (update.data.capacity())
        storage->bins[update.data.capacity()].push_back(std::move(update.data));
    return storage;
  }

  // The recorder must overwrite the entire requested range before publication.
  bool Take(Buffer& target, std::size_t size)
  {
    auto found = bins.find(size);
    if (!target.empty() || found == bins.end() || found->second.empty())
      return false;
    target.swap(found->second.back());
    found->second.pop_back();
    ++hits;
    reused += size;
    return true;
  }
};

// One spare per live writer. The writer serializes access under its queue
// lock and returns only buffers whose publication has finished. Swapping
// leaves replaced storage with the caller for destruction outside the lock.
class PublishedCommands
{
public:
  using Buffer = std::vector<std::uint8_t>;
  static constexpr std::size_t limit = 4 * 1024 * 1024;

  void Return(Buffer& published)
  {
    if (published.capacity() > limit || published.capacity() <= m_spare.capacity())
      return;
    published.clear();
    m_spare.swap(published);
  }

  bool Take(Buffer& next)
  {
    if (!next.empty() || next.capacity() >= m_spare.capacity())
      return false;
    m_spare.swap(next);
    return true;
  }

  // For a fresh buffer after handoff, reserve a small amount beyond the
  // previous frame even when it ended exactly on an allocation boundary.
  // Small streams use proportional headroom and large ones stay capped.
  static constexpr std::size_t NextFrameSize(std::size_t previous)
  {
    constexpr std::size_t headroom = 32 * 1024;
    constexpr std::size_t page = 4096;
    if (!previous || previous >= limit)
      return previous;
    const auto extra = previous / 16 < headroom ? previous / 16 : headroom;
    const auto rounded = (previous + extra + page - 1) / page * page;
    return rounded < limit ? rounded : limit;
  }

  // Leave room for small command count changes without rounding huge
  // allocations or overflowing at the maximum representable size.
  static constexpr std::size_t ReserveSize(std::size_t requested)
  {
    constexpr std::size_t block = 64 * 1024;
    return requested > limit ? requested : (requested + block - 1) / block * block;
  }

private:
  Buffer m_spare;
};

// The preview's native XFB is 256 BGRA words by 448 rows after encoding.
// Only allocate a compact readback on a pool miss. The normal acquisition
// can also refill the pool by flushing pending copies on allocation failure.
template <class AllocateCompact, class AcquireNormal>
auto AcquirePreviewReadback(std::uint32_t width, std::uint32_t height,
                            std::uint32_t max_width, std::uint32_t max_height,
                            bool try_compact, AllocateCompact allocate, AcquireNormal acquire)
    -> decltype(acquire())
{
  if (!width || !height || width > max_width || height > max_height)
    return {};
  if (try_compact && width == 256 && height == 448)
  {
    if (auto texture = allocate())
      return texture;
  }

  // A larger request can encounter compact buffers in the free list,
  // including ones returned during a drain. Discard only those too small.
  while (auto texture = acquire())
  {
    if (texture->GetWidth() >= width && texture->GetHeight() >= height)
      return texture;
  }
  return {};
}

// A dynamic EFB update only refreshes the recorder shadow. Combine its
// rows when they cover one contiguous span of physical main RAM. Keep
// padding, overlapping rows, aliases and other memory banks on the row path.
constexpr bool CanCombineEfbRows(std::uint32_t address, std::uint32_t row_bytes,
                                 std::uint32_t stride, std::uint32_t rows,
                                 std::uint32_t ram_bytes)
{
  return rows > 1 && row_bytes != 0 && stride == row_bytes && address < ram_bytes &&
         rows <= (ram_bytes - address) / row_bytes;
}

// A failed renderer cannot publish a ready marker. Never start a capture
// without a live consumer, even if a departed worker left its marker behind.
constexpr bool CanStartPoseCapture(unsigned expected, unsigned ready, unsigned detached)
{
  const unsigned live = expected & ~detached;
  return live != 0 && (ready & live) == live;
}

// A requested file needs the recorder's first frame intact. Only a live
// preview with an independent stream can transfer ownership immediately.
constexpr bool CanTransferFirstCapture(const char* file, const char* stream, bool live_preview,
                                       bool transfer_enabled, bool move_bootstrap)
{
  return !file && stream && *stream && live_preview && transfer_enabled && move_bootstrap;
}

// The history slot is tagged by packet number. Check the original as well
// because workers reuse slots after a stream restart. Unknown counts must
// never be interpreted as confirmation that no image was requested.
template <typename Record>
constexpr std::optional<unsigned> PoseCopyCount(std::uint32_t original,
                                                const std::optional<Record>& record)
{
  if (!record || record->value != original || record->flags > 255)
    return std::nullopt;
  return static_cast<unsigned>(record->flags);
}

// Graphics-only workers can keep the display copy in VRAM. In that mode
// guest memory contains a placeholder. A late lookup of a deferred copy can
// also select a different image when several targets reuse an address.
enum class PoseCopySource
{
  SharedTexture,
  GuestMemory,
  Readback,
  Omit,
};

constexpr PoseCopySource SelectPoseCopySource(bool shared, bool texture_only, bool deferred)
{
  if (shared)
    return PoseCopySource::SharedTexture;
  if (!texture_only)
    return PoseCopySource::GuestMemory;
  return deferred ? PoseCopySource::Omit : PoseCopySource::Readback;
}

// The video interface can present an original after the final FIFO command.
// Before another presentation or loop exit, hand off only the already
// delimited packet. Never synthesize a command or finish a partial next frame.
constexpr bool ShouldDrainPresentedPacket(std::optional<std::uint32_t> presented,
                                          std::uint32_t latest, bool frame_ended,
                                          bool has_commands, bool retiring)
{
  return presented && *presented == latest && frame_ended && has_commands && !retiring;
}

// Check after deferred readback. A real image always follows normal validation.
constexpr bool EmptyPosePacket(std::optional<unsigned> count, bool has_pixels,
                               std::uint32_t width, std::uint32_t height, std::uint32_t stride)
{
  return count == 0u && !has_pixels && !width && !height && !stride;
}

// The recorder supplies the number of display copies and, when known, the copy
// selected by the presenter. Only the final copy ends the packet's pose phase.
class PoseCopyBoundary
{
public:
  struct Target
  {
    std::uint32_t address;
    std::uint32_t width;
    std::uint32_t height;
    std::uint32_t stride;

    constexpr bool Matches(Target other) const
    {
      return address == other.address && width == other.width && height == other.height &&
             stride == other.stride;
    }
  };

  struct Copy
  {
    bool final = false;
    bool can_publish = false;
  };

  struct Selection
  {
    unsigned ordinal;
    Target target;
  };

  constexpr explicit PoseCopyBoundary(unsigned expected = 0,
                                      std::optional<Selection> selection = std::nullopt)
      : m_expected(expected), m_selection(selection)
  {
  }

  constexpr Copy Observe(Target target)
  {
    if (m_seen == m_expected)
      return {};
    if (m_seen == 0)
      m_target = target;
    m_matching = m_matching && m_target.Matches(target);

    const bool final = ++m_seen == m_expected;
    if (m_selection)
      return {final, m_seen == m_selection->ordinal && m_selection->target.Matches(target)};
    return {final, final && m_matching};
  }

private:
  unsigned m_expected;
  std::optional<Selection> m_selection;
  unsigned m_seen = 0;
  Target m_target{};
  bool m_matching = true;
};

// Match the original presenter's framebuffer to a unique copy in this packet.
// A repeated address is ambiguous even when the dimensions differ.
class PresentedPoseCopies
{
public:
  using Target = PoseCopyBoundary::Target;
  using Selection = PoseCopyBoundary::Selection;

  constexpr void Add(Target target)
  {
    if (m_count < capacity)
      m_targets[m_count++] = target;
    else
      m_overflow = true;
  }

  // Single-copy packets have no ordinal. Tag both native RAM addresses in the
  // existing selection history so a worker can verify alternating buffers.
  static constexpr std::uint64_t DisplayPair(Target presented, Target copy)
  {
    if (presented.width != 512 || presented.height != 448 || presented.stride != 1024 ||
        presented.address >= 0x02000000 || copy.address >= 0x02000000)
      return 0;
    const auto address = presented.address;
    presented.address = copy.address;
    if (!presented.Matches(copy) || address == copy.address)
      return 0;
    return (std::uint64_t{1} << 63) | (std::uint64_t{address} << 32) | copy.address;
  }

  static constexpr bool Alternates(std::uint64_t current, std::uint64_t next)
  {
    constexpr auto tag = std::uint64_t{1} << 63;
    if (!(current & tag) || !(next & tag))
      return false;
    const auto pair = current ^ tag;
    return (next ^ tag) == ((pair >> 32) | (pair << 32));
  }

  // Only a complete sequence writing the same presented buffer can share
  // one animation history boundary. This tag cannot decode as an ordinal.
  constexpr std::uint64_t RepeatedDisplay(Target presented, unsigned expected) const
  {
    if (m_overflow || expected < 2 || expected != m_count || presented.width != 512 ||
        presented.height != 448 || presented.stride != 1024)
      return 0;
    for (unsigned i = 0; i < m_count; ++i)
      if (!presented.Matches(m_targets[i]))
        return 0;
    return RepeatTag | expected;
  }

  static constexpr bool IsRepeatedDisplay(std::uint64_t payload, unsigned expected)
  {
    return expected >= 2 && expected <= capacity && payload == (RepeatTag | expected);
  }

  constexpr std::optional<Target> SingleCopy() const
  {
    if (m_overflow || m_count != 1)
      return std::nullopt;
    return m_targets[0];
  }

  constexpr std::optional<Selection> Select(Target presented, unsigned expected) const
  {
    if (m_overflow || expected != m_count || expected < 2 || !presented.width ||
        !presented.height || !presented.stride)
      return std::nullopt;
    unsigned ordinal = 0;
    for (unsigned i = 0; i < m_count; ++i)
    {
      if (m_targets[i].address != presented.address)
        continue;
      if (ordinal || !presented.Matches(m_targets[i]))
        return std::nullopt;
      ordinal = i + 1;
    }
    if (!ordinal)
      return std::nullopt;
    return Selection{ordinal, presented};
  }

  // The preview's native-size stream carries one 64-bit payload per packet.
  // Reserve zero for no selection so the history advances on every packet.
  static constexpr std::uint64_t Encode(const std::optional<Selection>& selection)
  {
    if (!selection || !selection->ordinal || selection->ordinal > capacity)
      return 0;
    const auto& t = selection->target;
    if (t.width != 512 || t.height != 448 || t.stride != 1024)
      return 0;
    return (std::uint64_t{selection->ordinal} << 32) | t.address;
  }

  static constexpr std::optional<Selection> Decode(std::uint64_t payload, unsigned expected)
  {
    const auto ordinal = static_cast<unsigned>(payload >> 32);
    if (!ordinal || ordinal > expected || expected < 2 || expected > capacity)
      return std::nullopt;
    return Selection{ordinal, {static_cast<std::uint32_t>(payload), 512, 448, 1024}};
  }

private:
  static constexpr std::uint64_t RepeatTag = std::uint64_t{1} << 62;
  static constexpr unsigned capacity = 8;
  Target m_targets[capacity]{};
  unsigned m_count = 0;
  bool m_overflow = false;
};
}  // namespace twin_snakes
