"""Measure actual compositor submissions between two original frames in a private preview trace."""

import argparse
from bisect import bisect_left
from collections import Counter
from contextlib import ExitStack
import csv
import json
import math
import re
from statistics import median
from pathlib import Path

if __package__:
    from .benchmark_fifo_overlap import samples
    from .check_preview_audio import envelope_offsets, mixer_window, session_log, window_audio
else:
    from benchmark_fifo_overlap import samples
    from check_preview_audio import envelope_offsets, mixer_window, session_log, window_audio


def cpu_profile(rows, start, end, guest_seconds, slow_window, deficit_window=None):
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
                    compositor=round(values[1] * scale, 3),
                    workers=round((values[2] + values[3]) * scale, 3),
                    preview=round(processes * scale, 3),
                    outside_preview=round((kernel + user - idle - processes) * scale, 3))

    costs = [v * 1000 / guest_seconds for v in delta(start, end)[:4]]
    result = {"cpu_ms_per_guest_second": dict(producer=round(costs[0], 2),
                                               compositor=round(costs[1], 2),
                                               workers=round(costs[2] + costs[3], 2),
                                               combined=round(sum(costs), 2))}
    if columns == 9 and slow_window:
        # A long polling stall can smear a load spike across the whole window.
        widest = max(b[0] - a[0] for a, b in zip(samples, samples[1:])
                     if a[0] < end and b[0] > start)
        result["max_cpu_sample_gap_us"] = widest
        if widest <= 200_000:
            result["cpu_seconds_per_host_second"] = dict(
                interval=load(start, end), slowest_half_second=load(*slow_window))
            # Use the same minimum observation time as the sliding speed sample.
            # A short spike may fall entirely between two CPU polls.
            if deficit_window and deficit_window[1] - deficit_window[0] >= 500_000:
                result["cpu_seconds_per_host_second"]["largest_guest_deficit"] = load(*deficit_window)
    return result


def source_gap_decode(path, start_us, end_us):
    """Measure sampled video-thread work between original publications."""
    start, end = start_us * 1000, end_us * 1000
    spans = samples(path, start, end, cpu=False)
    # Clip elapsed time only. Cycles can include work on either side of
    # the gap, so count only samples fully inside it for the work totals.
    overlap = [min(b, end) - max(a, start) for a, b, *_ in spans]
    whole = [(cycles, gathers) for a, b, cycles, gathers in spans
             if start <= a and b <= end]
    return dict(sampled_ns=sum(overlap), outside_samples_ns=end - start - sum(overlap),
                longest_overlap_ns=max(overlap), complete_samples=len(whole),
                complete_cycles=sum(c for c, _ in whole),
                complete_gathers=sum(g for _, g in whole))


def source_gap_spans(rows, start_us, end_us):
    """Clip recorded producer scopes and count nested wall time once."""
    rows = iter(rows)
    count_label, count, capacity_label, capacity = next(rows, ["", "0", "", "0"])
    count, capacity = int(count), int(capacity)
    if count_label != "count" or capacity_label != "capacity" or not 0 <= count <= capacity:
        raise ValueError("invalid or overflowed producer timing trace")
    by_kind = {}
    seen = 0
    for kind, begin, end in rows:
        seen += 1
        begin, end = int(begin), int(end)
        if not kind or not 0 <= begin < end:
            raise ValueError("invalid producer timing scope")
        left, right = max(start_us, begin), min(end_us, end)
        if left < right:
            by_kind.setdefault(kind, []).append((left, right))
    if seen != count:
        raise ValueError("incomplete producer timing trace")

    def covered_us(intervals):
        covered = 0
        end = start_us
        for left, right in sorted(intervals):
            covered += max(0, right - max(end, left))
            end = max(end, right)
        return covered

    covered = covered_us(span for spans in by_kind.values() for span in spans)
    return dict(timed_us=covered, outside_scopes_us=end_us - start_us - covered,
                by_scope_us={kind: covered_us(spans) for kind, spans in sorted(by_kind.items())})


def source_gap_clocks(rows, start_us, end_us):
    """Bracket a source stall with complete graphics and memory clock queries."""
    before = after = None
    previous_end = 0
    inside = 0
    for row in rows:
        begin, end, graphics, memory = map(int, row)
        if begin < previous_end or end < begin or min(graphics, memory) <= 0:
            raise ValueError("invalid GPU clock sample")
        previous_end = end
        # A query that straddles either boundary cannot be assigned to a side.
        if end <= start_us:
            before = (begin, end, graphics, memory)
        elif begin >= end_us:
            if after is None:
                after = (begin, end, graphics, memory)
        elif begin >= start_us and end <= end_us:
            inside += 1

    def reading(sample, boundary):
        if sample is None:
            raise ValueError("GPU clock trace does not bracket source gap")
        begin, end, graphics, memory = sample
        return dict(graphics_mhz=graphics, memory_mhz=memory,
                    begin_offset_us=begin - boundary, end_offset_us=end - boundary)

    return dict(before=reading(before, start_us), after=reading(after, end_us),
                complete_queries_inside=inside)


def guest_interval(ticks, resets, first, last):
    """Select whole originals inside one fully covered guest-time interval."""
    candidates = []
    boundaries = sorted({0, *resets, len(ticks)})
    for begin, end in zip(boundaries, boundaries[1:]):
        if any(ticks[i] < ticks[i - 1] for i in range(begin + 1, end)):
            raise ValueError("guest clock reversed without a restore")
        if ticks[begin] <= first and ticks[end - 1] >= last:
            candidates.append((begin, end))
    if len(candidates) != 1:
        raise ValueError("guest interval must be covered by exactly one clock segment")
    begin, end = candidates[0]
    a = next(i for i in range(begin, end) if ticks[i] >= first)
    b = next(i for i in reversed(range(begin, end)) if ticks[i] <= last)
    if a >= b:
        raise ValueError("too few originals in guest interval")
    return a, b


