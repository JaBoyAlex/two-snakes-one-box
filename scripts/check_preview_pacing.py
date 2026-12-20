"""Measure actual compositor submissions between two original frames in a private preview trace."""

import argparse
from bisect import bisect_left
import csv
import json
import math
from pathlib import Path


def cpu_profile(rows, start, end, guest_seconds, slow_window):
    # Each sample records host us, a polled guest tick, then cumulative process
    # seconds for the producer, compositor and two workers. The polled guest
    # tick can be stale, so align the counters on original publication times.
    samples = []
    columns = None
    for row in rows:
        if len(row) < 6:
            raise ValueError("incomplete four-process CPU sample")
        if columns is None:
            columns = len(row)
        if columns not in (6, 9) or len(row) != columns:
            raise ValueError("inconsistent CPU counter layout")
        point = (int(row[0]), *map(float, row[2:]))
        if not all(math.isfinite(v) and v >= 0 for v in point):
            raise ValueError("invalid CPU counter")
        if samples and (point[0] <= samples[-1][0] or any(a < b for a, b in zip(point, samples[-1]))):
            raise ValueError("CPU samples went backwards")
        samples.append(point)

    def at(t):
        if not samples or not samples[0][0] <= t <= samples[-1][0]:
            raise ValueError("CPU samples do not cover the selected originals")
        i = bisect_left(samples, t, key=lambda p: p[0])
        if samples[i][0] == t:
            return samples[i][1:]
        a, b = samples[i - 1], samples[i]
        fraction = (t - a[0]) / (b[0] - a[0])
        return [x + (y - x) * fraction for x, y in zip(a[1:], b[1:])]

    def delta(left, right):
        return [b - a for a, b in zip(at(left), at(right))]

    # GetSystemTimes supplies idle, kernel (including idle), and user seconds.
    # Compare on host time so a guest slowdown cannot inflate the load estimate.
    def load(left, right):
        values = delta(left, right)
        idle, kernel, user = values[4:]
        processes = sum(values[:4])
        scale = 1e6 / (right - left)
        return dict(producer=round(values[0] * scale, 3),
                    preview=round(processes * scale, 3),
                    outside_preview=round((kernel + user - idle - processes) * scale, 3))

    costs = [v * 1000 / guest_seconds for v in delta(start, end)[:4]]
    result = {"cpu_ms_per_guest_second": dict(producer=round(costs[0], 2),
                                               combined=round(sum(costs), 2))}
    if columns == 9 and slow_window:
        # A long polling stall can smear a load spike across the whole window.
        widest = max(b[0] - a[0] for a, b in zip(samples, samples[1:])
                     if a[0] < end and b[0] > start)
        result["max_cpu_sample_gap_us"] = widest
        if widest <= 200_000:
            result["cpu_seconds_per_host_second"] = dict(
                interval=load(start, end), slowest_half_second=load(*slow_window))
    return result


