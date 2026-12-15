#pragma once

#include <string>
#include <windows.h>

namespace twin_snakes
{
// Plan notifications wake one worker to read the latest published sequence.
// A replacement stream has its own mapping and can wake both workers.
class PreviewPosePlanReady
{
public:
  enum class Kind
  {
    PosePlan,
    ReplacementStream,
  };

  explicit PreviewPosePlanReady(const char* mapping, Kind kind = Kind::PosePlan)
  {
    if (mapping && *mapping)
    {
      const bool broadcast = kind == Kind::ReplacementStream;
      const auto name = std::string(mapping) + (broadcast ? "-stream-ready" : "-pose-plan-ready");
      m_event = CreateEventA(nullptr, broadcast, FALSE, name.c_str());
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