def capture_ranges(lines, ticks, originals, *, inactive_drain=False, canceled=None,
                   pose_frames=None):
    """Validate complete sessions before clipping, including single-frame captures."""
    starts, drains = [], []
    published_segments = 0
    retry_pending = False
    retired = None
    queue_exits = {}
    speed_retries, speed_exits = {}, {}
    for line in lines:
        # A pose needs two living endpoints, even during the single field
        # before the guest clamps a negative health value to zero.
        if pose_frames is not None and "[state408]" in line:
            match = re.fullmatch(r"\[state408\] (\d+) [a-f0-9]{8} ([a-f0-9]{4}) "
                                 r"[a-f0-9]{16} [a-f0-9]{16}", line.strip())
            if not match:
                raise ValueError("invalid gameplay state record")
            if not 0 < int(match[2], 16) < 0x8000:
                frame = int(match[1])
                if frame in pose_frames or frame + 1 in pose_frames:
                    raise ValueError(f"pose touches nonpositive health at original {frame}")
        if inactive_drain and "[gx capture queue retired]" in line:
            match = re.fullmatch(r"\[gx capture queue retired\] original=(\d+) packet=(\d+) pending=(\d+)",
                                 line.strip())
            if (not match or not 0 < int(match[3]) <= int(match[2]) or retired is not None
                    or len(starts) != len(drains) + 1 or len(starts) in queue_exits):
                raise ValueError("invalid queue retirement")
            queue_exits[len(starts)] = int(match[1]), int(match[2])
        if inactive_drain and "[gameplay retry]" in line:
            match = re.fullmatch(r"\[gameplay retry\] original=(\d+) delay_ms=(1600|3200|6400)",
                                 line.strip())
            if (not match or retired is not None or len(starts) != len(drains) + 1
                    or len(starts) in speed_retries):
                raise ValueError("invalid gameplay retry before inactive drain")
            speed_retries[len(starts)] = int(match[1])
        if inactive_drain and "[gx capture retired] game speed pressure" in line:
            match = re.fullmatch(r"\[gx capture retired\] game speed pressure at original=(\d+)",
                                 line.strip())
            if (not match or retired is not None or len(starts) != len(drains) + 1
                    or len(starts) in speed_exits or speed_retries.get(len(starts)) != int(match[1])):
                raise ValueError("unmatched speed retirement before inactive drain")
            speed_exits[len(starts)] = int(match[1])
        if inactive_drain and "[inactive gameplay]" in line:
            match = re.fullmatch(r"\[inactive gameplay\] retiring at original=(\d+)", line.strip())
            if not match or retired is not None or len(starts) != len(drains) + 1:
                raise ValueError("unexpected inactive gameplay retirement")
            retired = int(match[1])
        if "[gx capture start]" in line:
            match = re.search(r"\[gx capture start\].*? observed=(\d+)\b", line)
            if not match:
                raise ValueError("invalid capture start")
            starts.append(int(match[1]))
            retry_pending = False
        if "[capture segment] offset=" in line:
            published_segments += 1
        if "[gx retry empty stream]" in line:
            # A canceled pre-snapshot attempt has no writer and no drain.
            # Require a subsequent start for the same one-based generation.
            match = re.fullmatch(r"\[gx retry empty stream\] segment=(\d+)", line.strip())
            if (not match or not starts or int(match[1]) != len(starts) or
                    len(starts) <= max(len(drains), published_segments) or inactive_drain):
                raise ValueError("invalid empty stream retry")
            if canceled is not None:
                canceled.setdefault(len(starts), starts[-1])
            starts.pop()
            retry_pending = True
        if "[capture drain]" in line:
            match = re.search(r"\[capture drain\] original=(\d+) accepted=(\d+) published=(\d+) "
                              r"queued=(\d+) failed=(\d+)\b", line)
            if not match or len(drains) >= len(starts):
                raise ValueError("invalid capture drain")
            end, count, published, queued, failed = map(int, match.groups())
            if not count or count != published or queued or failed:
                raise ValueError("incomplete capture drain")
            drains.append((end - count + 1, end))
    if retry_pending or published_segments > len(drains) or len(starts) != len(drains):
        raise ValueError("missing capture drain")

    previous = -1
    for tick, (left, right) in zip(starts, drains):
        if left <= previous or right >= len(originals) or ticks.get(left - 1) != tick:
            raise ValueError("capture boundaries disagree with original frames")
        previous = right
    if inactive_drain:
        if not drains or retired != drains[-1][1] + 1 or retired >= len(originals):
            raise ValueError("expected one inactive retirement followed by original frames")
        if (speed_retries != speed_exits or queue_exits.keys() & speed_exits.keys()
                or queue_exits.keys() | speed_exits.keys() != set(range(1, len(drains)))):
            raise ValueError("expected one queue or speed retirement before each replacement")
        for generation, rejected in speed_exits.items():
            if rejected != drains[generation - 1][1] + 1 or rejected >= drains[generation][0]:
                raise ValueError("speed retirement disagrees with capture boundaries")
        for generation, (rejected, packet) in queue_exits.items():
            left, right = drains[generation - 1]
            if (rejected != right + 1 or packet != right - left + 1
                    or rejected >= drains[generation][0]):
                raise ValueError("queue retirement disagrees with capture boundaries")
    return drains


def capture_profile(lines, ticks, originals, first, last, *, streams=None, inactive_drain=False):
    if inactive_drain and streams is None:
        raise ValueError("inactive drain needs worker logs")
    canceled = {}
    pose_frames = {sequence for _, sequence, _ in streams[2]} if inactive_drain else None
    ranges = capture_ranges(lines, ticks, originals, inactive_drain=inactive_drain,
                            canceled=canceled, pose_frames=pose_frames)
    result = capture_spans(ranges, ticks, originals, first, last)
    # Use only frames strictly between two verified recordings. Including
    # either boundary would charge retirement or rearming to steady originals.
    gaps = [(end + 1, start - 1) for (_, end), (start, _) in zip(ranges, ranges[1:])]
    result["between_recordings"] = capture_spans(gaps, ticks, originals, first, last)
    if streams is not None:
        workers, restarts, poses = streams
        # The display switches rings on the first attempt. Worker offsets and
        # submitted poses must still refer to the eventual published snapshot.
        display_starts = {}
        for segment, offset in restarts:
            if segment in canceled and 2 <= segment <= len(ranges):
                if (not ranges[segment - 2][1] < offset < ranges[segment - 1][0] or
                        ticks.get(offset - 1) != canceled[segment]):
                    raise ValueError("display restart disagrees with canceled capture")
                display_starts[segment] = offset
        result["streams"] = check_streams(ranges, len(originals), workers, restarts, poses,
                                          inactive_drain=inactive_drain, display_starts=display_starts)
    return result


