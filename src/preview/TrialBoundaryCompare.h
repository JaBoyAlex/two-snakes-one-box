#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

namespace TrialBoundaryCompare
{
template <typename Word> inline Word Load(const std::uint8_t* data)
{
  Word value;
  std::memcpy(&value, data, sizeof(value));
  return value;
}

template <typename Word> inline Word Difference(const std::uint8_t* left, const std::uint8_t* right)
{
  return Load<Word>(left) ^ Load<Word>(right);
}

template <typename Word>
inline bool EqualEnds(const std::uint8_t* left, const std::uint8_t* right, std::size_t length)
{
  const auto tail = length - sizeof(Word);
  return (Difference<Word>(left, right) | Difference<Word>(left + tail, right + tail)) == 0;
}

inline bool Equal(const std::uint8_t* left, const std::uint8_t* right, std::size_t length)
{
  // The two ends overlap when necessary. Every read stays within the requested range.
  if (length < 8)
  {
    if (length >= 4)
      return EqualEnds<std::uint32_t>(left, right, length);
    if (length >= 2)
      return EqualEnds<std::uint16_t>(left, right, length);
    return length == 0 || *left == *right;
  }
  if (length <= 16)
    return EqualEnds<std::uint64_t>(left, right, length);
  return std::memcmp(left, right, length) == 0;
}
} // namespace TrialBoundaryCompare
