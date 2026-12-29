#include "windows_present_mode.h"
#include "preview_frame_rate.h"
#include "windows_monitor_refresh.h"
#define TSOB_TRIAL_FRAME_COUNT 6400
#include "TrialCaptureLimits.h"
static_assert(TrialCaptureLimits::FrameCount == 6400);
#include "PlaytestInput.h"
#include "preview_controller.h"
#include <dwmapi.h>
#define XXH_INLINE_ALL
#include "xxhash.h"

#include "TrialDisplayBus.h"
#include "TrialFrameTiming.h"
#include "TrialFrameHistory.h"
#include "pose_frame_schedule.h"
#include "TrialPoseGap.h"
#include "windows_deadline_timer.h"
#include "preview_producer_exit.h"
#include "ScheduledGpuPoses.h"
#include "PoseReaderExit.h"
#include "TrialPoseStream.h"
#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <new>
#include <string>
#include <string_view>
#include <thread>
#include <vector>
#include <avrt.h>
#include <d3d11_1.h>
#include <d3dcompiler.h>
#include <dxgi1_3.h>
#include <wrl/client.h>

using Microsoft::WRL::ComPtr;
using Clock = std::chrono::steady_clock;

template <class... Values> void FrameTrace(const char* format, Values... args)
{
  if (TrialCaptureLimits::TraceFrames())
    std::printf(format, args...);
}

static bool ValidDisplayAspect(float aspect)
{
  return std::isfinite(aspect) && aspect >= 0.25f && aspect <= 8.f;
}

class MultimediaScheduling final
{
public:
  explicit MultimediaScheduling(bool enabled)
  {
    DWORD task = 0;
    if (enabled)
    {
      m_registration = AvSetMmThreadCharacteristicsW(L"Games", &task);
      if (!m_registration)
        std::fprintf(stderr, "MMCSS Games registration failed: %lu\n", GetLastError());
    }
    std::printf("multimedia_scheduling,%u,%lu\n", m_registration != nullptr ? 1 : 0, task);
  }

  ~MultimediaScheduling()
  {
    if (m_registration)
      AvRevertMmThreadCharacteristics(m_registration);
  }

  MultimediaScheduling(const MultimediaScheduling&) = delete;
  MultimediaScheduling& operator=(const MultimediaScheduling&) = delete;

private:
  HANDLE m_registration{};
};

namespace
{
std::array<bool, 256> play_keys{};
HWND play_window{};

static bool manual_close_requested = false;
bool IsManualPlay()
{
  static const bool manual = std::getenv("TSOB_MANUAL_INPUT_BUS") != nullptr;
  return manual;
}

std::uint8_t StickAxis(SHORT value)
{
  constexpr int deadzone = 6000;
  const int axis = value;
  if (std::abs(axis) <= deadzone)
    return 128;
  const int scaled = axis < 0 ? (axis + deadzone) * 100 / (32768 - deadzone)
                              : (axis - deadzone) * 100 / (32767 - deadzone);
  return static_cast<std::uint8_t>(128 + scaled);
}

static twin_snakes::PreviewController controller;

PreviewPortSwitch& ControllerPort()
{
  static PreviewPortSwitch port;
  return port;
}

void UpdatePlaytestInput()
{
  static PlaytestInput connection;
  static const bool injected_input = std::getenv("TSOB_CHECKPOINT_VALIDATION") != nullptr;
  if (injected_input)
    return;
  PlaytestInput::State output;
  if (GetForegroundWindow() == play_window)
  {
    using GetState = DWORD(WINAPI*)(DWORD, XINPUT_STATE*);
    static const auto module =
        LoadLibraryExW(L"xinput1_4.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    static const auto get_state =
        module ? reinterpret_cast<GetState>(GetProcAddress(module, "XInputGetState")) : nullptr;
    if (get_state)
    {
      XINPUT_STATE state{};
      if (controller.Poll(GetTickCount64(), get_state, state))
      {
        const auto& pad = state.Gamepad;
        if (controller.PortChordPressed(pad.wButtons))
          ControllerPort().Request();
        output.x = StickAxis(pad.sThumbLX);
        output.y = StickAxis(pad.sThumbLY);
        output.cx = StickAxis(pad.sThumbRX);
        output.cy = StickAxis(pad.sThumbRY);
        output.left = pad.bLeftTrigger;
        output.right = pad.bRightTrigger;
        constexpr std::pair<WORD, PlaytestInput::Button> mapping[] = {
            {XINPUT_GAMEPAD_A, PlaytestInput::A},
            {XINPUT_GAMEPAD_B, PlaytestInput::B},
            {XINPUT_GAMEPAD_X, PlaytestInput::X},
            {XINPUT_GAMEPAD_Y, PlaytestInput::Y},
            {XINPUT_GAMEPAD_START, PlaytestInput::Start},
            {XINPUT_GAMEPAD_RIGHT_SHOULDER, PlaytestInput::Z},
            {XINPUT_GAMEPAD_DPAD_LEFT, PlaytestInput::Left},
            {XINPUT_GAMEPAD_DPAD_RIGHT, PlaytestInput::Right},
            {XINPUT_GAMEPAD_DPAD_DOWN, PlaytestInput::Down},
            {XINPUT_GAMEPAD_DPAD_UP, PlaytestInput::Up}};
        for (const auto& [win, game] : mapping)
          if (pad.wButtons & win)
            output.buttons |= game;
      }
    }
    if (play_keys['A'] || play_keys['D'])
      output.x = static_cast<std::uint8_t>(128 + 92 * (int(play_keys['D']) - int(play_keys['A'])));
    if (play_keys['S'] || play_keys['W'])
      output.y = static_cast<std::uint8_t>(128 + 92 * (int(play_keys['W']) - int(play_keys['S'])));
    constexpr std::pair<unsigned, PlaytestInput::Button> keys[] = {
        {'J', PlaytestInput::A},        {'K', PlaytestInput::B},
        {'L', PlaytestInput::X},        {'I', PlaytestInput::Y},
        {'Q', PlaytestInput::Z},        {VK_RETURN, PlaytestInput::Start},
        {VK_LEFT, PlaytestInput::Left}, {VK_RIGHT, PlaytestInput::Right},
        {VK_DOWN, PlaytestInput::Down}, {VK_UP, PlaytestInput::Up}};
    for (const auto& [key, game] : keys)
      if (play_keys[key])
        output.buttons |= game;
    if (play_keys['U'])
      output.left = 255;
    if (play_keys['O'])
      output.right = 255;
    if (output.left > 224)
      output.buttons |= PlaytestInput::L;
    if (output.right > 224)
      output.buttons |= PlaytestInput::R;
  }
  connection.Store(output);
}
} // namespace

static LRESULT CALLBACK Dispatch(HWND window, UINT msg, WPARAM wp, LPARAM lp)
{
  if (IsManualPlay())
  {
    if (msg == WM_DEVICECHANGE || msg == WM_SETFOCUS)
      controller.Reset();
    if (msg == WM_KILLFOCUS)
      play_keys.fill(false);
    if ((msg == WM_KEYDOWN || msg == WM_KEYUP) && wp < play_keys.size())
    {
      if (msg == WM_KEYDOWN && wp == VK_ESCAPE)
        return Dispatch(window, WM_CLOSE, 0, 0);
      if (msg == WM_KEYDOWN && wp == VK_F2 && !(lp & (1LL << 30)) &&
          GetForegroundWindow() == window && !std::getenv("TSOB_CHECKPOINT_VALIDATION"))
        ControllerPort().Request();
      play_keys[wp] = msg == WM_KEYDOWN;
    }
  }
  if (msg == WM_CLOSE)
  {
    if (IsManualPlay())
    {
      manual_close_requested = true;
      std::puts("manual_window_closed");
      std::fflush(stdout);
    }
    PostQuitMessage(0);
    return 0;
  }
  return DefWindowProcW(window, msg, wp, lp);
}

static MONITORINFOEXW DisplayInfo(HMONITOR monitor)
{
  MONITORINFOEXW info{};
  info.cbSize = sizeof(info);
  return monitor && GetMonitorInfoW(monitor, &info) ? info : MONITORINFOEXW{};
}

static MONITORINFOEXW PrimaryDisplay()
{
  return DisplayInfo(MonitorFromPoint(POINT{}, MONITOR_DEFAULTTOPRIMARY));
}

static MONITORINFOEXW NamedDisplay(std::string_view name)
{
  struct Search
  {
    std::wstring device;
    MONITORINFOEXW match{};
  } search{L"\\\\.\\" + std::wstring(name.begin(), name.end())};
  EnumDisplayMonitors(
      nullptr, nullptr,
      [](HMONITOR monitor, HDC, LPRECT, LPARAM data) -> BOOL
      {
        auto& search = *reinterpret_cast<Search*>(data);
        const auto info = DisplayInfo(monitor);
        if (search.device != info.szDevice)
          return TRUE;
        search.match = info;
        return FALSE;
      },
      reinterpret_cast<LPARAM>(&search));
  return search.match;
}

template <typename T> static bool ParseArgument(std::string_view text, T& value)
{
  const auto end = text.data() + text.size();
  const auto result = std::from_chars(text.data(), end, value);
  return result.ec == std::errc{} && result.ptr == end;
}

static int ReportMonitorRefresh(int argc, char** argv)
{
  SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
  MONITORINFOEXW info{};
  if (argc == 3 && std::strcmp(argv[2], "last") != 0)
  {
    if (std::strcmp(argv[2], "primary") != 0)
      info = NamedDisplay(argv[2]);
  }
  else if (argc == 5 && std::strcmp(argv[2], "last") == 0)
  {
    POINT saved{};
    if (!ParseArgument(argv[3], saved.x) || !ParseArgument(argv[4], saved.y))
      return 2;
    if (saved.x != -1 || saved.y != -1)
      info = DisplayInfo(MonitorFromPoint(saved, MONITOR_DEFAULTTONULL));
  }
  else if (argc != 2)
  {
    return 2;
  }
  if (!info.cbSize)
    info = PrimaryDisplay();
  const auto rate = twin_snakes::ConfiguredMonitorRefresh(info.szDevice);
  const auto millihertz = twin_snakes::RefreshMillihertz(rate);
  if (!millihertz)
    return 2;
  std::printf("%u,%u,%llu", rate.Numerator, rate.Denominator,
              static_cast<unsigned long long>(millihertz));
  if (argc != 2)
    std::printf(",%ls", info.szDevice + 4);  // Skip the four-character GDI device prefix.
  std::putchar('\n');
  return 0;
}

#include "nvapi.h"

class VrrObservation
{
public:
  static NvAPI_Status DisplayInfo(NV_GET_VRR_INFO& info, HWND window)
  {
    static const auto init = NvAPI_Initialize();
    if (init != NVAPI_OK)
      return init;
    NvU32 id = 0;
    const auto output = twin_snakes::PreviewMonitor(window);
    if (window && !output.szDevice[0])
      return NVAPI_INVALID_ARGUMENT;
    const auto result = window ? NvAPI_DISP_GetDisplayIdByDisplayName(output.szDevice, &id)
                               : NvAPI_DISP_GetGDIPrimaryDisplayId(&id);
    if (result != NVAPI_OK)
      return result;
    std::printf("vrr_output,name=%s,id=%u\n", output.szDevice, id);
    info.version = NV_GET_VRR_INFO_VER;
    return NvAPI_Disp_GetVRRInfo(id, &info);
  }

  struct Result
  {
    NvAPI_Status status{};
    NvU32 id{};
    uint64_t refresh_millihertz{};
    NV_GET_VRR_INFO info{};
  };
  static Result Read(const char* device) noexcept
  {
    Result result{};
    // Query Windows independently of driver VRR support, off the render thread.
    wchar_t name[CCHDEVICENAME]{};
    try
    {
      if (MultiByteToWideChar(CP_ACP, 0, device, -1, name, CCHDEVICENAME))
        result.refresh_millihertz =
            twin_snakes::RefreshMillihertz(twin_snakes::ConfiguredMonitorRefresh(name));
    }
    catch (const std::bad_alloc&)
    {
      // Retain the last usable rate if the display configuration cannot be allocated.
    }
    if (!std::getenv("TSOB_TEST_ENABLE_VARIABLE_REFRESH"))
      return result;
    result.info.version = NV_GET_VRR_INFO_VER;
    result.status = NvAPI_DISP_GetDisplayIdByDisplayName(device, &result.id);
    if (result.status == NVAPI_OK)
      result.status = NvAPI_Disp_GetVRRInfo(result.id, &result.info);
    return result;
  }
  void Sample(ID3D11Device* device = nullptr, IDXGISwapChain1* swap = nullptr,
              twin_snakes::WindowsPresentMode* mode = nullptr, HWND window = nullptr,
              const Result* sample = nullptr)
  {
    NV_GET_VRR_INFO info{};
    if (sample)
      info = sample->info;
    const auto status = sample ? sample->status : DisplayInfo(info, window);
    // Sample the actual game window alongside the surface query. The display
    // can be in VRR mode while this swap chain is in the background.
    const bool shown = window && IsWindowVisible(window) && !IsIconic(window);
    std::printf("vrr_driver,status=%d,possible=%u,requested=%u,enabled=%u,in_mode=%u,"
                "shown=%d,foreground=%d\n", status, info.bIsVRRPossible, info.bIsVRRRequested,
                info.bIsVRREnabled, info.bIsDisplayInVRRMode, shown,
                window && GetForegroundWindow() == window);
    if (mode && mode->swap_chain_flags)
    {
      // A stale probe temporarily uses the fixed-refresh policy.
      // Restore its startup policy once a fresh sample matches the window.
      const bool dxgi_only = std::getenv("TSOB_TEST_VRR_DXGI_ONLY") != nullptr;
      const auto updated = twin_snakes::RefreshPreviewPresentMode(
          *mode, status == NVAPI_OK && info.bIsVRRPossible,
          status == NVAPI_OK && (info.bIsVRRRequested || info.bIsVRREnabled), dxgi_only);
      if (updated.present_flags != mode->present_flags)
        std::printf("preview_present_mode,%s,driver_change=1\n",
                    updated.present_flags ? "tearing-permitted" : "fixed");
      *mode = updated;
    }
    if (status != NVAPI_OK || !device || !swap)
      return;
    Microsoft::WRL::ComPtr<ID3D11Texture2D> surface;
    if (FAILED(swap->GetBuffer(0, IID_PPV_ARGS(&surface))))
      return;
    NVDX_ObjectHandle resource{};
    auto active_status = NvAPI_D3D_GetObjectHandleForResource(device, surface.Get(), &resource);
    BOOL active = FALSE;
    if (active_status == NVAPI_OK)
      active_status = NvAPI_D3D_IsGSyncActive(device, resource, &active);
    std::printf("vrr_surface,status=%d,active=%d\n", active_status, active != FALSE);
  }
};

twin_snakes::WindowsPresentMode ChoosePreviewPresentMode(IDXGIFactory2* factory, bool requested,
                                                         HWND window)
{
  const BOOL tearing = requested && twin_snakes::PreviewSupportsTearing(factory);
  NV_GET_VRR_INFO info{};
  const auto status = requested ? VrrObservation::DisplayInfo(info, window) : NVAPI_NOT_SUPPORTED;
  const bool forced_fixed = std::getenv("TSOB_TEST_VRR_FORCE_FIXED") != nullptr;
  const bool dxgi_only = std::getenv("TSOB_TEST_VRR_DXGI_ONLY") != nullptr;
  const bool fixed_vsync = (requested || std::getenv("TSB_COMPOSE_VSYNC")) &&
                           !std::getenv("TSB_COMPOSE_FIXED_VSYNC_OFF");
  const auto mode = twin_snakes::PreviewPresentMode(
      requested, tearing && !forced_fixed, status == NVAPI_OK && info.bIsVRRPossible,
      status == NVAPI_OK && (info.bIsVRRRequested || info.bIsVRREnabled), dxgi_only, fixed_vsync);
  std::printf("fixed_refresh_sync_interval,%u\n", mode.fixed_sync_interval);
  std::printf("initial_driver_vrr,requested=%u,enabled=%u\n", info.bIsVRRRequested,
              info.bIsVRREnabled);
  std::printf("preview_present_mode,%s,requested=%d,dxgi_tearing=%d,driver_status=%d,monitor_vrr=%u"
              ",forced_fixed=%d,dxgi_only=%d\n",
              mode.present_flags ? "tearing-permitted" : "fixed", requested, tearing != FALSE,
              status, info.bIsVRRPossible, forced_fixed, dxgi_only);
  return mode;
}

class WindowOutput
{
public:
  ~WindowOutput()
  {
    if (m_window)
      ShowWindow(m_window, SW_HIDE);
    if (m_frame_ready)
      CloseHandle(m_frame_ready);
  }

