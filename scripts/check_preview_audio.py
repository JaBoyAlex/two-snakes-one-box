"""Check process-loopback continuity through high-refresh worker restarts."""

import argparse
from bisect import bisect_left, bisect_right
import math
from statistics import correlation, StatisticsError
import csv
import json
from pathlib import Path
import re


MAX_PACKET_ERROR_100NS = 20_000


class AudioTimingError(ValueError):
    """A packet clock discontinuity within an otherwise readable recording."""


def session_log(case):
    """Require a single unambiguous producer log across both harness layouts."""
    logs = [log for profile in ("fresh-profile", "data")
            for log in (case / profile / "logs").glob("session-*.log")]
    if len(logs) != 1:
        raise ValueError(f"expected one producer session log, found {len(logs)}")
    return logs[0]


def packet_int(row, field):
    try:
        return int(row[field])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"missing or invalid audio packet field {field}") from exc


def audio_span(rows, rate, *, last_original_us=None, reference='last original'):
    """Use 100 ns QPC timestamps. Silent packets still advance the device clock."""
    start = end = None
    count = peak = max_error = 0
    for row in rows:
        stamp, frames, flags = (packet_int(row, k) for k in ("qpc_100ns", "frames", "flags"))
        if stamp <= 0 or frames <= 0 or rate <= 0 or flags & ~2:
            raise ValueError("invalid audio packet, discontinuity or unreliable timestamp")
        if start is None:
            start = stamp
        else:
            error = abs(stamp - end)
            if stamp <= previous or error > MAX_PACKET_ERROR_100NS:
                detail = ""
                if last_original_us is not None:
                    offset = (end - last_original_us * 10) / 10_000
                    detail = f", expected packet at {offset:+.3f} ms relative to {reference}"
                raise AudioTimingError(f"audio packet timing error of {error / 10_000:.3f} ms "
                                       f"or clock reversal{detail}")
            max_error = max(max_error, error)
        if not flags & 2:
            peak = max(peak, packet_int(row, "peak"))
        end = stamp + round(frames * 10_000_000 / rate)
        previous = stamp
        count += 1
    if count < 2 or peak <= 1:
        raise ValueError("insufficient loopback data or no signal above the noise floor")
    return start, end, count, max_error


def report_signal_coverage(result, rows, rate, cutoff, verified_count):
    """Locate the last signal packet and check continuity up to and including it."""
    # A malformed tail cannot establish which packet was the last signal.
    try:
        for i in range(len(rows) - 1, -1, -1):
            row = rows[i]
            flags = packet_int(row, "flags")
            frames = packet_int(row, "frames")
            if flags & ~2 or frames <= 0:
                return
            if not flags and packet_int(row, "peak") > 1:
                break
        else:
            return
    except ValueError:
        return

    signal_end = packet_int(row, "qpc_100ns") + round(frames * 10_000_000 / rate)
    result["last_signal_end_relative_to_final_original_ms"] = (signal_end - cutoff) / 10_000
    # A gap after the last original can still interrupt trailing game audio.
    # Start at the last verified packet to check the join and any intervening
    # silence. Earlier packets already passed the final-original check.
    if i < verified_count:
        result["continuous_through_last_signal"] = True
        return
    try:
        audio_span(rows[verified_count - 1:i + 1], rate)
    except ValueError:
        result["continuous_through_last_signal"] = False
    else:
        result["continuous_through_last_signal"] = True


def stream_lifetime(lines):
    """Return the final successful stream's start, stop request and stop completion."""
    transitions = {None: ("start",), "start": ("started",), "started": ("stop",),
                   "stop": ("stopped",), "stopped": ("start", "destroyed")}
    state = None
    times = {}
    for line in lines:
        if "[sound clock]" not in line:
            continue
        match = re.search(r"\[sound clock\] (\w+) us=(\d+)\s*$", line)
        if not match:
            raise ValueError("malformed sound clock event")
        event, stamp = match[1], int(match[2])
        if event not in transitions.get(state, ()):
            raise ValueError(f"unexpected sound clock event {event}")
        if stamp <= 0 or stamp < times.get(state, 0):
            raise ValueError("invalid sound clock timestamp")
        times[event] = stamp
        state = event
    if state != "destroyed" or times["stop"] <= times["started"]:
        raise ValueError("missing completed sound stream")
    return times["started"], times["stop"], times["stopped"]


