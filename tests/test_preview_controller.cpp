#include "../src/preview_controller.h"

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
  return 0;
}
