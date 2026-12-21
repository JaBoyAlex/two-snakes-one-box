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
  if (variable_refresh_requested && tearing_supported && output_supports_variable_refresh)
    chain.swap_chain_flags = DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
  return RefreshPreviewPresentMode(chain, output_supports_variable_refresh,
                                   driver_allows_variable_refresh);
}
}  // namespace twin_snakes