def shutdown_timing(rows, rate, lifetime):
    """Locate timing faults across the final backend lifetime, including quiet edges."""
    started, stop, stopped = lifetime
    result = {"stop_call_us": stopped - stop}
    end = last_signal_end = fault = last_fault = None
    previous_peak = previous_device_frame = None
    stop_faults = []
    phases = dict(before_start=0, playback=0, during_stop=0, after_stop=0)
    for row in rows:
        stamp, frames, flags = (packet_int(row, k) for k in ("qpc_100ns", "frames", "flags"))
        if stamp <= 0 or frames <= 0 or flags & ~2:
            raise ValueError("invalid audio packet in shutdown trace")
        peak = 0 if flags & 2 else packet_int(row, "peak")
        if peak < 0:
            raise ValueError("invalid peak in shutdown trace")
        device_frame = row.get("device_frames")
        if end is not None and abs(stamp - end) > MAX_PACKET_ERROR_100NS:
            # A loopback startup discontinuity must not mask a later dropout.
            # Count each fault once, with a stop overlap taking precedence.
            last_fault = left, right = min(end, stamp), max(end, stamp)
            if fault is None:
                fault = last_fault
            if right < started * 10:
                phases["before_start"] += 1
            elif right < stop * 10:
                phases["playback"] += 1
            elif left <= stopped * 10:
                phases["during_stop"] += 1
                detail = dict(expected_ms=(end - stop * 10) / 10_000,
                              actual_ms=(stamp - stop * 10) / 10_000,
                              previous_peak=previous_peak, next_peak=peak)
                try:
                    former_frame, next_frame = int(previous_device_frame), int(device_frame)
                except (TypeError, ValueError):
                    pass  # Older traces can omit the device frame position.
                else:
                    if former_frame >= 0 and next_frame >= 0:
                        detail["device_frame_repeated"] = former_frame == next_frame
                stop_faults.append(detail)
            else:
                phases["after_stop"] += 1
        end = stamp + round(frames * 10_000_000 / rate)
        if peak > 1:
            last_signal_end = end
        previous_peak, previous_device_frame = peak, device_frame
    if end is None or end <= stopped * 10 or last_signal_end is None:
        raise ValueError("missing audio coverage through shutdown")
    result["last_signal_to_stop_ms"] = (stop * 10 - last_signal_end) / 10_000
    if fault:
        result["first_fault_relative_to_stop_ms"] = [(t - stop * 10) / 10_000 for t in fault]
        result["first_fault_overlaps_stop"] = fault[0] <= stopped * 10 and fault[1] >= stop * 10
        result["fault_counts"] = phases
        result["last_fault_relative_to_stop_ms"] = [(t - stop * 10) / 10_000 for t in last_fault]
    if stop_faults:
        result["stop_faults"] = stop_faults
    return result


def running_audio(rows, stamps, rate, lifetime):
    """Check backend playback separately from loopback startup and teardown."""
    started, stop, _ = lifetime
    begin = bisect_right(stamps, started * 10) - 1
    finish = bisect_right(stamps, stop * 10 - 1)
    if begin < 0 or finish <= begin:
        raise ValueError("missing loopback at playback start")
    first_end = stamps[begin] + round(packet_int(rows[begin], "frames") * 10_000_000 / rate)
    if first_end <= started * 10:
        raise ValueError("gap at playback start")
    _, end, count, error = audio_span(rows[begin:finish], rate)
    if end < stop * 10:
        missing_ms = (stop * 10 - end) / 10_000
        if finish == len(rows):
            raise ValueError(f"loopback capture ends {missing_ms:.3f} ms before playback stop")
        raise ValueError(f"gap of {missing_ms:.3f} ms before playback stop")
    return dict(packets=count, max_packet_error_us=error / 10)