def check_streams(ranges, count, workers, restarts, poses, *, inactive_drain=False,
                  display_starts=None):
    """Correlate the full session even when the measurement window is short."""
    if inactive_drain:
        if not ranges or ranges[-1][1] >= count - 1:
            raise ValueError("expected a retired final recording")
    elif len(ranges) < 2 or ranges[-1][1] != count - 1:
        raise ValueError("expected a replacement recording through shutdown")
    offsets = [left for left, _ in ranges]
    expected_restarts = [(i, (display_starts or {}).get(i, offset))
                         for i, offset in enumerate(offsets[1:], 2)]
    if restarts != expected_restarts:
        raise ValueError("display restart disagrees with recording offsets")
    if len(workers) not in (1, 2):
        raise ValueError("expected one or two pose workers")
    streams = [dict(first=a, last=b, submissions=[0] * len(workers)) for a, b in ranges]
    for segment, sequence, lane in poses:
        if not 1 <= lane <= len(workers):
            raise ValueError("submission from unconfigured worker")
        stream = streams[segment - 1]
        if not stream["first"] <= sequence <= stream["last"]:
            raise ValueError("pose submitted outside its recording")
        stream["submissions"][lane - 1] += 1
    if not all(streams[-1]["submissions"]):
        raise ValueError("all configured workers must resume before shutdown")
    for lane, lines in enumerate(workers, 1):
        markers = ("[capture segment]", "[pose worker reused]", "[pose producer completed]",
                   "[pose recovery] reader relinquished", "[pose supervisor]")
        if inactive_drain:
            events = iter(line.strip() for line in lines if line.startswith(markers + ("[gx live read]",)))
            error = f"invalid worker {lane} inactive drain"
            # FrameCount persists across worker reuse, packet numbers restart at zero.
            rendered = 0
            for segment, stream in enumerate(streams, 1):
                if next(events, "") != f"[capture segment] worker display offset={stream['first']}":
                    raise ValueError(error)
                if segment > 1 and not re.fullmatch(
                        rf"\[pose worker reused\] lane={lane} segment={segment} pid=\d+", next(events, "")):
                    raise ValueError(error)
                packets = stream["last"] - stream["first"] + 1
                match = re.fullmatch(r"\[gx live read\] complete frames=(\d+) rendered=(\d+)",
                                     next(events, ""))
                if (not match or int(match[1]) != packets or
                        not stream["submissions"][lane - 1] <= int(match[2]) - rendered <= packets):
                    raise ValueError(error)
                rendered = int(match[2])
            # The supervisor can reserve one unused ring before shutdown.
            receipt = f"[pose supervisor] exited lane={lane} retired=0 segment={len(streams) + 1}"
            if next(events, "") != "[pose producer completed] before snapshot" or list(events) not in ([], [receipt]):
                raise ValueError(f"invalid worker {lane} inactive drain")
            continue
        events = [line for line in lines if line.startswith(markers)]
        expected = []
        for segment, offset in enumerate(offsets, 1):
            expected.append(f"[capture segment] worker display offset={offset}")
            if segment > 1:
                expected.append(f"[pose worker reused] lane={lane} segment={segment}")
        if [line.strip().split(" pid=")[0] for line in events[:len(expected)]] != expected:
            raise ValueError(f"worker {lane} restart history disagrees with recordings")
        check_retry_drain(events, lane, offsets[-1], len(offsets), count - offsets[-1])
    return streams


def capture_spans(ranges, ticks, originals, first, last):
    """Count only intervals between accepted originals in the same capture."""
    spans = []
    elapsed = guest = 0
    for left, right in ranges:
        left, right = max(first, left), min(last, right)
        if left >= right:
            continue
        wall = originals[right][1] - originals[left][1]
        delta = ticks[right] - ticks[left]
        elapsed += wall
        guest += delta
        spans.append(dict(first=left, last=right, host_us=wall,
                          guest_speed_percent=round(delta * 100 / (486 * wall), 3)))
    return dict(spans=spans, host_us=elapsed,
                guest_speed_percent=round(guest * 100 / (486 * elapsed), 3) if elapsed else None)


def present_decode_overlap(path, entries, returns, begin, finish):
    """Intersect actual Present calls with video samples on the host clock."""
    if not entries:
        raise ValueError("decode overlap requires Present telemetry")
    # The closing original starts the next gap. Keep full sample counters
    # separate from the time spent inside a possibly much shorter call.
    spans = samples(path, entries[begin] * 1000, entries[finish] * 1000, cpu=False)
    total = index = 0
    peak = None
    for call in range(begin, finish):
        start, end = entries[call] * 1000, returns[call] * 1000
        while index < len(spans):
            a, b, cycles, gathers = spans[index]
            if a >= end:
                break
            overlap = min(end, b) - max(start, a)
            if overlap > 0:
                total += overlap
                if peak is None or overlap > peak["overlap_ns"]:
                    peak = dict(submission=call, overlap_ns=overlap, present_us=(end - start) // 1000,
                                sample_ns=b - a, sample_cycles=cycles, sample_gathers=gathers)
            if b > end:
                break
            index += 1
    return dict(total_ns=total, largest_pair=peak)


def original_present_age(originals, present_calls, first, last):
    """Publication to DXGI Present entry, excluding input and physical scanout."""
    ages = sorted(present_calls[index] - source for index, source in originals[first:last + 1])
    if not ages or ages[0] < 0:
        raise ValueError("invalid original Present age")
    return dict(count=len(ages), median_us=median(ages),
                p95_us=ages[math.ceil(len(ages) * .95) - 1], max_us=ages[-1])


