#pragma once

#include <array>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>

#include <windows.h>

#include "Core/FifoPlayer/FifoDataFile.h"

namespace TrialFifoBootstrap
{
inline bool Enabled()
{
  static const bool enabled = std::getenv("TSOB_SHARED_FIFO_BOOTSTRAP") != nullptr &&
                              std::getenv("TSB_TEST_FIFO_LIVE_MAPPING") != nullptr;
  return enabled;
}

struct State
{
  volatile LONG ready{};
  uint32_t wii{};
  uint32_t fifo_start{}, fifo_end{};
  std::array<u32, FifoDataFile::BP_MEM_SIZE> bp;
  std::array<u32, FifoDataFile::CP_MEM_SIZE> cp;
  std::array<u32, FifoDataFile::XF_MEM_SIZE> xf;
  std::array<u32, FifoDataFile::XF_REGS_SIZE> xf_registers;
  std::array<u8, FifoDataFile::TEX_MEM_SIZE> texture;
};

class Mapping
{
public:
  explicit Mapping(const char* command_mapping)
  {
    if (!command_mapping)
      return;
    const auto name = std::string(command_mapping) + "-bootstrap-v1";
    m_handle = CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(State),
                                  name.c_str());
    if (m_handle)
      m_state =
          static_cast<State*>(MapViewOfFile(m_handle, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(State)));
  }

  Mapping(const Mapping&) = delete;
  Mapping& operator=(const Mapping&) = delete;

  ~Mapping()
  {
    if (m_state)
      UnmapViewOfFile(m_state);
    if (m_handle)
      CloseHandle(m_handle);
  }

  bool Valid() const { return m_state != nullptr; }

  bool Ready() const { return m_state && InterlockedCompareExchange(&m_state->ready, 0, 0) == 1; }

  bool Save(FifoDataFile& file)
  {
    if (!Valid() || file.GetFrameCount() != 1 || Ready())
      return false;
    const auto& frame = file.GetFrame(0);
    m_state->wii = file.GetIsWii();
    m_state->fifo_start = frame.fifoStart;
    m_state->fifo_end = frame.fifoEnd;
    std::memcpy(m_state->bp.data(), file.GetBPMem(), sizeof(m_state->bp));
    std::memcpy(m_state->cp.data(), file.GetCPMem(), sizeof(m_state->cp));
    std::memcpy(m_state->xf.data(), file.GetXFMem(), sizeof(m_state->xf));
    std::memcpy(m_state->xf_registers.data(), file.GetXFRegs(), sizeof(m_state->xf_registers));
    std::memcpy(m_state->texture.data(), file.GetTexMem(), sizeof(m_state->texture));
    InterlockedExchange(&m_state->ready, 1);
    return true;
  }

  std::unique_ptr<FifoDataFile> Load(FifoFrameInfo* stored_frame = nullptr) const
  {
    if (!Ready())
      return {};
    auto file = std::make_unique<FifoDataFile>();
    file->SetIsWii(m_state->wii != 0);
    FifoFrameInfo stub{};
    auto& fifo = stored_frame ? *stored_frame : stub;
    fifo.fifoStart = m_state->fifo_start;
    fifo.fifoEnd = m_state->fifo_end;
    file->AddFrame(fifo);
    std::memcpy(file->GetBPMem(), m_state->bp.data(), sizeof(m_state->bp));
    std::memcpy(file->GetCPMem(), m_state->cp.data(), sizeof(m_state->cp));
    std::memcpy(file->GetXFMem(), m_state->xf.data(), sizeof(m_state->xf));
    std::memcpy(file->GetXFRegs(), m_state->xf_registers.data(), sizeof(m_state->xf_registers));
    std::memcpy(file->GetTexMem(), m_state->texture.data(), sizeof(m_state->texture));
    return file;
  }

private:
  HANDLE m_handle{};
  State* m_state{};
};
} // namespace TrialFifoBootstrap
