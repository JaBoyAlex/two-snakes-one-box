#define TSOB_TRIAL_FRAME_COUNT 6400
#include "../src/preview/TrialDisplayBus.h"

#include <string>

int main()
{
  using namespace TrialLongDisplayBus;
  _putenv_s("TSOB_SPARSE_FRAME_BUFFER", "");
  _putenv_s("TSB_TEST_DISPLAY_REUSE_IMAGES", "");
  const auto name = "Local\\tsob-display-test-" + std::to_string(GetCurrentProcessId());
  Mapping consumer(name.c_str(), true);
  if (!consumer.Valid() || !consumer.Reusing())
    return 1;
  Mapping duplicate(name.c_str(), true);
  if (duplicate.Valid() || duplicate.Acquire(0, 0))
    return 2;
  Mapping producer(name.c_str(), false);
  if (!producer.Valid() || !producer.Reusing() || producer.Acquire(LaneCount, 0) ||
      producer.PreparePayload(LaneCount, 0, 1) || producer.PreparePayload(0, 0, Storage + 1) ||
      consumer.Ready(LaneCount, 0))
    return 3;

  // Exercise every slot, then wrap it. A stale sequence must never read the
  // following frame sharing its slot.
  for (unsigned sequence = 0; sequence < 2 * ReusableSlots; ++sequence)
  {
    for (unsigned lane = 0; lane < LaneCount; ++lane)
    {
      auto* frame = producer.Acquire(lane, sequence);
      if (!frame || consumer.Ready(lane, sequence) ||
          !producer.PreparePayload(lane, sequence, 4))
        return 4;
      frame->guest_ticks = 1000 + sequence;
      frame->Pixels()[3] = static_cast<std::byte>(lane + sequence);
      producer.Commit(*frame, sequence);
      const auto* visible = consumer.Ready(lane, sequence);
      if (!visible || visible->guest_ticks != 1000 + sequence ||
          visible->Pixels()[3] != static_cast<std::byte>(lane + sequence) ||
          (sequence >= ReusableSlots && consumer.Ready(lane, sequence - ReusableSlots)))
        return 5;
      consumer.ReleaseThrough(lane, sequence);
    }
  }
  return 0;
}
