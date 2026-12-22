#pragma once

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <locale>

namespace twin_snakes
{
// Copy into the first queued packet. The producer can advance while the
// writer is publishing the segment, so never read live counters there.
struct PoseSegmentStart
{
  std::uint32_t original;
  std::uint64_t guest_tick;

  // Writer thread only, before making the bootstrap or packet zero visible.
  // A failed publication must retire the optional stream.
  template <typename PublishFile>
  bool PublishOffset(const std::filesystem::path& root, PublishFile publish) const
  {
    const auto pending = root / "segment-offset.tmp";
    std::ofstream metadata(pending);
    metadata.imbue(std::locale::classic());
    metadata << original << '\n';
    metadata.close();
    return metadata && publish(pending, root / "segment-offset");
  }
};
}
