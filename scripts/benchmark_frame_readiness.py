#!/usr/bin/env python3
"""Compare offscreen frame readiness with a fixed-refresh output schedule."""

import argparse
from bisect import bisect_left, bisect_right
import csv
from dataclasses import dataclass
from fractions import Fraction
import json
import math
from pathlib import Path
from statistics import median


@dataclass(frozen=True)
class Frame:
    lane: int
    sequence: int
    guest_tick: int
    source_us: int
    observed_us: int
    image_key: tuple[int, int, int, str] | None


def read_frames(path, *, timing_only=False):
    images = {}
    times = {}
    with path.open(newline='', encoding='ascii') as source:
        for row in csv.reader(source):
            if not row or row[0] not in ('image', 'ready'):
                continue
            kind, lane, sequence, *values = row
            if timing_only and kind == 'image':
                continue
            key = int(lane), int(sequence)
            records = images if kind == 'image' else times
            if key in records:
                raise ValueError(f'duplicate {kind} record for lane {lane}, frame {sequence}')
            if kind == 'image':
                width, height, stride, digest = values
                records[key] = (int(width), int(height), int(stride), digest)
            else:
                records[key] = tuple(map(int, values))
    if not timing_only and images.keys() != times.keys():
        raise ValueError('image checksums and readiness records cover different frames')
    frames = {}
    for key, (tick, source, observed) in times.items():
        if observed < source:
            raise ValueError(f'observation precedes image production for {key}')
        # Distinguish changes in image dimensions even if the sample hashes agree.
        frames[key] = Frame(*key, tick, source, observed, images.get(key))
    return frames


def hold_reason(previous_tick, tick, camera_cuts, hold_gap_ticks):
    if previous_tick == tick:
        return 'stationary_guest_intervals'
    cut_index = bisect_right(camera_cuts, previous_tick)
    if cut_index < len(camera_cuts) and camera_cuts[cut_index] <= tick:
        return 'camera_cut_intervals'
    if hold_gap_ticks is not None and tick - previous_tick > hold_gap_ticks:
        return 'long_original_intervals'
    return None


