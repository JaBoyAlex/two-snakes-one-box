#pragma once

#include <algorithm>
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
      : WindowsDeadlineTimer(prefer_high_resolution, prepare_early ? MaxSpinLead : std::chrono::microseconds{})
  {
  }

  WindowsDeadlineTimer(bool prefer_high_resolution, std::chrono::microseconds high_resolution_spin_lead)
      : m_spin_lead(std::clamp(high_resolution_spin_lead, std::chrono::microseconds{}, MaxSpinLead))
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

    if (m_timer)
    {
      using TimerTicks = std::chrono::duration<LONGLONG, std::ratio<1, 10'000'000>>;
      LARGE_INTEGER due{};
      due.QuadPart = -std::chrono::ceil<TimerTicks>(left - m_spin_lead).count();
      if (left <= m_spin_lead ||
          (SetWaitableTimer(m_timer, &due, 0, nullptr, nullptr, FALSE) &&
           WaitForSingleObject(m_timer, INFINITE) == WAIT_OBJECT_0))
      {
        if (m_spin_lead.count() && deadline - Clock::now() <= m_spin_lead)
          SpinUntil(deadline);
        return;
      }

      CloseHandle(m_timer);
      m_timer = nullptr;
      EnableFallback();
    }

    // Keep the fallback's spin margin when early wakeup is enabled. A shorter margin
    // here replaces the spin with more calls to SwitchToThread.
    const auto remaining = deadline - Clock::now();
    if (remaining > std::chrono::milliseconds(2))
      Sleep(1);
    else if (m_spin_lead.count() && remaining <= MaxSpinLead)
      SpinUntil(deadline);
    else if (remaining > Clock::duration::zero())
      SwitchToThread();
  }

private:
  static constexpr auto MaxSpinLead = std::chrono::microseconds(300);

  void EnableFallback() { m_requested_period = timeBeginPeriod(1) == TIMERR_NOERROR; }

  static void SpinUntil(Clock::time_point deadline)
  {
    while (Clock::now() < deadline)
      YieldProcessor();
  }

  const std::chrono::microseconds m_spin_lead;
  HANDLE m_timer = nullptr;
  bool m_requested_period = false;
};
}  // namespace twin_snakes