  bool Init(bool offscreen)
  {
    m_offscreen = offscreen;
    const auto requested = D3D_FEATURE_LEVEL_10_0;
    D3D_FEATURE_LEVEL actual{};
    const bool software_test = offscreen && std::getenv("TSOB_TEST_WARP_COMPOSITOR");
    const auto driver = software_test ? D3D_DRIVER_TYPE_WARP : D3D_DRIVER_TYPE_HARDWARE;
    if (FAILED(D3D11CreateDevice(nullptr, driver, nullptr, 0, &requested, 1, D3D11_SDK_VERSION,
                                 &m_device, &actual, &m_context)))
      return false;
    if (software_test)
      std::puts("compositor_driver,warp");
    std::printf("compositor_feature_level,%x\n", static_cast<unsigned>(actual));
    if (!(offscreen ? InitOffscreenTarget() : InitWindowTarget()) || !InitShaders())
      return false;
    if (offscreen)
    {
      m_context->Begin(m_draws.Get());
      if (std::getenv("TSOB_MEASURE_GPU_DRAWS") && !InitGpuTiming())
        return false;
    }
    return true;
  }

  ID3D11Device* Device() const { return m_device.Get(); }

  bool Finish()
  {
    if (!m_draws)
      return true;
    if (m_frequency_query)
      m_context->End(m_frequency_query.Get());
    m_context->End(m_draws.Get());
    m_context->Flush();
    D3D11_QUERY_DATA_PIPELINE_STATISTICS stats{};
    const auto deadline = Clock::now() + std::chrono::seconds(2);
    HRESULT status{};
    do
    {
      status = m_context->GetData(m_draws.Get(), &stats, sizeof(stats), 0);
      if (status != S_FALSE)
        break;
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    } while (Clock::now() < deadline);
    if (status != S_OK)
      return false;
    std::printf("gpu_pipeline,%llu,%llu\n", stats.VSInvocations, stats.PSInvocations);
    return !m_frequency_query || ReportGpuTiming();
  }

  bool InitOffscreenTarget()
  {
    const bool large_target = std::getenv("TSOB_COMPOSE_1440P") != nullptr;
    m_width = large_target ? 2560 : PoseGpu::Width;
    m_height = large_target ? 1440 : PoseGpu::Height;
    std::printf("compositor_target,%u,%u\n", m_width, m_height);
    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = m_width;
    desc.Height = m_height;
    desc.MipLevels = desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BindFlags = D3D11_BIND_RENDER_TARGET;
    const D3D11_QUERY_DESC query{D3D11_QUERY_PIPELINE_STATISTICS, 0};
    return SUCCEEDED(m_device->CreateTexture2D(&desc, nullptr, m_target.GetAddressOf())) &&
           SUCCEEDED(
               m_device->CreateRenderTargetView(m_target.Get(), nullptr, m_back.GetAddressOf())) &&
           SUCCEEDED(m_device->CreateQuery(&query, m_draws.GetAddressOf()));
  }

  bool InitWindowTarget()
  {
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    const char* target = std::getenv("TSB_COMPOSE_DISPLAY");
    const auto monitor = target ? NamedDisplay(target) : PrimaryDisplay();
    const RECT display = monitor.rcMonitor;
    if (display.left == display.right)
      return false;
    m_monitor = display;
    m_display_millihertz =
        twin_snakes::RefreshMillihertz(twin_snakes::ConfiguredMonitorRefresh(monitor.szDevice));
    if (const char* expected = std::getenv("TSB_COMPOSE_REFRESH"))
    {
      std::uint64_t refresh{};
      if (!ParseArgument(expected, refresh) || refresh != m_display_millihertz)
      {
        std::fputs("Selected display refresh changed before compositor startup\n", stderr);
        return false;
      }
    }
    std::printf("compositor_output,%ls,%llu\n", monitor.szDevice,
                static_cast<unsigned long long>(m_display_millihertz));
    WNDCLASSW cls{};
    cls.lpfnWndProc = Dispatch;
    cls.hInstance = GetModuleHandleW(nullptr);
    cls.lpszClassName = L"TSBCompositeTrialWindow";
    if (!RegisterClassW(&cls))
      return false;
    const bool fullscreen = std::getenv("TSB_COMPOSE_MONITOR_SIZE") != nullptr;
    const DWORD style = fullscreen ? WS_POPUP : WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU;
    LONG width = fullscreen ? display.right - display.left : 256;
    LONG height = fullscreen ? display.bottom - display.top : 224;
    LONG x = display.left;
    LONG y = display.top;
    if (!fullscreen && IsManualPlay())
    {
      const RECT area = monitor.rcWork;
      const LONG available_width = area.right - area.left;
      const LONG available_height = area.bottom - area.top;
      width = std::min({800L, available_width, available_height * 800 / 624});
      height = width * 624 / 800;
      if (width <= 0 || height <= 0)
        return false;
      x = area.left + (available_width - width) / 2;
      y = area.top + (available_height - height) / 2;
    }
    else if (!fullscreen)
    {
      const char* left = std::getenv("TSOB_TEST_WINDOW_X");
      const char* top = std::getenv("TSOB_TEST_WINDOW_Y");
      if (!left || !top)
        return false;
      const auto parsed_x = std::from_chars(left, left + std::strlen(left), x);
      const auto parsed_y = std::from_chars(top, top + std::strlen(top), y);
      if (parsed_x.ec != std::errc() || parsed_y.ec != std::errc() || *parsed_x.ptr ||
          *parsed_y.ptr || x < display.left || x > display.right - width || y < display.top ||
          y > display.bottom - height)
        return false;
    }
    std::printf("compositor_window,%ld,%ld,%ld,%ld\n", x, y, width, height);
    const DWORD extended_style = IsManualPlay() ? 0 : WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW;
    m_window =
        CreateWindowExW(extended_style, cls.lpszClassName,
                        IsManualPlay() ? L"Twin Snakes Recomp"
                                       : L"Twin Snakes timing check",
                        style, x, y, width, height, nullptr, nullptr, cls.hInstance, nullptr);
    if (!m_window)
      return false;
    if (IsManualPlay())
      play_window = m_window;
    ComPtr<IDXGIDevice> interop;
    ComPtr<IDXGIAdapter> adapter;
    ComPtr<IDXGIFactory2> factory;
    if (FAILED(m_device.As(&interop)) || FAILED(interop->GetAdapter(&adapter)) ||
        FAILED(adapter->GetParent(IID_PPV_ARGS(&factory))))
      return false;
    RECT client{};
    GetClientRect(m_window, &client);
    m_width = client.right;
    m_height = client.bottom;
    if (fullscreen &&
        (m_width != static_cast<UINT>(width) || m_height != static_cast<UINT>(height)))
      return false;
    std::printf("compositor_client,%u,%u,%d\n", m_width, m_height, fullscreen);
    if (fullscreen && std::getenv("TSOB_QA_HALF_PRESENT_TARGET") && m_width >= 2 && m_height >= 2 &&
        m_width % 2 == 0 && m_height % 2 == 0)
    {
      m_width /= 2;
      m_height /= 2;
    }
    std::printf("compositor_swap_target,%u,%u\n", m_width, m_height);
    DXGI_SWAP_CHAIN_DESC1 desc{};
    desc.Scaling = DXGI_SCALING_STRETCH;
    desc.Width = m_width;
    desc.Height = m_height;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    // Leave a free back buffer for nonblocking poses between original frames.
    const bool high_rate_fullscreen = IsManualPlay() && fullscreen &&
                                      !std::getenv("TSB_TEST_FIFO_SINGLE_POSE");
    desc.BufferCount = high_rate_fullscreen || std::getenv("TSOB_QA_TRIPLE_BUFFER") ? 3 : 2;
    desc.SwapEffect = std::getenv("TSOB_TEST_FLIP_SEQUENTIAL") ? DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL
                                                               : DXGI_SWAP_EFFECT_FLIP_DISCARD;
    const bool preserve_source =
        std::getenv("TSOB_KEEP_ALL_ORIGINALS") && std::getenv("TSOB_SOURCE_TIMED_OUTPUT");
    const bool requested = std::getenv("TSOB_TEST_ENABLE_VARIABLE_REFRESH") != nullptr;
    m_present_mode = ChoosePreviewPresentMode(factory.Get(), requested, m_window);
    const bool use_frame_wait = !m_present_mode.present_flags &&
                                std::getenv("TSB_COMPOSE_SWAP_CHAIN_WAIT") &&
                                !m_fullscreen_request && !preserve_source;
    if (use_frame_wait)
      desc.Flags = DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT;
    HRESULT create_result = twin_snakes::CreatePreviewChain(
        m_present_mode, desc,
        [&](const DXGI_SWAP_CHAIN_DESC1& config)
        {
          std::printf("present_buffer_count,%u\n", config.BufferCount);
          std::printf("preview_chain_flags,%u\n", config.Flags);
          return factory->CreateSwapChainForHwnd(m_device.Get(), m_window, &config, nullptr,
                                                 nullptr, &m_swap);
        });
    if (FAILED(create_result))
      return false;

    m_swap.As(&m_media);
    if (use_frame_wait)
    {
      ComPtr<IDXGISwapChain2> paced;
      if (FAILED(m_swap.As(&paced)) || FAILED(paced->SetMaximumFrameLatency(1)))
        return false;
      m_frame_ready = paced->GetFrameLatencyWaitableObject();
      if (!m_frame_ready)
        return false;
    }
    factory->MakeWindowAssociation(m_window, DXGI_MWA_NO_ALT_ENTER);
    ComPtr<ID3D11Texture2D> back;
    if (FAILED(m_swap->GetBuffer(0, IID_PPV_ARGS(&back))) ||
        FAILED(m_device->CreateRenderTargetView(back.Get(), nullptr, &m_back)))
      return false;

    return true;
  }

  bool InitShaders()
  {
    static constexpr char shader[] = R"(
Texture2D<float4> video : register(t0);
cbuffer Viewport : register(b0) { uint2 origin; uint2 extent; }
uint2 SourcePixel(float2 position, uint2 size) {
  const uint2 pixel = uint2(position) - origin;
  return min(((2u * pixel + 1u) * size) / (2u * extent), size - 1u);
}
struct Vertex { float4 p : SV_Position; float2 uv : TEXCOORD0; };
Vertex vs(uint id : SV_VertexID) {
  Vertex result;
  result.uv = float2((id << 1) & 2, id & 2);
  result.p = float4(result.uv * float2(2,-2) + float2(-1,1),0,1);
  return result;
}
float4 ps_rgba(Vertex v) : SV_Target {
  uint w,h; video.GetDimensions(w,h);
  return video.Load(int3(SourcePixel(v.p.xy, uint2(w,h)), 0));
}
float4 ps_rgba_native(Vertex v) : SV_Target {
  return video.Load(int3(uint2(v.p.xy), 0));
}
float4 ps(Vertex v) : SV_Target {
  uint w,h; video.GetDimensions(w,h);
  const uint2 pixel = SourcePixel(v.p.xy, uint2(2u*w,h));
  const uint x = pixel.x;
  const float4 pair = video.Load(int3(x/2,pixel.y,0));
  const float lum = 1.1643836 * (((x & 1) ? pair.b : pair.r) - 0.0627451);
  const float u = pair.g - 0.5019608;
  const float vr = pair.a - 0.5019608;
  return float4(saturate(float3(lum + 1.596027*vr, lum - 0.391762*u - 0.812968*vr,
     lum + 2.017232*u)),1);
}
)";
    D3D11_BUFFER_DESC constants{};
    constants.ByteWidth = sizeof(m_viewport);
    constants.Usage = D3D11_USAGE_DEFAULT;
    constants.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    if (FAILED(m_device->CreateBuffer(&constants, nullptr, m_viewport_constants.GetAddressOf())))
      return false;
    ComPtr<ID3DBlob> vert, pixel, rgba, native_rgba;
    if (FAILED(D3DCompile(shader, sizeof(shader) - 1, nullptr, nullptr, nullptr, "vs", "vs_4_0", 0,
                          0, &vert, nullptr)) ||
        FAILED(D3DCompile(shader, sizeof(shader) - 1, nullptr, nullptr, nullptr, "ps", "ps_4_0", 0,
                          0, &pixel, nullptr)) ||
        FAILED(D3DCompile(shader, sizeof(shader) - 1, nullptr, nullptr, nullptr, "ps_rgba",
                          "ps_4_0", 0, 0, &rgba, nullptr)) ||
        FAILED(D3DCompile(shader, sizeof(shader) - 1, nullptr, nullptr, nullptr, "ps_rgba_native",
                          "ps_4_0", 0, 0, &native_rgba, nullptr)) ||
        FAILED(m_device->CreatePixelShader(native_rgba->GetBufferPointer(),
                                           native_rgba->GetBufferSize(), nullptr,
                                           &m_ps_rgba_native)) ||
        FAILED(m_device->CreatePixelShader(rgba->GetBufferPointer(), rgba->GetBufferSize(), nullptr,
                                           &m_ps_rgba)) ||
        FAILED(m_device->CreateVertexShader(vert->GetBufferPointer(), vert->GetBufferSize(),
                                            nullptr, &m_vs)) ||
        FAILED(m_device->CreatePixelShader(pixel->GetBufferPointer(), pixel->GetBufferSize(),
                                           nullptr, &m_ps)))
      return false;
    return true;
  }

