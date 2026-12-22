#pragma once

#include <cstdlib>

namespace TrialRender
{
inline unsigned Scale()
{
  static const unsigned scale = []
  {
    const char* setting = std::getenv("TSOB_CAPTURE_SCALE");
    if (!setting)
      return 1u;
    char* end{};
    const auto value = std::strtoul(setting, &end, 10);
    return end != setting && !*end && value >= 1 && value <= 3 ? static_cast<unsigned>(value) : 1u;
  }();
  return scale;
}
} // namespace TrialRender