def measure(rows, first, last, cpu=None):
    if first < 0 or last <= first:
        raise ValueError("select at least two consecutive originals")
    ticks, slots, originals, submissions = {}, {}, [], []
    present_calls = []
    pending = None
    drained = summary = None
    previous_lane = 0
    for row in rows:
        if not row:
            continue
        if row[0] == "scheduled_image" and row[1] == "0":
            sequence, tick = map(int, row[2:4])
            if sequence in ticks:
                raise ValueError("duplicate original image")
            ticks[sequence] = tick
        elif row[0] == "held_restored_clock" and first < int(row[1]) <= last:
            raise ValueError("selected interval crosses a restored clock")
        elif row[0] == "original_grid_slot":
            sequence, slot = map(int, row[1:])
            if sequence in slots:
                raise ValueError("duplicate grid slot")
            slots[sequence] = slot
        elif row[0] == "present_call":
            if pending is not None or len(row) < 6 or row[5] != "00000000":
                raise ValueError("duplicate or unsuccessful Present call")
            pending = tuple(map(int, row[1:5]))
        elif row[0] == "submit":
            lane, sequence, source, start, end, late = map(int, row[1:])
            if (drained is not None or sequence != len(originals) or lane not in (0, 1, 2)
                    or (lane and not sequence)):
                raise ValueError("unexpected submission order")
            if submissions and (start <= submissions[-1] or (lane and lane <= previous_lane)):
                raise ValueError("repeated or reordered submission")
            if not 0 <= source <= start <= end or late not in (0, 1):
                raise ValueError("invalid submission time")
            if pending is not None:
                pl, ps, entered, returned = pending
                if ((pl, ps) != (lane, sequence) or not start <= entered <= returned <= end
                        or len(present_calls) != len(submissions)
                        or (present_calls and entered <= present_calls[-1])):
                    raise ValueError("Present call does not match submission")
                present_calls.append(entered)
                pending = None
            elif present_calls:
                raise ValueError("missing Present call")
            previous_lane = lane
            if not lane:
                originals.append((len(submissions), source))
            submissions.append(start)
        elif row[0] == "producer_drained":
            if drained is not None:
                raise ValueError("duplicate drain")
            drained = int(row[1])
        elif row[0] == "live_summary":
            if summary is not None or drained is None:
                raise ValueError("unexpected summary")
            summary = tuple(map(int, row[1:3]))
    if pending is not None:
        raise ValueError("unpaired Present call")
    count = len(originals)
    if drained != count or summary != (count, len(submissions) - count) or last >= count:
        raise ValueError("incomplete submission trace")
    if ticks.keys() != slots.keys() or ticks.keys() != set(range(count)):
        raise ValueError("missing original timing")
    largest = None
    window_start = first
    slowest = None
    for i in range(first + 1, last + 1):
        guest = ticks[i] - ticks[i - 1]
        wall = originals[i][1] - originals[i - 1][1]
        if guest < 0 or wall <= 0 or slots[i] <= slots[i - 1]:
            raise ValueError("select a continuous clock interval")
        # Retain the shortest whole-frame interval spanning at least half a
        # host second. A later catch-up must not hide slowdown in the mean.
        while originals[i][1] - originals[window_start + 1][1] >= 500_000:
            window_start += 1
        duration = originals[i][1] - originals[window_start][1]
        if duration >= 500_000:
            percent = (ticks[i] - ticks[window_start]) * 100 / (486 * duration)
            if slowest is None or percent < slowest["percent"]:
                slowest = dict(first=window_start, last=i, host_us=duration, percent=percent)
        if largest is None or wall > largest["host_us"]:
            largest = dict(sequence=i, host_us=wall, guest_us=round(guest / 486, 2))
    begin, source_begin = originals[first]
    finish, source_end = originals[last]
    guest_seconds = (ticks[last] - ticks[first]) / 486_000_000
    if not guest_seconds:
        raise ValueError("guest clock did not advance")
    gaps = sorted(submissions[i] - submissions[i - 1] for i in range(begin + 1, finish + 1))
    if slowest:
        slowest["percent"] = round(slowest["percent"], 3)
    result = dict(first=first, last=last, first_tick=ticks[first], last_tick=ticks[last],
                  guest_speed_percent=round(guest_seconds * 1e8 / (source_end - source_begin), 3),
                  submissions_per_second=round(len(gaps) * 1e6 / sum(gaps), 3),
                  p99_us=gaps[math.ceil(len(gaps) * .99) - 1], max_us=gaps[-1],
                  largest_source_gap=largest, slowest_half_second=slowest,
                  supplemental=len(gaps) - (last - first))
    if present_calls:
        # Submission starts before draw work. Present entry is a separate
        # pacing measurement and still cannot establish physical scanout.
        intervals = sorted(present_calls[i] - present_calls[i - 1]
                           for i in range(begin + 1, finish + 1))
        result["present_entry"] = dict(p99_us=intervals[math.ceil(len(intervals) * .99) - 1],
                                       max_us=intervals[-1])
    if cpu is not None:
        window = (originals[slowest["first"]][1], originals[slowest["last"]][1]) if slowest else None
        result.update(cpu_profile(cpu, source_begin, source_end, guest_seconds, window))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    parser.add_argument("--cpu", action="store_true", help="Include process costs and available host load counters")
    args = parser.parse_args()
    try:
        with (args.directory / "display.log").open(encoding="utf-8", newline="") as display:
            if args.cpu:
                with (args.directory / "cpu.csv").open(encoding="ascii", newline="") as cpu:
                    result = measure(csv.reader(display), args.first, args.last, csv.reader(cpu))
            else:
                result = measure(csv.reader(display), args.first, args.last)
    except (ValueError, IndexError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