def window_audio(rows, first_us, last_us, rate=48_000, *, final_original_us=None, sound_clock=None):
    """Check every packet overlapping the selected source-to-display interval."""
    if rate <= 0 or first_us >= last_us:
        raise ValueError("invalid audio interval")
    rows = list(rows)
    stamps = [packet_int(row, "qpc_100ns") for row in rows]
    if any(a >= b for a, b in zip(stamps, stamps[1:])):
        raise ValueError("audio timestamp reversal")
    # Keep the packet containing the first publication, including when it
    # begins before the selected interval. Cover the closing call's return.
    first, last = first_us * 10, last_us * 10
    begin = bisect_right(stamps, first) - 1
    finish = bisect_right(stamps, last)
    if begin < 0 or finish <= begin:
        raise ValueError("loopback does not cover the selected interval")
    first_end = stamps[begin] + round(packet_int(rows[begin], "frames") * 10_000_000 / rate)
    if first_end <= first:
        raise ValueError("loopback gap at first publication")
    try:
        _, end, count, error = audio_span(rows[begin:finish], rate, last_original_us=first_us,
                                          reference="first selected publication")
    except AudioTimingError as exc:
        # A dropout fails the selected window. Still locate independent faults
        # at startup and shutdown and retain the pacing and mixer measurements.
        result = {"selected_error": str(exc)}
    else:
        if end <= last:
            result = {"selected_error": "loopback ended before final submission completed"}
        else:
            result = dict(packets=count, max_packet_error_us=error / 10)
    try:
        _, full_end, _, _ = audio_span(rows, rate, last_original_us=last_us,
                                       reference="selected submission end")
        if final_original_us is not None and full_end <= final_original_us * 10:
            raise ValueError("loopback ended before the final original submission completed")
    except ValueError as exc:
        result["full_recording_error"] = str(exc)
        # Keep the full failure, even when only the shutdown tail was affected.
        if final_original_us is not None:
            cutoff = final_original_us * 10
            prefix = rows[:bisect_right(stamps, cutoff)]
            try:
                _, covered, _, _ = audio_span(prefix, rate)
            except ValueError:
                result["continuous_through_final_original"] = False
                # A gap before the selected run can obscure a second dropout
                # after it. Check the entire tail from the first publication
                # without weakening the full recording or playback checks.
                if begin:
                    tail = {}
                    result["from_selected_start"] = tail
                    try:
                        _, covered, count, error = audio_span(prefix[begin:], rate)
                    except ValueError as exc:
                        tail["continuous_through_final_original"] = False
                        tail["error"] = str(exc)
                    else:
                        tail.update(continuous_through_final_original=covered > cutoff,
                                    packets=count, max_packet_error_us=error / 10)
                        if covered > cutoff:
                            report_signal_coverage(tail, rows[begin:], rate, cutoff, count)
            else:
                result["continuous_through_final_original"] = covered > cutoff
                if covered > cutoff:
                    report_signal_coverage(result, rows, rate, cutoff, len(prefix))
    if sound_clock is not None:
        lifetime = stream_lifetime(sound_clock)
        started, stop, _ = lifetime
        if not started <= first_us < last_us <= stop:
            raise ValueError("selected interval outside final running audio stream")
        try:
            result["shutdown"] = shutdown_timing(rows, rate, lifetime)
        except ValueError as exc:
            result["shutdown_error"] = str(exc)
        try:
            result["playback"] = running_audio(rows, stamps, rate, lifetime)
        except ValueError as exc:
            result["playback_error"] = str(exc)
            # Keep both failures visible when only quiet lead-in/tail packets
            # are affected. Include all silence between signal packets.
            try:
                signal = [i for i, row in enumerate(rows)
                          if not packet_int(row, "flags") and packet_int(row, "peak") > 1]
                if signal:
                    _, _, count, error = audio_span(rows[signal[0]:signal[-1] + 1], rate)
                    result["signal_span"] = dict(packets=count, max_packet_error_us=error / 10)
            except ValueError as signal_error:
                result["signal_span_error"] = str(signal_error)
    return result


