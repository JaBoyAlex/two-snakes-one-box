#include "../src/preview_controller.h"
#include "../src/preview/PlaytestInput.h"

int main()
{
  twin_snakes::PreviewController controller;
  XINPUT_STATE state{};
  std::array<DWORD, XUSER_MAX_COUNT> status{};
  status.fill(ERROR_DEVICE_NOT_CONNECTED);
  std::array<unsigned, XUSER_MAX_COUNT> calls{};
  auto read = [&](DWORD slot, XINPUT_STATE* output) {
    ++calls.at(slot);
    output->Gamepad.wButtons = static_cast<WORD>(slot + 1);
    return status.at(slot);
  };

  for (unsigned ms = 0; ms < 1000; ++ms)
    if (controller.Poll(ms, read, state) || state.Gamepad.wButtons)
      return 1;
  if (calls != std::array<unsigned, 4>{4, 4, 4, 4})
    return 2;

  status[2] = ERROR_SUCCESS;
  for (unsigned ms = 1000; ms < 1250; ++ms)
    if (!controller.Poll(ms, read, state) || state.Gamepad.wButtons != 3)
      return 3;
  if (calls != std::array<unsigned, 4>{5, 5, 254, 4})
    return 4;

  // Losing the first connected controller must allow a later one immediately.
  status[2] = ERROR_DEVICE_NOT_CONNECTED;
  status[3] = ERROR_SUCCESS;
  if (!controller.Poll(1250, read, state) || state.Gamepad.wButtons != 4)
    return 5;
  status[3] = ERROR_DEVICE_NOT_CONNECTED;
  if (controller.Poll(1251, read, state) || state.Gamepad.wButtons)
    return 6;

  // A device change or focus gain bypasses the disconnected-slot timeout.
  controller.Reset();
  status[0] = ERROR_GEN_FAILURE;
  if (controller.Poll(1252, read, state))
    return 7;
  status[0] = ERROR_SUCCESS;
  if (!controller.Poll(1252, read, state) || state.Gamepad.wButtons != 1)
    return 8;
  constexpr WORD both = XINPUT_GAMEPAD_LEFT_THUMB | XINPUT_GAMEPAD_RIGHT_THUMB;
  if (controller.PortChordPressed(both) || controller.PortChordPressed(XINPUT_GAMEPAD_LEFT_THUMB) ||
      !controller.PortChordPressed(both) || controller.PortChordPressed(both))
    return 9;
  controller.PortChordPressed(0);
  controller.Reset();
  if (!controller.Poll(1253, read, state) || controller.PortChordPressed(both))
    return 10;
  controller.PortChordPressed(0);
  status[0] = ERROR_DEVICE_NOT_CONNECTED;
  status[1] = ERROR_SUCCESS;
  if (!controller.Poll(1254, read, state) || state.Gamepad.wButtons != 2 ||
      controller.PortChordPressed(both))
    return 11;
  if (controller.PortChordPressed(XINPUT_GAMEPAD_RIGHT_THUMB) ||
      !controller.PortChordPressed(both))
    return 12;

  const auto name = "Local\\tsob-test-input-" + std::to_string(GetCurrentProcessId());
  if (_putenv_s("TSOB_MANUAL_INPUT_BUS", name.c_str()) != 0)
    return 13;
  PreviewPortSwitch display;
  PreviewPortSwitch game;
  if (!display.Available() || !game.Available() || game.Consume() || display.Port())
    return 14;
  display.Request();
  display.Request();
  if (!game.Consume() || game.Consume())
    return 15;
  game.Report(4);
  if (display.Port() != 4)
    return 16;
  display.Request();
  if (!game.Consume())
    return 17;
  game.Report(1);
  if (display.Port() != 1)
    return 18;
  return 0;
}
