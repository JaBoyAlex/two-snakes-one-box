#pragma once

#include <chrono>
#include <windows.h>
#include <mmsystem.h>

namespace twin_snakes
{
class WindowsDeadlineTimer
{
public:
  using Clock = std::chrono::steady_clock;

  WindowsDeadlineTimer(bool prefer_high_resolution, bool prepare_early)
      : m_prepare_early(prepare_early)
  {
    if (prefer_high_resolution)
    {
      m_timer = CreateWaitableTimerExW(nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                      TIMER_MODIFY_STATE | SYNCHRONIZE);
    }
    if (!m_timer)
      EnableFallback();
  }

  ~WindowsDeadlineTimer()
  {
    if (m_timer)
      CloseHandle(m_timer);
    if (m_requested_period)
      timeEndPeriod(1);
  }

  WindowsDeadlineTimer(const WindowsDeadlineTimer&) = delete;
  WindowsDeadlineTimer& operator=(const WindowsDeadlineTimer&) = delete;

  bool HighResolution() const { return m_timer != nullptr; }
  bool RequestedFallbackPeriod() const { return m_requested_period; }

  void Wait(Clock::time_point deadline)
  {
    const auto left = deadline - Clock::now();
    if (left <= Clock::duration::zero())
      return;

    constexpr auto preparation = std::chrono::microseconds(300);
    const auto lead = m_prepare_early ? preparation : std::chrono::microseconds::zero();
    if (m_timer)
    {
      using TimerTicks = std::chrono::duration<LONGLONG, std::ratio<1, 10'000'000>>;
      LARGE_INTEGER due{};
      due.QuadPart = -std::chrono::ceil<TimerTicks>(left - lead).count();
      if (left <= lead || (SetWaitableTimer(m_timer, &due, 0, nullptr, nullptr, FALSE) &&
                           WaitForSingleObject(m_timer, INFINITE) == WAIT_OBJECT_0))
      {
        if (m_prepare_early && deadline - Clock::now() <= preparation)
          SpinUntil(deadline);
        return;
      }

      CloseHandle(m_timer);
      m_timer = nullptr;
      EnableFallback();
    }

    const auto remaining = deadline - Clock::now();
    if (remaining > std::chrono::milliseconds(2))
      Sleep(1);
    else if (m_prepare_early && remaining <= preparation)
      SpinUntil(deadline);
    else if (remaining > Clock::duration::zero())
      SwitchToThread();
  }

private:
  void EnableFallback() { m_requested_period = timeBeginPeriod(1) == TIMERR_NOERROR; }

  static void SpinUntil(Clock::time_point deadline)
  {
    while (Clock::now() < deadline)
      YieldProcessor();
  }

  const bool m_prepare_early;
  HANDLE m_timer = nullptr;
  bool m_requested_period = false;
};
}  // namespace twin_snakes
