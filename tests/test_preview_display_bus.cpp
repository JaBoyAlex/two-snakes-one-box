#define TSOB_TRIAL_FRAME_COUNT 6400
#include "../src/preview/TrialDisplayBus.h"

#include "../src/preview/LiveFifoBoot.h"
#include "../src/preview/PoseReaderExit.h"
#include "../src/preview/TrialPoseStream.h"

#include <future>
#include <string>

static_assert(twin_snakes::IsLiveFifoBoot("twin-snakes-live-fifo:GGSEA4"));
static_assert(!twin_snakes::IsLiveFifoBoot("twin-snakes-live-fifo:GGSEA4.log"));
static_assert(!twin_snakes::IsLiveFifoBoot("twin-snakes-live-fifo:GGSEB4"));
static_assert(!twin_snakes::IsLiveFifoBoot("GGSEA4"));
static_assert(!twin_snakes::IsLiveFifoBoot(""));
static_assert(twin_snakes::HasLiveFifoStream("stream", "mapping"));
static_assert(!twin_snakes::HasLiveFifoStream(nullptr, "mapping"));
static_assert(!twin_snakes::HasLiveFifoStream("stream", ""));
static_assert(twin_snakes::ReplayLane("1") == 1 && twin_snakes::ReplayLane("2") == 2);
static_assert(!twin_snakes::ReplayLane("0") && !twin_snakes::ReplayLane("3"));
static_assert(!twin_snakes::ReplayLane("1x") && !twin_snakes::ReplayLane(" 2"));

int main()
{
  using namespace TrialLongDisplayBus;
  _putenv_s("TSOB_SPARSE_FRAME_BUFFER", "");
  _putenv_s("TSB_TEST_DISPLAY_REUSE_IMAGES", "");
  const auto name = "Local\\tsob-display-test-" + std::to_string(GetCurrentProcessId());
  const auto first = name + TrialPoseStream::Suffix(1);
  const auto replacement = name + TrialPoseStream::Suffix(2);
  PoseReaderExit previous(first.c_str());
  PoseReaderExit current(replacement.c_str());
  if (!PoseReaderExit(replacement.c_str()).Signal(twin_snakes::ReplayLane("2")) ||
      !current.Detached(2) || current.Detached(1) || previous.Detached(2))
    return 20;

  _putenv_s("TSB_TEST_DISPLAY_FRAME_EVENT", "1");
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

  if (producer.FixedDisplayRate() != 0)
    return 40;
  consumer.SetFixedDisplayRate(74889);
  producer.SetFixedDisplayRate(165003);
  if (producer.FixedDisplayRate() != 74889)
    return 41;
  consumer.SetFixedDisplayRate(0);
  if (producer.FixedDisplayRate() != 0)
    return 42;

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
      if (producer.HasReleased(lane, sequence))
        return 6;
      consumer.ReleaseThrough(lane, sequence);
      if (!producer.HasReleased(lane, sequence) || producer.HasReleased(lane, sequence + 1) ||
          producer.HasReleased(LaneCount, sequence) || producer.HasReleased(lane, UINT32_MAX))
        return 7;
    }
  }
  // Fill the original queue and resume retirement before the publisher times out.
  _putenv_s("TSB_TEST_DISPLAY_BUS", name.c_str());
  _putenv_s("TSB_TEST_DISPLAY_LANE", "0");
  constexpr auto first_blocked = 3 * ReusableSlots;
  for (auto sequence = 2 * ReusableSlots; sequence < first_blocked; ++sequence)
  {
    auto* frame = producer.Acquire(0, sequence);
    if (!frame)
      return 50;
    producer.Commit(*frame, sequence);
  }
  if (!consumer.WaitForFrame(0, 0))
    return 51;

  constexpr uint8_t pixels[] = {16, 128, 16, 128};
  auto pending = std::async(std::launch::async, [&] {
    Remember(pixels, 2, 1, 4, 2000);
    Publish(first_blocked);
  });
  const bool blocked = pending.wait_for(std::chrono::milliseconds(30)) ==
                       std::future_status::timeout;
  consumer.ReleaseThrough(0, first_blocked - ReusableSlots);
  pending.get();
  const auto* resumed = consumer.Ready(0, first_blocked);
  if (!blocked || !resumed || resumed->guest_ticks != 2000 || !consumer.WaitForFrame(0, 0))
    return 55;

  // The next original still needs another retired slot. Let it time out.
  constexpr auto lost = first_blocked + 1;
  Remember(pixels, 2, 1, 4, 2100);
  Publish(lost);
  consumer.ReleaseThrough(0, lost - 1);
  // The next original can no longer arrive. The compositor must see the
  // failure as soon as it resumes instead of waiting for that sequence.
  if (consumer.Ready(0, lost) || consumer.WaitForFrame(0, 0))
    return 52;
  const auto ready_event = OpenEventA(SYNCHRONIZE, FALSE, (name + "-frame-ready").c_str());
  if (!ready_event)
    return 53;
  const auto wake = WaitForSingleObject(ready_event, 0);
  CloseHandle(ready_event);
  if (wake != WAIT_OBJECT_0)
    return 54;
  return 0;
}
