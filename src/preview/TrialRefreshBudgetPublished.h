#pragma once

#include "TrialFrameHistory.h"
#include "pose_frame_schedule.h"

class TrialRefreshBudget
{
public:
  using Plan = twin_snakes::PoseFramePlan;

  TrialRefreshBudget(const char* display_name, twin_snakes::PoseFrameSchedule::Config config)
      : m_history(display_name, "-refresh-budget-v2"), m_schedule(config)
  {
  }

  bool EnteredSevereHold() const { return m_schedule.EnteredSevereHold(); }

  bool Publish(unsigned frame, std::uint64_t source_us, std::uint64_t tick, bool restored_clock,
               Plan& result, std::optional<std::uint64_t> repeated, bool smooth_cut,
               unsigned restart, std::uint8_t excluded_lanes)
  {
    if (!m_history.CanPublish(frame))
      return false;

    result = m_schedule.Plan(source_us, tick, restored_clock, repeated, smooth_cut, restart);
    result.flags |= excluded_lanes;
    return m_history.Publish(frame, {result.flags, result.slot});
  }

private:
  TrialFrameHistory m_history;
  twin_snakes::PoseFrameSchedule m_schedule;
};
