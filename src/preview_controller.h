#pragma once

#include <windows.h>
#include <Xinput.h>
#include <array>

namespace twin_snakes
{
// Only cache absence. Connected controllers and transient failures are polled
// every time, and no previous button state survives a disconnect.
class PreviewController
{
public:
  void Reset() { m_retry.fill(0); }

  template <typename Read>
  bool Poll(ULONGLONG now_ms, Read read, XINPUT_STATE& output)
  {
    for (DWORD slot = 0; slot < XUSER_MAX_COUNT; ++slot)
    {
      if (now_ms < m_retry[slot])
        continue;
      XINPUT_STATE state{};
      const DWORD status = read(slot, &state);
      m_retry[slot] = status == ERROR_DEVICE_NOT_CONNECTED ? now_ms + 250 : 0;
      if (status == ERROR_SUCCESS)
      {
        output = state;
        return true;
      }
    }
    output = {};
    return false;
  }

private:
  std::array<ULONGLONG, XUSER_MAX_COUNT> m_retry{};
};
}  // namespace twin_snakes