def mixer_window(rows, first_us, last_us, *, source_us=None):
    """Count queue corrections before the mixer fills gaps or skips old audio."""
    rows = iter(rows)
    header = next(rows, [])
    if (len(header) != 4 or header[::2] != ["count", "capacity"] or
            next(rows, []) != ["us", "queue", "limit", "depth"]):
        raise ValueError("invalid mixer trace header")
    count, capacity = int(header[1]), int(header[3])
    if not 0 < count <= capacity or first_us >= last_us:
        raise ValueError("incomplete mixer trace or invalid interval")
    queues = {"dma": [], "stream": []}
    previous = seen = 0
    for stamp, name, limit, depth in rows:
        stamp, limit, depth = int(stamp), int(limit), int(depth)
        if (stamp <= 0 or stamp < previous or name not in queues or
                not 4 <= limit <= 256 or not 0 <= depth <= 255):
            raise ValueError("invalid mixer sample")
        previous = stamp
        seen += 1
        queues[name].append((stamp, limit, depth))
    if seen != count:
        raise ValueError("mixer sample count mismatch")

    result = {}
    if source_us is not None and (
            not source_us or source_us[0] > first_us or
            any(a >= b for a, b in zip(source_us, source_us[1:]))):
        raise ValueError("invalid mixer source clock")
    for name, samples in queues.items():
        selected = [(limit, depth) for t, limit, depth in samples if first_us <= t < last_us]
        if not selected or samples[0][0] > first_us or samples[-1][0] < last_us:
            raise ValueError(f"incomplete {name} mixer coverage")
        # Preserve the historical "empty" count for a queue with one retained
        # granule. Depth zero cannot reuse audio, even when gap filling is enabled.
        result[name] = dict(samples=len(selected), empty=sum(d == 1 for _, d in selected),
                            no_history=sum(d == 0 for _, d in selected),
                            over_limit=sum(d > limit for limit, d in selected),
                            limits=sorted({limit for limit, _ in selected}))
        if source_us is not None:
            # A later source may arrive before the final submission finishes.
            events = []
            for stamp, limit, depth in samples:
                if not first_us <= stamp < last_us or 1 < depth <= limit:
                    continue
                if depth == 0:
                    kind = "no_history"
                elif depth == 1:
                    kind = "empty"
                else:
                    kind = "over_limit"
                index = bisect_right(source_us, stamp) - 1
                events.append(dict(source=index, after_source_us=stamp - source_us[index],
                                   depth=depth, limit=limit, kind=kind))
            result[name]["corrections"] = events
    return result


def quiet_intervals(packets, marks):
    """Locate quiet spans of at least 100 ms between matched submissions.

    Input is the continuous 48 kHz, 10 ms packet slice verified below. Include
    silent packets and clip both edges to avoid counting adjacent gameplay.
    A quiet span is a comparison point, not by itself evidence of a dropout.
    """
    times = [stamp * 10 for stamp, _ in marks]
    spans = []
    start = None
    for row in packets:
        stamp = packet_int(row, "qpc_100ns")
        quiet = packet_int(row, "flags") & 2 or packet_int(row, "peak") <= 1
        if quiet and start is None:
            start = max(times[0], stamp)
        if start is None:
            continue
        end = min(times[-1], stamp + 100_000 if quiet else stamp)
        if quiet and end < times[-1]:
            continue
        if end - start >= 1_000_000:
            i = bisect_right(times, start) - 1
            spans.append(dict(tick=marks[i][1], after_submission_ms=(start - times[i]) / 10_000,
                              duration_ms=(end - start) / 10_000))
        start = None
    return spans