def schedule(frames, first_sequence, refresh_hz, guest_tick_hz, *, pose_count=2,
             allow_missing_poses=False, hold_gap_ticks=None, camera_cut_ticks=(),
             restore_sequences=(), preserve_originals=False):
    """Select the closest pose in guest time, with holds across gaps and camera cuts."""
    subdivisions = pose_count + 1
    camera_cuts = sorted(camera_cut_ticks)
    restores = set(restore_sequences)
    last_sequence = max((seq for lane, seq in frames if lane == 0), default=-1)
    if not 0 <= first_sequence < last_sequence:
        raise ValueError('the evaluation needs at least two consecutive native frames')
    cadence = []
    original_indices = []
    held_endpoints = set()
    previous = None
    timeline_tick = 0
    for sequence in range(first_sequence, last_sequence + 1):
        try:
            native = frames[0, sequence]
            if previous is not None:
                restored = sequence in restores
                interval = native.guest_tick - previous.guest_tick
                stationary = interval == 0
                if restored or stationary:
                    wall_us = native.source_us - previous.source_us
                    if wall_us < 0:
                        raise ValueError(f'native host timestamps must not go backward at frame {sequence}')
                    # Bridge a restored or stationary guest clock using the interval
                    # between the two original publications.
                    interval = max(1, (wall_us * guest_tick_hz + 500_000) // 1_000_000)
                elif interval < 0:
                    raise ValueError(f'native guest timestamps must not go backward at frame {sequence}')

                if restored or hold_reason(previous.guest_tick, native.guest_tick, camera_cuts, hold_gap_ticks):
                    held_endpoints.add(len(cadence))
                else:
                    for lane in range(1, subdivisions):
                        pose = frames.get((lane, sequence)) if allow_missing_poses else frames[lane, sequence]
                        cadence.append((subdivisions * timeline_tick + lane * interval, pose))
                timeline_tick += interval
        except KeyError as error:
            raise ValueError(f'missing frame in lane {error.args[0][0]}, sequence {sequence}') from error
        original_indices.append(len(cadence))
        cadence.append((subdivisions * timeline_tick, native))
        previous = native

    # Integer arithmetic keeps long captures and halfway selections reproducible.
    times = [tick * refresh_hz.numerator for tick, _ in cadence]
    target_step = subdivisions * guest_tick_hz * refresh_hz.denominator
    if preserve_originals:
        return schedule_reserved_originals(cadence, times, target_step, original_indices)
    result = []
    for target in range(times[0], times[-1] + 1, target_step):
        right = bisect_left(times, target)
        left = right - 1
        index = right
        if right and target < times[right]:
            if right in held_endpoints or target - times[left] < times[right] - target:
                index = left
        result.append(cadence[index][1])
    return result


def schedule_reserved_originals(cadence, times, target_step, original_indices):
    selected = [cadence[0][1]]
    for left, right in zip(original_indices, original_indices[1:]):
        # Reserve the nearest slot for each original, after all earlier originals.
        slot = max(len(selected), (times[right] + target_step // 2) // target_step)
        for target in range(len(selected) * target_step, slot * target_step, target_step):
            index = min(bisect_left(times, target, left, right), right - 1)
            if index > left and target - times[index - 1] < times[index] - target:
                index -= 1
            selected.append(cadence[index][1])
        selected.append(cadence[right][1])
    return selected


def evaluate(selected, refresh_hz, buffers_ms, margin_ms, *, native_frames=None):
    origin_us = selected[0].source_us
    period_us = float(1_000_000 / refresh_hz)
    deadlines = [origin_us + i * period_us - margin_ms * 1000 for i in range(len(selected))]
    complete = [frame.observed_us - deadline if frame is not None else None
                for frame, deadline in zip(selected, deadlines)]
    available = [frame for frame in selected if frame is not None]
    with_images = all(frame.image_key is not None for frame in available)

    def simulate(delay_ms):
        misses = 0
        changes = 0
        previous = None
        stages = {'native_frame': 0, 'pose_pipeline': 0, 'reader_observation': 0}
        delay_us = delay_ms * 1000
        for frame, deadline, deficit_us in zip(selected, deadlines, complete):
            if frame is None:
                continue
            if deficit_us > delay_us:
                misses += 1
                if native_frames is not None:
                    cutoff = deadline + delay_us
                    if frame.source_us <= cutoff:
                        stages['reader_observation'] += 1
                    elif native_frames[frame.sequence].source_us > cutoff:
                        stages['native_frame'] += 1
                    else:
                        stages['pose_pipeline'] += 1
                continue
            if previous is not None and frame.image_key != previous:
                changes += 1
            previous = frame.image_key
        report = {'buffer_ms': delay_ms, 'missed_input_deadlines': misses}
        if native_frames is not None:
            report['missed_by_stage'] = stages
        if with_images:
            report['image_changes'] = changes
        return report

    report = {
        'selected_refreshes': len(selected),
        'required_start_buffer_ms': round(max(0, max(delay for delay in complete
                                                     if delay is not None)) / 1000, 3),
        'buffers': [simulate(delay) for delay in buffers_ms],
    }
    unavailable = len(selected) - len(available)
    if unavailable:
        report['unavailable_pose_refreshes'] = unavailable
    if with_images:
        report['ideal_image_changes'] = sum(
            left.image_key != right.image_key for left, right in zip(available, available[1:]))
    return report


def compare_delivery(selected, refresh_hz, buffers_ms, margin_ms):
    """Model whether waiting for a late pose delays subsequent original frames."""
    period_us = 1_000_000 / Fraction(refresh_hz)
    margin_us = 1000 * Fraction(str(margin_ms))
    with_images = all(frame.image_key is not None for frame in selected if frame is not None)

    def deliver(origin, *, skip_late_poses, retime_after_native_delay=False):
        next_slot = 0
        schedule_delay = 0
        omitted = 0
        submissions = 0
        native_ages = []
        image_changes = 0
        previous_image = None
        previous = None
        for target, frame in enumerate(selected):
            if frame is None:
                continue
            # A higher output refresh rate can select one rendered image more than once.
            if frame == previous:
                continue
            previous = frame
            scheduled_slot = target + schedule_delay
            ready_slot = math.ceil((frame.observed_us + margin_us - origin) / period_us)
            slot = max(scheduled_slot, next_slot, ready_slot)
            if skip_late_poses and frame.lane != 0 and slot > scheduled_slot:
                omitted += 1
                continue
            if frame.lane == 0:
                native_ages.append(origin + slot * period_us - frame.source_us)
                if retime_after_native_delay:
                    schedule_delay = slot - target
            if previous_image is not None and frame.image_key != previous_image:
                image_changes += 1
            previous_image = frame.image_key
            submissions += 1
            next_slot = slot + 1

        refresh_slots = max(len(selected), next_slot)
        result = {
            'native_submissions': len(native_ages),
            'pose_submissions': submissions - len(native_ages),
            'skipped_late_poses': omitted,
            'refresh_slots': refresh_slots,
            'refreshes_without_submissions': refresh_slots - submissions,
            'median_native_source_age_ms': round(float(median(native_ages)) / 1000, 3),
        }
        if with_images:
            rate = image_changes * refresh_hz / max(1, refresh_slots - 1)
            result['distinct_images_per_second'] = round(float(rate), 3)
        return result

    reports = []
    for delay_ms in buffers_ms:
        origin = selected[0].source_us + 1000 * Fraction(str(delay_ms))
        reports.append({
            'buffer_ms': delay_ms,
            'wait_for_poses': deliver(origin, skip_late_poses=False),
            'skip_late_poses': deliver(origin, skip_late_poses=True),
            'retime_after_native_delay': deliver(origin, skip_late_poses=True,
                                                 retime_after_native_delay=True),
        })
    return reports


def audit_intermediate_images(frames, first_sequence, *, pose_count=2, restore_sequences=(),
                              camera_cut_ticks=(), hold_gap_ticks=None):
    last_sequence = max(sequence for lane, sequence in frames if lane == 0)
    restores = set(restore_sequences)
    camera_cuts = sorted(camera_cut_ticks)
    report = {
        'native_intervals': 0,
        'intervals_with_new_pose_images': 0,
        'intervals_with_two_distinct_new_pose_images': 0,
        'intervals_with_pose_matching_next_original': 0,
    }
    pair_audit = {'observed_pairs': 0, 'matching_pairs': 0} if pose_count == 2 else None
    for sequence in range(first_sequence + 1, last_sequence + 1):
        if sequence in restores:
            continue
        report['native_intervals'] += 1
        previous = frames[0, sequence - 1]
        current = frames[0, sequence]
        observed_poses = [frames[lane, sequence].image_key for lane in range(1, pose_count + 1)
                          if (lane, sequence) in frames]
        held = hold_reason(previous.guest_tick, current.guest_tick, camera_cuts, hold_gap_ticks)
        if held:
            report[held] = report.get(held, 0) + 1
            if observed_poses:
                report['pose_records_during_holds'] = report.get('pose_records_during_holds', 0) + len(observed_poses)
            continue
        previous_image = previous.image_key
        next_image = current.image_key
        native_images = {previous_image, next_image}
        pose_images = set(observed_poses)
        if pair_audit is not None and len(observed_poses) == 2:
            pair_audit['observed_pairs'] += 1
            pair_audit['matching_pairs'] += len(pose_images) == 1
        new_images = pose_images - native_images
        report['intervals_with_new_pose_images'] += bool(new_images)
        report['intervals_with_two_distinct_new_pose_images'] += len(new_images) == 2
        report['intervals_with_pose_matching_next_original'] += (
            next_image != previous_image and next_image in pose_images
        )
    if pair_audit is not None:
        report['pose_pair_audit'] = pair_audit
    return report


def audit_source_gaps(frames, first_sequence, guest_tick_hz, *, restore_sequences=()):
    """Locate long gaps between consecutive native frame publications."""
    originals = sorted((frame for frame in frames.values()
                        if frame.lane == 0 and frame.sequence >= first_sequence),
                       key=lambda frame: frame.sequence)
    longest = {}
    restores = set(restore_sequences)
    for previous, current in zip(originals, originals[1:]):
        if current.sequence in restores:
            continue
        source_us = current.source_us - previous.source_us
        guest_ticks = current.guest_tick - previous.guest_tick
        wall_ms = source_us / 1000
        guest_ms = guest_ticks * 1000 / guest_tick_hz
        excess = source_us * guest_tick_hz - guest_ticks * 1_000_000
        gap = {
            'after_sequence': previous.sequence,
            'before_sequence': current.sequence,
            'wall_ms': round(wall_ms, 3),
            'guest_ms': round(guest_ms, 3),
            'wall_minus_guest_ms': round(excess / (1000 * guest_tick_hz), 3),
        }
        candidates = [('largest_gap', source_us), ('largest_wall_minus_guest', excess)]
        if previous.image_key is not None and current.image_key is not None:
            same_image = previous.image_key == current.image_key
            gap['same_image'] = same_image
            category = 'largest_gap_same_image' if same_image else 'largest_gap_changed_image'
            candidates.append((category, source_us))
        for category, weight in candidates:
            if category not in longest or weight > longest[category][0]:
                longest[category] = weight, gap
    return {category: gap for category, (_, gap) in longest.items()}


def parse_refresh_hz(value):
    try:
        refresh_hz = Fraction(value)
    except (ValueError, ZeroDivisionError) as error:
        raise argparse.ArgumentTypeError('expected a positive refresh rate') from error
    if refresh_hz <= 0:
        raise argparse.ArgumentTypeError('expected a positive refresh rate')
    return refresh_hz


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path, help='capture CSV with reader readiness timestamps')
    parser.add_argument('--timing-only', action='store_true', help='measure deadlines without image hashes')
    parser.add_argument('--attribute-misses', action='store_true',
                        help='report where each missed frame was held up')
    parser.add_argument('--report-source-gaps', action='store_true',
                        help='compare long original-frame intervals in host and guest time, using image hashes when present')
    parser.add_argument('--compare-delivery', action='store_true',
                        help='model waiting for late poses versus skipping them while preserving selected originals')
    parser.add_argument('--preserve-originals', action='store_true',
                        help='reserve a refresh for every native frame before selecting supplemental poses')
    parser.add_argument('--refresh-hz', type=parse_refresh_hz, default=165,
                        help='output cadence as an integer, decimal, or ratio such as 120000/1001')
    parser.add_argument('--guest-tick-hz', type=int, default=486_000_000)
    parser.add_argument('--first-sequence', type=int, default=0, help='first native frame to schedule')
    parser.add_argument('--last-sequence', type=int,
                        help='last native frame to schedule, inclusive')
    parser.add_argument('--pose-count', type=int, choices=(1, 2), default=2,
                        help='number of equally spaced intermediate renders per native frame interval')
    parser.add_argument('--allow-missing-poses', action='store_true',
                        help='preserve the refresh slots of missing poses and report them separately')
    parser.add_argument('--hold-original-gap-ms', type=float,
                        help='hold the earlier original across longer intervals of guest time')
    parser.add_argument('--camera-cut-ticks', type=Path,
                        help='text file of guest ticks at which to hold across camera cuts')
    parser.add_argument('--restore-sequences', type=Path,
                        help='text file of original sequences at which the guest clock was restored')
    parser.add_argument('--buffer-ms', type=float, action='append', help='startup buffer to simulate, repeatable')
    parser.add_argument('--margin-ms', type=float, default=0.75, help='time reserved before each refresh')
    parser.add_argument('--min-distinct-pose-coverage', type=float, metavar='PERCENT',
                        help='require every intermediate image to be distinct in at least this percentage of source intervals')
    args = parser.parse_args()
    buffers = args.buffer_ms if args.buffer_ms is not None else [16.67, 50.0, 100.0]
    if args.guest_tick_hz <= 0:
        parser.error('guest clock rate must be positive')
    if any(not math.isfinite(delay) or delay < 0 for delay in [args.margin_ms, *buffers]):
        parser.error('margin and buffers must be finite and nonnegative')
    hold_gap_ticks = None
    if args.hold_original_gap_ms is not None:
        if not math.isfinite(args.hold_original_gap_ms) or args.hold_original_gap_ms <= 0:
            parser.error('the original-frame gap threshold must be positive and finite')
        hold_gap_ticks = Fraction(str(args.hold_original_gap_ms)) * args.guest_tick_hz / 1000
    minimum_coverage = args.min_distinct_pose_coverage
    if minimum_coverage is not None:
        if not 0 <= minimum_coverage <= 100:
            parser.error('minimum distinct pose coverage must be between 0 and 100 percent')
        if args.timing_only:
            parser.error('minimum distinct pose coverage requires image records')
    try:
        camera_cut_ticks = ()
        restore_sequences = set()
        if args.camera_cut_ticks is not None:
            camera_cut_ticks = tuple(map(int, args.camera_cut_ticks.read_text(encoding='ascii').split()))
        frames = read_frames(args.capture, timing_only=args.timing_only)
        if args.restore_sequences is not None:
            restore_sequences = set(map(int, args.restore_sequences.read_text(encoding='ascii').split()))
            if any((0, sequence) not in frames for sequence in restore_sequences):
                raise ValueError('every restore sequence must name a native frame in the capture')
        if args.last_sequence is not None:
            if (0, args.last_sequence) not in frames:
                raise ValueError('the last sequence must name a native frame in the capture')
            frames = {key: frame for key, frame in frames.items() if key[1] <= args.last_sequence}
        if any(lane not in range(args.pose_count + 1) for lane, _ in frames):
            raise ValueError('the capture contains lanes outside the configured pose count')
        selected = schedule(frames, args.first_sequence, args.refresh_hz, args.guest_tick_hz,
                            pose_count=args.pose_count, allow_missing_poses=args.allow_missing_poses,
                            hold_gap_ticks=hold_gap_ticks, camera_cut_ticks=camera_cut_ticks,
                            restore_sequences=restore_sequences, preserve_originals=args.preserve_originals)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    native_frames = None
    if args.attribute_misses:
        native_frames = {seq: frame for (lane, seq), frame in frames.items() if lane == 0}
    result = evaluate(selected, args.refresh_hz, buffers, args.margin_ms,
                      native_frames=native_frames)
    result['source_original_frames'] = sum(lane == 0 and sequence >= args.first_sequence
                                           for lane, sequence in frames)
    result['selected_original_frames'] = len({frame.sequence for frame in selected
                                              if frame is not None and frame.lane == 0})
    if args.restore_sequences is not None:
        result['restored_native_sequences'] = sorted(sequence for sequence in restore_sequences
                                                    if sequence > args.first_sequence and (0, sequence) in frames)
    if args.report_source_gaps:
        result['source_gaps'] = audit_source_gaps(frames, args.first_sequence, args.guest_tick_hz,
                                                 restore_sequences=restore_sequences)
    if args.allow_missing_poses:
        last_sequence = max(sequence for lane, sequence in frames if lane == 0)
        cuts = sorted(camera_cut_ticks)
        result.setdefault('unavailable_pose_refreshes', 0)
        result['missing_pose_frames'] = sum(
            (lane, sequence) not in frames for sequence in range(args.first_sequence + 1, last_sequence + 1)
            if sequence not in restore_sequences and not hold_reason(
                frames[0, sequence - 1].guest_tick, frames[0, sequence].guest_tick, cuts, hold_gap_ticks)
            for lane in range(1, args.pose_count + 1))
    if args.compare_delivery:
        result['delivery'] = compare_delivery(selected, args.refresh_hz, buffers, args.margin_ms)
    if not args.timing_only:
        result['intermediate_image_audit'] = audit_intermediate_images(
            frames, args.first_sequence, pose_count=args.pose_count, restore_sequences=restore_sequences,
            camera_cut_ticks=camera_cut_ticks, hold_gap_ticks=hold_gap_ticks)
    print(json.dumps(result, indent=2), flush=True)
    if minimum_coverage is not None:
        audit = result['intermediate_image_audit']
        metric = ('intervals_with_new_pose_images' if args.pose_count == 1
                  else 'intervals_with_two_distinct_new_pose_images')
        distinct_intervals = audit[metric]
        if not audit['native_intervals']:
            parser.exit(1, 'No native intervals are eligible for distinct pose coverage.\n')
        coverage = 100 * distinct_intervals / audit['native_intervals']
        if coverage < minimum_coverage:
            parser.exit(1, f'Distinct pose coverage was {coverage:.2f}%, below {minimum_coverage:g}%.\n')


if __name__ == '__main__':
    main()
