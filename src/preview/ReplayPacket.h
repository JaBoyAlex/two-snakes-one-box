#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <optional>
#include <span>
#include <type_traits>
#include <utility>

namespace TrialFifoStream
{
inline constexpr std::uint32_t MAGIC = 0x31584647;
inline constexpr std::uint32_t MAX_UPDATES = 65536;
class Cursor
{
public:
  explicit Cursor(std::span<const std::uint8_t> bytes) : m_remaining(bytes) {}
  std::span<const std::uint8_t> Take(size_t count)
  {
    if (count > m_remaining.size())
      return {};
    const auto piece = m_remaining.first(count);
    m_remaining = m_remaining.subspan(count);
    return piece;
  }
  template <class T> bool ReadValue(T& v)
  {
    static_assert(std::is_unsigned_v<T>);
    const auto bytes = Take(sizeof(v));
    if (bytes.empty())
      return false;
    std::memcpy(&v, bytes.data(), sizeof(v));
    return true;
  }

  bool ReadUpdate(std::uint32_t& position, std::uint32_t& address, std::uint32_t& kind,
                  std::span<const std::uint8_t>& data, std::uint32_t previous, size_t size)
  {
    std::uint32_t length{};
    if (!ReadValue(position) || !ReadValue(address) || !ReadValue(kind) || !ReadValue(length) ||
        position < previous || position > size ||
        (kind != 1 && kind != 2 && kind != 4 && kind != 8))
      return false;
    data = Take(length);
    return data.size() == length;
  }

  std::span<const std::uint8_t> Remaining() const { return m_remaining; }

private:
  std::span<const std::uint8_t> m_remaining;
};

struct SharedPacket
{
  std::span<const std::uint8_t> commands;
  Cursor updates;
  std::uint32_t count;
  std::uint64_t source_us;
};

inline std::optional<SharedPacket> DecodeShared(std::span<const std::uint8_t> bytes,
                                                std::uint32_t sequence)
{
  Cursor input(bytes);
  std::uint32_t magic{}, number{}, length{}, count{};
  std::uint64_t stamp{};
  if (!input.ReadValue(magic) || magic != MAGIC || !input.ReadValue(number) || number != sequence ||
      !input.ReadValue(stamp) || !input.ReadValue(length) || !input.ReadValue(count) ||
      count > MAX_UPDATES)
    return std::nullopt;
  const auto commands = input.Take(length);
  if (commands.empty() || count > input.Remaining().size() / 16 ||
      (!count && !input.Remaining().empty()))
    return std::nullopt;
  return SharedPacket{commands, std::move(input), count, stamp};
}
} // namespace TrialFifoStream
