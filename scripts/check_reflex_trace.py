"""Check original-frame attribution in a private Vulkan Reflex trace."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import math
from pathlib import Path
import re
from statistics import median

HOST = re.compile(
    r"\[reflex host\] id=(\d+) xfb=(\d+) fence=(\d+) guest_tick=(\d+) poll=(\d+) poll_tick=(\d+) "
    r"poll_us=(\d+) copy_us=(\d+) queue_us=(\d+) submit=(\d+)/(\d+) result=(-?\d+) "
    r"present=(\d+)/(\d+) result=(-?\d+)(?: generation=(?P<generation>\d+))?"
)
DRIVER = re.compile(
    r"\[reflex driver( snapshot)?\] id=(\d+) submit=(\d+)/(\d+) present=(\d+)/(\d+) gpu=(\d+)/(\d+)"
    r"(?: input=(\d+) simulation=(\d+)/(\d+) driver=(\d+)/(\d+) os_queue=(\d+)/(\d+))?"
)
INPUT = re.compile(
    r"\[reflex input\] id=(\d+) poll=(\d+) tick=(\d+) sampled_us=(\d+)"
    r"(?: before=(\d+) after=(\d+))?"
)
STICK = re.compile(
    r"\[reflex stick\] id=(\d+) poll=(\d+) tick=(\d+) sampled_us=(\d+) x=(-1|0|1) y=(-1|0|1)"
)
REFLEX_MODES = ("Off", "On", "On + Boost")
MODE_RESULT = re.compile(r"\[reflex probe\] set (Off|On|On \+ Boost) result=(-?\d+)")
DRIVER_INTERVALS = (
    "Driver input sample to render submit", "Driver simulation markers",
    "Driver submission processing", "OS render queue", "Driver GPU render",
)
DRIVER_MARKERS = ("Driver render submit markers", "Driver present markers")
HOST_POLL_INTERVALS = ("Host guest poll to XFB copy", "Host guest poll to present start")
HOST_SPACING = "Host successful original present spacing"
HOST_BUTTON_COPY = "Host sampled button change to first presented XFB copy"
HOST_BUTTON_CHANGE = "Host sampled button change to first present start"
HOST_STICK_COPY = "Host sampled stick change to first presented XFB copy"
HOST_STICK_CHANGE = "Host sampled stick change to first present start"


@dataclass
class PresentSample:
    tick: int
    poll_tick: int | None
    previous_tick: int | None
    present_begin_us: int
    present_end_us: int
    playback_segment: int
    durations: dict[str, int] = field(default_factory=dict)
    button_change: tuple[int] | tuple[int, int, int] | None = None
    stick_change: tuple[int, int, int] | None = None
    reflex_scope: tuple[int, str] | None = None


def record_duration(samples, present_sample, phase, duration):
    if samples is not None:
        samples[phase].append(duration)
    if present_sample is not None:
        present_sample.durations[phase] = duration


def validate(path, windowed, require_driver, samples=None, reversed_intervals=None, *,
             present_samples=None, conflicting_snapshots=None):
    host_frames = {}
    polls = {}
    driver_rows = {}
    snapshots = set()
    driver_conflicts = {}
    input_rows = {}
    stick_rows = {}
    previous_id = previous_fence = 0
    successful_presents = set()
    previous_present = 0
    previous_tick = None
    previous_generation = None
    playback_segment = 0
    swapchain = 0
    reflex_scope = None
    swapchain_changed = False
    for number, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if "Validation Error:" in raw or "Validation Warning:" in raw:
            raise ValueError(f"Vulkan validation message on line {number}")
        if raw.startswith("[reflex probe] set "):
            swapchain += 1
            mode = MODE_RESULT.fullmatch(raw)
            reflex_scope = (swapchain, mode[1]) if mode and int(mode[2]) == 0 else None
            swapchain_changed = True
        elif raw.startswith("[reflex swapchain]"):
            reflex_scope = None
            swapchain_changed = True
        elif raw.startswith("[display] Vulkan client=") and " swapchain=" in raw:
            swapchain_changed = True
        if raw.startswith(("[reflex driver]", "[reflex driver snapshot]")):
            row = DRIVER.fullmatch(raw)
            if not row:
                raise ValueError(f"Invalid driver timing on line {number}")
            snapshot, frame, *fields = row.groups()
            frame = int(frame)
            timestamps = tuple(int(field or 0) for field in fields)
            if frame in driver_rows:
                if not snapshot or frame not in snapshots:
                    raise ValueError(f"Driver frame {frame} has no unique host match")
                previous = driver_rows[frame]
                conflicts = {index for index, (old, new) in enumerate(zip(previous, timestamps))
                             if old and new and old != new}
                if conflicts:
                    driver_conflicts.setdefault(frame, set()).update(conflicts)
                timestamps = tuple(old or new for old, new in zip(previous, timestamps))
            driver_rows[frame] = timestamps
            if snapshot:
                snapshots.add(frame)
            continue
        if raw.startswith(("[reflex input]", "[reflex stick]")):
            pattern, rows = (STICK, stick_rows) if raw.startswith("[reflex stick]") else (INPUT, input_rows)
            row = pattern.fullmatch(raw)
            if not row:
                raise ValueError(f"Invalid input change on line {number}")
            frame, poll, tick, sampled = map(int, row.groups()[:4])
            state = tuple(int(value) for value in row.groups()[4:] if value is not None)
            if pattern is INPUT and state and (state[0] == state[1] or max(state) > 0xffff):
                raise ValueError(f"Invalid button transition on line {number}")
            if frame in rows:
                raise ValueError(f"Duplicate input change for frame {frame}")
            rows[frame] = (poll, tick, sampled, state)
            continue
        if not raw.startswith("[reflex host]"):
            continue
        row = HOST.fullmatch(raw)
        if not row:
            raise ValueError(f"Invalid host timing on line {number}")
        (frame, xfb, fence, guest_tick, poll, poll_tick, poll_time, copy_time, queue_time,
         submit_begin, submit_end, submitted, present_begin, present_end, presented_result) = map(
             int, row.groups()[:-1]
         )
        if not (frame > previous_id and fence > previous_fence and xfb > 0):
            raise ValueError(f"Frame or GPU submission ordering is invalid on line {number}")
        if submitted != 0 or not (0 < copy_time <= queue_time <= submit_begin <= submit_end):
            raise ValueError(f"GPU submission timing is invalid for frame {frame}")
        previous_id, previous_fence = frame, fence
        host_frames[frame] = (poll, poll_tick, copy_time, present_begin)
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
        present_sample = None
        if successful_present:
            successful_presents.add(frame)
            generation = row["generation"]
            prior_tick = previous_tick
            if previous_present:
                if present_begin < previous_present:
                    raise ValueError(f"Host present starts are out of order for frame {frame}")
                playback_changed = generation != previous_generation or guest_tick < previous_tick
                if playback_changed:
                    playback_segment += 1
                if playback_changed or swapchain_changed:
                    prior_tick = None
                else:
                    present_spacing = present_begin - previous_present
            if present_samples is not None:
                present_sample = PresentSample(guest_tick, poll_tick if poll else None, prior_tick,
                                               present_begin, present_end, playback_segment,
                                               reflex_scope=reflex_scope)
                present_samples[frame] = present_sample
            previous_present = present_begin
            previous_tick = guest_tick
            previous_generation = generation
            swapchain_changed = False
        if samples is None and present_sample is None:
            continue

        def record(phase, duration):
            record_duration(samples, present_sample, phase, duration)

        if poll:
            record(HOST_POLL_INTERVALS[0], copy_time - poll_time)
        record("Host XFB copy to queue handoff", queue_time - copy_time)
        record("Host queue handoff to submit start", submit_begin - queue_time)
        record("Host submit call", submit_end - submit_begin)
        if successful_present:
            record("Host submit end to present start", present_begin - submit_end)
            record("Host present call", present_end - present_begin)
            if poll:
                record(HOST_POLL_INTERVALS[1], present_begin - poll_time)
            if present_spacing is not None:
                record(HOST_SPACING, present_spacing)

    if len(host_frames) < 2 or not polls:
        raise ValueError("Expected multiple original submissions and at least one candidate input poll")
    if windowed and not successful_presents:
        raise ValueError("Expected successful Vulkan present calls")
    if not windowed and (successful_presents or driver_rows):
        raise ValueError("A headless trace should have no swapchain presents or driver timing reports")

    for rows, copy_phase, present_phase in (
        (input_rows, HOST_BUTTON_COPY, HOST_BUTTON_CHANGE),
        (stick_rows, HOST_STICK_COPY, HOST_STICK_CHANGE),
    ):
        changes = {}
        presented_changes = set()
        for frame, (poll, tick, sampled, state) in sorted(rows.items()):
            if frame not in host_frames:
                raise ValueError(f"Input change for frame {frame} has no host match")
            latest_poll, latest_tick, copy_time, present_begin = host_frames[frame]
            if not (0 < poll <= latest_poll and tick <= latest_tick and 0 < sampled <= copy_time):
                raise ValueError(f"Input change follows its original XFB for frame {frame}")
            if poll in polls:
                poll_tick, started = polls[poll]
                if tick != poll_tick or sampled < started:
                    raise ValueError(f"Input change does not match its recorded poll {poll}")
            if changes.setdefault(poll, (tick, sampled, state)) != (tick, sampled, state):
                raise ValueError(f"Input change poll {poll} has inconsistent data")
            if frame in successful_presents and poll not in presented_changes:
                presented_changes.add(poll)
                present_sample = None if present_samples is None else present_samples[frame]
                if present_sample is not None:
                    if rows is stick_rows:
                        present_sample.stick_change = (tick, *state)
                    else:
                        present_sample.button_change = (tick, *state)
                record_duration(samples, present_sample, copy_phase, copy_time - sampled)
                record_duration(samples, present_sample, present_phase, present_begin - sampled)

    driver_ids = set()
    for frame, timestamps in driver_rows.items():
        if frame not in host_frames:
            raise ValueError(f"Driver frame {frame} has no unique host match")
        if conflicts := driver_conflicts.get(frame):
            if conflicting_snapshots is not None and frame in successful_presents:
                conflicting_snapshots.add(frame)
            timestamps = tuple(0 if index in conflicts else stamp
                               for index, stamp in enumerate(timestamps))
        (submit_begin, submit_end, present_begin, present_end, gpu_begin, gpu_end,
         input_time, sim_begin, sim_end, driver_begin, driver_end, queue_begin, queue_end) = timestamps
        if frame in snapshots and not all((submit_begin, submit_end, present_begin, present_end)):
            continue
        if not (0 < submit_begin <= submit_end <= present_begin <= present_end):
            raise ValueError(f"Driver markers are out of order for frame {frame}")
        if gpu_begin and gpu_end and gpu_end < gpu_begin:
            raise ValueError(f"Driver GPU times are out of order for frame {frame}")
        driver_ids.add(frame)
        aggregate = samples if frame in successful_presents else None
        present_sample = None if present_samples is None else present_samples.get(frame)
        record_duration(aggregate, present_sample, DRIVER_MARKERS[0], submit_end - submit_begin)
        record_duration(aggregate, present_sample, DRIVER_MARKERS[1], present_end - present_begin)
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
            record_duration(aggregate, present_sample, name, end - begin)
    matched_driver_ids = driver_ids & successful_presents
    if require_driver and not matched_driver_ids:
        raise ValueError("Expected driver latency timing reports for successful Vulkan presents")
    return len(host_frames), len(polls), len(successful_presents), len(matched_driver_ids)


def unique_present_ticks(samples, first, last):
    in_range = [sample for sample in samples.values() if first <= sample.tick <= last]
    counts = Counter(sample.tick for sample in in_range)
    return {sample.tick: sample for sample in in_range if counts[sample.tick] == 1}


def matched_intervals(traces, common_ticks):
    recorded_phases = {phase for trace in traces for tick in common_ticks for phase in trace[tick].durations}
    intervals = {phase: [] for phase in sorted(recorded_phases.union(DRIVER_MARKERS, DRIVER_INTERVALS))}
    for tick in sorted(common_ticks):
        samples = [trace[tick] for trace in traces]
        same_poll = len({sample.poll_tick for sample in samples}) == 1
        same_button_change = len({sample.button_change for sample in samples}) == 1
        same_stick_change = len({sample.stick_change for sample in samples}) == 1
        preceding = samples[0].previous_tick
        same_preceding_frame = (preceding in common_ticks and preceding < tick and
                                all(sample.previous_tick == preceding for sample in samples))
        for phase, cohort in intervals.items():
            if phase in HOST_POLL_INTERVALS and not same_poll:
                continue
            if phase in (HOST_BUTTON_COPY, HOST_BUTTON_CHANGE) and not same_button_change:
                continue
            if phase in (HOST_STICK_COPY, HOST_STICK_CHANGE) and not same_stick_change:
                continue
            if phase == HOST_SPACING and not same_preceding_frame:
                continue
            if all(phase in sample.durations for sample in samples):
                cohort.append(tuple(sample.durations[phase] for sample in samples))
    return intervals


def describe(values):
    ordered = sorted(values)
    p95 = ordered[math.ceil(len(ordered) * 0.95) - 1]
    return f"median {median(ordered):g}  p95 {p95}  max {ordered[-1]}"


def mode_expectations(count, expected_modes):
    if expected_modes is None:
        return [None] * count
    if len(expected_modes) != count:
        raise ValueError("Supply one --expect-mode for each input run")
    return expected_modes


def require_continuous_playback(path, samples, matched_ticks):
    # A rewind can put both guest-time endpoints in one segment while an
    # intermediate tick came from an earlier or later pass through the scene.
    if len({samples[tick].playback_segment for tick in matched_ticks}) > 1:
        raise ValueError(f"{path}: the matched playback interval crosses a save-state load or guest clock reset")


def describe_mode(path, first_sample, last_sample, expected):
    if first_sample.reflex_scope != last_sample.reflex_scope:
        observed = "the measured interval crosses a swapchain change"
    elif first_sample.reflex_scope is None:
        observed = "no accepted mode on the measured swapchain"
    else:
        _, mode = first_sample.reflex_scope
        if expected is None or mode == expected:
            return f"Reflex {mode} confirmed"
        observed = f"the driver confirmed {mode}"
    if expected is not None:
        raise ValueError(f"{path}: expected Reflex {expected}, but {observed}")
    return "Reflex mode unconfirmed"


def require_driver_phase_samples(intervals, minimum):
    counts = {phase: len(intervals.get(phase, ())) for phase in DRIVER_INTERVALS}
    missing = [f"{phase}: {count:,}" for phase, count in counts.items() if count < minimum]
    if missing:
        raise ValueError(f"Expected at least {minimum:,} samples per driver phase. "
                         f"Insufficient coverage: {', '.join(missing)}")


def compare_windowed(logs, first, last, require_driver=False, *, expected_modes=None,
                     min_driver_phase_samples=0):
    if not 0 <= first <= last:
        raise ValueError("Guest ticks must form a nonnegative range")
    expected = mode_expectations(len(logs), expected_modes)
    traces = []
    for path in logs:
        samples = {}
        validate(path, windowed=True, require_driver=require_driver, present_samples=samples)
        traces.append(unique_present_ticks(samples, first, last))
    common = set.intersection(*(set(trace) for trace in traces))
    if not common:
        raise ValueError("The traces share no unique successful present ticks in the requested range")
    begin, end = min(common), max(common)
    for path, trace in zip(logs, traces):
        require_continuous_playback(path, trace, common)
    intervals = matched_intervals(traces, common)
    if require_driver and not intervals[DRIVER_MARKERS[0]]:
        raise ValueError("The traces share no driver timing reports on matched guest ticks")
    if min_driver_phase_samples:
        require_driver_phase_samples(intervals, min_driver_phase_samples)
    modes = [describe_mode(path, trace[begin], trace[end], wanted)
             for path, trace, wanted in zip(logs, traces, expected)]
    print(f"{len(common):,} matched successful present ticks within {first:,} to {last:,}")
    for index, (path, trace, mode) in enumerate(zip(logs, traces, modes), 1):
        print(f"Run {index}: {path} ({len(trace):,} eligible ticks, {mode})")
    for phase, cohort in intervals.items():
        print(f"{phase} ({len(cohort):,} of {len(common):,} matched ticks, microseconds)")
        if not cohort:
            continue
        baseline = [row[0] for row in cohort]
        for index, values in enumerate(zip(*cohort), 1):
            delta = median(trial - control for trial, control in zip(values, baseline))
            difference = f"  paired median delta vs run 1 {delta:+g}" if index != 1 else ""
            print(f"  Run {index} {describe(values)}{difference}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="+")
    parser.add_argument("--windowed", action="store_true", help="expect successful Vulkan presents")
    parser.add_argument("--require-driver", action="store_true",
                        help="require NVIDIA timing reports matched to successful Vulkan presents")
    parser.add_argument("--min-driver-phase-samples", type=int, metavar="COUNT",
                        help="require this many complete samples per driver phase, paired across logs for a comparison")
    parser.add_argument("--timings", action="store_true",
                        help="report duration distributions for the observed host and driver phases")
    parser.add_argument("--guest-ticks", type=int, nargs=2, metavar=("FIRST", "LAST"),
                        help="compare two or more windowed logs at shared successful present ticks")
    parser.add_argument("--expect-mode", action="append", choices=REFLEX_MODES,
                        help="require an accepted Reflex mode for each log in a comparison")
    args = parser.parse_args()
    if args.min_driver_phase_samples is not None and args.min_driver_phase_samples < 1:
        parser.error("--min-driver-phase-samples must be positive")
    minimum = args.min_driver_phase_samples or 0
    if args.guest_ticks is not None:
        if len(args.log) < 2:
            parser.error("--guest-ticks requires at least two windowed logs")
        try:
            compare_windowed(args.log, *args.guest_ticks, require_driver=args.require_driver,
                             expected_modes=args.expect_mode, min_driver_phase_samples=minimum)
        except (OSError, ValueError) as error:
            parser.exit(1, f"{error}\n")
        return
    if len(args.log) != 1:
        parser.error("Comparing multiple logs requires --guest-ticks")
    if args.expect_mode is not None:
        parser.error("--expect-mode requires a --guest-ticks comparison")
    samples = defaultdict(list) if args.timings or minimum else None
    reversed_intervals = Counter()
    conflicting_snapshots = set()
    try:
        submissions, polls, presents, driver = validate(
            args.log[0], args.windowed or args.require_driver or bool(minimum), args.require_driver, samples,
            reversed_intervals,
            conflicting_snapshots=conflicting_snapshots,
        )
        if minimum:
            require_driver_phase_samples(samples, minimum)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{submissions} original submissions, {polls} candidate input polls, "
          f"{presents} successful Vulkan presents, {driver} matched driver reports")
    if conflicting_snapshots:
        count = len(conflicting_snapshots)
        noun = "present" if count == 1 else "presents"
        print(f"Excluded conflicting driver timestamps from {count:,} successful {noun}")
    if args.timings:
        for phase, values in samples.items():
            print(f"{phase} ({len(values)} samples, microseconds)  {describe(values)}")
        if driver:
            for phase in DRIVER_INTERVALS:
                count = reversed_intervals[phase]
                invalid = f" ({count} reversed)" if count else ""
                print(f"{phase} coverage {len(samples.get(phase, ()))} of {driver} matched driver reports{invalid}")


if __name__ == "__main__":
    main()