def measure(rows, first, last, cpu=None, *, guest_ticks=False, audio=None, capture=None,
            original_step=None, workers=None, decode_path=None, cadence=None, sound_clock=None,
            gpu_clocks=None, nonblocking_poses=False, source_decode=None,
            manual_close=False, inactive_drain=False, audio_marks=None, mixer=None,
            source_audio_marks=None, producer_spans=None):
    if inactive_drain and workers is None:
        raise ValueError("inactive drain needs worker logs")
    if workers is not None and capture is None:
        raise ValueError("stream check needs capture logs")
    restarts, poses = [], []
    if original_step is not None and original_step <= 0:
        raise ValueError("expected original tick step must be positive")
    if first < 0 or last <= first:
        raise ValueError("select at least two consecutive originals")
    ticks, slots, originals, submissions = {}, {}, [], []
    submitted_lanes = bytearray()
    resets = set()
    speed_holds = set()
    send_stalls = []
    retired = None
    send_durations = []
    original_ends = []
    present_calls = []
    present_returns = []
    surface_samples = {}
    window_state = "unclassified"
    post_present = []
    pending = None
    busy_pending = None
    busy = []
    last_busy_return = 0
    drained = summary = None
    closed = False
    if manual_close and workers is not None:
        raise ValueError("manual close cannot certify worker drains")
    previous_lane = 0
    for row in rows:
        if not row:
            continue
        if closed and (summary is not None or row[0] != "live_summary"):
            raise ValueError("unexpected event after manual close")
        if busy_pending is not None:
            # The periodic driver probe runs inside Send, before the caller
            # retires a rejected draw. Never skip another frame event here.
            if row[0] in ("vrr_output", "display_refresh_millihertz", "vrr_driver",
                          "preview_present_mode", "vrr_surface", "surface_capability"):
                continue
            if row[0] != "pose_present_busy" or tuple(map(int, row[1:])) != busy_pending:
                raise ValueError("missing busy pose disposition")
            busy_pending = None
            continue
        if row[0] == "pose_present_busy":
            raise ValueError("unexpected busy pose disposition")
        if row[0] == "scheduled_image" and row[1] == "0":
            sequence, tick = map(int, row[2:4])
            if sequence in ticks:
                raise ValueError("duplicate original image")
            ticks[sequence] = tick
        elif workers is not None and row[0] == "pose_stream_restarted":
            restarts.append((int(row[1]), len(originals)))
        elif row[0] == "held_guest_speed":
            sequence, lane = map(int, row[1:])
            if lane not in (1, 2) or sequence < 0 or (sequence, lane) in speed_holds:
                raise ValueError("invalid guest speed hold")
            speed_holds.add((sequence, lane))
        elif row[0] == "retire_complete":
            if retired is not None:
                raise ValueError("duplicate submission retirement")
            retired = tuple(map(int, row[1:]))
        elif row[0] == "send_stall":
            lane, sequence, start, upload, setup, draw, flushed = map(int, row[1:])
            if (lane not in (0, 1, 2) or sequence < 0
                    or not 0 <= start <= upload <= setup <= draw <= flushed
                    or flushed - start < 2000):
                raise ValueError("invalid compositor stall")
            send_stalls.append((start, flushed, lane, sequence, upload, setup, draw))
        elif row[0] == "held_restored_clock":
            resets.add(int(row[1]))
        elif row[0] == "original_grid_slot":
            sequence, slot = map(int, row[1:])
            if sequence in slots:
                raise ValueError("duplicate grid slot")
            slots[sequence] = slot
        elif row[0] == "present_call":
            # DXGI_ERROR_WAS_STILL_DRAWING is a dropped optional draw only
            # when DO_NOT_WAIT was used and the compositor confirms the drop.
            if workers is not None and int(row[1]) > len(workers):
                raise ValueError("Present from unconfigured worker")
            if nonblocking_poses and len(row) == 8 and row[5] == "887a000a":
                lane, sequence, entered, returned = map(int, row[1:5])
                if (pending is not None or drained is not None or lane not in (1, 2)
                        or sequence != len(originals) or lane <= previous_lane
                        or int(row[6]) not in (8, 8 | 512) or row[7] != "0"
                        or not present_returns or entered < max(present_returns[-1], last_busy_return)
                        or returned < entered):
                    raise ValueError("invalid nonblocking pose rejection")
                busy_pending = lane, sequence
                previous_lane = lane
                last_busy_return = returned
                busy.append(sequence)
                continue
            if pending is not None or len(row) < 6 or row[5] != "00000000":
                raise ValueError("duplicate or unsuccessful Present call")
            if nonblocking_poses:
                # DXGI_PRESENT_DO_NOT_WAIT (8) is reserved for optional lanes.
                # DXGI_PRESENT_ALLOW_TEARING (512) is independent of lane.
                required = 8 if int(row[1]) else 0
                if len(row) != 8 or int(row[6]) not in (required, required | 512) or row[7] != "0":
                    raise ValueError("unexpected nonblocking Present flags")
            pending = tuple(map(int, row[1:5]))
            window_state = "unclassified"
        elif row[0] == "vrr_driver" and pending is not None:
            # Older traces have no window observation. Never infer focus from
            # display capability, startup visibility or the preceding Present.
            window_state = {
                ("shown=1", "foreground=1"): "foreground",
                ("shown=1", "foreground=0"): "background",
                ("shown=0", "foreground=0"): "hidden",
                ("shown=0", "foreground=1"): "hidden",
            }.get(tuple(row[-2:]), "unclassified")
        elif row[0] == "vrr_surface" and pending is not None:
            if len(submissions) in surface_samples:
                raise ValueError("duplicate surface probe")
            active = {("status=0", "active=1"): "active",
                      ("status=0", "active=0"): "inactive"}.get(tuple(row[1:]), "unknown")
            surface_samples[len(submissions)] = window_state, active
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
                if ((pl, ps) != (lane, sequence) or not last_busy_return <= start <= entered <= returned <= end
                        or len(present_calls) != len(submissions)
                        or (present_calls and (entered <= present_calls[-1] or start < present_returns[-1]))):
                    raise ValueError("Present call does not match submission")
                present_calls.append(entered)
                present_returns.append(returned)
                post_present.append(end - returned)
                pending = None
            elif present_calls:
                raise ValueError("missing Present call")
            if workers is not None and lane:
                poses.append((1 + len(restarts), sequence, lane))
            if retired is not None:
                rl, rs, completed = retired
                if ((rl, rs) != (lane, sequence) or completed < end
                        or len(send_durations) != len(submissions)
                        or (send_durations and submissions[-1] + send_durations[-1] > start)):
                    raise ValueError("invalid submission retirement")
                send_durations.append(completed - start)
                retired = None
            elif send_durations:
                raise ValueError("missing submission retirement")
            previous_lane = lane
            if not lane:
                originals.append((len(submissions), source))
                original_ends.append(end)
            submissions.append(start)
            submitted_lanes.append(lane)
        elif row[0] == "manual_window_closed":
            if not manual_close or drained is not None or len(row) != 1:
                raise ValueError("unexpected manual close")
            closed = True
        elif row[0] == "producer_drained":
            if drained is not None:
                raise ValueError("duplicate drain")
            drained = int(row[1])
        elif row[0] == "live_summary":
            if summary is not None or (drained is None and not closed):
                raise ValueError("unexpected summary")
            summary = tuple(map(int, row[1:3]))
    if nonblocking_poses and not present_calls:
        raise ValueError("nonblocking poses require Present telemetry")
    if busy_pending is not None or (busy and busy[-1] >= len(originals)):
        raise ValueError("incomplete busy pose interval")
    if pending is not None:
        raise ValueError("unpaired Present call")
    count = len(originals)
    if manual_close != closed or (not closed and drained != count):
        raise ValueError("incomplete submission trace")
    if summary != (count, len(submissions) - count) or (not guest_ticks and last >= count):
        raise ValueError("incomplete submission trace")
    if retired is not None:
        raise ValueError("unmatched submission retirement")
    # WM_CLOSE can interrupt planning the next original. Only allow a
    # trailing slot without an image, never an unsubmitted original image.
    if closed and count not in ticks:
        slots.pop(count, None)
    if ticks.keys() != slots.keys() or ticks.keys() != set(range(count)):
        raise ValueError("missing original timing")
    if any(i >= count for i, _ in speed_holds):
        raise ValueError("guest speed hold outside original stream")
    if any(i < 0 or i >= count for i in resets):
        raise ValueError("invalid restored clock sequence")
    if guest_ticks:
        requested = first, last
        first, last = guest_interval(ticks, resets, first, last)
        if (original_step is not None or cadence is not None) and (ticks[first], ticks[last]) != requested:
            raise ValueError("expected exact original tick boundaries for cadence check")
    elif any(first < i <= last for i in resets):
        raise ValueError("selected interval crosses a restored clock")
    largest = None
    window_start = first
    slowest = None
    deficit_start = first
    deficit = peak_deficit = 0
    worst_span = None
    original_steps = Counter()
    extras_per_interval = Counter()
    grid_coverage = Counter()
    longest_original_only = None
    run_start = first
    for i in range(first + 1, last + 1):
        # Count only accepted submissions between adjacent originals. This
        # exposes long drops back to baseline even if both workers drain.
        extras = originals[i][0] - originals[i - 1][0] - 1
        extras_per_interval[extras] += 1
        if extras:
            run_start = i
        else:
            span_us = submissions[originals[i][0]] - submissions[originals[run_start][0]]
            if longest_original_only is None or span_us > longest_original_only["host_us"]:
                longest_original_only = dict(first=run_start, last=i, host_us=span_us,
                                             guest_ticks=ticks[i] - ticks[run_start])
        guest = ticks[i] - ticks[i - 1]
        wall = originals[i][1] - originals[i - 1][1]
        if guest < 0 or wall <= 0 or slots[i] <= slots[i - 1]:
            raise ValueError("select a continuous clock interval")
        # Grid slots are timer opportunities, not physical display refreshes.
        # Keep each step separate so a fully used two-slot interval cannot
        # hide an unused third slot in a different interval at the same rate.
        step = slots[i] - slots[i - 1]
        if extras >= step:
            raise ValueError(f"original {i} and {extras} extra frames exceed {step} grid slots")
        grid_coverage[step, extras] += 1
        # Count original intervals separately from compositor submissions.
        # Extra poses and catch-up can conceal an altered guest cadence.
        original_steps[guest] += 1
        if original_step is not None and guest != original_step:
            raise ValueError(f"original {i} advanced {guest} ticks, expected {original_step}")
        # Find the largest loss of guest time over any contiguous span.
        # Keep sub-microsecond field fractions and discard earlier catch-up
        # so neither early nor late fast frames can hide a slowdown.
        deficit += wall * 486 - guest
        if deficit <= 0:
            deficit = 0
            deficit_start = i
        elif deficit > peak_deficit:
            peak_deficit = deficit
            worst_span = dict(first=deficit_start, last=i, deficit_us=round(deficit / 486, 2))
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
    gaps = [submissions[i] - submissions[i - 1] for i in range(begin + 1, finish + 1)]
    # The worst submission gap can fall between poses, far from the slowest
    # original. Locate its enclosing source interval before sorting the gaps.
    peak_end = begin + 1 + gaps.index(max(gaps))
    right = bisect_left(originals, (peak_end,), first + 1, last + 1)
    submission_gap = dict(first=right - 1, last=right,
                          from_lane=submitted_lanes[peak_end - 1], to_lane=submitted_lanes[peak_end],
                          host_us=gaps[peak_end - begin - 1],
                          source_us=originals[right][1] - originals[right - 1][1],
                          guest_us=round((ticks[right] - ticks[right - 1]) / 486, 2),
                          grid_slots=slots[right] - slots[right - 1],
                          supplemental=originals[right][0] - originals[right - 1][0] - 1)
    gaps.sort()
    if slowest:
        slowest["percent"] = round(slowest["percent"], 3)
    result = dict(first=first, last=last, first_tick=ticks[first], last_tick=ticks[last],
                  guest_speed_percent=round(guest_seconds * 1e8 / (source_end - source_begin), 3),
                  submissions_per_second=round(len(gaps) * 1e6 / sum(gaps), 3),
                  p99_us=gaps[math.ceil(len(gaps) * .99) - 1], max_us=gaps[-1],
                  original_intervals=last - first,
                  extras_per_interval=dict(sorted(extras_per_interval.items())),
                  grid_slots=slots[last] - slots[first],
                  grid_coverage=[dict(slots=step, supplemental=extra, intervals=count)
                                 for (step, extra), count in sorted(grid_coverage.items())],
                  longest_original_only=longest_original_only,
                  original_tick_steps=dict(sorted(original_steps.items())),
                  largest_guest_deficit=worst_span,
                  largest_submission_gap=submission_gap,
                  largest_source_gap=largest, slowest_half_second=slowest,
                  supplemental=len(gaps) - (last - first))
    if closed:
        result["manual_close"] = dict(submitted_originals=count, producer_drained=False)
    if send_durations:
        # End after the compositor's retirement pass. This measures host work,
        # not completion of asynchronous GPU execution or physical scanout.
        durations = sorted(send_durations[originals[i][0]] for i in range(first + 1, last + 1))
        result["original_send_through_retire_us"] = dict(
            count=len(durations), median=median(durations),
            p99=durations[math.ceil(len(durations) * .99) - 1], maximum=durations[-1])
    # The compositor can still be processing an earlier frame when the source
    # stalls. Match by host time, not frame number. Overlap does not imply cause.
    peak = largest["sequence"]
    left, right = originals[peak - 1][1], originals[peak][1]
    for start, flushed, lane, sequence, upload, setup, draw in send_stalls:
        overlap = min(right, flushed) - max(left, start)
        if overlap > 0:
            largest.setdefault("overlapping_sends", []).append(dict(
                lane=lane, sequence=sequence, overlap_us=overlap,
                upload_us=upload - start, setup_us=setup - upload,
                draw_us=draw - setup, flush_us=flushed - draw))
    if source_decode is not None:
        largest["video_decode"] = source_gap_decode(
            source_decode, originals[peak - 1][1], originals[peak][1])
    if producer_spans is not None:
        largest["producer_scopes"] = source_gap_spans(producer_spans, left, right)
    if gpu_clocks is not None:
        largest["gpu_clocks"] = source_gap_clocks(
            gpu_clocks, originals[peak - 1][1], originals[peak][1])
    if audio_marks is not None:
        audio_marks.extend(submissions[originals[i][0]] for i in range(first, last + 1))
    if source_audio_marks is not None:
        source_audio_marks.extend(originals[i][1] for i in range(first, last + 1))
    if cadence is not None:
        cadence.extend(ticks[i] for i in range(first, last + 1))
    # Supplemental lanes for sequence N fall between originals N-1 and N.
    # A sustained recorder can still have every extra submission withheld.
    held = [i for i, _ in speed_holds if first < i <= last]
    result["guest_speed_holds"] = dict(intervals=len(set(held)), lanes=len(held))
    if nonblocking_poses:
        result["busy_pose_drops"] = sum(first < i <= last for i in busy)
    if present_calls:
        # Submission starts before draw work. Present entry is a separate
        # pacing measurement and still cannot establish physical scanout.
        intervals = sorted(present_calls[i] - present_calls[i - 1]
                           for i in range(begin + 1, finish + 1))
        result["present_entry"] = dict(p99_us=intervals[math.ceil(len(intervals) * .99) - 1],
                                       max_us=intervals[-1])
        result["original_present_age"] = original_present_age(originals, present_calls, first, last)
        # A driver probe after Present can delay the next draw without
        # appearing in the Present duration. Measure accepted calls only.
        if surface_samples:
            by_window = {}
            for i, (window, state) in surface_samples.items():
                if begin <= i < finish:
                    by_window.setdefault(window, Counter())[state] += 1
            result["vrr_surface_by_window"] = by_window

            def tail(with_probe):
                values = sorted(post_present[i] for i in range(begin, finish)
                                if (i in surface_samples) == with_probe)
                if not values:
                    return None
                return dict(count=len(values), median_us=median(values),
                            max_us=values[-1], over_3ms=sum(t > 3000 for t in values))
            result["post_present"] = dict(surface_probe=tail(True), ordinary=tail(False))
        # For each gap count the preceding call, including the opening
        # original. The closing call cannot have delayed this interval.
        blocked = sorted(present_returns[i] - present_calls[i] for i in range(begin, finish))
        result["present_duration"] = dict(
            p99_us=blocked[math.ceil(len(blocked) * .99) - 1], max_us=blocked[-1],
            total_us=sum(blocked),
            min_return_to_submit_us=min(submissions[i + 1] - present_returns[i]
                                        for i in range(begin, finish)))
    if decode_path is not None:
        result["present_decode_overlap"] = present_decode_overlap(
            decode_path, present_calls, present_returns, begin, finish)
    if audio is not None:
        result["audio"] = window_audio(audio, source_begin, original_ends[last],
                                       final_original_us=original_ends[-1], sound_clock=sound_clock)
    if mixer is not None:
        result["mixer"] = mixer_window(
            mixer, source_begin, original_ends[last], source_us=[stamp for _, stamp in originals])
    if cpu is not None:
        def window(span):
            return (originals[span["first"]][1], originals[span["last"]][1]) if span else None

        result.update(cpu_profile(cpu, source_begin, source_end, guest_seconds,
                                  window(slowest), window(worst_span)))
    if capture is not None:
        streams = (workers, restarts, poses) if workers is not None else None
        result["capture"] = capture_profile(capture, ticks, originals, first, last, streams=streams,
                                            inactive_drain=inactive_drain)
    return result