  HRESULT Send(const TrialLongDisplayBus::Frame& frame, ScheduledGpuPoses::Selection pose,
               unsigned lane, unsigned sequence, float display_aspect)
  {
    if (!pose &&
        !TrialLongDisplayBus::ValidImage(frame.format, frame.width, frame.height, frame.stride))
      return E_FAIL;
    const bool rgba = pose || frame.format == TrialLongDisplayBus::PixelFormat::Rgba8;
    const auto width = pose ? PoseGpu::Width : frame.width;
    const auto height = pose ? PoseGpu::Height : frame.height;
    const auto begin = TrialLongDisplayBus::Microseconds();
    GpuSample* sample = nullptr;
    if (m_frequency_query && m_draw_count++ % 32 == 0 && m_sample_count < m_samples.size())
    {
      sample = &m_samples[m_sample_count++];
      sample->lane = lane;
      sample->sequence = sequence;
      m_context->End(sample->begin.Get());
    }
    if (!pose)
    {
      const auto tex_width = rgba ? width : width / 2;
      if (tex_width != m_tex_width || height != m_tex_height)
      {
        m_plane.Reset();
        m_view.Reset();
        D3D11_TEXTURE2D_DESC desc{};
        desc.Width = tex_width;
        desc.Height = height;
        desc.MipLevels = desc.ArraySize = 1;
        desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
        desc.SampleDesc.Count = 1;
        desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        if (FAILED(m_device->CreateTexture2D(&desc, nullptr, &m_plane)) ||
            FAILED(m_device->CreateShaderResourceView(m_plane.Get(), nullptr, &m_view)))
          return E_FAIL;
        m_tex_width = desc.Width;
        m_tex_height = desc.Height;
      }
      m_context->UpdateSubresource(m_plane.Get(), 0, nullptr, frame.Pixels(), frame.stride, 0);
    }
    const auto upload_end = TrialLongDisplayBus::Microseconds();
    ID3D11RenderTargetView* back = m_back.Get();
    m_context->OMSetRenderTargets(1, &back, nullptr);
    // Fractional heights just below an integer can lose the last row on feature level 10.
    const double aspect =
        ValidDisplayAspect(display_aspect) ? display_aspect : double(width) / height;
    const double fitted_lines = std::min(double(m_height), double(m_width) / aspect);
    const auto fitted_width = std::clamp<uint32_t>(std::lround(fitted_lines * aspect), 1, m_width);
    const auto fitted_height = std::clamp<uint32_t>(std::lround(fitted_lines), 1, m_height);
    const std::array<uint32_t, 4> layout{
        (m_width - fitted_width) / 2, (m_height - fitted_height) / 2, fitted_width, fitted_height};
    static const bool skip_full_clear = std::getenv("TSOB_TEST_SKIP_FULL_CLEAR") != nullptr;
    if (!skip_full_clear || fitted_width != m_width || fitted_height != m_height)
    {
      const float black[4]{0, 0, 0, 1};
      m_context->ClearRenderTargetView(back, black);
    }
    if (layout != m_viewport)
    {
      m_viewport = layout;
      const D3D11_VIEWPORT viewport{
          float(layout[0]), float(layout[1]), float(layout[2]), float(layout[3]), 0, 1};
      m_context->RSSetViewports(1, &viewport);
      m_context->UpdateSubresource(m_viewport_constants.Get(), 0, nullptr, m_viewport.data(), 0, 0);
      ID3D11Buffer* constants = m_viewport_constants.Get();
      m_context->PSSetConstantBuffers(0, 1, &constants);
      std::printf("compositor_viewport,%u,%u,%u,%u\n", layout[0], layout[1], layout[2], layout[3]);
    }
    m_context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    m_context->VSSetShader(m_vs.Get(), nullptr, 0);
    const auto setup_end = TrialLongDisplayBus::Microseconds();
    const bool native_pixels = rgba && width == fitted_width && height == fitted_height &&
                               layout[0] == 0 && layout[1] == 0;
    auto* shader = native_pixels ? m_ps_rgba_native.Get() : rgba ? m_ps_rgba.Get() : m_ps.Get();
    m_context->PSSetShader(shader, nullptr, 0);
    ID3D11ShaderResourceView* view = pose ? pose.texture->view.Get() : m_view.Get();
    m_context->PSSetShaderResources(0, 1, &view);
    m_context->Draw(3, 0);
    if (sample)
      m_context->End(sample->end.Get());
    view = nullptr;
    m_context->PSSetShaderResources(0, 1, &view);
    if (pose)
    {
      pose.texture->drawn = true;
      FrameTrace("gpu_draw,%u,%u,%llu,%llu\n", lane, sequence, pose.frame->producer_us,
                 TrialLongDisplayBus::Microseconds());
      if (m_offscreen && pose.frame->expected_digest &&
          !Audit(lane, sequence, pose.frame->expected_digest, pose.texture->image.Get()))
        return E_FAIL;
    }
    const auto draw_end = TrialLongDisplayBus::Microseconds();
    // An original goes straight to a blocking Present before its keyed mutex
    // is released. Keep explicit submission for optional and offscreen draws.
    const bool present_original = pose && lane == 0 && !m_offscreen;
    if ((pose && !present_original) ||
        (m_offscreen && !std::getenv("TSOB_TEST_DEFER_OFFSCREEN_ORIGINAL_FLUSH")))
      m_context->Flush();
    const auto flush_end = TrialLongDisplayBus::Microseconds();
    if (flush_end - begin >= 2000)
    {
      FrameTrace("send_stall,%u,%u,%llu,%llu,%llu,%llu,%llu\n", lane, sequence, begin, upload_end,
                 setup_end, draw_end, flush_end);
    }
    if (m_offscreen)
    {
      static const bool no_pixel_dump =
          std::getenv("TSOB_TEST_NO_COMPOSITOR_PIXEL_DUMP") != nullptr;
      const char* directory = no_pixel_dump ? nullptr : std::getenv("TSOB_TEST_ROUTE_IMAGES");
      const bool cutscene_audit =
          std::getenv("TSOB_TEST_PURSUIT_CUTSCENE") &&
          ((sequence >= 202 && sequence <= 209) || (sequence >= 281 && sequence <= 288) ||
           (sequence >= 386 && sequence <= 393) || (sequence >= 425 && sequence <= 432) ||
           (sequence >= 496 && sequence <= 503) || (sequence >= 548 && sequence <= 555) ||
           (sequence >= 606 && sequence <= 613) || (sequence >= 790 && sequence <= 797) ||
           (sequence >= 970 && sequence <= 977) || (sequence >= 1190 && sequence <= 1197) ||
           (sequence >= 1410 && sequence <= 1417));
      if (directory &&
          (cutscene_audit || (sequence >= 115 && sequence <= 121) || sequence == 400 ||
           sequence == 1400 || (sequence >= 1750 && sequence <= 1756) ||
           (sequence >= 1890 && sequence <= 1896) || (sequence >= 2140 && sequence <= 2146)))
      {
        const auto audit_begin = TrialLongDisplayBus::Microseconds();
        if (!ReadPixels(m_target.Get(), m_audit, m_rendered_pixels))
          return E_FAIL;
        const auto copied = TrialLongDisplayBus::Microseconds();
        char path[1024];
        const int size = std::snprintf(path, sizeof(path), "%s/%04u-%u-%ux%u.rgba", directory,
                                       sequence, lane, m_width, m_height);
        if (size <= 0 || static_cast<size_t>(size) >= sizeof(path))
          return E_FAIL;
        auto* output = std::fopen(path, "wb");
        if (!output)
          return E_FAIL;
        const size_t written = std::fwrite(m_rendered_pixels.data(), sizeof(uint32_t),
                                           m_rendered_pixels.size(), output);
        const int closed = std::fclose(output);
        if (written != m_rendered_pixels.size() || closed != 0)
          return E_FAIL;
        FrameTrace("raw_pixel_audit,%u,%u,%llu,%llu\n", lane, sequence,
                   static_cast<unsigned long long>(copied - audit_begin),
                   static_cast<unsigned long long>(TrialLongDisplayBus::Microseconds() - copied));
      }
      return S_OK;
    }
    if (std::getenv("TSB_COMPOSE_FRAME_MARKER"))
    {
      if (!m_context1 && FAILED(m_context.As(&m_context1)))
        return E_FAIL;
      const UINT draw_id = SubmissionId() + 1;
      const float red = static_cast<float>(draw_id & 255) / 255;
      const float green = static_cast<float>((draw_id >> 8) & 255) / 255;
      const float id_color[4]{red, green, 0.8f, 1};
      const float check_color[4]{1 - red, 1 - green, 0.2f, 1};
      const LONG x = static_cast<LONG>(m_width / 2);
      const LONG y = static_cast<LONG>(m_height / 2);
      const RECT id_area{x - 8, y - 4, x, y + 4};
      const RECT check_area{x, y - 4, x + 8, y + 4};
      m_context1->ClearView(back, id_color, &id_area, 1);
      m_context1->ClearView(back, check_color, &check_area, 1);
    }
    UpdateFullscreenBurst();
    if (!m_shown && CanShowWindow())
    {
      const HWND foreground = GetForegroundWindow();
      ShowWindow(m_window, IsManualPlay() ? SW_SHOW : SW_SHOWNOACTIVATE);
      if (!SetWindowPos(m_window, HWND_TOP, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER))
        return E_FAIL;
      RECT client{};
      if (!GetClientRect(m_window, &client))
        return E_FAIL;
      POINT marker{(client.right - client.left) / 2, (client.bottom - client.top) / 2};
      ClientToScreen(m_window, &marker);
      std::printf("marker_window,%lu,%ld,%ld,%d,%d\n", GetDpiForWindow(m_window), marker.x,
                  marker.y, WindowFromPoint(marker) == m_window,
                  GetForegroundWindow() == foreground);
      m_shown = true;
      PublishFullscreenBurst(false);
    }
    static const bool inject_pose_busy = std::getenv("TSOB_QA_INJECT_POSE_BUSY") != nullptr;
    const UINT flags = twin_snakes::PreviewPresentFlags({}, lane);
    const bool injected_busy = flags && inject_pose_busy && sequence % 43 == 0;
    const auto present_begin = TrialLongDisplayBus::Microseconds();
    const auto before = m_present_mode.present_flags;
    HRESULT status = injected_busy
                         ? DXGI_ERROR_WAS_STILL_DRAWING
                         : twin_snakes::PresentPreviewFrame(*m_swap.Get(), m_present_mode, lane);
    if (before && !m_present_mode.present_flags)
      std::printf("preview_present_mode,fixed,present_rejected=1\n");
    const auto present_end = TrialLongDisplayBus::Microseconds();
    // Occlusion or a failed present may have left the draw queued.
    if (present_original && status != S_OK)
      m_context->Flush();
    FrameTrace("present_call,%u,%u,%llu,%llu,%08lx,%u,%u\n", lane, sequence, present_begin,
               present_end, static_cast<unsigned long>(status),
               flags | m_present_mode.present_flags, injected_busy);
    if (!m_fullscreen_burst_finished &&
        (m_present_mode.swap_chain_flags || m_present_mode.sync_interval))
    {
      if (auto sample = m_probe.Poll())
      {
        const auto output = twin_snakes::PreviewMonitor(m_window);
        if (sample->Matches(output) && present_end - m_last_probe < 500000)
        {
          std::printf("vrr_output,name=%s,id=%u\n", output.szDevice, sample->result.id);
          if (sample->result.refresh_millihertz &&
              sample->result.refresh_millihertz != m_display_millihertz)
          {
            m_display_millihertz = sample->result.refresh_millihertz;
            std::printf("display_refresh_millihertz,%llu\n", m_display_millihertz);
          }
          if (m_present_mode.swap_chain_flags)
            VrrObservation{}.Sample(m_device.Get(), m_swap.Get(), &m_present_mode, m_window,
                                    &sample->result);
        }
        else
          m_present_mode = twin_snakes::RefreshPreviewPresentMode(m_present_mode, false, false);
      }
      if (present_end - m_last_probe > 500000)
      {
        const auto output = twin_snakes::PreviewMonitor(m_window);
        if (m_probe.Request(output))
          m_last_probe = present_end;
        else
          m_present_mode = twin_snakes::RefreshPreviewPresentMode(m_present_mode, false, false);
      }
    }
    if (status == DXGI_STATUS_OCCLUDED)
      ++m_occluded;
    if (IsManualPlay())
      UpdateFrameRate(status == S_OK, lane == 0);
    return status;
  }

