#pragma once

#include <dxgi1_5.h>

namespace twin_snakes
{
struct WindowsPresentMode
{
  UINT swap_chain_flags = 0;
  UINT sync_interval = 1;
  UINT present_flags = 0;
};

// Optional draws can be retired when the queue is full. Originals must
// still wait for acceptance, including after a synchronized fallback.
constexpr UINT PreviewPresentFlags(WindowsPresentMode mode, unsigned lane)
{
  return mode.present_flags | (lane == 1 || lane == 2 ? DXGI_PRESENT_DO_NOT_WAIT : 0u);
}

constexpr bool BusyPreviewPose(HRESULT result, unsigned lane, UINT flags)
{
  return result == DXGI_ERROR_WAS_STILL_DRAWING && (lane == 1 || lane == 2) &&
         (flags & DXGI_PRESENT_DO_NOT_WAIT);
}

// Resolve the window on every driver probe. A move or display reconnect can
// change both the monitor and its driver ID during the lifetime of the chain.
inline MONITORINFOEXA PreviewMonitor(HWND window)
{
  MONITORINFOEXA info{};
  if (!window)
    return {};
  const HMONITOR monitor = MonitorFromWindow(window, MONITOR_DEFAULTTONULL);
  info.cbSize = sizeof(info);
  if (!monitor || !GetMonitorInfoA(monitor, &info) || !info.szDevice[0])
    return {};
  return info;
}

// A flip-model chain must opt in at creation, before a visible surface
// exists. Keep synchronized presents until the driver permits VRR.
constexpr WindowsPresentMode RefreshPreviewPresentMode(WindowsPresentMode chain,
                                                       bool output_supports_variable_refresh,
                                                       bool driver_allows_variable_refresh)
{
  if ((chain.swap_chain_flags & DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING) &&
      output_supports_variable_refresh && driver_allows_variable_refresh)
    return {chain.swap_chain_flags, 0, DXGI_PRESENT_ALLOW_TEARING};
  return {chain.swap_chain_flags, 1, 0};
}

constexpr WindowsPresentMode PreviewPresentMode(bool variable_refresh_requested,
                                                bool tearing_supported,
                                                bool output_supports_variable_refresh,
                                                bool driver_allows_variable_refresh)
{
  WindowsPresentMode chain{};
  // The initial monitor may be fixed-rate or unavailable until first present.
  // Reserve the chain capability independently of the per-output permission.
  if (variable_refresh_requested && tearing_supported)
    chain.swap_chain_flags = DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
  return RefreshPreviewPresentMode(chain, output_supports_variable_refresh,
                                   driver_allows_variable_refresh);
}
}  // namespace twin_snakes