def envelope_offsets(rows, control, anchors, *, quiet=None):
    """Compare 3 s RMS windows at matched submissions. Positive means later preview audio."""
    def packets(data, column):
        stamps, levels = [], []
        for row in data:
            stamp = packet_int(row, "qpc_100ns")
            if stamp <= 0 or (stamps and stamp <= stamps[-1]):
                raise ValueError("invalid envelope packet timestamp")
            stamps.append(stamp)
        first, last = anchors[0][column] * 10, anchors[-1][column] * 10
        begin = bisect_right(stamps, first) - 1
        end = bisect_left(stamps, last)
        if begin < 0 or begin >= end:
            raise ValueError("missing envelope coverage")
        audio_span(data[begin:end], 48000)
        if stamps[begin] + 100000 <= first or stamps[end - 1] + 100000 < last:
            raise ValueError("incomplete envelope coverage")
        for row in data[begin:end]:
            if packet_int(row, "frames") != 480:
                raise ValueError("expected 10 ms loopback packets at 48 kHz")
            try:
                rms = 0.0 if packet_int(row, "flags") & 2 else float(row["rms"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("invalid packet RMS") from exc
            if not math.isfinite(rms) or rms < 0:
                raise ValueError("invalid packet RMS")
            levels.append(rms)
        if quiet is not None:
            marks = [(point[column], point[2]) for point in anchors]
            quiet["preview" if column == 0 else "control"] = quiet_intervals(data[begin:end], marks)
        return stamps[begin:end], levels

    if len(anchors) < 2:
        raise ValueError("missing matched audio anchors")
    if any(a[0] >= b[0] or a[1] >= b[1] or a[2] > b[2]
           for a, b in zip(anchors, anchors[1:])):
        raise ValueError("matched submissions out of order")
    x, preview = packets(list(rows), 0)
    y, baseline = packets(list(control), 1)
    result = []
    next_tick = anchors[0][2]
    for index, (start, reference, tick) in enumerate(anchors):
        if tick < next_tick:
            continue
        i, j = bisect_left(x, start * 10), bisect_left(y, reference * 10)
        # Use the middle 2.5 seconds so all +/-250 ms shifts have equal support.
        if i + 300 > len(x) or j + 300 > len(y):
            break
        next_tick = tick + 3 * 486_000_000
        segment = preview[i + 25:i + 275]
        scores = []
        for shift in range(-25, 26):
            other = baseline[j + 25 + shift:j + 275 + shift]
            try:
                if max(segment) <= 1 or max(other) <= 1:
                    scores.append(-1.0)
                else:
                    scores.append(correlation(segment, other))
            except StatisticsError:
                scores.append(-1.0)
        peak = max(scores)
        best = scores.index(peak)
        alternative = max(v for k, v in enumerate(scores) if abs(k - best) >= 5)
        # Reject weak, repetitive and search-edge matches. This is a diagnostic,
        # not proof of lip sync or a replacement for packet continuity checks.
        delay = None
        if 0 < best < 50 and peak >= 0.8 and peak - alternative >= 0.1:
            delay = round(((x[i + 25] - 10 * start) - (y[j + best] - 10 * reference)) / 10000, 3)
        window = dict(tick=tick, correlation=round(peak, 4), offset_ms=delay)
        # An audio match is relative to the first pair of submissions. A stall
        # in either run can move later pictures within the same three seconds.
        # Keep the measured offset intact and show the timing change separately.
        previous, prior = start, reference
        largest = preview_gap = control_gap = 0
        drift_tick = tick
        for k in range(index + 1, len(anchors)):
            current, other, at = anchors[k]
            if current - start >= 3_000_000 or other - reference >= 3_000_000:
                break
            preview_gap = max(preview_gap, current - previous)
            control_gap = max(control_gap, other - prior)
            previous, prior = current, other
            drift = (current - start) - (other - reference)
            if abs(drift) > abs(largest):
                largest, drift_tick = drift, at
        if preview_gap:
            window["submission_timing"] = dict(
                peak_drift_ms=largest / 1000, tick=drift_tick,
                preview_max_gap_ms=preview_gap / 1000, control_max_gap_ms=control_gap / 1000)
        result.append(window)
    if not result:
        raise ValueError("no complete audio comparison window")
    return result


def settled_tail(frames, lanes, last_event):
    """Require two seconds of continuous play after the final pressure event."""
    last = max(frames)
    end = frames[last][0]
    first = last
    while first > last_event and first in frames and end - frames[first][0] < 2_000_000:
        first -= 1
    if first <= last_event or first not in frames:
        raise ValueError("not enough originals after the final pressure event")
    begin = frames[first][0]
    for seq in range(first + 1, last + 1):
        host, tick = frames[seq]
        prev_host, prev_tick = frames[seq - 1]
        if not (0 < host - prev_host <= 100_000 and 0 < tick - prev_tick <= 48_600_000):
            raise ValueError("interrupted original stream during recovery")
    speed = (frames[last][1] - frames[first][1]) / (486 * (end - begin))
    if not 0.97 <= speed <= 1.03:
        raise ValueError("game speed has not settled")
    counts = []
    for lane in lanes:
        times = [host for seq, host in lane if first <= seq <= last and begin <= host <= end]
        if any(not 0 <= b - a <= 250_000 for a, b in zip([begin] + times, times + [end])):
            raise ValueError("supplemental stream has not settled")
        counts.append(len(times))
    return {"tail_speed_percent": round(100 * speed, 3), "tail_worker_frames": counts}


def check(session, workers, audio, rate=48_000, *, require_settled=False):
    frames = {}
    stops = []
    last_event = 0
    holding = False
    for line in session:
        match = re.search(r"lane=0 seq=(\d+) host_us=(\d+) guest_ticks=(\d+)", line)
        if match:
            seq, host, tick = map(int, match.groups())
            if seq in frames:
                raise ValueError("duplicate original sequence")
            frames[seq] = (host, tick)
        stop = re.search(r"capture retired\] game speed pressure at original=(\d+)", line)
        if stop:
            stops.append(int(stop[1]))
        guard = re.search(r"guest speed guard\] original=(\d+) hold=([01])", line)
        if guard:
            last_event = int(guard[1])
            holding = guard[2] == "1"
    if not frames:
        raise ValueError("missing original stream")
    start, end, count, error = audio_span(audio, rate, last_original_us=frames[max(frames)][0])
    if not stops or len(workers) != 2:
        raise ValueError("expected pressure stops and two worker traces")
    lanes = []
    for lane, worker in enumerate(workers, 1):
        pattern = re.compile(rf"lane={lane} seq=(\d+) host_us=(\d+)")
        lanes.append([(int(m[1]), int(m[2])) for line in worker if (m := pattern.search(line))])

    recoveries = []
    for index, seq in enumerate(stops):
        if seq not in frames:
            raise ValueError("missing retirement timestamp")
        begin = frames[seq][0]
        limit = stops[index + 1] if index + 1 < len(stops) else max(frames) + 1
        resumed = []
        for lane in lanes:
            first = next((host for original, host in lane if seq < original < limit), None)
            if first is None or first <= begin:
                raise ValueError("worker failed to resume before the next stop")
            resumed.append(first)
        if begin * 10 < start or max(resumed) * 10 > end:
            raise ValueError("loopback does not cover the entire recovery")
        recoveries.append({"original": seq, "both_workers_ms": (max(resumed) - begin) / 1000})

    span = [(h, t) for h, t in frames.values() if start <= h * 10 < end]
    if len(span) < 2 or any(h <= ph or t < pt for (ph, pt), (h, t) in zip(span, span[1:])):
        raise ValueError("missing or discontinuous game clock")
    wall = span[-1][0] - span[0][0]
    guest = (span[-1][1] - span[0][1]) / 486
    tail = {}
    if require_settled:
        if holding or frames[max(frames)][0] * 10 > end:
            raise ValueError("active hold or loopback ended before the last original")
        tail = settled_tail(frames, lanes, max(last_event, stops[-1]))
    return {**tail, "packets": count, "max_packet_error_us": error / 10,
            "clock_span_seconds": wall / 1_000_000, "speed_percent": round(100 * guest / wall, 3),
            "recoveries": recoveries}


def report(session, workers, audio, rate=48_000, *, require_settled=False):
    """Retain full-recording failures alongside a separate in-game result."""
    lines = list(session)
    rows = list(audio)
    originals = [int(m[1]) for line in lines
                 if (m := re.search(r"lane=0 seq=\d+ host_us=(\d+) guest_ticks=", line))]
    if not originals:
        raise ValueError("missing original stream")
    end = originals[-1]
    try:
        audio_span(rows, rate, last_original_us=end)
    except ValueError as error:
        # Only split an ordered suffix. Never discard an in-game reversal.
        stamps = [packet_int(row, "qpc_100ns") for row in rows]
        if any(a >= b for a, b in zip(stamps, stamps[1:])):
            raise
        active = [row for row, stamp in zip(rows, stamps) if stamp <= end * 10]
        if len(active) == len(rows):
            raise
        result = check(lines, workers, active, rate, require_settled=require_settled)
        return {"full_recording_error": str(error), "through_last_original": result}
    return check(lines, workers, rows, rate, require_settled=require_settled)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--rate", type=int, default=48_000)
    parser.add_argument("--require-settled", action="store_true",
                        help="require the two-worker stress run to finish at normal speed with audio coverage")
    args = parser.parse_args()
    case = args.case
    session = session_log(case)
    with (session.open(errors="replace") as game, (case / "worker-1.log").open(errors="replace") as a,
          (case / "worker-2.log").open(errors="replace") as b,
          (case / "windows-audio.csv").open(newline="") as audio):
        result = report(game, [a, b], csv.DictReader(audio), args.rate,
                        require_settled=args.require_settled)
    print(json.dumps(result, indent=2))
    if "full_recording_error" in result:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
