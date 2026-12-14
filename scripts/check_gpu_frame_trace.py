"""Summarize submitted windowed frame spans from the optional Vulkan probe."""

import argparse
import math
from pathlib import Path
import re
from statistics import median
from typing import NamedTuple

from check_reflex_trace import HOST, require_continuous_playback


CLOCK = re.compile(r"\[gpu batches\] timestamp_bits=(\d+) period_ns=(\S+)")
BATCH = re.compile(
    r"\[gpu batch\] fence=(\d+) begin=(\d+) end=(\d+) ns=([0-9.]+) "
    r"uploads=([01]) frame_end=([01]) present=([01])"
)

POST_PROCESS = re.compile(
    r"\[gpu post-process\] fence=(\d+) shader=(native|fxaa) size=(\d+)x(\d+) begin=(\d+) end=(\d+)"
)


class PostProcessSpan(NamedTuple):
    duration: float
    shader: str
    width: int
    height: int


class PresentSpan(NamedTuple):
    span: float | PostProcessSpan
    playback_segment: int


def timestamp_clock(trace):
    clocks = CLOCK.findall(trace)
    if len(clocks) != 1:
        raise ValueError("Expected one Vulkan timestamp clock in the trace")
    bits, period_ns = int(clocks[0][0]), float(clocks[0][1])
    if not 36 <= bits <= 64 or not (math.isfinite(period_ns) and period_ns > 0):
        raise ValueError("Invalid Vulkan timestamp clock")
    return (1 << bits) - 1, period_ns


def frame_spans(trace):
    mask, period_ns = timestamp_clock(trace)
    if "[gpu batches] unavailable fence=" in trace:
        raise ValueError("One or more submitted batches had unavailable timestamp results")

    rows = sorted(BATCH.findall(trace), key=lambda row: int(row[0]))
    if not rows:
        raise ValueError("The trace has no timestamp batches")

    preceding_end = absolute_end = 0
    frame_intervals = []
    durations = {}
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
                durations[fence] = union_duration(frame_intervals) * period_ns / 1e6
            frame_intervals.clear()
    if not durations:
        raise ValueError("The trace has no windowed frame submissions")
    return len(rows), durations


def post_process_spans(trace):
    mask, period_ns = timestamp_clock(trace)
    bounds = {int(row[0]): (int(row[1]), int(row[2])) for row in BATCH.findall(trace)}
    spans = {}
    for fence, shader, width, height, begin, end in POST_PROCESS.findall(trace):
        fence, width, height, begin, end = map(int, (fence, width, height, begin, end))
        if fence in spans or fence not in bounds or min(width, height) < 1 or max(begin, end) > mask:
            raise ValueError(f"Invalid post-process timestamp at fence {fence}")
        batch_start, batch_end = bounds[fence]
        span = (end - begin) & mask
        batch_span = (batch_end - batch_start) & mask
        if ((begin - batch_start) & mask) + span > batch_span:
            raise ValueError(f"Post-process draw falls outside its GPU batch at fence {fence}")
        spans[fence] = PostProcessSpan(span * period_ns / 1e6, shader, width, height)
    if not spans:
        raise ValueError("The trace has no final post-process draw timings")
    return spans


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


def present_spans(trace, durations, first, last, *, allow_missing=False):
    samples = {}
    duplicate_ticks = set()
    previous_tick = previous_generation = None
    segment = 0
    for row in HOST.finditer(trace):
        submitted, present_begin, present_result = int(row[12]), int(row[13]), int(row[15])
        if submitted != 0 or present_begin == 0 or present_result not in {0, 1000001003}:
            continue
        fence, tick = int(row[3]), int(row[4])
        generation = row["generation"]
        if previous_tick is not None and (generation != previous_generation or tick < previous_tick):
            segment += 1
        previous_tick, previous_generation = tick, generation
        if not first <= tick <= last:
            continue
        if tick in samples:
            duplicate_ticks.add(tick)
        if fence in durations:
            samples[tick] = PresentSpan(durations[fence], segment)
        elif allow_missing:
            samples[tick] = None
        else:
            raise ValueError(f"Successful present at fence {fence} has no GPU frame span")
    return {tick: sample for tick, sample in samples.items() if sample is not None and tick not in duplicate_ticks}


