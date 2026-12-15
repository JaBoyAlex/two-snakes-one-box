#include "../src/temporal_camera.h"

#undef NDEBUG
#include <cassert>
#include <limits>

int main()
{
  using twin_snakes::ContinuesTemporalCameraPan;
  using twin_snakes::TemporalCameraStep;

  constexpr TemporalCameraStep first{{-922.0, 0.0, 20.0}, 0.075, 8'100'000};
  constexpr TemporalCameraStep easing{{-910.0, 0.0, 20.0}, 0.076, 8'110'000};

  assert(ContinuesTemporalCameraPan(first, easing));
  assert(!ContinuesTemporalCameraPan({{-100.0, 0.0, 0.0}, 0.005, 8'100'000}, first));
  assert(!ContinuesTemporalCameraPan(easing, first));
  assert(!ContinuesTemporalCameraPan(first, {{910.0, 0.0, 0.0}, 0.070, 8'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{0.0, 0.0, 910.0}, 0.070, 8'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, 0.0, 0.0}, 0.28, 8'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, 0.0, 0.0}, 0.10, 8'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, 0.0, 0.0}, 0.070, 16'200'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, 0.0, 0.0}, 0.070, 0}));
  assert(!ContinuesTemporalCameraPan(first, {{-910.0, 0.0, 20.0}, 0.076, 4'100'000}));
  assert(ContinuesTemporalCameraPan(first, {{-450.0, 0.0, 20.0}, 0.076, 4'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-128.0, 0.0, 0.0}, 0.070, 8'100'000}));

  constexpr double nan = std::numeric_limits<double>::quiet_NaN();
  constexpr double infinity = std::numeric_limits<double>::infinity();
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, 0.0, 0.0}, nan, 8'100'000}));
  assert(!ContinuesTemporalCameraPan(first, {{-900.0, infinity, 0.0}, 0.070, 8'100'000}));
}
