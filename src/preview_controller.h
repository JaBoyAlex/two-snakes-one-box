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
  void Reset()
  {
    m_retry.fill(0);
    m_slot = XUSER_MAX_COUNT;
  }

  bool PortChordPressed(WORD buttons)
  {
    constexpr WORD chord = XINPUT_GAMEPAD_LEFT_THUMB | XINPUT_GAMEPAD_RIGHT_THUMB;
    const bool down = (buttons & chord) == chord;
    const bool pressed = down && !m_chord_down;
    m_chord_down = down;
    return pressed;
  }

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
        // Require a release after focus gain, reconnect or switching pads.
        if (slot != m_slot)
          m_chord_down = true;
        m_slot = slot;
        output = state;
        return true;
      }
    }
    m_slot = XUSER_MAX_COUNT;
    output = {};
    return false;
  }

private:
  DWORD m_slot = XUSER_MAX_COUNT;
  bool m_chord_down = true;
  std::array<ULONGLONG, XUSER_MAX_COUNT> m_retry{};
};
}  // namespace twin_snakes
