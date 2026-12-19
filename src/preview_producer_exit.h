#pragma once

#include <chrono>
#include <string>
#include <windows.h>

namespace twin_snakes
{
// The supervisor signals the event after the producer exits. It can also be watched
// directly so a worker can wait for the first scene even during a long menu session.
class PreviewProducerExit
{
public:
  enum class ProgressWait
  {
    Ready,
    Stopped,
    Timeout,
    Failed,
  };

  explicit PreviewProducerExit(const char* display_mapping, DWORD supervisor_id = 0)
  {
    if (display_mapping && *display_mapping)
    {
      const auto name = std::string(display_mapping) + "-producer-stopped";
      m_event = OpenEventA(SYNCHRONIZE, FALSE, name.c_str());
    }
    if (supervisor_id)
      m_supervisor = OpenProcess(SYNCHRONIZE, FALSE, supervisor_id);
  }

  ~PreviewProducerExit()
  {
    if (m_event)
      CloseHandle(m_event);
    if (m_supervisor)
      CloseHandle(m_supervisor);
  }

  PreviewProducerExit(const PreviewProducerExit&) = delete;
  PreviewProducerExit& operator=(const PreviewProducerExit&) = delete;

  bool IsAvailable() const { return m_event != nullptr; }
  bool HasSupervisor() const { return m_event && m_supervisor; }

  bool WaitForSignal(DWORD timeout_ms) const
  {
    if (HasSupervisor())
    {
      const HANDLE handles[] = {m_event, m_supervisor};
      const DWORD result = WaitForMultipleObjects(2, handles, FALSE, timeout_ms);
      return result == WAIT_OBJECT_0 || result == WAIT_OBJECT_0 + 1;
    }
    const HANDLE handle = m_event ? m_event : m_supervisor;
    return handle && WaitForSingleObject(handle, timeout_ms) == WAIT_OBJECT_0;
  }

  bool IsSignaled() const { return WaitForSignal(0); }

  ProgressWait WaitForProgress(HANDLE ready, DWORD timeout_ms) const
  {
    if (!ready)
      return ProgressWait::Failed;

    HANDLE handles[3];
    DWORD count = 0;
    if (m_event)
      handles[count++] = m_event;
    if (m_supervisor)
      handles[count++] = m_supervisor;
    // Prefer shutdown if readiness and producer exit are signaled together.
    const DWORD ready_result = WAIT_OBJECT_0 + count;
    handles[count++] = ready;
    const DWORD result = WaitForMultipleObjects(count, handles, FALSE, timeout_ms);
    if (result == ready_result)
      return ProgressWait::Ready;
    if (result < ready_result)
      return ProgressWait::Stopped;
    return result == WAIT_TIMEOUT ? ProgressWait::Timeout : ProgressWait::Failed;
  }

  // Notifications may coalesce or still refer to the previous plan. Always
  // check the requested sequence and keep the original deadline across wakes.
  template <typename ReadPlan>
  ProgressWait WaitForPlan(HANDLE ready, std::chrono::steady_clock::time_point deadline,
                           ReadPlan read_plan) const
  {
    using namespace std::chrono;
    if (read_plan())
      return ProgressWait::Ready;
    for (;;)
    {
      const auto now = steady_clock::now();
      if (now >= deadline)
        return ProgressWait::Timeout;
      const auto remaining = ceil<milliseconds>(deadline - now).count();
      const DWORD timeout = remaining >= INFINITE ? INFINITE - 1 : static_cast<DWORD>(remaining);
      const auto result = WaitForProgress(ready, timeout);
      if (result == ProgressWait::Stopped || result == ProgressWait::Failed)
        return result;
      // A publication can race the timeout, even if its signal was lost.
      if (read_plan())
        return ProgressWait::Ready;
      // Windows can return a tick early. Reuse the same absolute deadline.
    }
  }

private:
  HANDLE m_event = nullptr;
  HANDLE m_supervisor = nullptr;
};
}  // namespace twin_snakes
