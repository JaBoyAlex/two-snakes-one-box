#pragma once
#include <array>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <optional>
#include <string>

#include "Core/FifoPlayer/FifoDataFile.h"

namespace TrialFifoStream
{
constexpr u32 MAGIC = 0x31584647;
constexpr u32 MAX_BYTES = 32 * 1024 * 1024;
constexpr u32 MAX_UPDATES = 65536;
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;

inline u64 Timestamp()
{
  return std::chrono::duration_cast<std::chrono::microseconds>(Clock::now().time_since_epoch())
      .count();
}

inline std::filesystem::path PacketPath(const std::filesystem::path& root, u32 number)
{
  return root / ("packet-" + std::to_string(number) + ".bin");
}

inline bool Publish(const std::filesystem::path& partial, const std::filesystem::path& complete)
{
  std::error_code status;
  std::filesystem::rename(partial, complete, status);
  return !status;
}

template <typename T> bool Read(std::ifstream& input, T& item)
{
  return static_cast<bool>(input.read(reinterpret_cast<char*>(&item), sizeof(T)));
}

template <typename T> void Write(std::ofstream& output, const T& item)
{
  output.write(reinterpret_cast<const char*>(&item), sizeof(T));
}

inline bool SavePacket(const std::filesystem::path& root, u32 number, u64 source_us,
                       const FifoFrameInfo& frame)
{
  if (frame.fifoData.empty() || frame.fifoData.size() > MAX_BYTES ||
      frame.memoryUpdates.size() > MAX_UPDATES)
    return false;
  const auto name = PacketPath(root, number);
  const auto partial = std::filesystem::path(name).concat(".tmp");
  std::ofstream output(partial, std::ios::binary);
  Write(output, MAGIC);
  Write(output, number);
  Write(output, source_us);
  Write(output, static_cast<u32>(frame.fifoData.size()));
  Write(output, static_cast<u32>(frame.memoryUpdates.size()));
  output.write(reinterpret_cast<const char*>(frame.fifoData.data()), frame.fifoData.size());
  for (const auto& update : frame.memoryUpdates)
  {
    if (update.data.size() > MAX_BYTES)
      return false;
    Write(output, update.fifoPosition);
    Write(output, update.address);
    Write(output, static_cast<u32>(update.type));
    Write(output, static_cast<u32>(update.data.size()));
    output.write(reinterpret_cast<const char*>(update.data.data()), update.data.size());
  }
  output.close();
  return output && Publish(partial, name);
}

struct Packet
{
  FifoFrameInfo frame;
  u64 source_us{};
};

inline std::optional<Packet> ReadPacket(const std::filesystem::path& name, u32 number)
{
  std::error_code error;
  const auto bytes = std::filesystem::file_size(name, error);
  if (error || bytes > MAX_BYTES || bytes < 24)
    return std::nullopt;
  std::ifstream input(name, std::ios::binary);
  u32 magic{}, sequence{}, count{}, size{};
  Packet result;
  if (!Read(input, magic) || magic != MAGIC || !Read(input, sequence) || sequence != number ||
      !Read(input, result.source_us) || !Read(input, size) || !Read(input, count) || size == 0 ||
      size > bytes - 24 || count > MAX_UPDATES)
    return std::nullopt;
  result.frame.fifoData.resize(size);
  if (!input.read(reinterpret_cast<char*>(result.frame.fifoData.data()), size))
    return std::nullopt;
  u32 last_offset = 0;
  for (u32 i = 0; i < count; ++i)
  {
    MemoryUpdate update;
    u32 type{}, data_size{};
    if (!Read(input, update.fifoPosition) || !Read(input, update.address) || !Read(input, type) ||
        !Read(input, data_size) || update.fifoPosition < last_offset ||
        update.fifoPosition > size || data_size > bytes || input.tellg() < 0 ||
        static_cast<u64>(input.tellg()) + data_size > bytes)
      return std::nullopt;
    if (type != 1 && type != 2 && type != 4 && type != 8)
      return std::nullopt;
    update.type = static_cast<MemoryUpdate::Type>(type);
    update.data.resize(data_size);
    if (!input.read(reinterpret_cast<char*>(update.data.data()), data_size))
      return std::nullopt;
    last_offset = update.fifoPosition;
    result.frame.memoryUpdates.push_back(std::move(update));
  }
  if (input.peek() != std::char_traits<char>::eof())
    return std::nullopt;
  return result;
}
} // namespace TrialFifoStream
