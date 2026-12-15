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
// DXGI tearing support is separate from variable refresh on the selected output.
constexpr WindowsPresentMode PreviewPresentMode(bool variable_refresh_requested,
                                                 bool tearing_supported,
                                                 bool output_supports_variable_refresh)
{
  if (variable_refresh_requested && tearing_supported && output_supports_variable_refresh)
    return {DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING, 0, DXGI_PRESENT_ALLOW_TEARING};
  return {};
}
}  // namespace twin_snakes
