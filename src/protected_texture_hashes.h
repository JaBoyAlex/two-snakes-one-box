#pragma once

#include <array>
#include <atomic>
#include <cstdint>
#include <utility>

namespace twin_snakes
{
// One per video thread. A range may supply a checksum only while every alias
// is read-only in the same tracker epoch. Never retain a proof for another draw.
class ProtectedTextureHashes
{
public:
  void Begin() { m_proof = {}; }

  void Offer(const std::uint8_t* data, std::uint32_t size, std::uint64_t epoch,
             const std::atomic<std::uint64_t>& current)
  {
    m_proof = {data, size, epoch, &current};
  }

  template <typename Hash>
  std::uint64_t Compute(const std::uint8_t* data, std::uint32_t size, std::uint32_t samples,
                        Hash hash)
  {
    const Proof proof = std::exchange(m_proof, Proof{});
    if (size < 65536 || !proof.current || data != proof.data || size != proof.size ||
        proof.current->load(std::memory_order_acquire) != proof.epoch)
      return hash(data, size, samples);

    const auto address = reinterpret_cast<std::uintptr_t>(data);
    const auto key = (address >> 5) ^ (address >> 13) ^ (size >> 9);
    auto& slot = m_entries[key & (m_entries.size() - 1)];
    if (slot.data == data && slot.size == size && slot.samples == samples &&
        slot.epoch == proof.epoch)
      return slot.value;

    const auto value = hash(data, size, samples);
    // A fault during the read invalidates this epoch before the write resumes.
    if (proof.current->load(std::memory_order_acquire) == proof.epoch)
      slot = {data, size, samples, proof.epoch, value};
    return value;
  }

private:
  struct Proof
  {
    const std::uint8_t* data;
    std::uint32_t size;
    std::uint64_t epoch;
    const std::atomic<std::uint64_t>* current;
  };
  struct Entry
  {
    const std::uint8_t* data;
    std::uint32_t size;
    std::uint32_t samples;
    std::uint64_t epoch;
    std::uint64_t value;
  };
  Proof m_proof{};
  std::array<Entry, 256> m_entries{};
};

inline thread_local ProtectedTextureHashes protected_texture_hashes;
}  // namespace twin_snakes