def guest_tick_spans(trace, durations, first, last, *, allow_missing=False):
    samples = present_spans(trace, durations, first, last, allow_missing=allow_missing)
    return {tick: sample.span for tick, sample in samples.items()}


def describe_span(values):
    ordered = sorted(values)
    p95 = ordered[math.ceil(len(ordered) * 0.95) - 1]
    return f"median {median(ordered):.3f} ms, p95 {p95:.3f} ms, max {ordered[-1]:.3f} ms"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, nargs="+")
    parser.add_argument("--first-frame", type=int, default=1, help="first windowed frame to include")
    parser.add_argument("--last-frame", type=int, help="last windowed frame to include")
    parser.add_argument("--guest-ticks", nargs=2, type=int, metavar=("FIRST", "LAST"),
                        help="match successful presents across traces by exact guest tick")
    parser.add_argument("--paired-deltas", action="store_true",
                        help="show each trial's per-frame difference from the first trace")
    parser.add_argument("--post-process", action="store_true",
                        help="compare final native or FXAA draws at matched guest ticks")
    args = parser.parse_args(argv)
    if args.guest_ticks is None and len(args.trace) != 1:
        parser.error("Comparing multiple traces requires --guest-ticks")
    if args.guest_ticks is not None and (args.first_frame != 1 or args.last_frame is not None):
        parser.error("Select either a guest tick range or a frame number range")
    if args.post_process and args.guest_ticks is None:
        parser.error("--post-process requires --guest-ticks")
    if args.paired_deltas and (args.guest_ticks is None or len(args.trace) < 2):
        parser.error("--paired-deltas requires --guest-ticks and at least two traces")

    try:
        if args.guest_ticks is None:
            batches, frames = frame_spans(args.trace[0].read_text(encoding="utf-8", errors="replace"))
            last = len(frames) if args.last_frame is None else args.last_frame
            if not 1 <= args.first_frame <= last <= len(frames):
                raise ValueError(f"Frame range must lie within 1 to {len(frames)}")
            values = list(frames.values())[args.first_frame - 1:last]
            print(f"{batches:,} GPU batches, {len(frames):,} windowed frame submissions")
            print(f"Frames {args.first_frame} to {last} GPU batch span {describe_span(values)}")
            return

        first, last = args.guest_ticks
        if not 0 <= first <= last:
            raise ValueError("Guest ticks must form a nonnegative range")
        results = []
        for path in args.trace:
            trace = path.read_text(encoding="utf-8", errors="replace")
            _, frames = frame_spans(trace)
            durations = post_process_spans(trace) if args.post_process else frames
            results.append(present_spans(trace, durations, first, last, allow_missing=args.post_process))
        common = set.intersection(*(set(samples) for samples in results))
        if not common:
            raise ValueError("The traces share no unique successful present ticks in the requested range")
        matched = sorted(common)
        for path, samples in zip(args.trace, results):
            require_continuous_playback(path, samples[matched[0]], samples[matched[-1]])
        print(f"{len(common):,} matched successful present ticks within {first:,} to {last:,}")
        label = "GPU post-process draw" if args.post_process else "GPU batch span"
        measurements = []
        extent = None
        for path, samples in zip(args.trace, results):
            selected = [samples[tick].span for tick in matched]
            detail = ""
            if args.post_process:
                modes = {(row.shader, row.width, row.height) for row in selected}
                if len(modes) != 1:
                    raise ValueError(f"Select a fixed shader and destination extent in {path}")
                shader, width, height = modes.pop()
                if extent is not None and extent != (width, height):
                    raise ValueError("Compare post-process draws at the same destination extent")
                extent = (width, height)
                detail = f" {shader} {width}x{height}"
                selected = [row.duration for row in selected]
            measurements.append(selected)
            print(f"{path} ({len(samples):,} eligible ticks) {label}{detail} {describe_span(selected)}")
        if args.paired_deltas:
            baseline = measurements[0]
            for path, samples in zip(args.trace[1:], measurements[1:]):
                deltas = [sample - control for sample, control in zip(samples, baseline)]
                print(f"{path} paired {label} delta {describe_span(deltas)}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
