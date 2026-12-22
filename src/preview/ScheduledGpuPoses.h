#pragma once

#include "PoseGpuBus.h"

#include <d3d11_1.h>
#include <dxgi1_2.h>
#include <wrl/client.h>

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>

class ScheduledGpuPoses
{
public:
  struct Texture
  {
    Microsoft::WRL::ComPtr<ID3D11Texture2D> image;
    Microsoft::WRL::ComPtr<ID3D11ShaderResourceView> view;
    Microsoft::WRL::ComPtr<IDXGIKeyedMutex> key;
    HANDLE handle{};
    bool acquired{};
    bool drawn{};

    ~Texture()
    {
      if (handle)
        CloseHandle(handle);
    }
  };

  bool Init(const char* name, ID3D11Device* device, unsigned lanes = PoseGpu::LaneCount,
            unsigned lane_base = 1)
  {
    if (!name || !device || !lanes || lanes > PoseGpu::LaneCount)
      return false;
    auto bus = std::make_unique<PoseGpu::Bus>(name, true);
    if (!bus->data || !bus->event)
      return false;
    auto textures = std::make_unique<TexturePool>();

    Microsoft::WRL::ComPtr<IDXGIDevice> interop;
    Microsoft::WRL::ComPtr<IDXGIAdapter> adapter;
    DXGI_ADAPTER_DESC adapter_desc{};
    if (FAILED(device->QueryInterface(IID_PPV_ARGS(interop.GetAddressOf()))) ||
        FAILED(interop->GetAdapter(adapter.GetAddressOf())) ||
        FAILED(adapter->GetDesc(&adapter_desc)))
      return false;

    D3D11_TEXTURE2D_DESC desc{};
    desc.Width = PoseGpu::Width;
    desc.Height = PoseGpu::Height;
    desc.MipLevels = desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE;
    desc.MiscFlags = D3D11_RESOURCE_MISC_SHARED_NTHANDLE | D3D11_RESOURCE_MISC_SHARED_KEYEDMUTEX;
    for (unsigned lane = 0; lane < lanes; ++lane)
    {
      for (unsigned index = 0; index < PoseGpu::SlotsPerLane; ++index)
      {
        auto& texture = (*textures)[lane][index];
        Microsoft::WRL::ComPtr<IDXGIResource1> resource;
        if (FAILED(device->CreateTexture2D(&desc, nullptr, texture.image.GetAddressOf())))
          return false;
        if (FAILED(texture.image.As(&texture.key)) || FAILED(texture.image.As(&resource)) ||
            FAILED(device->CreateShaderResourceView(texture.image.Get(), nullptr,
                                                    texture.view.GetAddressOf())) ||
            FAILED(resource->CreateSharedHandle(
                nullptr, DXGI_SHARED_RESOURCE_READ | DXGI_SHARED_RESOURCE_WRITE, nullptr,
                &texture.handle)))
          return false;
        bus->data->lanes[lane][index].texture = reinterpret_cast<uintptr_t>(texture.handle);
        if (lane == 0 && index == 0 && std::getenv("TSOB_TEST_REJECT_SHARED_POSE_POOL"))
        {
          std::puts("shared_pool_fixture_rejected_after_handle");
          return false;
        }
      }
    }
    bus->data->adapter = adapter_desc.AdapterLuid;
    bus->data->consumer = GetCurrentProcessId();
    m_textures = std::move(textures);
    m_bus = std::move(bus);
    m_lanes = lanes;
    m_lane_base = lane_base;
    InterlockedExchange(&m_bus->data->ready, 1);
    return true;
  }

  struct Selection
  {
    Texture* texture{};
    const PoseGpu::Slot* frame{};
    explicit operator bool() const { return texture != nullptr; }
  };