  void UpdateFrameRate(bool presented = false, bool original = false)
  {
    if (!m_show_fps)
    {
      const bool port_four = ControllerPort().Port() == 4;
      if (port_four != m_title_port_four)
      {
        m_title_port_four = port_four;
        SetWindowTextW(m_window, port_four ? L"Twin Snakes Recomp | Controller port 4"
                                          : L"Twin Snakes Recomp");
      }
      return;
    }
    const auto now = TrialLongDisplayBus::Microseconds();
    const auto sample = presented ? m_rate.Presented(now, original) : m_rate.Poll(now);
    if (!sample)
      return;
    const bool port_four = ControllerPort().Port() == 4;
    wchar_t title[128];
    std::swprintf(title, std::size(title), L"Twin Snakes | %u FPS | %u original + %u extra%ls",
                  sample->Total(), sample->originals, sample->supplemental,
                  port_four ? L" | Controller port 4" : L"");
    SetWindowTextW(m_window, title);
  }

  uint64_t FixedDisplayRate() const
  {
    return m_present_mode.sync_interval ? m_display_millihertz : 0;
  }

  bool FrameWaitEnabled() const { return m_frame_ready != nullptr; }

  DWORD WaitForFrameSlot(DWORD timeout) const
  {
    return WaitForSingleObject(m_frame_ready, timeout);
  }

  UINT SubmissionId() const
  {
    UINT id = 0;
    m_swap->GetLastPresentCount(&id);
    return id;
  }

  void ObserveDisplay()
  {
    UpdateFullscreenBurst();
    if (IsManualPlay() && play_window)
      UpdatePlaytestInput();
    if (!TrialCaptureLimits::TraceFrames())
      return;
    const auto now = TrialLongDisplayBus::Microseconds();
    if (now < m_next_observation)
      return;
    m_next_observation = now + 750;
    if (m_media)
    {
      DXGI_FRAME_STATISTICS_MEDIA media{};
      const auto status = m_media->GetFrameStatisticsMedia(&media);
      if (FAILED(status))
        ++m_media_errors;
      else if (media.PresentCount && media.PresentCount != m_last_media &&
               media.SyncQPCTime.QuadPart > 0)
      {
        m_last_media = media.PresentCount;
        std::printf("display_media,%u,%u,%u,%lld,%u\n", media.PresentCount,
                    media.PresentRefreshCount, media.SyncRefreshCount,
                    static_cast<long long>(media.SyncQPCTime.QuadPart),
                    static_cast<unsigned>(media.CompositionMode));
      }
    }
    DXGI_FRAME_STATISTICS stats{};
    const HRESULT result = m_swap->GetFrameStatistics(&stats);
    if (FAILED(result))
    {
      if (result == DXGI_ERROR_FRAME_STATISTICS_DISJOINT)
        ++m_disjoint;
      else
        ++m_other_errors;
      return;
    }
    if (!stats.PresentCount || stats.PresentCount == m_last_present ||
        stats.SyncQPCTime.QuadPart <= 0)
      return;
    m_last_present = stats.PresentCount;
    std::printf("display,%u,%u,%u,%lld,%llu\n", stats.PresentCount, stats.PresentRefreshCount,
                stats.SyncRefreshCount, static_cast<long long>(stats.SyncQPCTime.QuadPart),
                static_cast<unsigned long long>(now));
  }

