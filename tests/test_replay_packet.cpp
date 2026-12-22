#include "../src/preview/ReplayPacket.h"

#include <vector>

using namespace TrialFifoStream;

static void Append(std::vector<std::uint8_t>& packet, std::uint32_t value)
{
  for (unsigned i = 0; i < 4; ++i)
    packet.push_back(static_cast<std::uint8_t>(value >> (8 * i)));
}

int main()
{
  std::vector<std::uint8_t> bytes;
  for (auto field : {MAGIC, 5u, 7u, 1u, 3u, 1u})
    Append(bytes, field);
  bytes.insert(bytes.end(), {42, 43, 44});
  for (auto field : {2u, 0x100u, 4u, 2u})
    Append(bytes, field);
  bytes.insert(bytes.end(), {17, 19});
  const auto valid = [](const auto& data) {
    auto packet = DecodeShared(data, 5);
    if (!packet || packet->commands.size() != 3 || packet->commands[2] != 44 ||
        packet->count != 1 || packet->source_us != 0x100000007ull)
      return false;
    std::uint32_t position{}, address{}, kind{};
    std::span<const std::uint8_t> payload;
    return packet->updates.ReadUpdate(position, address, kind, payload, 1, packet->commands.size()) &&
           position == 2 && address == 0x100 && kind == 4 && payload.size() == 2 &&
           payload[0] == 17 && payload[1] == 19 && packet->updates.Remaining().empty();
  };
  if (!valid(bytes) || DecodeShared(bytes, 6))
    return 1;
  for (size_t n = 0; n < bytes.size(); ++n)
  {
    if (valid(std::span<const std::uint8_t>(bytes).first(n)))
      return 2;
  }
  for (auto index : {0, 16, 20, 23})
  {
    auto broken = bytes;
    broken[index] = 255;
    if (DecodeShared(broken, 5))
      return 3;
  }
  for (auto index : {27, 35, 39})
  {
    auto broken = bytes;
    broken[index] = 255;
    auto packet = DecodeShared(broken, 5);
    std::uint32_t position{}, address{}, kind{};
    std::span<const std::uint8_t> payload;
    if (packet && packet->updates.ReadUpdate(position, address, kind, payload, 0, 3))
      return 4;
  }
  auto packet = DecodeShared(bytes, 5);
  std::uint32_t position{}, address{}, kind{};
  std::span<const std::uint8_t> payload;
  if (packet->updates.ReadUpdate(position, address, kind, payload, 3, 3))
    return 5;
  bytes[20] = 0;
  if (DecodeShared(bytes, 5))
    return 6;
  bytes.resize(27);
  return DecodeShared(bytes, 5) ? 0 : 7;
}
