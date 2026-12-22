#pragma once
#include "camera_cut_history.h"

inline twin_snakes::CameraCutHistory& TrialCameraHistory()
{
  static twin_snakes::CameraCutHistory history;
  return history;
}