  void ReportDisplayErrors() const
  {
    LARGE_INTEGER frequency{};
    QueryPerformanceFrequency(&frequency);
    std::printf("occluded_presents,%u\n", m_occluded);
    std::printf("display_media_summary,%u,%u,%u\n", m_media ? 1 : 0, m_media_errors, m_last_media);
    std::printf("display_summary,%u,%u,%lld\n", m_disjoint, m_other_errors,
                static_cast<long long>(frequency.QuadPart));
  }

private:
  bool CanShowWindow()
  {
    if (IsManualPlay())
      return !std::getenv("TSOB_PLAYTEST_HIDE_WINDOW");
    if (!m_fullscreen_burst_status)
      return false;
    if (!m_fullscreen_request ||
        GetFileAttributesA(m_fullscreen_request) == INVALID_FILE_ATTRIBUTES)
      return false;
    LASTINPUTINFO input{sizeof(input)};
    if (!GetLastInputInfo(&input) || GetTickCount() - input.dwTime <= 30'000)
      return false;
    m_fullscreen_burst_input = input.dwTime;
    m_fullscreen_burst_begin = TrialLongDisplayBus::Microseconds();
    return true;
  }

  void PublishFullscreenBurst(bool finished)
  {
    // A normal Play session has no diagnostic status file.
    if (!m_fullscreen_burst_status)
      return;
    if (auto* status = std::fopen(m_fullscreen_burst_status, "wb"))
    {
      std::fprintf(status, "%s %lu\n", finished ? "hidden" : "visible", m_fullscreen_burst_input);
      std::fclose(status);
    }
    std::printf("fullscreen_burst,%s,%llu\n", finished ? "hidden" : "visible",
                static_cast<unsigned long long>(TrialLongDisplayBus::Microseconds()));
    std::fflush(stdout);
  }

  void UpdateFullscreenBurst()
  {
    if (!m_fullscreen_burst_begin || m_fullscreen_burst_finished)
      return;
    LASTINPUTINFO input{sizeof(input)};
    if (GetLastInputInfo(&input) && input.dwTime == m_fullscreen_burst_input &&
        TrialLongDisplayBus::Microseconds() - m_fullscreen_burst_begin < 6'500'000)
      return;
    ShowWindow(m_window, SW_HIDE);
    m_fullscreen_burst_finished = true;
    PublishFullscreenBurst(true);
  }

  struct GpuSample
  {
    ComPtr<ID3D11Query> begin, end;
    unsigned lane{}, sequence{};
  };

  bool InitGpuTiming()
  {
    const D3D11_QUERY_DESC frequency{D3D11_QUERY_TIMESTAMP_DISJOINT, 0};
    if (FAILED(m_device->CreateQuery(&frequency, m_frequency_query.GetAddressOf())))
      return false;
    const D3D11_QUERY_DESC timestamp{D3D11_QUERY_TIMESTAMP, 0};
    for (auto& sample : m_samples)
    {
      if (FAILED(m_device->CreateQuery(&timestamp, sample.begin.GetAddressOf())) ||
          FAILED(m_device->CreateQuery(&timestamp, sample.end.GetAddressOf())))
        return false;
    }
    m_context->Begin(m_frequency_query.Get());
    return true;
  }

  bool ReportGpuTiming()
  {
    D3D11_QUERY_DATA_TIMESTAMP_DISJOINT info{};
    if (m_context->GetData(m_frequency_query.Get(), &info, sizeof(info), 0) != S_OK ||
        info.Disjoint || !info.Frequency)
      return false;
    for (size_t i = 0; i < m_sample_count; ++i)
    {
      const auto& sample = m_samples[i];
      uint64_t first{}, last{};
      if (m_context->GetData(sample.begin.Get(), &first, sizeof(first), 0) != S_OK ||
          m_context->GetData(sample.end.Get(), &last, sizeof(last), 0) != S_OK || last < first)
        return false;
      FrameTrace("gpu_draw_us,%u,%u,%.3f\n", sample.lane, sample.sequence,
                 double(last - first) * 1e6 / double(info.Frequency));
    }
    return true;
  }

  bool ReadPixels(ID3D11Texture2D* texture, ComPtr<ID3D11Texture2D>& staging,
                  std::vector<uint32_t>& output)
  {
    D3D11_TEXTURE2D_DESC desc{};
    texture->GetDesc(&desc);
    if (!staging)
    {
      desc.BindFlags = desc.MiscFlags = 0;
      desc.Usage = D3D11_USAGE_STAGING;
      desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
      if (FAILED(m_device->CreateTexture2D(&desc, nullptr, staging.GetAddressOf())))
        return false;
    }
    m_context->CopyResource(staging.Get(), texture);
    D3D11_MAPPED_SUBRESOURCE image{};
    if (FAILED(m_context->Map(staging.Get(), 0, D3D11_MAP_READ, 0, &image)))
      return false;
    output.resize(size_t(desc.Width) * desc.Height);
    const auto* bytes = static_cast<const unsigned char*>(image.pData);
    for (unsigned y = 0; y < desc.Height; ++y)
      std::memcpy(output.data() + size_t(y) * desc.Width, bytes + size_t(y) * image.RowPitch,
                  desc.Width * sizeof(uint32_t));
    m_context->Unmap(staging.Get(), 0);
    return true;
  }

  bool Audit(unsigned lane, unsigned sequence, uint64_t expected, ID3D11Texture2D* shared)
  {
    if (!ReadPixels(shared, m_source_audit, m_source_pixels) ||
        !ReadPixels(m_target.Get(), m_audit, m_rendered_pixels))
      return false;
    uint64_t input_digest = 14695981039346656037ull;
    const auto* bytes = reinterpret_cast<const unsigned char*>(m_source_pixels.data());
    for (size_t i = 0; i < m_source_pixels.size() * sizeof(uint32_t); ++i)
      input_digest = (input_digest ^ bytes[i]) * 1099511628211ull;
    if (input_digest != expected)
      return false;

    const auto [left, top, width, height] = m_viewport;
    std::vector<unsigned> columns(width);
    for (unsigned x = 0; x < width; ++x)
      columns[x] = ((2 * x + 1) * PoseGpu::Width) / (2 * width);
    unsigned unequal_picture = 0;
    unsigned unequal_bars = 0;
    for (unsigned y = 0; y < m_height; ++y)
    {
      const auto* row = m_rendered_pixels.data() + size_t(y) * m_width;
      if (y < top || y >= top + height)
      {
        unequal_bars +=
            std::count_if(row, row + m_width, [](uint32_t pixel) { return pixel != 0xff000000; });
        continue;
      }
      const auto source_y = ((2 * (y - top) + 1) * PoseGpu::Height) / (2 * height);
      const auto* input = m_source_pixels.data() + size_t(source_y) * PoseGpu::Width;
      unequal_bars +=
          std::count_if(row, row + left, [](uint32_t pixel) { return pixel != 0xff000000; });
      unequal_bars += std::count_if(row + left + width, row + m_width,
                                    [](uint32_t pixel) { return pixel != 0xff000000; });
      for (unsigned x = 0; x < width; ++x)
        unequal_picture += row[left + x] != input[columns[x]];
    }
    FrameTrace("scaled_pixel_audit,%u,%u,%u,%u,%u,%u\n", lane, sequence, width, height,
               unequal_picture, unequal_bars);
    return unequal_picture == 0 && unequal_bars == 0;
  }

  RECT m_monitor{};
  HWND m_window{};
  HANDLE m_frame_ready{};
  uint32_t m_width{}, m_height{}, m_tex_width{}, m_tex_height{};
  twin_snakes::WindowsPresentMode m_present_mode{};
  const bool m_show_fps = !std::getenv("TSB_COMPOSE_HIDE_FPS");
  bool m_title_port_four = false;
  twin_snakes::PreviewDisplayProbe<VrrObservation::Result> m_probe{VrrObservation::Read};
  uint64_t m_last_probe{};
  uint64_t m_display_millihertz{};
  bool m_shown{};
  const char* const m_fullscreen_request = std::getenv("TSOB_FULLSCREEN_BURST_REQUEST");
  const char* const m_fullscreen_burst_status = std::getenv("TSOB_FULLSCREEN_BURST_STATUS");
  uint64_t m_fullscreen_burst_begin{};
  DWORD m_fullscreen_burst_input{};
  bool m_fullscreen_burst_finished{};
  bool m_offscreen{};
  UINT m_last_present{}, m_disjoint{}, m_other_errors{}, m_occluded{};
  twin_snakes::PreviewFrameRate m_rate;
  uint64_t m_next_observation{};
  ComPtr<ID3D11Device> m_device;
  ComPtr<ID3D11DeviceContext> m_context;
  ComPtr<ID3D11DeviceContext1> m_context1;
  ComPtr<IDXGISwapChain1> m_swap;
  ComPtr<IDXGISwapChainMedia> m_media;
  UINT m_last_media{};
  unsigned m_media_errors{};
  ComPtr<ID3D11RenderTargetView> m_back;
  ComPtr<ID3D11VertexShader> m_vs;
  ComPtr<ID3D11PixelShader> m_ps, m_ps_rgba, m_ps_rgba_native;
  ComPtr<ID3D11Texture2D> m_plane;
  ComPtr<ID3D11Texture2D> m_target, m_audit, m_source_audit;
  std::vector<uint32_t> m_source_pixels, m_rendered_pixels;
  std::array<uint32_t, 4> m_viewport{};
  ComPtr<ID3D11Buffer> m_viewport_constants;
  ComPtr<ID3D11Query> m_draws, m_frequency_query;
  std::array<GpuSample, 96> m_samples;
  unsigned m_draw_count{};
  size_t m_sample_count{};
  ComPtr<ID3D11ShaderResourceView> m_view;
};

static bool Pump()
{
  if (IsManualPlay() && play_window)
    UpdatePlaytestInput();
  MSG msg{};
  while (PeekMessageW(&msg, nullptr, 0, 0, PM_REMOVE))
  {
    if (msg.message == WM_QUIT)
      return false;
    TranslateMessage(&msg);
    DispatchMessageW(&msg);
  }
  return true;
}

int main(int argc, char** argv)
{
  static std::array<char, 1024 * 1024> trace_buffer{};
  const bool buffer_trace = std::getenv("TSOB_BUFFER_COMPOSITOR_TRACE") != nullptr;
  if (buffer_trace && std::setvbuf(stdout, trace_buffer.data(), _IOFBF, trace_buffer.size()) != 0)
    return 11;
  if (argc == 2 && std::strcmp(argv[1], "--vrr-info") == 0)
  {
    HWND probe = CreateWindowExW(WS_EX_NOACTIVATE, L"STATIC", L"", WS_POPUP, 0, 0, 32, 32, nullptr,
                                 nullptr, nullptr, nullptr);
    if (!probe || twin_snakes::PreviewMonitor(nullptr).szDevice[0])
      return 13;
    const BOOL ok = EnumDisplayMonitors(
        nullptr, nullptr,
        [](HMONITOR monitor, HDC, LPRECT rect, LPARAM p) -> BOOL
        {
          HWND window = reinterpret_cast<HWND>(p);
          MONITORINFOEXA expected{};
          expected.cbSize = sizeof(expected);
          if (!GetMonitorInfoA(monitor, &expected) ||
              !SetWindowPos(window, nullptr, rect->left + 5, rect->top + 5, 32, 32,
                            SWP_NOACTIVATE | SWP_NOZORDER))
            return FALSE;
          if (std::strcmp(expected.szDevice, twin_snakes::PreviewMonitor(window).szDevice))
            return FALSE;
          VrrObservation{}.Sample(nullptr, nullptr, nullptr, window);
          return TRUE;
        },
        reinterpret_cast<LPARAM>(probe));
    DestroyWindow(probe);
    if (!ok || twin_snakes::PreviewMonitor(probe).szDevice[0])
      return 14;
    VrrObservation{}.Sample();
    return 0;
  }
  if (argc >= 2 && std::strcmp(argv[1], "--monitor-refresh") == 0)
    return ReportMonitorRefresh(argc, argv);
  if (argc != 4 && argc != 5)
    return 2;
  double rate{};
  unsigned depth{};
  if (!*argv[1] || !ParseArgument(argv[2], rate) || !std::isfinite(rate) ||
      !ParseArgument(argv[3], depth))
    return 2;
  if ((rate != 0 && (rate < 59.0 || rate > 180.0)) || depth >= TrialLongDisplayBus::FrameCount)
    return 2;
  TrialLongDisplayBus::Mapping mapping(argv[1], true);
  if (!mapping.Valid() || (mapping.Reusing() && depth >= TrialLongDisplayBus::ReusableSlots))
    return 3;
  const bool drain_on_exit = std::getenv("TSOB_TEST_DRAIN_ON_PRODUCER_EXIT") != nullptr;
  const twin_snakes::PreviewProducerExit producer_stopped(drain_on_exit ? argv[1] : nullptr);
  if (drain_on_exit && !producer_stopped.IsAvailable())
    return 3;
  const bool native_only = std::getenv("TSB_TEST_DISPLAY_NATIVE_LANE_ONLY") != nullptr;
  const unsigned active_lanes =
      native_only ? 1
                  : (std::getenv("TSB_TEST_FIFO_SINGLE_POSE") ? 2 : TrialLongDisplayBus::LaneCount);
  if (rate == 0)
  {
    const bool drain = std::getenv("TSB_TEST_DISPLAY_DRAIN_ALL") != nullptr;
    const bool audit = std::getenv("TSB_TEST_DISPLAY_AUDIT_FULL_IMAGES") != nullptr;
    if (mapping.Reusing() && !drain)
      return 3;
    std::puts("display_ready");
    std::fflush(stdout);
    const bool packet_audit = std::getenv("TSOB_TEST_CPU_PACKET_AUDIT") != nullptr;
    const auto limit = Clock::now() + std::chrono::seconds(packet_audit ? 165 : 105);
    if (drain)
    {
      std::array<uint32_t, TrialLongDisplayBus::LaneCount> next{};
      unsigned remaining = active_lanes * TrialLongDisplayBus::FrameCount;
      while (remaining)
      {
        if (Clock::now() >= limit)
          return 4;
        bool progressed = false;
        for (unsigned lane = 0; lane < active_lanes; ++lane)
        {
          const auto seq = next[lane];
          if (seq >= TrialLongDisplayBus::FrameCount)
            continue;
          const auto* frame = mapping.Ready(lane, seq);
          if (!frame)
            continue;
          const auto observed_us = TrialLongDisplayBus::Microseconds();
          const auto byte_count = size_t(frame->stride) * frame->height;
          if (!TrialLongDisplayBus::ValidImage(frame->format, frame->width, frame->height,
                                               frame->stride))
            return 8;
          if (audit)
          {
            static const bool fast_hash = std::getenv("TSB_TEST_DISPLAY_FAST_HASH") != nullptr;
            uint64_t hash = 14695981039346656037ull;
            if (fast_hash)
            {
              hash = XXH3_64bits(frame->Pixels(), byte_count);
            }
            else
            {
              for (size_t i = 0; i < byte_count; ++i)
              {
                hash ^= std::to_integer<unsigned>(frame->Pixels()[i]);
                hash *= 1099511628211ull;
              }
            }
            std::printf("image,%u,%u,%u,%u,%u,%016llx\n", lane, seq, frame->width, frame->height,
                        frame->stride, static_cast<unsigned long long>(hash));
          }
          if (std::getenv("TSOB_AUDIT_XFB_LUMA"))
          {
            const auto* pixels = reinterpret_cast<const uint8_t*>(frame->Pixels());
            std::printf("luma,%u,%u,%u,", lane, seq, static_cast<unsigned>(frame->format));
            std::string samples;
            for (unsigned y = 8; y < frame->height; y += 16)
            {
              for (unsigned x = 8; x < frame->width; x += 16)
              {
                const auto* row = pixels + y * frame->stride;
                unsigned luma = row[x * 2];
                if (frame->format == TrialLongDisplayBus::PixelFormat::Rgba8)
                  luma = 16 +
                         (66 * row[x * 4] + 129 * row[x * 4 + 1] + 25 * row[x * 4 + 2] + 128) / 256;
                constexpr char hex[] = "0123456789abcdef";
                samples += hex[luma >> 4];
                samples += hex[luma & 15];
              }
            }
            std::puts(samples.c_str());
          }
          if (audit)
            std::printf("ready,%u,%u,%llu,%llu,%llu\n", lane, seq,
                        static_cast<unsigned long long>(frame->guest_ticks),
                        static_cast<unsigned long long>(frame->source_us),
                        static_cast<unsigned long long>(observed_us));
          mapping.ReleaseThrough(lane, seq);
          ++next[lane];
          --remaining;
          progressed = true;
        }
        if (!progressed && !mapping.WaitForFrame(25, 1))
          return 4;
      }
      std::printf("drain_complete,%u,%u,%u\n", next[0], next[1], next[2]);
    }
    else
    {
      while (!mapping.Ready(0, TrialLongDisplayBus::FrameCount - 1))
      {
        if (Clock::now() >= limit || !mapping.WaitForFrame(25, 2))
          return 4;
      }
      if (argc == 5)
      {
        auto* f = std::fopen(argv[4], "wb");
        if (!f)
          return 7;
        for (uint32_t seq = 0; seq < TrialLongDisplayBus::FrameCount; ++seq)
        {
          const auto* frame = mapping.Ready(0, seq);
          if (!frame || !TrialLongDisplayBus::ValidImage(frame->format, frame->width, frame->height,
                                                         frame->stride))
          {
            std::fclose(f);
            return 8;
          }
          const uint32_t record[] = {frame->width, frame->height, frame->stride};
          if (std::fwrite(record, sizeof(uint32_t), 3, f) != 3 ||
              std::fwrite(frame->Pixels(), 1, size_t(frame->stride) * frame->height, f) !=
                  size_t(frame->stride) * frame->height)
          {
            std::fclose(f);
            return 9;
          }
        }
        if (std::fclose(f) != 0)
          return 10;
      }
    }
    std::puts("capture_complete");
    return 0;
  }
  const bool offscreen = std::getenv("TSOB_PACED_OFFSCREEN") != nullptr;
  const bool skip_late_pose = std::getenv("TSOB_SKIP_LATE_POSE") != nullptr;
  const bool retime_originals = std::getenv("TSOB_RETIME_ORIGINALS") != nullptr;
  WindowOutput output;
  ScheduledGpuPoses gpu;
  ScheduledGpuPoses original_gpu;
  const char* gpu_name = std::getenv("TSOB_POSE_GPU_BUS");
  const bool draw = !offscreen || gpu_name || std::getenv("TSOB_POSE_COMPOSITE_DRAW");
  if (draw && !output.Init(offscreen))
    return 3;
  const bool share_poses = gpu_name && !std::getenv("TSOB_CPU_POSES_ONLY");
  if (share_poses && !gpu.Init(gpu_name, output.Device()))
    std::fputs("pose_gpu_pool_unavailable,using_cpu_uploads\n", stderr);
  if (gpu_name && !share_poses)
    std::puts("pose_gpu_pool_skipped");
  const bool share_originals = gpu_name && std::getenv("TSOB_SHARE_ORIGINALS");
  if (share_originals)
  {
    const auto name = std::string(gpu_name) + "-originals";
    if (!original_gpu.Init(name.c_str(), output.Device(), 1, 0))
      std::fputs("original_gpu_pool_unavailable\n", stderr);
  }
  const auto gpu_marker = [&](unsigned lane, const TrialLongDisplayBus::Frame& frame)
  {
    return (lane ? share_poses : share_originals) && frame.width == 2 && frame.height == 1 &&
           frame.stride == 4 && frame.format == TrialLongDisplayBus::PixelFormat::Yuyv;
  };
  const char* initial_command_mapping = std::getenv("TSOB_COMPOSITOR_COMMAND_MAPPING");
  const char* command_base = std::getenv("TSOB_POSE_COMMAND_BASE");
  auto reader_exit = std::make_unique<PoseReaderExit>(initial_command_mapping);
  auto restart_signal = std::make_unique<TrialPoseStream::RestartSignal>(initial_command_mapping);
  unsigned pose_segment = 1;
  std::array<bool, TrialLongDisplayBus::LaneCount> detached{};
  const auto select_pose_stream = [&](unsigned segment)
  {
    if (!command_base || segment <= pose_segment)
      return;
    const auto name = std::string(command_base) + TrialPoseStream::Suffix(segment);
    reader_exit = std::make_unique<PoseReaderExit>(name.c_str());
    restart_signal = std::make_unique<TrialPoseStream::RestartSignal>(name.c_str());
    detached.fill(false);
    pose_segment = segment;
    std::printf("pose_stream_restarted,%u\n", segment);
  };
  const auto check_readers = [&]
  {
    for (unsigned lane = 1; lane < active_lanes; ++lane)
    {
      if (!detached[lane] && reader_exit->Detached(lane))
      {
        detached[lane] = true;
        const auto before = TrialLongDisplayBus::Microseconds();
        if (!restart_signal->IsSignaled())
          gpu.DisableLane(lane);
        std::printf("pose_reader_detached,%u,%llu,%llu\n", lane, before,
                    TrialLongDisplayBus::Microseconds());
      }
    }
  };
  const auto gpu_ready = [&](unsigned lane, uint32_t sequence)
  { return lane ? gpu.Ready(lane, sequence) : original_gpu.Ready(1, sequence); };
  const auto ready_to_draw = [&](unsigned lane,
                                 uint32_t sequence) -> const TrialLongDisplayBus::Frame*
  {
    if (detached[lane])
      return nullptr;
    const auto* frame = mapping.Ready(lane, sequence);
    if (!frame || !gpu_marker(lane, *frame))
      return frame;
    if (gpu_ready(lane, sequence))
      return frame;
    // An original whose texture was lost must reach the retirement path.
    // An unavailable pose can still be replaced by an earlier ready pose.
    return lane == 0 && original_gpu.LaneDisabled(1) ? frame : nullptr;
  };
  const auto retire = [&](unsigned lane, uint32_t sequence)
  {
    mapping.ReleaseThrough(lane, sequence);
    if (lane)
      gpu.RetireThrough(lane, sequence);
    else
      original_gpu.RetireThrough(1, sequence);
  };
  const bool prepare_early = std::getenv("TSOB_PREPARE_DEADLINE_EARLY") != nullptr;
  twin_snakes::WindowsDeadlineTimer timer(std::getenv("TSB_TEST_DISPLAY_DEADLINE_TIMER") != nullptr,
                                          prepare_early);
  std::printf("early_wake,%u\n", prepare_early && timer.HighResolution() ? 1 : 0);
  std::printf("deadline_timer,%s\n", timer.HighResolution()            ? "high-resolution"
                                     : timer.RequestedFallbackPeriod() ? "one-ms-fallback"
                                                                       : "poll");
  std::printf("pacing,%s\n", output.FrameWaitEnabled() ? "swap-chain" : "timer");
  std::printf("buffered_trace,%u\n", buffer_trace ? 1 : 0);
  std::puts("display_ready");
  std::fflush(stdout);
  std::printf("render_scale,%u,pose_extent,%u,%u\n", TrialRender::Scale(), PoseGpu::Width,
              PoseGpu::Height);
  mapping.ReportCommit("startup");
  std::fflush(stdout);
  constexpr auto stall_timeout = std::chrono::seconds(80);
  auto limit = Clock::now() + stall_timeout;
  const auto period =
      std::chrono::duration_cast<Clock::duration>(std::chrono::duration<double>(1 / rate));
  const bool start_on_originals = std::getenv("TSOB_START_ON_ORIGINALS") != nullptr;
  const unsigned startup_lanes = start_on_originals ? 1 : active_lanes;
  const auto startup_ready = [&]
  {
    for (unsigned lane = 0; lane < startup_lanes; ++lane)
      if (!mapping.Ready(lane, depth))
        return false;
    return true;
  };
  while (!startup_ready())
  {
    if (IsManualPlay())
      output.UpdateFrameRate();
    if (producer_stopped.IsSignaled())
    {
      // A short run may stop before filling the startup reserve.
      if (mapping.Ready(0, 0))
        break;
      std::puts("producer_stopped_before_first_frame");
      return output.Finish() ? 0 : 12;
    }
    if (Clock::now() >= limit || !Pump() || !mapping.WaitForFrame(8, 1))
      return manual_close_requested ? 0 : 4;
  }
  const MultimediaScheduling scheduling(std::getenv("TSOB_COMPOSITOR_MMCSS") != nullptr);
  const auto cpu_usage = []
  {
    FILETIME start{}, end{}, kernel{}, user{};
    GetProcessTimes(GetCurrentProcess(), &start, &end, &kernel, &user);
    const auto ticks = [](FILETIME time)
    { return (static_cast<uint64_t>(time.dwHighDateTime) << 32) | time.dwLowDateTime; };
    return ticks(kernel) + ticks(user);
  };
  const auto cpu_begin = cpu_usage();
  using TrialLongDisplayBus::Microseconds;
  struct FrameTiming
  {
    uint64_t begin, original_wait, deadline, ready, poll, pump, wake_overrun, wait_for_image;
    uint64_t hash, log, submit, send_end, observe_after, submit_log, finish;
    unsigned lane, sequence;
    const char* outcome = "no_frame";
  };
  struct RecordSlot
  {
    std::vector<FrameTiming>* records;
    FrameTiming& timing;
    ~RecordSlot()
    {
      if (records)
      {
        timing.finish = Microseconds();
        records->push_back(timing);
      }
    }
  };
  std::vector<FrameTiming> timings;
  const bool trace_frames = TrialCaptureLimits::TraceFrames();
  if (trace_frames)
    timings.reserve(TrialLongDisplayBus::FrameCount * active_lanes);
  const auto origin = Clock::now();
  std::printf("startup_ready,%u,%u,%llu\n", startup_lanes, depth,
              static_cast<unsigned long long>(TrialLongDisplayBus::Microseconds()));
  auto due = origin;
  auto scheduled = origin;
  unsigned ordinary = 0, early = 0, late = 0, misses = 0, submitted = 0, skipped = 0;
  unsigned last_pose = 0;
  unsigned lost_originals = 0;
  const bool continuous = TrialCaptureLimits::Continuous();
  struct SessionSummary
  {
    bool enabled;
    const unsigned& originals;
    const unsigned& first;
    const unsigned& second;
    const unsigned& last_pose;
    ~SessionSummary()
    {
      if (enabled)
        std::printf("live_summary,%u,%u,%u\n", originals, first + second, last_pose);
    }
  };
  const SessionSummary summary{continuous, ordinary, early, late, last_pose};
  const bool track_wall_clock = std::getenv("TSB_COMPOSE_TRACK_WALL_CLOCK") != nullptr;
  const bool preserve_original = std::getenv("TSB_COMPOSE_KEEP_ORDINARY_DRAWS") != nullptr;
  const bool keep_all_originals = !output.FrameWaitEnabled() &&
                                  std::getenv("TSOB_KEEP_ALL_ORIGINALS") != nullptr &&
                                  std::getenv("TSOB_SOURCE_TIMED_OUTPUT") != nullptr;
  const auto slot_at = [rate, active_lanes, keep_all_originals](unsigned target)
  {
    if (keep_all_originals)
      return target;
    return static_cast<unsigned>(std::llround(target * (active_lanes * 60000.0) / (1001.0 * rate)));
  };
  // Keep sequential time and all selected original frames. Advance a single
  // intermediate slot when the native source is old and the next two source
  // frames are already available. Give the producer time to refill afterward.
  const unsigned max_native_age_us = []
  {
    const char* value = std::getenv("TSB_TEST_COMPOSE_NATIVE_AGE_LIMIT_US");
    return value ? static_cast<unsigned>(std::strtoul(value, nullptr, 10)) : 0u;
  }();
  unsigned earliest_trim = 0;
  const bool complete_age_reserve = std::getenv("TSB_TEST_COMPOSE_COMPLETE_AGE_RESERVE") != nullptr;
  struct ReadinessMisses
  {
    unsigned native = 0;
    unsigned pose = 0;
  };
  std::array<ReadinessMisses, 3> readiness_misses{};
  const auto sequence_of = [active_lanes](unsigned slot)
  { return (slot + active_lanes - 1) / active_lanes; };
  auto previous_send = origin - period;
  const bool use_source_clock = (active_lanes == 2 || keep_all_originals) &&
                                !output.FrameWaitEnabled() &&
                                std::getenv("TSOB_SOURCE_TIMED_OUTPUT") != nullptr;
  constexpr uint64_t baseline_reserve_us = twin_snakes::BaselineSourceReserveUs;
  const uint64_t period_us = std::chrono::ceil<std::chrono::microseconds>(period).count();
  const bool extra_refresh_reserve =
      use_source_clock && std::getenv("TSOB_EXTRA_REFRESH_RESERVE") != nullptr;
  const uint64_t source_reserve_us = baseline_reserve_us + (extra_refresh_reserve ? period_us : 0);
  const uint64_t source_advance_limit_us = std::min(baseline_reserve_us / 2, period_us);
  std::printf("source_reserve_us,%llu\n", static_cast<unsigned long long>(source_reserve_us));
  constexpr uint64_t guest_ticks_per_us = 486;
  uint64_t first_original_ticks = 0;
  const uint64_t refresh_millihertz = std::llround(rate * 1000.0);
  const auto guest_refresh_at = [&](uint64_t ticks)
  {
    return (ticks - first_original_ticks) * refresh_millihertz /
           (guest_ticks_per_us * 1'000'000'000ull);
  };
  const bool pace_from_guest_clock =
      use_source_clock && std::getenv("TSOB_PACE_FROM_GUEST_CLOCK") != nullptr;
  const bool hold_across_gaps =
      use_source_clock && std::getenv("TSOB_HOLD_ORIGINAL_ACROSS_GAP") != nullptr;
  const bool hold_camera_cut = use_source_clock && std::getenv("TSOB_HOLD_CAMERA_CUT");
  TrialFrameTiming original_timing(hold_camera_cut ? argv[1] : nullptr);
  const bool hold_room = use_source_clock && std::getenv("TSOB_HOLD_ROOM_CHANGE");
  const bool hold_combat = hold_room && std::getenv("TSOB_HOLD_OCELOT_COMBAT");
  TrialLongFrameRooms rooms(hold_room ? argv[1] : nullptr);
  const auto maximum_pose_gap_ticks = TrialPoseGapTicks(hold_combat, hold_camera_cut);
  const bool hold_following_original =
      use_source_clock && std::getenv("TSOB_HOLD_FOLLOWING_ORIGINAL") != nullptr;
  // Only traces and the optional duplicate-image check consume the pixel hash.
  const bool need_image_hash = TrialCaptureLimits::TraceFrames() || hold_following_original;
  struct ImageIdentity
  {
    uint64_t hash;
    uint32_t width, height, stride;
    TrialLongDisplayBus::PixelFormat format;
    bool operator==(const ImageIdentity&) const = default;
  };
  ImageIdentity previous_original_image{};
  uint64_t previous_original_deadline_us = 0;
  uint64_t previous_continuous_deadline_us = 0;
  uint64_t previous_original_ticks = 0;
  twin_snakes::PoseStreamHistory history;
  std::optional<unsigned> history_sequence;
  float previous_original_aspect = 0.f;

  const bool fixed_refresh_grid = keep_all_originals && pace_from_guest_clock &&
                                  std::getenv("TSOB_FIXED_REFRESH_GRID") != nullptr;
  const bool use_ready_pose = fixed_refresh_grid && skip_late_pose && active_lanes == 3 &&
                              std::getenv("TSOB_USE_READY_EARLIER_POSE") != nullptr;
  const bool test_late_pose = fixed_refresh_grid && offscreen && active_lanes == 3 &&
                              std::getenv("TSOB_TEST_HOLD_LATE_POSE") != nullptr;
  const bool shared_plan = fixed_refresh_grid && !extra_refresh_reserve &&
                           std::getenv("TSOB_TEST_USE_POSE_BUDGET") &&
                           std::getenv("TSOB_TEST_PUBLISHED_PLAN");
  TrialFrameHistory frame_plans(shared_plan ? argv[1] : nullptr, "-refresh-budget-v2");
  const char* const missing_plan_frame = std::getenv("TSOB_TEST_MISSING_PLAN_FRAME");
  const unsigned omitted_plan =
      missing_plan_frame ? std::strtoul(missing_plan_frame, nullptr, 10) : ~0u;
  unsigned earlier_poses_used = 0;
  const bool replay_pressure = std::getenv("TSOB_QA_REPLAY_PRESSURE") != nullptr;
  twin_snakes::GuestSpeedGuard replay_speed;
  unsigned replay_sequence = ~0u;
  uint64_t grid_origin_us = 0;
  uint64_t previous_original_grid_slot = 0;
  const auto grid_deadline = [&](uint64_t slot)
  { return twin_snakes::RefreshSlotDeadline(grid_origin_us, refresh_millihertz, slot); };
  auto offset = Clock::duration::zero();
  unsigned rebases = 0;
  const bool absolute_cadence = std::getenv("TSOB_ABSOLUTE_CADENCE") != nullptr;
  // Offscreen consumption positions are measured against the requested timer.
  // Preserve a short guard after a late wake so a single overrun does not shift every later slot.
  const auto minimum_interval = absolute_cadence ? period / 2 : period;
  const bool drop_expired_midpoint =
      use_source_clock && skip_late_pose && std::getenv("TSOB_DROP_EXPIRED_MIDPOINT") != nullptr;
  const bool inject_midpoint_delay =
      use_source_clock && offscreen && std::getenv("TSOB_INJECT_MIDPOINT_DELAY") != nullptr;
  const auto minimum_interval_us =
      std::chrono::duration_cast<std::chrono::microseconds>(minimum_interval).count();
  uint64_t published_rate = 0;
  for (unsigned target = 0;; ++target)
  {
    // Workers can omit images the fixed display budget would discard. The
    // compositor still checks the current output when each image is due.
    const auto fixed_rate = shared_plan ? output.FixedDisplayRate() : 0;
    if (fixed_rate != published_rate)
    {
      mapping.SetFixedDisplayRate(fixed_rate);
      published_rate = fixed_rate;
    }
    check_readers();
    gpu.Reclaim();
    original_gpu.Reclaim();
    FrameTiming timing{};
    timing.begin = Microseconds();
    if (skip_late_pose)
    {
      scheduled = origin + target * period + offset;
      due = std::max(scheduled, previous_send + minimum_interval);
    }
    if (sequence_of(slot_at(target)) >= TrialCaptureLimits::SessionLimit())
      break;
    const RecordSlot record{trace_frames ? &timings : nullptr, timing};
    if (output.FrameWaitEnabled())
    {
      for (;;)
      {
        if (!offscreen)
          output.ObserveDisplay();
        const DWORD wait = output.WaitForFrameSlot(2);
        if (wait == WAIT_OBJECT_0)
          break;
        if (wait != WAIT_TIMEOUT || Clock::now() >= limit || !Pump())
          return manual_close_requested ? 0 : 5;
      }
      due = Clock::now();
    }
    static const bool trim_source_age = std::getenv("TSB_COMPOSE_TRIM_SOURCE_AGE") != nullptr;
    const unsigned current_slot = slot_at(target);
    if (trim_source_age && current_slot % active_lanes != 0)
    {
      const unsigned next_slot = slot_at(target + 1);
      const unsigned reserve_slot = slot_at(target + 4);
      const auto* current = mapping.Ready(current_slot % active_lanes, sequence_of(current_slot));
      const auto now = TrialLongDisplayBus::Microseconds();
      constexpr uint64_t max_source_age_us = 40'000;
      if (current && now >= current->source_us && now - current->source_us > max_source_age_us &&
          sequence_of(reserve_slot) < TrialCaptureLimits::SessionLimit() &&
          mapping.Ready(next_slot % active_lanes, sequence_of(next_slot)) &&
          mapping.Ready(reserve_slot % active_lanes, sequence_of(reserve_slot)))
      {
        ++target;
        ++skipped;
      }
    }
    if (track_wall_clock && (!preserve_original || slot_at(target) % active_lanes != 0) &&
        target < (Clock::now() - origin) / period)
    {
      // Advance at most one additional slot per refresh, and only when that frame is ready.
      const unsigned next = slot_at(target + 1);
      const unsigned next_sequence = sequence_of(next);
      if (next_sequence < TrialCaptureLimits::SessionLimit() &&
          mapping.Ready(next % active_lanes, next_sequence))
      {
        ++target;
        ++skipped;
      }
    }
    const unsigned age_slot = slot_at(target);
    if (max_native_age_us && submitted >= earliest_trim && age_slot % active_lanes != 0)
    {
      const unsigned sequence = sequence_of(age_slot);
      const unsigned next_slot = slot_at(target + 1);
      const unsigned next_sequence = sequence_of(next_slot);
      const auto* native = mapping.Ready(0, sequence);
      const auto now = TrialLongDisplayBus::Microseconds();
      if (native && now > native->source_us && now - native->source_us > max_native_age_us &&
          sequence + 2 < TrialCaptureLimits::SessionLimit() && mapping.Ready(0, sequence + 2) &&
          (!complete_age_reserve || (mapping.Ready(1, sequence + 2) &&
                                     (active_lanes == 2 || mapping.Ready(2, sequence + 2)))) &&
          mapping.Ready(next_slot % active_lanes, next_sequence))
      {
        ++target;
        ++skipped;
        earliest_trim = submitted + 4;
      }
    }
    const unsigned slot = slot_at(target);
    unsigned lane = slot % active_lanes;
    const unsigned sequence = sequence_of(slot);
    const TrialLongDisplayBus::Frame* original = nullptr;
    uint64_t original_deadline_us = 0;
    bool single_pose_slot = false;
    uint64_t retry_us = 0, second_pose_deadline_us = 0;
    bool retried = false, single_retry = false, midpoint_retry = false;
    timing.lane = lane;
    timing.sequence = sequence;
    if (use_source_clock)
    {
      const auto wait_start = Microseconds();
      original = mapping.Ready(0, sequence);
      while (!original)
      {
        if (IsManualPlay())
          output.UpdateFrameRate();
        if (producer_stopped.IsSignaled())
        {
          original = mapping.Ready(0, sequence);
          break;
        }
        if (Clock::now() >= limit || !Pump() || !mapping.WaitForFrame(4, 1))
          return manual_close_requested ? 0 : 5;
        original = mapping.Ready(0, sequence);
      }
      if (!original)
      {
        std::printf("producer_drained,%u\n", sequence);
        timing.outcome = "producer_drained";
        break;
      }
      timing.original_wait = Microseconds() - wait_start;
      if (command_base)
        select_pose_stream(rooms.CaptureSegmentAt(sequence));
      const bool restored_clock =
          (sequence != 0 && original->guest_ticks < previous_original_ticks) ||
          rooms.RestoredVideoAt(sequence);
      if (history_sequence != sequence)
      {
        history_sequence = sequence;
        const auto segment = rooms.CaptureSegmentAt(sequence);
        history.Observe(segment, sequence, restored_clock);
        if (sequence >= 1178 && sequence <= 1230)
          FrameTrace("history_segment,%u,%u\n", sequence, segment);
      }
      if (lane && original->guest_ticks > previous_original_ticks &&
          history.Hold(original->guest_ticks - previous_original_ticks))
      {
        FrameTrace("held_history,%u,%u\n", sequence, lane);
        retire(lane, sequence);
        timing.outcome = "held_history";
        ++skipped;
        continue;
      }
      if (replay_pressure && replay_sequence != sequence)
      {
        replay_speed.Observe(original->source_us, original->guest_ticks, restored_clock);
        replay_sequence = sequence;
      }
      if (restored_clock && lane != 0)
      {
        retire(lane, sequence);
        timing.outcome = "held_restored_clock";
        FrameTrace("held_restored_clock,%u,%u\n", sequence, lane);
        ++skipped;
        continue;
      }
      if (hold_room && lane != 0)
      {
        const auto changed = rooms.Changed(sequence);
        const bool combat_blocked = hold_combat && !rooms.AllowsPose(sequence);
        if (!changed || *changed || combat_blocked)
        {
          retire(lane, sequence);
          timing.outcome = !changed   ? "held_room_unavailable"
                           : *changed ? "held_room_change"
                                      : "held_combat_state";
          FrameTrace("%s,%u\n", timing.outcome, sequence);
          ++skipped;
          continue;
        }
      }
      if (lane != 0 && ValidDisplayAspect(previous_original_aspect) &&
          ValidDisplayAspect(original->display_aspect) &&
          std::abs(previous_original_aspect - original->display_aspect) > 0.0001f)
      {
        retire(lane, sequence);
        timing.outcome = "held_aspect_change";
        ++skipped;
        continue;
      }
      if (hold_across_gaps && lane != 0 && original->guest_ticks > previous_original_ticks &&
          original->guest_ticks - previous_original_ticks > maximum_pose_gap_ticks &&
          !(hold_camera_cut &&
            twin_snakes::CanExtendThreeFieldGap(
                original->guest_ticks - previous_original_ticks, hold_room && hold_combat,
                TrialFrameTiming::Cut(original_timing.Read(sequence)))))
      {
        retire(lane, sequence);
        timing.outcome = "held_gap";
        FrameTrace(
            "held_original,%u,%llu\n", sequence,
            static_cast<unsigned long long>(original->guest_ticks - previous_original_ticks));
        ++skipped;
        continue;
      }
      if (hold_camera_cut && lane != 0)
      {
        const auto cut = TrialFrameTiming::Cut(original_timing.Read(sequence));
        if (!cut || *cut)
        {
          retire(lane, sequence);
          timing.outcome = cut ? "held_camera_cut" : "held_camera_unavailable";
          if (cut)
            FrameTrace("held_camera_cut,%u,%llu\n", sequence,
                       static_cast<unsigned long long>(*cut));
          else
            FrameTrace("held_camera_unavailable,%u,%u\n", sequence, lane);
          ++skipped;
          continue;
        }
      }
      const auto record =
          shared_plan && sequence != omitted_plan ? frame_plans.Read(sequence) : std::nullopt;
      const bool valid_plan =
          record &&
          (sequence == 0 ? record->flags == 0 : record->flags > previous_original_grid_slot);
      if (shared_plan && lane != 0)
      {
        const auto flags = record ? static_cast<std::uint8_t>(record->value) : std::uint8_t{0};
        const twin_snakes::PoseFramePlan plan{0, flags};
        const bool replay_sheds_pose =
            replay_pressure && active_lanes == 3 && flags == 0 && replay_speed.IsApproachingHold();
        if (valid_plan && lane == 1 && (plan.ShedsEarlierPose() || replay_sheds_pose))
        {
          retire(lane, sequence);
          timing.outcome = "reduced_pose_budget";
          FrameTrace("reduced_pose_budget,%u,%u\n", sequence, lane);
          ++skipped;
          continue;
        }
        if (!valid_plan || plan.UnderPressure() || plan.HoldsRepeatedOriginal() ||
            plan.HoldsLateInterval())
        {
          retire(lane, sequence);
          if (!valid_plan)
            timing.outcome = "held_plan_unavailable";
          else if (plan.HoldsRepeatedOriginal())
            timing.outcome = "held_repeated_original";
          else if (plan.HoldsLateInterval())
            timing.outcome = "held_late_interval";
          else
            timing.outcome = "held_guest_speed";
          FrameTrace("%s,%u,%u\n", timing.outcome, sequence, lane);
          ++skipped;
          continue;
        }
      }
      const uint64_t published_deadline_us = original->source_us + source_reserve_us;
      original_deadline_us = published_deadline_us;
      if (pace_from_guest_clock && sequence)
      {
        original_deadline_us = twin_snakes::ProjectOriginalDeadline(
            published_deadline_us, source_advance_limit_us, previous_continuous_deadline_us,
            original->guest_ticks / guest_ticks_per_us,
            previous_original_ticks / guest_ticks_per_us, restored_clock);
      }
      const uint64_t continuous_deadline_us = original_deadline_us;
      uint64_t original_grid_slot = 0;
      uint64_t grid_slots = 0;
      if (fixed_refresh_grid)
      {
        if (sequence == 0)
        {
          grid_origin_us = original_deadline_us;
          if (extra_refresh_reserve)
            grid_origin_us = std::max(grid_origin_us, TrialLongDisplayBus::Microseconds());
        }
        else if (valid_plan)
        {
          original_grid_slot = record->flags;
        }
        else
        {
          static const bool prefer_doubled =
              std::getenv("TSOB_TEST_PREFER_DOUBLE_CADENCE") != nullptr;
          if (active_lanes == 2 && prefer_doubled)
          {
            const auto guest_elapsed_us = restored_clock
                                              ? 0
                                              : original->guest_ticks / guest_ticks_per_us -
                                                    previous_original_ticks / guest_ticks_per_us;
            original_grid_slot = twin_snakes::NextDoubledOriginalSlot(
                original_deadline_us, published_deadline_us, source_advance_limit_us,
                grid_origin_us, refresh_millihertz, previous_original_grid_slot, guest_elapsed_us);
          }
          else
          {
            original_grid_slot =
                twin_snakes::NextOriginalSlot(original_deadline_us, grid_origin_us,
                                              refresh_millihertz, previous_original_grid_slot);
          }
        }
        original_deadline_us = grid_deadline(original_grid_slot);
        grid_slots = original_grid_slot - previous_original_grid_slot;
      }
      if (keep_all_originals && lane != 0)
      {
        const uint64_t interval_refreshes = fixed_refresh_grid
                                                ? grid_slots
                                                : guest_refresh_at(original->guest_ticks) -
                                                      guest_refresh_at(previous_original_ticks);
        const auto budget = twin_snakes::FixedDisplaySlots(
            interval_refreshes, refresh_millihertz, output.FixedDisplayRate(),
            previous_original_ticks, original->guest_ticks);
        const auto allowed_frames = std::clamp<uint64_t>(budget, 1, active_lanes);
        single_pose_slot = fixed_refresh_grid && grid_slots == 2 && allowed_frames == 2 &&
                           active_lanes == 3;
        // Hold the unused earlier pose until the only extra slot has been decided.
        if (lane <= active_lanes - allowed_frames)
        {
          if (!use_ready_pose || !single_pose_slot)
            retire(lane, sequence);
          timing.outcome = "no_budget";
          FrameTrace("refresh_budget_skipped,%u,%u\n", lane, sequence);
          ++skipped;
          continue;
        }
      }
      uint64_t deadline_us = original_deadline_us;
      if (lane != 0)
      {
        if (fixed_refresh_grid)
        {
          const uint64_t pose_offset = (grid_slots * lane + active_lanes / 2) / active_lanes;
          deadline_us = grid_deadline(previous_original_grid_slot + pose_offset);
          const auto pose_slot = previous_original_grid_slot + pose_offset;
          if (active_lanes == 3 && lane == 1 && grid_slots == 6 && valid_plan &&
              hold_room && hold_camera_cut && skip_late_pose &&
              original->guest_ticks > previous_original_ticks &&
              twin_snakes::CanRetryFirstPose(
                  original->guest_ticks - previous_original_ticks,
                  {original_grid_slot, static_cast<uint8_t>(record->value)}, active_lanes, lane,
                  grid_slots, TrialFrameTiming::Cut(original_timing.Read(sequence))))
          {
            const auto second_slot = pose_slot + 2;
            second_pose_deadline_us = grid_deadline(second_slot);
            retry_us = twin_snakes::LatePoseRetryDeadline(grid_origin_us, refresh_millihertz,
                                                          pose_slot, second_slot, Microseconds(),
                                                          minimum_interval_us)
                           .value_or(0);
          }
          if (active_lanes == 2 && valid_plan && hold_room && hold_camera_cut && skip_late_pose &&
              grid_slots == 6 && original->guest_ticks > previous_original_ticks &&
              twin_snakes::CanRetryMidpoint(
                  original->guest_ticks - previous_original_ticks,
                  {original_grid_slot, static_cast<uint8_t>(record->value)}, active_lanes, lane,
                  grid_slots, TrialFrameTiming::Cut(original_timing.Read(sequence))))
          {
            const auto next = grid_deadline(pose_slot + 1);
            if (Microseconds() < next && twin_snakes::PoseFitsBeforeOriginal(
                                             next, original_deadline_us, minimum_interval_us))
            {
              midpoint_retry = true;
              retry_us = next;
            }
          }
          if (active_lanes == 3 && valid_plan && hold_room && hold_camera_cut && skip_late_pose &&
              lane == 2 && original->guest_ticks > previous_original_ticks &&
              original_grid_slot - pose_slot >= 2)
          {
            const auto gap = original->guest_ticks - previous_original_ticks;
            const auto cut = TrialFrameTiming::Cut(original_timing.Read(sequence));
            const twin_snakes::PoseFramePlan plan{original_grid_slot,
                                                  static_cast<uint8_t>(record->value)};
            single_retry = twin_snakes::CanRetrySingleFieldPose(gap, plan, lane, pose_slot, cut);
            if (single_retry ||
                twin_snakes::CanRetryThreeFieldPose(gap, plan, lane, pose_slot, cut))
              retry_us = twin_snakes::LatePoseRetryDeadline(grid_origin_us, refresh_millihertz,
                                                            pose_slot, original_grid_slot,
                                                            Microseconds(), minimum_interval_us)
                             .value_or(0);
          }
        }
        else
        {
          deadline_us =
              previous_original_deadline_us +
              (original_deadline_us - previous_original_deadline_us) * lane / active_lanes;
        }
      }
      const auto now = Clock::now();
      const auto now_us = TrialLongDisplayBus::Microseconds();
      const auto wait_us = static_cast<int64_t>(deadline_us) - static_cast<int64_t>(now_us);
      scheduled = now + std::chrono::microseconds(wait_us);
      due = std::max(scheduled, previous_send + minimum_interval);
      if (lane == 0)
      {
        if (restored_clock)
          std::printf("video_restore_frame,%u\n", sequence);
        if (sequence == 0 || restored_clock)
          first_original_ticks = original->guest_ticks;
        previous_continuous_deadline_us = continuous_deadline_us;
        previous_original_deadline_us = original_deadline_us;
        previous_original_grid_slot = original_grid_slot;
        if (fixed_refresh_grid)
          FrameTrace("original_grid_slot,%u,%llu\n", sequence,
                     static_cast<unsigned long long>(original_grid_slot));
        if (shared_plan)
          FrameTrace("original_plan_source,%u,%s\n", sequence,
                     valid_plan ? "producer" : "fallback");
        FrameTrace("original_target,%u,%llu\n", sequence,
                   static_cast<unsigned long long>(original_deadline_us));
        previous_original_ticks = original->guest_ticks;
      }
    }
    if (sequence)
      for (unsigned index = 0; index < active_lanes; ++index)
        retire(index, sequence - 1);
    const auto until_due =
        std::chrono::duration_cast<std::chrono::microseconds>(due - Clock::now()).count();
    timing.deadline = static_cast<uint64_t>(static_cast<int64_t>(Microseconds()) + until_due);
    if (drop_expired_midpoint && lane != 0 &&
        !twin_snakes::PoseFitsBeforeOriginal(timing.deadline, original_deadline_us,
                                             minimum_interval_us))
    {
      if (use_ready_pose && single_pose_slot && lane == 2)
        retire(1, sequence);
      retire(lane, sequence);
      timing.outcome = "expired";
      FrameTrace("pose_wait_skipped,%u,%u\n", lane, sequence);
      ++skipped;
      continue;
    }
    const auto retry_limit_us =
        second_pose_deadline_us ? second_pose_deadline_us : original_deadline_us;
    const bool hold_test_pose =
        test_late_pose && single_pose_slot && lane == 2 && sequence % 17 == 0;
    if (detached[lane] && !(lane == 2 && use_ready_pose && single_pose_slot && !detached[1]))
    {
      retire(lane, sequence);
      timing.outcome = "reader_detached";
      ++skipped;
      continue;
    }
    const auto* frame = hold_test_pose ? nullptr : ready_to_draw(lane, sequence);
    if (frame)
      timing.ready = Microseconds();
    bool late_frame = false;
    bool omit_pose = false;
    while (Clock::now() < due || !frame)
    {
      if (!offscreen)
      {
        const auto poll_start = Microseconds();
        output.ObserveDisplay();
        timing.poll += Microseconds() - poll_start;
      }
      const auto pump_start = Microseconds();
      check_readers();
      if (detached[lane])
      {
        frame = nullptr;
        if (!(lane == 2 && use_ready_pose && single_pose_slot && !detached[1]))
        {
          omit_pose = true;
          break;
        }
      }
      gpu.Reclaim();
      original_gpu.Reclaim();
      if (Clock::now() >= limit || !Pump())
        return manual_close_requested ? 0 : 5;
      timing.pump += Microseconds() - pump_start;
      const auto left = due - Clock::now();
      if (!frame && left <= Clock::duration::zero() && (lane == 2 || second_pose_deadline_us) &&
          !hold_test_pose)
        frame = ready_to_draw(lane, sequence);
      if (use_ready_pose && single_pose_slot && lane == 2 && !frame &&
          left <= Clock::duration::zero() && due < scheduled + period &&
          twin_snakes::PoseFitsBeforeOriginal(Microseconds(), original_deadline_us,
                                              minimum_interval_us))
      {
        if (const auto* earlier_pose = ready_to_draw(1, sequence))
        {
          frame = earlier_pose;
          retire(2, sequence);
          lane = 1;
          timing.lane = lane;
          timing.ready = Microseconds();
          ++earlier_poses_used;
          FrameTrace("earlier_pose_used,%u\n", sequence);
          break;
        }
      }
      if (retry_us && !frame && left <= Clock::duration::zero() && !gpu.LaneDisabled(lane))
      {
        const auto retry_now = Microseconds();
        if (retry_now < retry_us && twin_snakes::PoseFitsBeforeOriginal(
                                        retry_us, retry_limit_us, minimum_interval_us))
        {
          FrameTrace(second_pose_deadline_us ? "first_retry,%u,%llu,%llu\n"
                     : midpoint_retry ? "midpoint_retry,%u,%llu,%llu\n"
                     : single_retry ? "single_retry,%u,%llu,%llu\n"
                                    : "three_retry,%u,%llu,%llu\n",
                     sequence, retry_us, original_deadline_us);
          scheduled = due = Clock::now() + std::chrono::microseconds(retry_us - retry_now);
          timing.deadline = retry_us;
          retried = true;
          retry_us = 0;
          continue;
        }
      }
      if (left <= Clock::duration::zero() && !frame && !late_frame)
      {
        late_frame = true;
        auto& counts = readiness_misses[sequence < 60 ? 0 : sequence < 480 ? 1 : 2];
        if (lane == 0 || !mapping.Ready(0, sequence))
          ++counts.native;
        else
          ++counts.pose;
      }
      // Each original keeps its slot when possible. There is no benefit in
      // waiting for a missing pose once its display opportunity has elapsed.
      const auto* disabled_marker =
          !frame && lane != 0 && gpu.LaneDisabled(lane) ? mapping.Ready(lane, sequence) : nullptr;
      const bool texture_lost = disabled_marker && gpu_marker(lane, *disabled_marker);
      if (lane != 0 && left <= Clock::duration::zero() &&
          (texture_lost || (skip_late_pose && (!frame || due >= scheduled + period))))
      {
        omit_pose = true;
        break;
      }
      if (late_frame)
      {
        const auto wait_start = Microseconds();
        if (!mapping.WaitForFrame(4, 1))
          return 5;
        timing.wait_for_image += Microseconds() - wait_start;
      }
      else
      {
        const auto wait_start = Clock::now();
        timer.Wait(due);
        if (wait_start < due)
        {
          const auto overrun =
              std::chrono::duration_cast<std::chrono::microseconds>(Clock::now() - due);
          timing.wake_overrun = std::max(
              timing.wake_overrun, static_cast<uint64_t>(std::max(int64_t{0}, overrun.count())));
        }
      }
      frame = hold_test_pose ? nullptr : ready_to_draw(lane, sequence);
      if (frame && !timing.ready)
        timing.ready = Microseconds();
    }
    if (use_ready_pose && single_pose_slot && lane == 2)
      retire(1, sequence);
    if (omit_pose || (skip_late_pose && lane != 0 && due >= scheduled + period))
    {
      retire(lane, sequence);
      ++skipped;
      misses += late_frame;
      continue;
    }
    check_readers();
    const bool on_gpu = gpu_marker(lane, *frame);
    const auto pose = on_gpu ? gpu_ready(lane, sequence) : ScheduledGpuPoses::Selection{};
    // Both drawn originals and explicitly retired originals advance the sequence.
    // Only draws count toward the presentation total.
    const unsigned expected_original = ordinary + lost_originals;
    if (continuous && lane == 0 && sequence != expected_original)
    {
      std::fprintf(stderr, "Original frame sequence interrupted at %u, expected %u.\n", sequence,
                   expected_original);
      return 13;
    }
    if (detached[lane] || (on_gpu && !pose))
    {
      if (lane == 0)
      {
        if (!original_gpu.LaneDisabled(1))
          return 5;
        timing.outcome = "original_texture_lost";
        FrameTrace("original_texture_lost,%u\n", sequence);
        ++lost_originals;
        due = std::max(due + period, Clock::now());
      }
      else
      {
        timing.outcome = "pose_unavailable";
      }
      retire(lane, sequence);
      ++skipped;
      continue;
    }
    if (twin_snakes::HoldUnpairedPose(lane, share_poses, original && gpu_marker(0, *original),
                                      on_gpu))
    {
      timing.outcome = "unpaired_cpu_pose";
      FrameTrace("unpaired_cpu_pose,%u,%u\n", lane, sequence);
      retire(lane, sequence);
      ++skipped;
      misses += late_frame;
      continue;
    }
    const auto source_us = frame->source_us;
    {
      const size_t bytes = size_t(frame->height) * frame->stride;
      const auto hash_start = Microseconds();
      const uint64_t hash = pose ? pose.frame->expected_digest :
                            need_image_hash ? XXH3_64bits(frame->Pixels(), bytes) : 0;
      static const bool audit_original = std::getenv("TSOB_AUDIT_ORIGINAL_RGB") != nullptr;
      if (audit_original && !lane && (sequence <= 5 || sequence % 83 == 0))
      {
        uint64_t digest = pose ? pose.frame->expected_digest : 14695981039346656037ull;
        if (!pose)
        {
          for (size_t offset = 0; offset < bytes; ++offset)
            digest =
                (digest ^ std::to_integer<unsigned>(frame->Pixels()[offset])) * 1099511628211ull;
        }
        FrameTrace("original_rgba_digest,%u,%016llx\n", sequence,
                   static_cast<unsigned long long>(digest));
      }
      static const char* capture = std::getenv("TSOB_TEST_ROUTE_IMAGES");
      if (capture && !lane &&
          (sequence == 5230 || sequence == 5300 || sequence == 5410 || sequence == 5470 ||
           sequence == 5540 || sequence == 5650 || sequence == 5790 || sequence == 6140))
      {
        char filename[1024];
        const int size = std::snprintf(filename, sizeof(filename), "%s/original-%u-%ux%u-%u-%u.raw",
                                       capture, sequence, frame->width, frame->height,
                                       frame->stride, static_cast<unsigned>(frame->format));
        if (size > 0 && static_cast<size_t>(size) < sizeof(filename))
        {
          if (auto* file = std::fopen(filename, "wb"))
          {
            std::fwrite(frame->Pixels(), 1, bytes, file);
            std::fclose(file);
          }
        }
      }
      timing.hash = Microseconds() - hash_start;
      const ImageIdentity image{hash, frame->width, frame->height, frame->stride, frame->format};
      // Keep the original's timestamp when the worker has only reproduced that image.
      if (hold_following_original && !pose && lane != 0 && image != previous_original_image &&
          original->width == frame->width && original->height == frame->height &&
          original->stride == frame->stride && original->format == frame->format &&
          std::memcmp(original->Pixels(), frame->Pixels(), bytes) == 0)
      {
        retire(lane, sequence);
        timing.outcome = "matches_next_original";
        FrameTrace("held_following_original,%u,%016llx\n", sequence,
                   static_cast<unsigned long long>(hash));
        ++skipped;
        misses += late_frame;
        continue;
      }
      if (lane != 0 && (drop_expired_midpoint || inject_midpoint_delay))
      {
        const uint64_t next_original_us = original_deadline_us;
        if (inject_midpoint_delay &&
            (sequence == 150 || sequence == 250 || sequence == 350 || sequence == 550))
        {
          const auto until_us = next_original_us + 8'000;
          while (const auto now_us = TrialLongDisplayBus::Microseconds())
          {
            if (now_us >= until_us)
              break;
            timer.Wait(Clock::now() + std::chrono::microseconds(until_us - now_us));
          }
          FrameTrace("injected_midpoint_delay,%u\n", sequence);
        }
        const auto now_us = TrialLongDisplayBus::Microseconds();
        if (!twin_snakes::PoseFitsBeforeOriginal(now_us, next_original_us, minimum_interval_us))
        {
          FrameTrace("midpoint_deadline_missed,%u,%llu,%llu,%u\n", sequence,
                     static_cast<unsigned long long>(now_us),
                     static_cast<unsigned long long>(next_original_us),
                     drop_expired_midpoint ? 1 : 0);
          if (drop_expired_midpoint)
          {
            timing.outcome = "expired";
            retire(lane, sequence);
            ++skipped;
            misses += late_frame;
            continue;
          }
        }
      }
      if (retried && !twin_snakes::PoseFitsBeforeOriginal(Microseconds(), retry_limit_us,
                                                          minimum_interval_us))
      {
        retire(lane, sequence);
        timing.outcome = "expired";
        ++skipped;
        continue;
      }
      if (lane == 0)
        previous_original_image = image;
      const auto log_start = Microseconds();
      FrameTrace("scheduled_image,%u,%u,%llu,%016llx\n", lane, sequence,
                 static_cast<unsigned long long>(frame->guest_ticks),
                 static_cast<unsigned long long>(hash));
      timing.log = Microseconds() - log_start;
    }
    const auto start = TrialLongDisplayBus::Microseconds();
    timing.submit = start;
    if (lane == 0)
    {
      previous_original_aspect = frame->display_aspect;
      FrameTrace("original_aspect,%u,%.9f\n", sequence, previous_original_aspect);
    }
    const HRESULT send =
        draw ? output.Send(*frame, pose, lane, sequence, previous_original_aspect) : S_OK;
    if (twin_snakes::BusyPreviewPose(send, lane, twin_snakes::PreviewPresentFlags({}, lane)))
    {
      timing.send_end = TrialLongDisplayBus::Microseconds();
      timing.outcome = "pose_present_busy";
      FrameTrace("pose_present_busy,%u,%u\n", lane, sequence);
      retire(lane, sequence);
      ++skipped;
      misses += late_frame;
      due = std::max(due + period, Clock::now());
      continue;
    }
    if (FAILED(send))
      return 6;
    if (gpu_name && lane && !pose)
      FrameTrace("cpu_pose_draw,%u,%u\n", lane, sequence);
    const auto end = TrialLongDisplayBus::Microseconds();
    timing.send_end = end;
    previous_send = Clock::now();
    if (!use_source_clock && retime_originals && skip_late_pose && lane == 0)
    {
      const auto delay = previous_send - scheduled;
      if (delay >= period)
      {
        offset += delay;
        ++rebases;
      }
    }
    retire(lane, sequence);
    if (trace_frames)
      FrameTrace("retire_complete,%u,%u,%llu\n", lane, sequence,
                 static_cast<unsigned long long>(TrialLongDisplayBus::Microseconds()));
    if (!offscreen)
    {
      if (trace_frames)
        std::printf("queue,%u,%u,%u\n", output.SubmissionId(), lane, sequence);
      const auto poll_start = Microseconds();
      output.ObserveDisplay();
      timing.observe_after = Microseconds() - poll_start;
    }
    timing.outcome = "submitted";
    const auto submit_log_start = Microseconds();
    FrameTrace("submit,%u,%u,%llu,%llu,%llu,%u\n", lane, sequence,
               static_cast<unsigned long long>(source_us), static_cast<unsigned long long>(start),
               static_cast<unsigned long long>(end), late_frame ? 1 : 0);
    if (buffer_trace && submitted == 0 && !offscreen)
      std::fflush(stdout);
    timing.submit_log = Microseconds() - submit_log_start;
    ++submitted;
    if (lane == 0)
      limit = Clock::now() + stall_timeout;
    ++(lane == 0 ? ordinary : lane == 1 ? early : late);
    if (lane != 0)
      last_pose = sequence;
    misses += late_frame;
    due += period;
    // A delayed frame must not produce a burst of queued presents.
    due = std::max(due, Clock::now());
  }
  const auto tail = Clock::now() + std::chrono::milliseconds(100);
  while (Clock::now() < tail && Pump())
  {
    gpu.Reclaim();
    original_gpu.Reclaim();
    if (!offscreen)
      output.ObserveDisplay();
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  if (!output.Finish())
    return 12;
  mapping.ReportCommit("finished");
  std::printf("gpu_recycled,%u\n", gpu.Recycled());
  std::printf("lost_original_textures,%u\n", lost_originals);
  output.ReportDisplayErrors();
  std::printf("earlier_poses_used,%u\n", earlier_poses_used);
  for (const auto& timing : timings)
  {
    std::printf(
        "slot_timing,%s,%u,%u,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%llu,%"
        "llu,%llu\n",
        timing.outcome, timing.lane, timing.sequence, static_cast<unsigned long long>(timing.begin),
        static_cast<unsigned long long>(timing.original_wait),
        static_cast<unsigned long long>(timing.deadline),
        static_cast<unsigned long long>(timing.ready), static_cast<unsigned long long>(timing.poll),
        static_cast<unsigned long long>(timing.pump),
        static_cast<unsigned long long>(timing.wake_overrun),
        static_cast<unsigned long long>(timing.wait_for_image),
        static_cast<unsigned long long>(timing.hash), static_cast<unsigned long long>(timing.log),
        static_cast<unsigned long long>(timing.submit),
        static_cast<unsigned long long>(timing.send_end),
        static_cast<unsigned long long>(timing.observe_after),
        static_cast<unsigned long long>(timing.submit_log),
        static_cast<unsigned long long>(timing.finish));
  }
  for (unsigned segment = 0; segment < readiness_misses.size(); ++segment)
  {
    const auto counts = readiness_misses[segment];
    std::printf("miss_stages,%u,%u,%u\n", segment, counts.native, counts.pose);
  }
  std::printf("original_deadline_rebases,%u,%lld\n", rebases,
              static_cast<long long>(
                  std::chrono::duration_cast<std::chrono::microseconds>(offset).count()));
  std::printf("compositor_cpu_us,%llu\n",
              static_cast<unsigned long long>((cpu_usage() - cpu_begin) / 10));
  std::printf("skipped_slots,%u\n", skipped);
  std::printf("complete,%u,%u,%u,%u,%u\n", submitted, ordinary, early, late, misses);
  return 0;
}
