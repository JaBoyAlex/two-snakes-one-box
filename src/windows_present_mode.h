#pragma once

#include <dxgi1_5.h>
#include <condition_variable>
#include <cstring>
#include <mutex>
#include <optional>
#include <thread>

namespace twin_snakes
{
struct WindowsPresentMode
{
  UINT swap_chain_flags = 0;
  UINT sync_interval = 1;
  UINT present_flags = 0;
  UINT fixed_sync_interval = 1;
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

inline bool PreviewSupportsTearing(IDXGIFactory2* factory)
{
  IDXGIFactory5* features = nullptr;
  if (!factory || FAILED(factory->QueryInterface(IID_PPV_ARGS(&features))))
    return false;
  BOOL supported = FALSE;
  const HRESULT status = features->CheckFeatureSupport(DXGI_FEATURE_PRESENT_ALLOW_TEARING,
                                                       &supported, sizeof(supported));
  features->Release();
  return SUCCEEDED(status) && supported;
}

constexpr bool PreviewModeRejected(HRESULT status)
{
  return status == DXGI_ERROR_INVALID_CALL || status == DXGI_ERROR_UNSUPPORTED;
}

// A driver can advertise tearing but reject the specific window or chain.
// Retry once without VRR, preserving latency flags and optional draw policy.
// Never retry a busy GPU, occlusion or device loss as a mode change.
template <typename Create>
HRESULT CreatePreviewChain(WindowsPresentMode& mode, DXGI_SWAP_CHAIN_DESC1 desc, Create create)
{
  desc.Flags |= mode.swap_chain_flags;
  HRESULT status = create(desc);
  // Preserve the previous two-buffer path before giving up variable refresh.
  if (desc.BufferCount == 3 && (PreviewModeRejected(status) || status == E_OUTOFMEMORY))
  {
    desc.BufferCount = 2;
    status = create(desc);
  }
  if (!PreviewModeRejected(status) || !(mode.swap_chain_flags & DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING))
    return status;
  mode = {};
  desc.Flags &= ~DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
  return create(desc);
}

template <typename SwapChain>
HRESULT PresentPreviewFrame(SwapChain& chain, WindowsPresentMode& mode, unsigned lane)
{
  const HRESULT status = chain.Present(mode.sync_interval, PreviewPresentFlags(mode, lane));
  if (!PreviewModeRejected(status) || !(mode.present_flags & DXGI_PRESENT_ALLOW_TEARING))
    return status;
  mode = {};
  return chain.Present(mode.sync_interval, PreviewPresentFlags(mode, lane));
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

// Keep slow display-driver queries off the presentation thread. The worker
// owns only a copied device name and plain driver data, never a window,
// swap chain or graphics context. One request at a time, no backlog.
template <typename Result>
class PreviewDisplayProbe
{
public:
  using Query = Result (*)(const char*) noexcept;
  struct Sample
  {
    MONITORINFOEXA monitor{};
    Result result{};

    bool Matches(const MONITORINFOEXA& current) const
    {
      // Windows can keep the same GDI name across a resolution or layout
      // change. Discard an in-flight result from the previous display mode.
      return current.szDevice[0] && std::strcmp(monitor.szDevice, current.szDevice) == 0 &&
             EqualRect(&monitor.rcMonitor, &current.rcMonitor) &&
             monitor.dwFlags == current.dwFlags;
    }
  };

  explicit PreviewDisplayProbe(Query query) : m_query(query), m_thread([this] { Run(); }) {}

  ~PreviewDisplayProbe()
  {
    {
      std::lock_guard lock(m_mutex);
      m_stop = true;
    }
    m_ready.notify_one();
    m_thread.join();
  }

  bool Request(const MONITORINFOEXA& monitor)
  {
    std::unique_lock lock(m_mutex, std::try_to_lock);
    if (!lock || !m_query || m_pending || m_sample || !monitor.szDevice[0])
      return false;
    m_pending = monitor;
    m_ready.notify_one();
    return true;
  }

  std::optional<Sample> Poll()
  {
    std::unique_lock lock(m_mutex, std::try_to_lock);
    if (!lock || !m_sample)
      return std::nullopt;
    const auto result = m_sample;
    m_sample.reset();
    return result;
  }

private:
  void Run()
  {
    std::unique_lock lock(m_mutex);
    for (;;)
    {
      m_ready.wait(lock, [this] { return m_stop || m_pending.has_value(); });
      if (m_stop)
        return;
      const auto monitor = *m_pending;
      lock.unlock();
      const auto result = m_query(monitor.szDevice);
      lock.lock();
      m_sample = Sample{monitor, result};
      m_pending.reset();
    }
  }

  const Query m_query;
  std::mutex m_mutex;
  std::condition_variable m_ready;
  bool m_stop = false;
  std::optional<MONITORINFOEXA> m_pending;
  std::optional<Sample> m_sample;
  std::thread m_thread;
};

// A flip-model chain must opt in at creation, before a visible surface exists.
// On a fixed-rate output, use the saved interval without allowing tearing.
constexpr WindowsPresentMode RefreshPreviewPresentMode(WindowsPresentMode chain,
                                                       bool output_supports_variable_refresh,
                                                       bool driver_allows_variable_refresh,
                                                       bool dxgi_only_test = false)
{
  const bool variable = (chain.swap_chain_flags & DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING) &&
                        (dxgi_only_test ||
                         (output_supports_variable_refresh && driver_allows_variable_refresh));
  chain.sync_interval = variable ? 0 : chain.fixed_sync_interval;
  chain.present_flags = variable ? DXGI_PRESENT_ALLOW_TEARING : 0;
  return chain;
}

constexpr WindowsPresentMode PreviewPresentMode(bool variable_refresh_requested,
                                                bool tearing_supported,
                                                bool output_supports_variable_refresh,
                                                bool driver_allows_variable_refresh,
                                                bool dxgi_only_test = false,
                                                bool fixed_vsync = true)
{
  WindowsPresentMode chain{};
  chain.fixed_sync_interval = fixed_vsync ? 1 : 0;
  // The initial monitor may be fixed-rate or unavailable until first present.
  // Reserve the chain capability independently of the per-output permission.
  if (variable_refresh_requested && tearing_supported)
    chain.swap_chain_flags = DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING;
  return RefreshPreviewPresentMode(chain, output_supports_variable_refresh,
                                   driver_allows_variable_refresh, dxgi_only_test);
}
}  // namespace twin_snakes
