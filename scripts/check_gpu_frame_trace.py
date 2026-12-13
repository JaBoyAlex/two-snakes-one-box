"""Summarize submitted windowed frame spans from the optional Vulkan probe."""

import argparse
import math
from pathlib import Path
import re
from statistics import median


CLOCK = re.compile(r"\[gpu batches\] timestamp_bits=(\d+) period_ns=(\S+)")
BATCH = re.compile(
    r"\[gpu batch\] fence=(\d+) begin=(\d+) end=(\d+) ns=([0-9.]+) "
    r"uploads=([01]) frame_end=([01]) present=([01])"
)


def frame_spans(trace):
    clocks = CLOCK.findall(trace)
    if len(clocks) != 1:
        raise ValueError("Expected one Vulkan timestamp clock in the trace")
    bits, period_ns = int(clocks[0][0]), float(clocks[0][1])
    if not 36 <= bits <= 64 or not (math.isfinite(period_ns) and period_ns > 0):
        raise ValueError("Invalid Vulkan timestamp clock")
    if "[gpu batches] unavailable fence=" in trace:
        raise ValueError("One or more submitted batches had unavailable timestamp results")

    rows = sorted(BATCH.findall(trace), key=lambda row: int(row[0]))
    if not rows:
        raise ValueError("The trace has no timestamp batches")

    mask = (1 << bits) - 1
    preceding_end = absolute_end = 0
    frame_intervals = []
    durations = []
    for expected_fence, row in enumerate(rows, 1):
        fence, begin, end = map(int, row[:3])
        if fence != expected_fence or begin > mask or end > mask:
            raise ValueError("Invalid batch fence sequence or timestamp")
        _, frame_end, present = map(int, row[4:])
        if present and not frame_end:
            raise ValueError(f"Batch {fence} requests presentation before the frame ends")
        absolute_end += (end - preceding_end) & mask
        preceding_end = end
        span = (end - begin) & mask
        frame_intervals.append((absolute_end - span, absolute_end))
        if frame_end:
            if present:
                durations.append(union_duration(frame_intervals) * period_ns / 1e6)
            frame_intervals.clear()
    if not durations:
        raise ValueError("The trace has no windowed frame submissions")
    return len(rows), durations


def union_duration(intervals):
    """Count overlapping submission spans once within a frame."""
    ordered = sorted(intervals)
    start, end = ordered[0]
    ticks = 0
    for next_start, next_end in ordered[1:]:
        if next_start > end:
            ticks += end - start
            start = next_start
        end = max(end, next_end)
    return ticks + end - start


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--first-frame", type=int, default=1, help="first windowed frame to include")
    parser.add_argument("--last-frame", type=int, help="last windowed frame to include")
    args = parser.parse_args()
    try:
        batches, frames = frame_spans(args.trace.read_text(encoding="utf-8", errors="replace"))
        last = len(frames) if args.last_frame is None else args.last_frame
        if not 1 <= args.first_frame <= last <= len(frames):
            raise ValueError(f"Frame range must lie within 1 to {len(frames)}")
        values = sorted(frames[args.first_frame - 1:last])
        p95 = values[math.ceil(len(values) * 0.95) - 1]
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{batches:,} GPU batches, {len(frames):,} windowed frame submissions")
    print(f"Frames {args.first_frame} to {last} GPU batch span "
          f"median {median(values):.3f} ms, p95 {p95:.3f} ms, max {values[-1]:.3f} ms")


if __name__ == "__main__":
    main()
