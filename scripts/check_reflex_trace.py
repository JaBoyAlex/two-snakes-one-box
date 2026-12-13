"""Check original-frame attribution in a private Vulkan Reflex trace."""

import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
import re
from statistics import median

HOST = re.compile(
    r"\[reflex host\] id=(\d+) xfb=(\d+) fence=(\d+) guest_tick=(\d+) poll=(\d+) poll_tick=(\d+) "
    r"poll_us=(\d+) copy_us=(\d+) queue_us=(\d+) submit=(\d+)/(\d+) result=(-?\d+) "
    r"present=(\d+)/(\d+) result=(-?\d+)"
)
DRIVER = re.compile(
    r"\[reflex driver\] id=(\d+) submit=(\d+)/(\d+) present=(\d+)/(\d+) gpu=(\d+)/(\d+)"
    r"(?: input=(\d+) simulation=(\d+)/(\d+) driver=(\d+)/(\d+) os_queue=(\d+)/(\d+))?"
)
DRIVER_INTERVALS = (
    "Driver input sample to render submit", "Driver simulation markers",
    "Driver submission processing", "OS render queue", "Driver GPU render",
)


def validate(path, windowed, require_driver, samples=None, reversed_intervals=None):
    host_ids = set()
    polls = {}
    driver_rows = []
    previous_id = previous_fence = 0
    successful_presents = set()
    previous_present = 0
    for number, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if "Validation Error:" in raw or "Validation Warning:" in raw:
            raise ValueError(f"Vulkan validation message on line {number}")
        if raw.startswith("[reflex driver]"):
            row = DRIVER.fullmatch(raw)
            if not row:
                raise ValueError(f"Invalid driver timing on line {number}")
            driver_rows.append(tuple(int(field or 0) for field in row.groups()))
            continue
        if not raw.startswith("[reflex host]"):
            continue
        row = HOST.fullmatch(raw)
        if not row:
            raise ValueError(f"Invalid host timing on line {number}")
        (frame, xfb, fence, guest_tick, poll, poll_tick, poll_time, copy_time, queue_time,
         submit_begin, submit_end, submitted, present_begin, present_end, presented_result) = map(
             int, row.groups()
         )
        if not (frame > previous_id and fence > previous_fence and xfb > 0):
            raise ValueError(f"Frame or GPU submission ordering is invalid on line {number}")
        if submitted != 0 or not (0 < copy_time <= queue_time <= submit_begin <= submit_end):
            raise ValueError(f"GPU submission timing is invalid for frame {frame}")
        previous_id, previous_fence = frame, fence
        host_ids.add(frame)
        if poll:
            if not (0 <= poll_tick <= guest_tick and 0 < poll_time <= copy_time):
                raise ValueError(f"Candidate input follows its original XFB for frame {frame}")
            stamp = (poll_tick, poll_time)
            if polls.setdefault(poll, stamp) != stamp:
                raise ValueError(f"Input poll {poll} has inconsistent timestamps")
        elif poll_tick or poll_time:
            raise ValueError(f"Frame {frame} has an unnamed input poll")
        if present_begin:
            if not (submit_end <= present_begin <= present_end):
                raise ValueError(f"Vulkan present timing is invalid for frame {frame}")
        elif present_end:
            raise ValueError(f"Vulkan present ends without a start timestamp for frame {frame}")

        successful_present = present_begin > 0 and presented_result in {0, 1000001003}
        present_spacing = None
        if successful_present:
            successful_presents.add(frame)
            if previous_present:
                if present_begin < previous_present:
                    raise ValueError(f"Host present starts are out of order for frame {frame}")
                present_spacing = present_begin - previous_present
            previous_present = present_begin
        if samples is None:
            continue
        if poll:
            samples["Host guest poll to XFB copy"].append(copy_time - poll_time)
        samples["Host XFB copy to queue handoff"].append(queue_time - copy_time)
        samples["Host queue handoff to submit start"].append(submit_begin - queue_time)
        samples["Host submit call"].append(submit_end - submit_begin)
        if successful_present:
            samples["Host submit end to present start"].append(present_begin - submit_end)
            samples["Host present call"].append(present_end - present_begin)
            if poll:
                samples["Host guest poll to present start"].append(present_begin - poll_time)
            if present_spacing is not None:
                samples["Host successful original present spacing"].append(present_spacing)

    if len(host_ids) < 2 or not polls:
        raise ValueError("Expected multiple original submissions and at least one candidate input poll")
    if windowed and not successful_presents:
        raise ValueError("Expected successful Vulkan present calls")
    if not windowed and (successful_presents or driver_rows):
        raise ValueError("A headless trace should have no swapchain presents or driver timing reports")

    driver_ids = set()
    for (frame, submit_begin, submit_end, present_begin, present_end, gpu_begin, gpu_end,
         input_time, sim_begin, sim_end, driver_begin, driver_end, queue_begin, queue_end) in driver_rows:
        if frame not in host_ids or frame in driver_ids:
            raise ValueError(f"Driver frame {frame} has no unique host match")
        if not (0 < submit_begin <= submit_end <= present_begin <= present_end):
            raise ValueError(f"Driver markers are out of order for frame {frame}")
        if gpu_begin and gpu_end and gpu_end < gpu_begin:
            raise ValueError(f"Driver GPU times are out of order for frame {frame}")
        driver_ids.add(frame)
        measure = samples is not None and frame in successful_presents
        if measure:
            samples["Driver render submit markers"].append(submit_end - submit_begin)
            samples["Driver present markers"].append(present_end - present_begin)
        intervals = (
            (input_time, submit_begin), (sim_begin, sim_end),
            (driver_begin, driver_end), (queue_begin, queue_end), (gpu_begin, gpu_end),
        )
        for name, (begin, end) in zip(DRIVER_INTERVALS, intervals):
            if not (begin and end):
                continue
            if end < begin:
                if reversed_intervals is not None and frame in successful_presents:
                    reversed_intervals[name] = reversed_intervals.get(name, 0) + 1
                continue
            if measure:
                samples[name].append(end - begin)
    matched_driver_ids = driver_ids & successful_presents
    if require_driver and not matched_driver_ids:
        raise ValueError("Expected driver latency timing reports for successful Vulkan presents")
    return len(host_ids), len(polls), len(successful_presents), len(matched_driver_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--windowed", action="store_true", help="expect successful Vulkan presents")
    parser.add_argument("--require-driver", action="store_true",
                        help="require NVIDIA timing reports matched to successful Vulkan presents")
    parser.add_argument("--timings", action="store_true",
                        help="report duration distributions for the observed host and driver phases")
    args = parser.parse_args()
    samples = defaultdict(list) if args.timings else None
    reversed_intervals = Counter()
    try:
        submissions, polls, presents, driver = validate(
            args.log, args.windowed or args.require_driver, args.require_driver, samples, reversed_intervals
        )
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{submissions} original submissions, {polls} candidate input polls, "
          f"{presents} successful Vulkan presents, {driver} matched driver reports")
    if samples is not None:
        for phase, values in samples.items():
            ordered = sorted(values)
            p95 = ordered[math.ceil(len(ordered) * 0.95) - 1]
            print(f"{phase} ({len(ordered)} samples, microseconds)  "
                  f"median {median(ordered):g}  p95 {p95}  max {ordered[-1]}")
        if driver:
            for phase in DRIVER_INTERVALS:
                count = reversed_intervals[phase]
                invalid = f" ({count} reversed)" if count else ""
                print(f"{phase} coverage {len(samples.get(phase, ()))} of {driver} matched driver reports{invalid}")


if __name__ == "__main__":
    main()