  Selection Ready(unsigned lane, uint32_t sequence)
  {
    if (!m_bus || !lane || lane > m_lanes || m_disabled[lane - 1])
      return {};
    const auto index = lane - 1;
    for (unsigned slot = 0; slot < PoseGpu::SlotsPerLane; ++slot)
    {
      auto& frame = m_bus->data->lanes[index][slot];
      if (InterlockedCompareExchange(&frame.state, 0, 0) != PoseGpu::SlotPending ||
          frame.sequence != sequence)
        continue;
      auto& texture = (*m_textures)[index][slot];
      if (sequence == 2 && (m_lane_base == 0 || lane == 1) &&
          std::getenv("TSOB_TEST_FAIL_SHARED_FRAME"))
      {
        Disable(index, "injected-key-loss");
        return {};
      }
      if (sequence == 5 && m_lane_base == 1 && lane == 2 && std::getenv("TSOB_TEST_FAIL_LATE_POSE"))
      {
        Disable(index, "injected-late-key-loss");
        return {};
      }
      return Acquire(index, texture) ? Selection{&texture, &frame} : Selection{};
    }
    return {};
  }

  void RetireThrough(unsigned lane, unsigned sequence)
  {
    if (!m_bus || !lane || lane > m_lanes)
      return;
    auto& watermark = m_retired[lane - 1];
    watermark = std::max(watermark, static_cast<int>(sequence));
    Reclaim();
  }

  bool LaneDisabled(unsigned lane) const { return lane && lane <= m_lanes && m_disabled[lane - 1]; }

  void DisableLane(unsigned lane)
  {
    if (m_bus && lane && lane <= m_lanes)
      Disable(lane - 1, "reader-exit");
  }

  void Reclaim()
  {
    if (!m_bus)
      return;
    for (unsigned lane = 0; lane < m_lanes; ++lane)
    {
      if (m_disabled[lane])
      {
        BlockFreeSlots(lane);
        continue;
      }
      for (unsigned slot = 0; slot < PoseGpu::SlotsPerLane && !m_disabled[lane]; ++slot)
      {
        auto& frame = m_bus->data->lanes[lane][slot];
        auto& texture = (*m_textures)[lane][slot];
        if (InterlockedCompareExchange(&frame.state, 0, 0) != PoseGpu::SlotPending ||
            static_cast<int>(frame.sequence) > m_retired[lane] || !Acquire(lane, texture))
          continue;

        if (texture.key->ReleaseSync(0) != S_OK)
        {
          texture.acquired = false;
          Disable(lane, "key-release");
          break;
        }
        if (TrialCaptureLimits::TraceFrames())
          std::printf("gpu_retired,%u,%u,%u\n", lane + m_lane_base, frame.sequence, texture.drawn);
        texture.acquired = false;
        texture.drawn = false;
        ++m_recycled;
        InterlockedExchange(&frame.state, PoseGpu::SlotFree);
      }
    }
  }

  unsigned Recycled() const { return m_recycled; }

private:
  void BlockFreeSlots(unsigned index)
  {
    // Writers only accept SlotFree. Leave a copy that was already in progress
    // alone, and block its slot if the writer later returns it to SlotFree.
    constexpr LONG blocked = -1;
    for (auto& frame : m_bus->data->lanes[index])
      InterlockedCompareExchange(&frame.state, blocked, PoseGpu::SlotFree);
  }

  void Disable(unsigned index, const char* reason)
  {
    if (m_disabled[index])
      return;
    m_disabled[index] = true;
    BlockFreeSlots(index);
    for (auto& texture : (*m_textures)[index])
    {
      if (texture.acquired)
      {
        texture.key->ReleaseSync(0);
        texture.acquired = false;
      }
    }
    std::printf("gpu_lane_disabled,%u,%s\n", index + m_lane_base, reason);
  }

  bool Acquire(unsigned index, Texture& texture)
  {
    if (texture.acquired)
      return true;
    const auto result = texture.key->AcquireSync(1, 0);
    if (result == S_OK)
      texture.acquired = true;
    else if (result != WAIT_TIMEOUT)
      Disable(index, result == WAIT_ABANDONED ? "key-abandoned" : "key-acquire");
    return texture.acquired;
  }

  unsigned m_lanes = 0;
  unsigned m_lane_base = 1;
  std::unique_ptr<PoseGpu::Bus> m_bus;
  using TexturePool = std::array<std::array<Texture, PoseGpu::SlotsPerLane>, PoseGpu::LaneCount>;
  std::unique_ptr<TexturePool> m_textures;
  std::array<int, PoseGpu::LaneCount> m_retired{-1, -1};
  unsigned m_recycled{};
  std::array<bool, PoseGpu::LaneCount> m_disabled{};
};