def check_source_pairs(rows, first, last):
    """Require distinct RGB in every submitted two-pose gap in a readback window."""
    samples = {}
    previous_early = None
    expected = set()
    for row in rows:
        if row[:1] == ["submit"]:
            lane, sequence = map(int, row[1:3])
            # measure() has already verified submission order and lane uniqueness.
            if first < sequence <= last and lane == 2 and previous_early == sequence:
                expected.add(sequence)
            previous_early = sequence if lane == 1 else None
        elif row[:1] == ["source_rgb"]:
            sequence, size, changed, peak, total = map(int, row[1:])
            if not first < sequence <= last:
                continue
            if (sequence in samples or size <= 0 or not 0 <= changed <= size or
                    not 0 <= peak <= 255 or bool(peak) != bool(changed) or
                    not max(0, changed + peak - 1) <= total <= 3 * changed * peak):
                raise ValueError("duplicate or invalid source RGB comparison")
            samples[sequence] = changed
    if not expected or samples.keys() != expected:
        raise ValueError("source RGB probes must cover exactly the submitted pairs")
    duplicates = sorted(sequence for sequence, changed in samples.items() if not changed)
    if duplicates:
        raise ValueError(f"{len(duplicates)} identical source RGB pairs, first at {duplicates[0]}")
    return dict(distinct_pairs=len(samples), minimum_changed_pixels=min(samples.values()))


