#pragma once

#include <array>
#include <cstdint>
#include <cstring>
#include <exception>
#include <limits>
#include <windows.h>

namespace twin_snakes
{
// Large repeated reads can fill a cold shadow well before the next frame.
// Keep the normal retry queue for edge pages (possibly only partly copied),
// and never override a write fault or a failed protection attempt.
constexpr bool RetryCaptureInterior(std::uint32_t size, std::uint32_t first, std::uint32_t last,
                                    std::uint32_t page, bool clean, bool unknown)
{
  return size >= 64 * 1024 && first < page && page < last && !clean && unknown;
}

// Scan at most 64 pages under the tracker lock. A clean run is only a candidate.
// Both protection paths must verify the bytes again after arming every alias.
template <typename Candidate, typename ProtectGroup, typename CheckPage>
constexpr std::uint64_t CaptureWritableMask(std::uint32_t first, std::uint32_t count,
                                            Candidate candidate, ProtectGroup protect_group,
                                            CheckPage check_page)
{
  std::uint64_t writable = 0;
  std::uint32_t start = 0;
  for (std::uint32_t i = 0; i <= count; ++i)
  {
    if (i < count && candidate(first + i))
      continue;
    if (i - start < 2 || !protect_group(first + start, i - start))
    {
      for (auto j = start; j < i; ++j)
        if (!check_page(first + j, true))
          writable |= std::uint64_t{1} << j;
    }
    if (i < count && !check_page(first + i, false))
      writable |= std::uint64_t{1} << i;
    start = i + 1;
  }
  return writable;
}

namespace detail
{
constexpr std::uint32_t capture_page_size = 4096;

template <typename Views>
bool CollectCaptureAliases(const Views& views, const std::uint8_t* source,
                           std::uint32_t offset, std::uint32_t bytes, DWORD expected,
                           std::array<void*, 8>& aliases, std::size_t& used)
{
  const auto end = offset + bytes;
  bool covers_source = false;
  for (const auto& view : views)
  {
    const auto view_end = std::uint64_t{view.offset} + view.size;
    if (view_end <= offset || view.offset >= end)
      continue;
    // Partial overlap needs the existing per-page path.
    if (view.offset > offset || view_end < end || used == aliases.size())
      return false;
    const auto delta = offset - view.offset;
    if (view.start > (std::numeric_limits<std::uintptr_t>::max)() - delta ||
        (view.start + delta) % capture_page_size)
      return false;
    auto* address = reinterpret_cast<void*>(view.start + delta);
    MEMORY_BASIC_INFORMATION info{};
    if (VirtualQuery(address, &info, sizeof(info)) != sizeof(info) ||
        info.BaseAddress != address || info.RegionSize < bytes || info.State != MEM_COMMIT ||
        info.Type != MEM_MAPPED || info.Protect != expected)
      return false;
    covers_source |= address == source + offset;
    aliases[used++] = address;
  }

  return covers_source;
}
}  // namespace detail

// A miss can only require a live byte comparison. It is never proof that
// recorded data is current, even when a page becomes protected again.
class UnprotectedPageHint
{
public:
  constexpr void Reset() { m_page = invalid; }
  constexpr void Remember(std::uint32_t page) { m_page = page; }

  constexpr bool Overlaps(std::uint32_t offset, std::uint32_t size) const
  {
    return m_page != invalid && size && offset / detail::capture_page_size <= m_page &&
           m_page <= (std::uint64_t{offset} + size - 1) / detail::capture_page_size;
  }

private:
  static constexpr auto invalid = std::numeric_limits<std::uint32_t>::max();
  std::uint32_t m_page = invalid;
};

// The caller holds the tracker lock and supplies a run of pages still owned
// by the recorder. On failure restore the whole run via the single-page path,
// including aliases already writable after a partially successful release.
template <typename Views, typename Protect = decltype(&VirtualProtect)>
bool RestoreCaptureGroup(const Views& views, const std::uint8_t* source, std::uint32_t ram_size,
                         std::uint32_t first, std::uint32_t count, Protect protect = &VirtualProtect)
{
  constexpr auto page_size = detail::capture_page_size;
  if (!source || !count || first >= ram_size / page_size || count > ram_size / page_size - first)
    return false;

  const auto bytes = count * page_size;
  std::array<void*, 8> aliases{};
  std::size_t used = 0;
  if (!detail::CollectCaptureAliases(views, source, first * page_size, bytes, PAGE_READONLY,
                                     aliases, used))
    return false;

  DWORD previous{};
  for (std::size_t i = 0; i < used; ++i)
    if (!protect(aliases[i], bytes, PAGE_READWRITE, &previous))
      return false;
  return true;
}

// Caller holds the recorder lock, supplies all RAM aliases, and owns restoration
// after success. The tracker uses 4 KiB pages and a 64-bit mask per range.
// Record temporary protection too. A writer may already be waiting on the
// recorder lock when the final comparison fails and the mapping is restored.
template <typename Views, typename History, typename Protect = decltype(&VirtualProtect)>
bool ProtectCaptureGroup(const Views& views, const std::uint8_t* source,
                         const std::uint8_t* shadow, std::uint32_t ram_size,
                         std::uint32_t first, std::uint32_t count, History& was_protected,
                         Protect protect = &VirtualProtect)
{
  constexpr auto page_size = detail::capture_page_size;
  if (!source || !shadow || !count || count > 64 || first >= ram_size / page_size ||
      count > ram_size / page_size - first || was_protected.size() < first + count)
    return false;

  const auto offset = first * page_size;
  const auto bytes = count * page_size;
  std::array<void*, 8> aliases{};
  std::size_t used = 0;
  if (!detail::CollectCaptureAliases(views, source, offset, bytes, PAGE_READWRITE, aliases, used))
    return false;
  DWORD previous{};
  std::size_t armed = 0;
  while (armed < used && protect(aliases[armed], bytes, PAGE_READONLY, &previous))
    ++armed;
  if (!armed)
    return false;
  for (auto page = first; page < first + count; ++page)
    was_protected[page] = true;
  // A guest write can race the preliminary comparison until every alias is read-only.
  if (armed == used && std::memcmp(source + offset, shadow + offset, bytes) == 0)
    return true;

  while (armed)
  {
    auto* address = static_cast<std::uint8_t*>(aliases[--armed]);
    if (!protect(address, bytes, PAGE_READWRITE, &previous))
    {
      // Never return a writable verdict while an alias is still read-only.
      for (std::uint32_t i = 0; i < bytes; i += page_size)
      {
        if (protect(address + i, page_size, PAGE_READWRITE, &previous))
          continue;
        MEMORY_BASIC_INFORMATION info{};
        if (VirtualQuery(address + i, &info, sizeof(info)) == sizeof(info) &&
            info.State == MEM_COMMIT && info.Type == MEM_MAPPED && info.Protect == PAGE_READWRITE)
          continue;
        if (!protect(address + i, page_size, PAGE_READWRITE, &previous))
          std::terminate();
      }
    }
  }
  return false;
}
}  // namespace twin_snakes
