#pragma once

#include <cstdint>
#include <cwchar>
#include <vector>
#include <windows.h>

namespace twin_snakes
{
constexpr std::uint64_t RefreshMillihertz(DISPLAYCONFIG_RATIONAL refresh)
{
  if (!refresh.Denominator)
    return 0;
  return (std::uint64_t{refresh.Numerator} * 1000 + refresh.Denominator / 2) /
         refresh.Denominator;
}

// When a synchronized window moves to a slower display, the producer still
// schedules poses for the original grid. Count the new display's refreshes
// between guest frames. One slot is always reserved for the original image.
constexpr std::uint64_t FixedDisplaySlots(std::uint64_t planned,
                                          std::uint64_t target_millihertz,
                                          std::uint64_t display_millihertz,
                                          std::uint64_t previous_ticks,
                                          std::uint64_t ticks)
{
  if (!display_millihertz || display_millihertz >= target_millihertz || planned <= 1)
    return planned;
  if (ticks <= previous_ticks)
    return 1;
  // Split before multiplying so a long-running session cannot wrap the grid.
  constexpr std::uint64_t units = 486'000'000'000ull;
  const auto slot = [=](std::uint64_t t) {
    return (t / units) * display_millihertz + (t % units) * display_millihertz / units;
  };
  const auto available = slot(ticks) - slot(previous_ticks);
  return available == 0 ? 1 : available < planned ? available : planned;
}

// Lane zero is always the original. When one additional image fits, the
// compositor keeps the later of the two workers, or the sole worker.
constexpr std::uint8_t FixedDisplayExclusions(std::uint64_t target, std::uint64_t display,
                                               std::uint64_t previous, std::uint64_t tick,
                                               bool single_pose)
{
  if (!display || display >= target || !previous || tick <= previous)
    return 0;
  const auto slots = FixedDisplaySlots(3, target, display, previous, tick);
  if (slots == 1)
    return (1u << 1) | (1u << 2);
  return slots == 2 && !single_pose ? (1u << 1) : 0;
}

// This is the configured desktop mode. A variable-refresh display can use other intervals.
inline DISPLAYCONFIG_RATIONAL ConfiguredMonitorRefresh(const wchar_t* gdi_device_name)
{
  if (!gdi_device_name || !*gdi_device_name)
    return {};

  constexpr UINT32 flags = QDC_ONLY_ACTIVE_PATHS;
  for (int attempt = 0; attempt < 3; ++attempt)
  {
    UINT32 path_count = 0;
    UINT32 mode_count = 0;
    if (GetDisplayConfigBufferSizes(flags, &path_count, &mode_count) != ERROR_SUCCESS ||
        !path_count || !mode_count)
      break;

    std::vector<DISPLAYCONFIG_PATH_INFO> paths(path_count);
    std::vector<DISPLAYCONFIG_MODE_INFO> modes(mode_count);
    const LONG result = QueryDisplayConfig(flags, &path_count, paths.data(), &mode_count,
                                           modes.data(), nullptr);
    if (result == ERROR_INSUFFICIENT_BUFFER)
      continue;
    if (result != ERROR_SUCCESS)
      break;

    DISPLAYCONFIG_RATIONAL rate{};
    for (UINT32 i = 0; i < path_count; ++i)
    {
      const auto& path = paths[i];
      DISPLAYCONFIG_SOURCE_DEVICE_NAME source{};
      source.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_SOURCE_NAME;
      source.header.size = sizeof(source);
      source.header.adapterId = path.sourceInfo.adapterId;
      source.header.id = path.sourceInfo.id;
      if (DisplayConfigGetDeviceInfo(&source.header) != ERROR_SUCCESS ||
          std::wcscmp(source.viewGdiDeviceName, gdi_device_name) != 0)
        continue;

      const auto target_rate = path.targetInfo.refreshRate;
      if (!target_rate.Numerator || !target_rate.Denominator)
        continue;
      // A cloned desktop may have several targets. Use its desktop rate if they disagree.
      if (rate.Numerator && std::uint64_t{rate.Numerator} * target_rate.Denominator !=
                                std::uint64_t{target_rate.Numerator} * rate.Denominator)
      {
        rate = {};
        break;
      }
      rate = target_rate;
    }
    if (rate.Numerator)
      return rate;
    break;
  }

  DEVMODEW desktop{};
  desktop.dmSize = sizeof(desktop);
  if (EnumDisplaySettingsW(gdi_device_name, ENUM_CURRENT_SETTINGS, &desktop) &&
      desktop.dmDisplayFrequency > 1)
    return {desktop.dmDisplayFrequency, 1};
  return {};
}
}  // namespace twin_snakes
