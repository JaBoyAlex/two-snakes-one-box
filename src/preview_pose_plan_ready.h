#pragma once

#include <string>
#include <windows.h>

namespace twin_snakes
{
// One pose worker waits on this event. The published sequence is the source of truth,
// since Windows can coalesce two notifications before the worker reads the plan.
class PreviewPosePlanReady
{
public:
  explicit PreviewPosePlanReady(const char* display_mapping)
  {
    if (display_mapping && *display_mapping)
    {
      const auto name = std::string(display_mapping) + "-pose-plan-ready";
      m_event = CreateEventA(nullptr, FALSE, FALSE, name.c_str());
    }
  }

  ~PreviewPosePlanReady()
  {
    if (m_event)
      CloseHandle(m_event);
  }

  PreviewPosePlanReady(const PreviewPosePlanReady&) = delete;
  PreviewPosePlanReady& operator=(const PreviewPosePlanReady&) = delete;

  HANDLE Handle() const { return m_event; }

  bool Notify() const { return m_event && SetEvent(m_event); }

private:
  HANDLE m_event = nullptr;
};
}  // namespace twin_snakes
