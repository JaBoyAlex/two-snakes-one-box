#pragma once

#include "PoseGpuBus.h"
#include "VideoCommon/VideoCommon.h"
#include "VideoCommon/AbstractTexture.h"

#include "VideoBackends/D3D/D3DBase.h"
#include "VideoBackends/D3D/DXTexture.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace PoseGpu
{
inline bool TraceXfbOffer(uint32_t sequence)
{
  static const bool trace = std::getenv("TSOB_QA_TRACE_XFB_OFFER") != nullptr;
  return trace && sequence != UINT32_MAX;
}

class Writer
{
public:
  Writer(const char* name, unsigned lane, APIType api) : m_bus(name, false), m_lane(lane)
  {
    if (api != APIType::D3D || !m_bus.data || !m_lane || m_lane > LaneCount ||
        InterlockedCompareExchange(&m_bus.data->ready, 0, 0) != 1 || !SameAdapter())
      return;

    const auto import_start = TraceSharedCopyStages() ? Timestamp() : 0;
    HANDLE consumer = OpenProcess(PROCESS_DUP_HANDLE, FALSE, m_bus.data->consumer);
    if (!consumer)
      return;

    bool imported = true;
    for (size_t i = 0; imported && i < SlotsPerLane; ++i)
    {
      const auto handle = reinterpret_cast<HANDLE>(m_bus.data->lanes[m_lane - 1][i].texture);
      HANDLE duplicate{};
      if (!DuplicateHandle(consumer, handle, GetCurrentProcess(), &duplicate, 0, FALSE,
                           DUPLICATE_SAME_ACCESS))
      {
        imported = false;
        break;
      }
      imported = ImportD3d(duplicate, m_d3d_surfaces[i]);
      CloseHandle(duplicate);
    }
    CloseHandle(consumer);
    m_valid = imported;
    if (import_start)
      std::fprintf(stderr, "[pose shared import] lane=%u us=%llu\n", m_lane,
                   static_cast<unsigned long long>(Timestamp() - import_start));
    if (m_valid)
      std::fprintf(stderr, "[pose gpu] imported lane=%u slots=%u api=D3D11\n", lane, SlotsPerLane);
  }

  bool Offer(const AbstractTexture* texture, uint32_t sequence, uint64_t source_us)
  {
    if (!m_valid || !texture || texture->GetWidth() != Width || texture->GetHeight() != Height ||
        texture->GetConfig().samples != 1 || m_last_sequence == sequence)
    {
      if (TraceXfbOffer(sequence))
        std::fprintf(stderr, "[pose offer gate] sequence=%u valid=%u samples=%u duplicate=%u\n",
                     sequence, m_valid, texture ? texture->GetConfig().samples : 0,
                     m_last_sequence == sequence);
      return false;
    }

    auto* d3d_source = static_cast<const DX11::DXTexture*>(texture)->GetD3DTexture();
    if (!d3d_source)
      return false;
    const bool audit = m_audit && (sequence <= 5 || sequence % 83 == 0);
    const auto digest = audit ? AuditD3d(d3d_source) : 0;
    if (audit && !digest)
    {
      if (TraceXfbOffer(sequence))
        std::fprintf(stderr, "[pose offer audit failed] sequence=%u\n", sequence);
      return false;
    }
    if (m_audit && sequence <= 5)
      std::fprintf(stderr, "[pose gpu startup audit] lane=%u sequence=%u digest=%016llx\n", m_lane,
                   sequence, digest);

    auto& lane = m_bus.data->lanes[m_lane - 1];
    unsigned free_slots = 0;
    for (size_t i = 0; i < lane.size(); ++i)
    {
      auto& slot = lane[i];
      if (InterlockedCompareExchange(&slot.state, SlotWriting, SlotFree) != SlotFree)
        continue;

      ++free_slots;
      const bool copied = CopyD3d(d3d_source, m_d3d_surfaces[i], sequence);
      if (!copied)
      {
        InterlockedExchange(&slot.state, SlotFree);
        if (!m_valid)
          return false;
        continue;
      }

      slot.sequence = sequence;
      slot.source_us = source_us;
      slot.producer_us = Timestamp();
      slot.expected_digest = digest;
      m_last_sequence = sequence;
      InterlockedExchange(&slot.state, SlotPending);
      return true;
    }
    if (TraceXfbOffer(sequence))
      std::fprintf(stderr, "[pose offer no copy] sequence=%u available_slots=%u\n", sequence,
                   free_slots);
    return false;
  }

private:
  struct D3dSurface
  {
    Microsoft::WRL::ComPtr<ID3D11Texture2D> texture;
    Microsoft::WRL::ComPtr<IDXGIKeyedMutex> key;
  };

  static bool TraceSharedCopyStages()
  {
    static const bool enabled = std::getenv("TSOB_QA_XFB_STAGE_METRICS") != nullptr;
    return enabled;
  }

  bool SameAdapter() const
  {
    using namespace DX11;
    if (!D3D::device1 || !D3D::context)
      return false;
    Microsoft::WRL::ComPtr<IDXGIDevice> dxgi;
    Microsoft::WRL::ComPtr<IDXGIAdapter> adapter;
    DXGI_ADAPTER_DESC desc{};
    return SUCCEEDED(D3D::device1.As(&dxgi)) &&
           SUCCEEDED(dxgi->GetAdapter(adapter.GetAddressOf())) &&
           SUCCEEDED(adapter->GetDesc(&desc)) &&
           !std::memcmp(&desc.AdapterLuid, &m_bus.data->adapter, sizeof(desc.AdapterLuid));
  }

  static bool ImportD3d(HANDLE handle, D3dSurface& surface)
  {
    if (FAILED(DX11::D3D::device1->OpenSharedResource1(
            handle, IID_PPV_ARGS(surface.texture.GetAddressOf()))) ||
        FAILED(surface.texture.As(&surface.key)))
      return false;
    D3D11_TEXTURE2D_DESC desc{};
    surface.texture->GetDesc(&desc);
    return desc.Width == Width && desc.Height == Height &&
           desc.Format == DXGI_FORMAT_R8G8B8A8_UNORM && desc.MipLevels == 1 &&
           desc.ArraySize == 1 && desc.SampleDesc.Count == 1;
  }

  bool CopyD3d(ID3D11Texture2D* source, D3dSurface& surface, uint32_t sequence)
  {
    if (!source)
      return false;
    D3D11_TEXTURE2D_DESC desc{};
    source->GetDesc(&desc);
    const bool rgba = desc.Format == DXGI_FORMAT_R8G8B8A8_UNORM ||
                      desc.Format == DXGI_FORMAT_R8G8B8A8_TYPELESS ||
                      desc.Format == DXGI_FORMAT_R8G8B8A8_UNORM_SRGB;
    if (!rgba || desc.Width != Width || desc.Height != Height || desc.ArraySize != 1 ||
        desc.MipLevels != 1 || desc.SampleDesc.Count != 1)
    {
      if (TraceXfbOffer(sequence))
        std::fprintf(
            stderr,
            "[pose offer resource] sequence=%u format=%u size=%ux%u layers=%u mips=%u samples=%u\n",
            sequence, static_cast<unsigned>(desc.Format), desc.Width, desc.Height, desc.ArraySize,
            desc.MipLevels, desc.SampleDesc.Count);
      return false;
    }

    const bool trace = TraceSharedCopyStages();
    const auto acquire_start = trace ? Timestamp() : 0;
    const auto status = surface.key->AcquireSync(0, 0);
    const auto copy_start = trace ? Timestamp() : 0;
    if (trace && copy_start - acquire_start >= 10'000)
      std::fprintf(stderr, "[pose shared acquire] lane=%u original=%u us=%llu status=%ld\n",
                   m_lane, sequence, static_cast<unsigned long long>(copy_start - acquire_start),
                   status);
    if (status != S_OK && TraceXfbOffer(sequence))
      std::fprintf(stderr, "[pose offer mutex] sequence=%u status=%ld\n", sequence, status);
    if (status == WAIT_TIMEOUT)
      return false;
    if (status != S_OK)
    {
      m_valid = false;
      return false;
    }

    DX11::D3D::context->CopyResource(surface.texture.Get(), source);
    const auto flush_start = trace ? Timestamp() : 0;
    DX11::D3D::context->Flush();
    const auto release_start = trace ? Timestamp() : 0;
    const auto released = surface.key->ReleaseSync(1);
    if (trace)
    {
      const auto end = Timestamp();
      if (end - copy_start >= 10'000)
      {
        std::fprintf(stderr, "[pose shared copy] lane=%u original=%u copy_us=%llu flush_us=%llu "
                             "release_us=%llu\n",
                     m_lane, sequence, static_cast<unsigned long long>(flush_start - copy_start),
                     static_cast<unsigned long long>(release_start - flush_start),
                     static_cast<unsigned long long>(end - release_start));
      }
    }
    if (released != S_OK)
    {
      m_valid = false;
      return false;
    }
    return true;
  }

  uint64_t AuditD3d(ID3D11Texture2D* source)
  {
    if (!source)
      return 0;
    if (!m_d3d_audit)
    {
      D3D11_TEXTURE2D_DESC desc{};
      source->GetDesc(&desc);
      desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
      desc.BindFlags = desc.MiscFlags = 0;
      desc.Usage = D3D11_USAGE_STAGING;
      desc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
      if (FAILED(DX11::D3D::device->CreateTexture2D(&desc, nullptr, m_d3d_audit.GetAddressOf())))
        return 0;
    }
    auto& context = DX11::D3D::context;
    context->CopyResource(m_d3d_audit.Get(), source);
    D3D11_MAPPED_SUBRESOURCE mapped{};
    if (FAILED(context->Map(m_d3d_audit.Get(), 0, D3D11_MAP_READ, 0, &mapped)))
      return 0;
    uint64_t digest = 14695981039346656037ull;
    const auto* pixels = static_cast<const unsigned char*>(mapped.pData);
    for (unsigned y = 0; y < Height; ++y)
      for (unsigned x = 0; x < Width * 4; ++x)
        digest = (digest ^ pixels[y * mapped.RowPitch + x]) * 1099511628211ull;
    context->Unmap(m_d3d_audit.Get(), 0);
    return digest;
  }

  Bus m_bus;
  std::array<D3dSurface, SlotsPerLane> m_d3d_surfaces;
  Microsoft::WRL::ComPtr<ID3D11Texture2D> m_d3d_audit;
  unsigned m_lane{};
  uint32_t m_last_sequence = UINT32_MAX;
  const bool m_audit = std::getenv("TSOB_POSE_GPU_AUDIT") != nullptr;
  bool m_valid = false;
};
} // namespace PoseGpu
