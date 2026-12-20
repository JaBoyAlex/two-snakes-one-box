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

// The preview uses a flip-model HWND swap chain in windowed or borderless mode.
// A capable monitor can still have variable refresh disabled by the driver.
// Use the driver's request or enable state here, not the current surface's
// activity bit, which may only turn on after the first eligible present.
constexpr WindowsPresentMode PreviewPresentMode(bool variable_refresh_requested,
                                                 bool tearing_supported,
                                                 bool output_supports_variable_refresh,
                                                 bool driver_allows_variable_refresh)
{
  if (variable_refresh_requested && tearing_supported && output_supports_variable_refresh &&
      driver_allows_variable_refresh)
    return {DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING, 0, DXGI_PRESENT_ALLOW_TEARING};
  return {};
}
}  // namespace twin_snakes
