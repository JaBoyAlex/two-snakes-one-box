#pragma once

#include <chrono>
#include <cstdint>
#include <thread>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <d3d11.h>
#include <wrl/client.h>
#endif

namespace twin_snakes
{
// Replacement pose workers can submit a burst of draws while the original
// renderer is waiting for its first framebuffer copies. Limit only that burst.
// A timeout is permission to continue replay, never proof of GPU completion.
constexpr bool PacePoseReplay(std::uint32_t segment, std::uint32_t packet)
{
  return segment > 1 && packet < 12;
}

template <typename Pending, typename Now, typename Sleep>
void PollPoseReplay(Pending pending, Now now, Sleep sleep)
{
  using namespace std::chrono_literals;
  const auto deadline = now() + 16ms;
  while (pending())
  {
    const auto current = now();
    if (current >= deadline)
      break;
    const auto remaining = std::chrono::duration_cast<std::chrono::microseconds>(deadline - current);
    if (remaining <= 0us)
      break;
    sleep(remaining < 250us ? remaining : 250us);
  }
}

#ifdef _WIN32
// Private D3D11 preview only. Call on the immediate context's owning worker
// after releasing the packet and publishing its image, including packet zero.
// The original renderer and compositor must never wait on this event.
inline void PacePoseWorker(ID3D11Device* device, ID3D11DeviceContext* context,
                           std::uint32_t segment, std::uint32_t packet)
{
  if (!PacePoseReplay(segment, packet) || !device || !context)
    return;

  const D3D11_QUERY_DESC desc{D3D11_QUERY_EVENT, 0};
  Microsoft::WRL::ComPtr<ID3D11Query> event;
  if (FAILED(device->CreateQuery(&desc, event.GetAddressOf())))
    return;

  context->End(event.Get());
  context->Flush();
  PollPoseReplay(
      [&] { return context->GetData(event.Get(), nullptr, 0, D3D11_ASYNC_GETDATA_DONOTFLUSH) == S_FALSE; },
      [] { return std::chrono::steady_clock::now(); },
      [](auto delay) { std::this_thread::sleep_for(delay); });
}
#endif
}  // namespace twin_snakes
