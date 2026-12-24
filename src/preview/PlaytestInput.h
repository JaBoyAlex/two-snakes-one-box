#pragma once

#include <windows.h>

#include <array>
#include <cstdint>
#include <cstdlib>
#include <string>

class PlaytestInput
{
public:
  enum Button : std::uint16_t
  {
    Left = 1,
    Right = 2,
    Down = 4,
    Up = 8,
    Z = 0x10,
    R = 0x20,
    L = 0x40,
    A = 0x100,
    B = 0x200,
    X = 0x400,
    Y = 0x800,
    Start = 0x1000
  };

  struct State
  {
    std::uint16_t buttons = 0;
    std::uint8_t x = 128, y = 128, cx = 128, cy = 128, left = 0, right = 0;
  };

  PlaytestInput()
  {
    const char* name = std::getenv("TSOB_MANUAL_INPUT_BUS");
    if (!name || !*name)
      return;
    m_mapping =
        CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(LONG64), name);
    if (m_mapping)
    {
      const bool created = GetLastError() != ERROR_ALREADY_EXISTS;
      m_state = static_cast<volatile LONG64*>(
          MapViewOfFile(m_mapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(LONG64)));
      if (m_state && created)
        Store({});
    }
  }

  ~PlaytestInput()
  {
    if (m_state)
      UnmapViewOfFile(const_cast<LONG64*>(m_state));
    if (m_mapping)
      CloseHandle(m_mapping);
  }

  PlaytestInput(const PlaytestInput&) = delete;
  PlaytestInput& operator=(const PlaytestInput&) = delete;

  bool Read(State& state) const
  {
    if (!m_state)
      return false;
    const auto bits = static_cast<std::uint64_t>(InterlockedCompareExchange64(m_state, 0, 0));
    if (!bits)
    {
      state = {};
      return true;
    }
    state = {static_cast<std::uint16_t>(bits),      static_cast<std::uint8_t>(bits >> 16),
             static_cast<std::uint8_t>(bits >> 24), static_cast<std::uint8_t>(bits >> 32),
             static_cast<std::uint8_t>(bits >> 40), static_cast<std::uint8_t>(bits >> 48),
             static_cast<std::uint8_t>(bits >> 56)};
    return true;
  }

  void Store(const State& state) const
  {
    if (!m_state)
      return;
    const auto bits = std::uint64_t{state.buttons} | (std::uint64_t{state.x} << 16) |
                      (std::uint64_t{state.y} << 24) | (std::uint64_t{state.cx} << 32) |
                      (std::uint64_t{state.cy} << 40) | (std::uint64_t{state.left} << 48) |
                      (std::uint64_t{state.right} << 56);
    InterlockedExchange64(m_state, static_cast<LONG64>(bits));
  }

private:
  HANDLE m_mapping{};
  volatile LONG64* m_state{};
};

// A short key tap can begin and end between emulated SI polls. Keep one
// pending request outside the packed GameCube input until SI consumes it.
class PreviewPortSwitch
{
public:
  PreviewPortSwitch()
  {
    const char* bus = std::getenv("TSOB_MANUAL_INPUT_BUS");
    if (!bus || !*bus)
      return;
    const auto name = std::string(bus) + "-port-switch";
    m_mapping = CreateFileMappingA(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0,
                                   sizeof(Shared), name.c_str());
    if (m_mapping)
      m_state = static_cast<Shared*>(
          MapViewOfFile(m_mapping, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Shared)));
  }

  ~PreviewPortSwitch()
  {
    if (m_state)
      UnmapViewOfFile(m_state);
    if (m_mapping)
      CloseHandle(m_mapping);
  }

  PreviewPortSwitch(const PreviewPortSwitch&) = delete;
  PreviewPortSwitch& operator=(const PreviewPortSwitch&) = delete;

  bool Available() const { return m_state != nullptr; }
  void Request() const
  {
    if (m_state)
      InterlockedExchange(&m_state->pending, 1);
  }
  bool Consume() const { return m_state && InterlockedExchange(&m_state->pending, 0) != 0; }
  void Report(int port) const
  {
    if (m_state)
      InterlockedExchange(&m_state->port, port);
  }
  int Port() const { return m_state ? InterlockedCompareExchange(&m_state->port, 0, 0) : 0; }

private:
  struct Shared
  {
    LONG pending;
    LONG port;
  };
  HANDLE m_mapping{};
  Shared* m_state{};
};
