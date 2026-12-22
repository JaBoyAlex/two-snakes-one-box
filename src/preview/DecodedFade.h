#pragma once

#include "pose_fade.h"

// One decoder state per graphics thread, shared with FIFO playback.
struct DecodedFade
{
  twin_snakes::DecodedPoseFade state;
  unsigned sequence;
  bool midpoint;
};
inline thread_local DecodedFade fade_draw{};