def check_retry_drain(lines, lane, offset, segment, count):
    """Check the replacement worker consumed every packet through producer exit."""
    markers = (
        f"[capture segment] worker display offset={offset}",
        f"[pose worker reused] lane={lane} segment={segment}",
        f"[pose producer completed] consumed={count}",
        f"[pose recovery] reader relinquished lane={lane} at sequence={count} segment={segment}",
    )
    index = 0
    for line in lines:
        if index == 0 and line.strip() != markers[0]:
            continue
        if not line.startswith(("[capture segment] worker display offset=", "[pose worker reused]",
                                "[pose producer completed]", "[pose recovery] reader relinquished",
                                "[pose supervisor]")):
            continue
        # Current renderers exit after reporting consumption. Independently
        # verify the supervisor observed a clean exit and the final packet.
        if index == 3 and line.strip() == (
                f"[pose supervisor] exited lane={lane} retired={count - 1} segment={segment}"):
            index += 1
            continue
        if index >= len(markers) or (line.strip() != markers[index] and
                                     not (index == 1 and line.startswith(markers[index] + " pid="))):
            raise ValueError(f"unexpected worker {lane} event during retry drain")
        index += 1
    if index != len(markers):
        raise ValueError(f"incomplete worker {lane} retry drain")


def check_gameplay_retry(rows, session, workers=None, *, nonblocking_poses=False):
    """Verify the first inactive-to-gameplay retry, independent of menu screenshots."""
    rows = list(rows)
    stopped = returned = ready = restart = None
    drain = None
    for line in session:
        if "[tick start]" in line:
            raise ValueError("scripted Start fixture in live retry")
        if workers is not None and restart is not None and "[capture drain]" in line:
            match = re.search(r"\[capture drain\] original=(\d+) accepted=(\d+) published=(\d+) "
                              r"queued=(\d+) failed=(\d+)$", line)
            if not match or drain is not None:
                raise ValueError("invalid or duplicate replacement capture drain")
            drain = tuple(map(int, match.groups()))
        if stopped is None:
            match = re.search(r"\[inactive gameplay\] retiring at original=(\d+)", line)
            if match:
                stopped = int(match[1])
        elif returned is None:
            match = re.search(r"\[capture room\] return sequence=(\d+) tick=\d+ room=(area\w{3})", line)
            if match:
                returned, room = int(match[1]), match[2]
        elif ready is None:
            match = re.search(r"\[capture room ready\] frame=(\d+) room=(area\w{3})", line)
            if match:
                if match[2] != room:
                    raise ValueError("retry room changed before readiness")
                ready = int(match[1])
        elif restart is None:
            match = re.search(r"\[gx pose restart\] capture armed at original=(\d+)$", line)
            if match:
                restart = int(match[1])
    if None in (stopped, returned, ready, restart) or not stopped < returned < ready <= restart:
        raise ValueError("missing or out-of-order gameplay retry")

    first = {}
    previous = set()
    resumed = None
    last = None
    changes = set()
    for row in rows:
        if not row:
            continue
        if row[0] == "held_room_change":
            changes.add(int(row[1]))
        elif row[0] == "held_restored_clock":
            if int(row[1]) >= stopped:
                raise ValueError("restore during gameplay retry")
            previous.clear()
        elif row[0] == "pose_stream_restarted" and last is not None and last >= returned:
            if resumed is not None and workers is not None:
                raise ValueError("retry drain requires a single replacement through shutdown")
            resumed = int(row[1]) if workers is not None else True
        elif row[0] == "submit":
            lane, seq = map(int, row[1:3])
            if not lane:
                last = seq
            elif seq < stopped:
                previous.add(lane)
            elif seq <= restart or not resumed:
                raise ValueError("stale pose submitted during retry")
            elif seq > restart:
                first.setdefault(lane, seq)
    if last is None or returned not in changes or previous != {1, 2} or set(first) != previous:
        raise ValueError("missing room boundary or worker submission")
    both = max(first.values())
    if any(returned < seq <= both for seq in changes):
        raise ValueError("another room change before both workers resumed")
    # Check the entire interval for restores, clock reversals and incomplete drains.
    measure(rows, stopped, last, nonblocking_poses=nonblocking_poses)
    # Keep the restart separate from the loading screen and subsequent play.
    # A late original and a long Present call need different fixes.
    startup = measure(rows, restart, both, nonblocking_poses=nonblocking_poses)
    recovery = dict(originals=both - restart, largest_source_gap=startup["largest_source_gap"],
                    max_submission_gap_us=startup["max_us"])
    if workers is not None:
        if drain is None:
            raise ValueError("missing replacement capture drain")
        final, accepted, published, queued, failed = drain
        if failed or queued or published != accepted or final != restart + published:
            raise ValueError("replacement recorder did not publish a complete stream")
        left, right = workers
        for lane, lines in enumerate((left, right), 1):
            check_retry_drain(lines, lane, restart + 1, resumed, published)
        if final != last:
            raise ValueError(f"both workers drained {published} packets through original {final}, "
                             f"but display ended at original {last}")
        recovery["packets_per_worker"] = published
    if "present_entry" in startup:
        recovery.update(max_present_gap_us=startup["present_entry"]["max_us"],
                        max_present_duration_us=startup["present_duration"]["max_us"])
    return dict(retired=stopped, returned=returned, ready=ready, armed=restart,
                first_submissions=[first[1], first[2]], originals_to_resume=both - returned,
                recovery=recovery)


