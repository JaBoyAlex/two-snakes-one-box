#include "../src/camera_cut_history.h"

#undef NDEBUG
#include <atomic>
#include <cassert>
#include <thread>

int main()
{
  using twin_snakes::CameraCutHistory;
  CameraCutHistory history;
  assert(!history.FirstBetween(0, 2));
  history.Reset(10);
  assert(!history.FirstBetween(9, 20));
  assert(history.FirstBetween(10, 20) == 0);
  assert(history.Record(20));
  assert(history.Record(20));
  assert(history.FirstBetween(10, 20) == 20);
  assert(history.FirstBetween(20, 25) == 0);

  for (std::uint64_t tick = 30; tick <= 1'000'000; tick += 10)
  {
    constexpr auto span = 10 * CameraCutHistory::Capacity;
    const auto oldest = tick > 10 + span ? tick - span : 10;
    assert(history.Record(tick));
    assert(!history.FirstBetween(oldest - 1, tick));
    assert(history.FirstBetween(oldest, tick) == oldest + 10);
    assert(history.FirstBetween(tick - 10, tick) == tick);
    assert(history.FirstBetween(tick - 9, tick - 1) == 0);
  }

  assert(!history.Record(10));
  assert(!history.Ready());
  assert(!history.FirstBetween(100, 110));
  history.Reset(100);
  assert(history.Record(110));
  assert(history.FirstBetween(100, 111) == 110);
  history.Invalidate();
  assert(!history.FirstBetween(100, 111));
  history.Reset(100);
  assert(history.FirstBetween(100, 111) == 0);
  history.Reset(2'000'000);
  assert(!history.FirstBetween(100, 111));
  assert(history.Record(2'000'010));
  assert(history.FirstBetween(2'000'000, 2'000'010) == 2'000'010);
  assert(!history.FirstBetween(2'000'010, 2'000'000));

  CameraCutHistory concurrent;
  concurrent.Reset(1);
  assert(concurrent.Record(2));
  std::atomic<std::uint64_t> latest{2};
  std::thread writer([&] {
    for (std::uint64_t tick = 3; tick <= 100'000; ++tick)
    {
      assert(concurrent.Record(tick));
      latest.store(tick);
    }
  });
  for (std::uint64_t tick = latest.load(); tick < 100'000; tick = latest.load())
  {
    const auto cut = concurrent.FirstBetween(tick - 1, tick);
    assert(!cut || *cut == tick);
  }
  writer.join();
}