def gameplay_polls(lines, first, last, step):
    """Require both controller polls per field on a single-field gameplay route."""
    if step <= 0 or first >= last or (last - first) % step:
        raise ValueError("invalid gameplay poll window")
    polls = []
    for line in lines:
        if "[poll410]" not in line:
            continue
        match = re.fullmatch(r"\[poll410\] (\d+) ([a-f0-9]{8}) ([a-f0-9]{4}) "
                             r"([a-f0-9]{16}) ([a-f0-9]{16}) (\d+) (\d+) (\d+)", line.strip())
        if not match:
            raise ValueError("malformed gameplay poll")
        tick = int(match[1])
        if not first <= tick < last:
            continue
        if polls and tick <= polls[-1][0]:
            raise ValueError("duplicate or reversed gameplay poll")
        if (tick - first) // step != len(polls) // 2:
            raise ValueError("expected two gameplay polls per field")
        if int(match[6]) > 65535 or max(int(match[7]), int(match[8])) > 255:
            raise ValueError("invalid controller value")
        polls.append((tick, *match.groups()[1:]))
    if len(polls) != 2 * ((last - first) // step):
        raise ValueError("incomplete gameplay poll window")
    return polls


def check_aim_sweep(polls):
    """Check both polls against the scripted Disc 2 input, even if both runs lost input."""
    if len(polls) < 360:
        raise ValueError("aim sweep requires at least 180 fields")
    for i, poll in enumerate(polls):
        field = i // 2
        phase = field % 120
        expected = (256 if field % 60 < 30 else 0, 68 + 2 * min(phase, 120 - phase),
                    152 if field % 180 < 90 else 104)
        if tuple(map(int, poll[5:])) != expected:
            raise ValueError(f"aim sweep differs at poll {i}")
    return dict(fields=len(polls) // 2,
                button_transitions=sum(a[5] != b[5] for a, b in zip(polls, polls[1:])))


def compare_gameplay_polls(candidate, control, first, last, step, *, aim_sweep=False):
    active = gameplay_polls(candidate, first, last, step)
    baseline = gameplay_polls(control, first, last, step)
    fields = ("tick", "player", "health", "actor hash", "camera hash", "buttons", "stick X", "stick Y")
    for index, (a, b) in enumerate(zip(active, baseline)):
        for name, left, right in zip(fields, a, b):
            if left != right:
                raise ValueError(f"gameplay poll {index} differs in {name}")
    report = dict(
        matched=len(active),
        health_changes=sum(a[2] != b[2] for a, b in zip(active, active[1:])),
        actor_states=len({p[3] for p in active}), camera_states=len({p[4] for p in active}),
        off_center=sum(p[6:] != ("128", "128") for p in active))
    if aim_sweep:
        report["aim_sweep"] = check_aim_sweep(active)
    return report


def read_control(control, result, step=None, cadence=None, audio_marks=None, *,
                 audio=None, sound_clock=None, source_audio_marks=None):
    first, last = result["first_tick"], result["last_tick"]
    with (control / "display.log").open(encoding="utf-8", newline="") as display:
        baseline = measure(csv.reader(display), first, last, guest_ticks=True,
                           original_step=step, cadence=cadence, audio_marks=audio_marks,
                           source_audio_marks=source_audio_marks,
                           audio=audio, sound_clock=sound_clock)
    if baseline["supplemental"]:
        raise ValueError("supplemental submissions in gameplay control")
    path = session_log(control)
    with path.open(encoding="utf-8", errors="replace") as reference:
        if any("[gx capture start]" in line for line in reference):
            raise ValueError("recording enabled in gameplay control")
    if audio is not None:
        result["control_audio"] = baseline["audio"]
    return path


def check_cadence_control(control, result, cadence, audio_marks=None, *,
                          audio=None, sound_clock=None, source_audio_marks=None):
    """Compare every original across loading gaps and deliberate rate changes."""
    if not result["supplemental"]:
        raise ValueError("cadence comparison needs supplemental submissions")
    expected = []
    read_control(control, result, cadence=expected, audio_marks=audio_marks,
                 audio=audio, sound_clock=sound_clock, source_audio_marks=source_audio_marks)
    offsets = [i for i, (a, b) in enumerate(zip(cadence, expected)) if a != b]
    if offsets or len(cadence) != len(expected):
        # A single missed field can shift many indices until the next rate
        # change. Count timestamp occurrences too, including duplicate ticks.
        observed, reference = Counter(cadence), Counter(expected)
        missing, extra = reference - observed, observed - reference
        details = (f"missing={sum(missing.values())} first_missing={min(missing, default=None)} "
                   f"extra={sum(extra.values())} first_extra={min(extra, default=None)}")
        if len(cadence) != len(expected):
            raise ValueError(f"original count differs from control ({len(cadence)} vs "
                             f"{len(expected)}), {details}")
        first = offsets[0]
        delta = cadence[first] - expected[first]
        raise ValueError(f"original offset {first} differs by {delta} ticks, "
                         f"mismatched_offsets={len(offsets)} last_offset={offsets[-1]} {details}")
    return len(expected) - 1


def check_poll_control(directory, control, result, step, *, aim_sweep=False):
    if not step or not result["supplemental"]:
        raise ValueError("poll comparison needs --original-step and supplemental submissions")
    reference = read_control(control, result, step)
    return compare_poll_logs(directory, reference, result, step, aim_sweep=aim_sweep)


def compare_poll_logs(directory, reference, result, step, *, aim_sweep=False):
    session = session_log(directory)
    with session.open(encoding="utf-8", errors="replace") as game, \
            reference.open(encoding="utf-8", errors="replace") as baseline:
        return compare_gameplay_polls(game, baseline, result["first_tick"], result["last_tick"], step,
                                      aim_sweep=aim_sweep)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("first", type=int)
    parser.add_argument("last", type=int)
    parser.add_argument("--cpu", action="store_true", help="Include process costs and available host load counters")
    parser.add_argument("--manual-close", action="store_true",
                        help="Require a window-close summary instead of a producer drain")
    parser.add_argument("--source-decode", action="store_true",
                        help="Measure video thread samples during the largest original publication gap")
    parser.add_argument("--producer-spans", action="store_true",
                        help="Measure timed scopes within the largest source gap using spans.csv")
    parser.add_argument("--gpu-clocks", action="store_true",
                        help="Bracket the largest original publication gap using clocks.csv")
    parser.add_argument("--guest-ticks", action="store_true",
                        help="Select by 486 MHz guest ticks instead of original sequence numbers")
    parser.add_argument("--original-step", type=int,
                        help="Require a fixed tick step and exact boundaries on a known constant-cadence route")
    parser.add_argument("--nonblocking-poses", action="store_true",
                        help="Account for confirmed busy optional presents separately from submissions")
    parser.add_argument("--source-pairs", action="store_true",
                        help="Check every submitted pair against full RGB readback in this interval")
    parser.add_argument("--cadence-control", type=Path,
                        help="Match ordered original ticks across mixed rates to an originals-only run")
    parser.add_argument("--aim-sweep", action="store_true",
                        help="Require the Disc 2 aim and button script starting at the first selected field")
    parser.add_argument("--poll-control", type=Path,
                        help="Compare two polls per field using --original-step or the same NTSC --cadence-control")
    parser.add_argument("--mixer", action="store_true",
                        help="Check private mixer.csv queue depths and fail on gaps or skips")
    parser.add_argument("--audio-offsets", action="store_true",
                        help="Compare 10 ms RMS envelopes and report quiet spans against --cadence-control")
    parser.add_argument("--audio", action="store_true",
                        help="Check 48 kHz Windows loopback through the last submission")
    parser.add_argument("--audio-shutdown", action="store_true",
                        help="Also compare loopback timing with instrumented audio stream shutdown")
    parser.add_argument("--capture", action="store_true",
                        help="Measure game speed within each completed recording span")
    parser.add_argument("--decode-overlap", action="store_true",
                        help="Intersect Present calls with sampled video-thread decoding")
    parser.add_argument("--single-worker", action="store_true",
                        help="Validate a single midpoint worker with --streams (default is two)")
    parser.add_argument("--streams", action="store_true",
                        help="Verify recording offsets, supplemental submissions and final worker drain")
    parser.add_argument("--inactive-drain", action="store_true",
                        help="With --streams, verify final inactive retirement including prior queue or speed recoveries")
    parser.add_argument("--retry", action="store_true",
                        help="Verify room and worker recovery after inactive gameplay")
    parser.add_argument("--retry-drain", action="store_true",
                        help="Also verify a single replacement through shutdown in both worker logs")
    args = parser.parse_args()
    if args.inactive_drain and (not args.streams or args.retry or args.retry_drain):
        parser.error("--inactive-drain requires --streams without retry checks")
    if args.single_worker and (not args.streams or args.retry or args.retry_drain):
        parser.error("--single-worker requires --streams without the two-worker retry checks")
    if args.aim_sweep and (not args.poll_control or args.original_step != 8108100):
        parser.error("--aim-sweep requires --poll-control and --original-step 8108100")
    try:
        with ExitStack() as stack:
            def open_trace(name):
                return stack.enter_context((args.directory / name).open(encoding="utf-8", newline=""))

            sound_clock = None
            if args.audio_shutdown:
                session = session_log(args.directory)
                sound_clock = stack.enter_context(session.open(encoding="utf-8", errors="replace"))
            capture = None
            if args.capture or args.streams:
                session = session_log(args.directory)
                capture = stack.enter_context(session.open(encoding="utf-8", errors="replace"))
            lanes = (1,) if args.single_worker else (1, 2)
            workers = [open_trace(f"worker-{lane}.log") for lane in lanes] if args.streams else None
            decode_path = args.directory / "fifo-phases.csv.cycles" if args.decode_overlap else None
            if args.audio_offsets and not args.cadence_control:
                raise ValueError("--audio-offsets requires --cadence-control")
            marks = [] if args.audio_offsets else None
            source_marks = [] if args.audio_offsets else None
            cadence = [] if args.cadence_control else None
            result = measure(csv.reader(open_trace("display.log")), args.first, args.last,
                             csv.reader(open_trace("cpu.csv")) if args.cpu else None,
                             guest_ticks=args.guest_ticks, capture=capture, original_step=args.original_step,
                             workers=workers, decode_path=decode_path, cadence=cadence,
                             manual_close=args.manual_close, inactive_drain=args.inactive_drain,
                             source_decode=(args.directory / "fifo-phases.csv.cycles"
                                            if args.source_decode else None),
                             nonblocking_poses=args.nonblocking_poses,
                             gpu_clocks=csv.reader(open_trace("clocks.csv")) if args.gpu_clocks else None,
                             sound_clock=sound_clock, audio_marks=marks, source_audio_marks=source_marks,
                             producer_spans=(csv.reader(open_trace("spans.csv"))
                                             if args.producer_spans else None),
                             mixer=csv.reader(open_trace("mixer.csv")) if args.mixer else None,
                             audio=csv.DictReader(open_trace("windows-audio.csv"))
                             if args.audio or args.audio_shutdown or args.audio_offsets else None)
            if args.source_pairs:
                result["source_rgb"] = check_source_pairs(
                    csv.reader(open_trace("display.log")), result["first"], result["last"])
            if args.cadence_control:
                reference = [] if args.audio_offsets else None
                reference_source = [] if args.audio_offsets else None
                control_packets = control_clock = None
                if args.audio_offsets:
                    path = args.cadence_control / "windows-audio.csv"
                    with path.open(encoding="utf-8", newline="") as baseline:
                        control_packets = list(csv.DictReader(baseline))
                    if args.audio_shutdown:
                        session = session_log(args.cadence_control)
                        control_clock = stack.enter_context(session.open(encoding="utf-8", errors="replace"))
                result["matched_original_intervals"] = check_cadence_control(
                    args.cadence_control, result, cadence, reference,
                    audio=control_packets, sound_clock=control_clock,
                    source_audio_marks=reference_source)
                if args.audio_offsets:
                    preview_packets = list(csv.DictReader(open_trace("windows-audio.csv")))
                    quiet = {}
                    try:
                        result["audio"]["envelope_windows"] = envelope_offsets(
                            preview_packets, control_packets,
                            list(zip(marks, reference, cadence, strict=True)), quiet=quiet)
                    except ValueError as error:
                        result["audio"]["envelope_error"] = str(error)
                    else:
                        result["audio"]["quiet_intervals"] = quiet
                    try:
                        result["audio"]["source_envelope_windows"] = envelope_offsets(
                            preview_packets, control_packets,
                            list(zip(source_marks, reference_source, cadence, strict=True)))
                    except ValueError as error:
                        result["audio"]["source_envelope_error"] = str(error)
            if args.poll_control:
                if args.original_step is not None:
                    result["gameplay_polls"] = check_poll_control(
                        args.directory, args.poll_control, result, args.original_step,
                        aim_sweep=args.aim_sweep)
                else:
                    # The cadence check above verified every original against this
                    # control. A held picture still needs both polls on each field.
                    if (not args.cadence_control or
                            args.cadence_control.resolve() != args.poll_control.resolve()):
                        raise ValueError("field polls require the same --cadence-control or --original-step")
                    field = 8_108_100
                    if any(t <= 0 or t % field for t in result["original_tick_steps"]):
                        raise ValueError("original cadence is not aligned to NTSC fields")
                    result["gameplay_polls"] = compare_poll_logs(
                        args.directory, session_log(args.poll_control), result, field)
            if args.retry or args.retry_drain:
                session = session_log(args.directory)
                with session.open(encoding="utf-8", errors="replace") as game:
                    workers = None
                    if args.retry_drain:
                        workers = [open_trace(f"worker-{lane}.log") for lane in (1, 2)]
                    result["retry"] = check_gameplay_retry(csv.reader(open_trace("display.log")),
                                                           game, workers,
                                                           nonblocking_poses=args.nonblocking_poses)
    except (ValueError, IndexError, KeyError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    if any(q["empty"] or q["over_limit"] for q in result.get("mixer", {}).values()):
        raise SystemExit(1)
    failures = {"selected_error", "full_recording_error", "playback_error", "shutdown_error",
                "envelope_error"}
    if any(failures.intersection(result.get(key, {})) for key in ("audio", "control_audio")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
