"""Measure a guarded high-refresh test from its local compositor and WGC traces."""

import argparse
from bisect import bisect_left, bisect_right
import csv
from dataclasses import dataclass
from pathlib import Path
from statistics import median, quantiles


MARKER_PERIOD = 1 << 16


@dataclass(frozen=True)
class Submission:
    lane: int
    original: int
    host_us: int


@dataclass(frozen=True)
class Capture:
    marker: int
    timestamp: int
    picture: str
    initial_hold: bool = False


def independent_samples(captures):
    """Keep one observation per capture timestamp and preserve marker order."""
    samples = []
    for capture in captures:
        if samples and (capture.marker <= samples[-1].marker or
                        capture.timestamp < samples[-1].timestamp):
            raise ValueError("display markers or capture timestamps moved backward")
        if samples and capture.timestamp == samples[-1].timestamp:
            samples[-1] = capture
        else:
            samples.append(capture)
    return samples


def verify_capture(stream, submissions, *, marker_covered_at_start=False):
    frequency = None
    previous_timestamp = None
    captures = []
    for row in csv.DictReader(stream):
        if row["visible"] != "1":
            continue
        current_frequency = int(row["qpc_hz"])
        if current_frequency <= 0 or (frequency is not None and current_frequency != frequency):
            raise ValueError("capture clock frequency changed")
        frequency = current_frequency
        token = int(row["rgb_hash"], 16)
        if not 0 <= token < MARKER_PERIOD:
            raise ValueError("capture marker does not identify a submitted image")
        marker_low = (token >> 8) | ((token & 255) << 8)
        candidates = range(marker_low or MARKER_PERIOD, len(submissions) + 1, MARKER_PERIOD)
        if not candidates:
            raise ValueError("capture marker does not identify a submitted image")
        timestamp = int(row["qpc"])
        captured_us = timestamp * 1_000_000 / frequency
        # The two color bytes wrap. Use the capture clock to recover the submission index.
        matches = [index for index in candidates
                   if -20_000 < captured_us - submissions[index - 1].host_us < 1_000_000]
        initial_hold = False
        if not matches and not captures:
            # Capture can start during a long hold. Only accept an older
            # initial marker if it belongs to the latest completed present.
            latest = bisect_right(submissions, captured_us, key=lambda sub: sub.host_us)
            if latest in candidates and captured_us - submissions[latest - 1].host_us >= 1_000_000:
                matches = [latest]
                initial_hold = True
        if not matches:
            raise ValueError("capture and submission timestamps do not align")
        if len(matches) != 1:
            raise ValueError("capture marker matches multiple submissions at this timestamp")
        marker, = matches
        if previous_timestamp is not None and timestamp < previous_timestamp:
            raise ValueError("capture timestamps moved backward")
        previous_timestamp = timestamp
        if captures and marker <= captures[-1].marker:
            if marker != captures[-1].marker:
                raise ValueError("display markers moved backward")
            continue
        if not row["image_hash"]:
            raise ValueError("capture is missing a picture hash")
        captures.append(Capture(marker, timestamp, row["image_hash"], initial_hold))
    if len(captures) < 3:
        if marker_covered_at_start:
            raise ValueError("fewer than three compositor markers were visible. "
                             "Another window covered the marker at fullscreen startup.")
        raise ValueError("fewer than three compositor markers were visible in the capture")
    return captures, frequency


def read_display_log(rows, verify_crops=False, *, foreground_probes=None):
    """Pair surface probes with the preceding successful present, using its end time."""
    submissions, crops, probes = [], [], []
    marker_visibility = set()
    present, driver = [], []
    output_seen = False
    refresh_seen = False
    pending_foreground = None
    for row in rows:
        # Output queries identify the monitor and may report a changed
        # refresh rate before reporting the driver state.
        if (not output_seen and driver[:1] == ["present_call"] and len(row) == 3
                and row[0] == "vrr_output" and row[1].startswith("name=") and row[1][5:]
                and row[2].startswith("id=") and row[2][3:].isdigit()):
            output_seen = True
            continue
        if (output_seen and not refresh_seen and len(row) == 2
                and row[0] == "display_refresh_millihertz" and row[1].isdigit()):
            refresh_seen = True
            continue
        output_seen = False
        refresh_seen = False
        # A mode decision applies to the next present. The surface probe
        # still describes the preceding call, even on a driver state change.
        if (driver[:1] == ["vrr_driver"] and len(row) == 3 and
                row[0] == "preview_present_mode" and row[2] == "driver_change=1" and
                row[1] in ("tearing-permitted", "fixed")):
            continue
        if row[:1] == ["present_call"]:
            pending_foreground = None
        elif row[:1] == ["submit"]:
            submission = Submission(int(row[1]), int(row[2]), int(row[4]))
            submissions.append(submission)
            if pending_foreground is not None and len(row) >= 6:
                lane, original, end_us, state = pending_foreground
                if ((lane, original) == (submission.lane, submission.original)
                        and submission.host_us <= end_us <= int(row[5])):
                    foreground_probes.append((len(submissions), state))
            pending_foreground = None
        elif verify_crops and row[:1] == ["gpu_crop"]:
            crops.append((int(row[1]), int(row[2]), row[3]))
        elif row[:1] == ["marker_window"] and len(row) == 6:
            marker_visibility.add(row[4])
        elif (row[:1] == ["vrr_surface"] and driver[:1] == ["vrr_driver"] and
              len(present) >= 6 and present[0] == "present_call" and present[5] == "00000000"):
            state = {("status=0", "active=0"): "inactive",
                     ("status=0", "active=1"): "active"}.get(tuple(row[1:]), "unknown")
            end_us = int(present[4])
            probes.append((end_us, state))
            if foreground_probes is not None and driver[-2:] == ["shown=1", "foreground=1"]:
                pending_foreground = (int(present[1]), int(present[2]), end_us, state)
        present, driver = driver, row
    return submissions, crops, marker_visibility, probes


def analyze(submissions, captures, frequency, source_ticks, original_range=None, *,
            source_host_us=None, surface_probes=(), foreground_probes=()):
    # Resolve timestamp ties before trimming. A later marker outside the
    # requested phase can supersede the last observation inside it.
    samples = independent_samples(captures)
    if original_range is not None:
        first, end = original_range
        if not 0 <= first < end <= len(source_ticks):
            raise ValueError("original range must be within the source frame sequence")
        def in_phase(capture):
            return first <= submissions[capture.marker - 1].original < end

        captures = list(filter(in_phase, captures))
        samples = list(filter(in_phase, samples))
    if len(samples) < 3:
        raise ValueError("fewer than three independent capture timestamps")
    # Surface activity is independent of monitor capability and DXGI flags.
    # Count observations in the sampled interval only. Missing data is not inactivity.
    probes = [state for us, state in surface_probes
              if samples[0].timestamp * 1_000_000 <= us * frequency <= samples[-1].timestamp * 1_000_000]
    originals = [marker for marker, sub in enumerate(submissions, 1) if sub.lane == 0]
    by_marker = {sample.marker: sample for sample in samples}
    captured_foreground = [state for marker, state in foreground_probes if marker in by_marker]
    visible_originals = [by_marker[marker] for marker in originals if marker in by_marker]
    if len(visible_originals) < 3:
        raise ValueError("fewer than three original frames were independently observed")

    # A capture that starts mid-hold observes only the tail of that guest interval.
    timed_originals = [sample for sample in visible_originals if not sample.initial_hold]
    if len(timed_originals) < 2:
        raise ValueError("fewer than two original frames have matching capture and guest intervals")
    first, last = timed_originals[0], timed_originals[-1]
    first_original = submissions[first.marker - 1].original
    last_original = submissions[last.marker - 1].original
    guest = (source_ticks[last_original] - source_ticks[first_original]) / 486_000_000
    if guest <= 0:
        raise ValueError("guest clock did not advance across the observed originals")
    original_span = (last.timestamp - first.timestamp) / frequency
    span = (samples[-1].timestamp - samples[0].timestamp) / frequency
    pairs = list(zip(samples, samples[1:]))
    changes = sum(before.picture != after.picture for before, after in pairs)
    intervals = [(after.timestamp - before.timestamp) * 1000 / frequency for before, after in pairs]
    longest = max(range(len(intervals)), key=intervals.__getitem__)
    before_gap, after_gap = pairs[longest]
    gap_originals = (submissions[before_gap.marker - 1].original,
                     submissions[after_gap.marker - 1].original)
    gap_ticks = source_ticks[gap_originals[1]] - source_ticks[gap_originals[0]]

    supplemental = [sample for sample in samples if submissions[sample.marker - 1].lane]
    # Measure only gaps bounded by two observed extra renders. Count missing
    # markers separately so a capture dropout cannot look like a render hold.
    # Use the same endpoints for both clocks. A skipped marker means WGC
    # did not independently observe it, not necessarily that DXGI dropped it.
    covered = submissions[samples[0].marker - 1:samples[-1].marker]
    # Distinguish captured markers sharing a clock reading from markers
    # absent entirely. Trim ties outside the independent endpoints too.
    in_span = [c for c in captures if samples[0].marker <= c.marker <= samples[-1].marker]
    submitted_us = [sub.host_us for sub in covered]
    if any(b < a for a, b in zip(submitted_us, submitted_us[1:])):
        raise ValueError("submission timestamps moved backward")
    submit_span_us = submitted_us[-1] - submitted_us[0]
    # Signed QPC offsets are to WGC, never a measurement of panel latency.
    offsets_ms = [(sample.timestamp * 1_000_000 - submissions[sample.marker - 1].host_us * frequency)
                  / (frequency * 1000) for sample in samples]
    gap_metrics = {
        "submission_to_capture_median_ms": median(offsets_ms),
        "submission_to_capture_p95_ms": quantiles(offsets_ms, n=20, method="inclusive")[18],
        "submitted_in_sample_span": len(covered),
        "markers_without_capture": len(covered) - len(in_span),
        "markers_with_unresolved_time": len(in_span) - len(samples),
        "unobserved_originals": sum(sub.lane == 0 for sub in covered) - len(visible_originals),
        "unobserved_supplemental": sum(bool(sub.lane) for sub in covered) - len(supplemental),
        "interval_max_unobserved": after_gap.marker - before_gap.marker - 1,
        "interval_max_submit_span_ms": (submissions[after_gap.marker - 1].host_us -
                                        submissions[before_gap.marker - 1].host_us) / 1000,
    }
    if submit_span_us:
        gap_metrics["submitted_per_second"] = (len(covered) - 1) * 1_000_000 / submit_span_us
    if len(supplemental) >= 2:
        gaps = list(zip(supplemental, supplemental[1:]))
        left, right = max(gaps, key=lambda pair: pair[1].timestamp - pair[0].timestamp)
        between = sum(left.marker < sample.marker < right.marker for sample in samples)
        gap_metrics.update({
            "supplemental_gaps_over_100ms": [
                (submissions[a.marker - 1].original, submissions[b.marker - 1].original,
                 round((b.timestamp - a.timestamp) * 1000 / frequency, 3))
                for a, b in gaps if (b.timestamp - a.timestamp) * 10 > frequency
            ],
            "supplemental_max_gap_ms": (right.timestamp - left.timestamp) * 1000 / frequency,
            "supplemental_gap_start_original": submissions[left.marker - 1].original,
            "supplemental_gap_end_original": submissions[right.marker - 1].original,
            "supplemental_gap_observed_originals": between,
            "supplemental_gap_unobserved_markers": right.marker - left.marker - 1 - between,
        })

    # Keep guest time separate from the producer's elapsed wall time. A long
    # capture interval may already be present before the compositor gets a frame.
    if source_host_us is not None:
        if len(source_host_us) != len(source_ticks) or any(
                b < a for a, b in zip(source_host_us, source_host_us[1:])):
            raise ValueError("invalid source host timestamps")
        start, end = gap_originals
        gap_metrics["interval_max_source_host_delta_ms"] = (
            source_host_us[end] - source_host_us[start]) / 1000

    # A bounded gap cannot show a worker that never returns. Include the
    # observed edges per lane, without attributing missing markers to a stall.
    for lane in (1, 2):
        seen = [sample for sample in supplemental if submissions[sample.marker - 1].lane == lane]
        prefix = f"lane_{lane}_"
        gap_metrics[prefix + "markers"] = len(seen)
        if not seen:
            continue
        gap_metrics[prefix + "first_original"] = submissions[seen[0].marker - 1].original
        gap_metrics[prefix + "last_original"] = submissions[seen[-1].marker - 1].original
        gap_metrics[prefix + "first_after_ms"] = (seen[0].timestamp - samples[0].timestamp) * 1000 / frequency
        gap_metrics[prefix + "trailing_ms"] = (samples[-1].timestamp - seen[-1].timestamp) * 1000 / frequency

    compared = different = 0
    matches_previous = matches_next = matches_both = 0
    # Count each new crop once per pair of bounding originals, even when
    # multiple workers emit the same intermediate picture.
    intermediate = set()
    next_ranges = []
    # Only a contiguous suffix of matching observations advances the
    # upcoming picture. A brief match followed by motion is not a hold.
    holds = {}
    previous = {after.marker: before for before, after in pairs}
    for sample in supplemental:
        right = bisect_left(originals, sample.marker)
        if not 0 < right < len(originals):
            continue
        left_neighbor, right_neighbor = (by_marker.get(marker) for marker in originals[right - 1:right + 1])
        if left_neighbor is None or right_neighbor is None:
            continue
        compared += 1
        if sample.picture == left_neighbor.picture == right_neighbor.picture:
            matches_both += 1
        elif sample.picture == left_neighbor.picture:
            matches_previous += 1
        elif sample.picture == right_neighbor.picture:
            matches_next += 1
            original = submissions[right_neighbor.marker - 1].original
            if original not in holds:
                earliest = right_neighbor
                while (prior := previous.get(earliest.marker)) and prior.picture == right_neighbor.picture:
                    earliest = prior
                if earliest != right_neighbor:
                    following = by_marker.get(originals[right + 1]) if right + 1 < len(originals) else None
                    lead_ms = (right_neighbor.timestamp - earliest.timestamp) * 1000 / frequency
                    holds[original] = (lead_ms, following is not None and following.picture == earliest.picture)
            if next_ranges and original <= next_ranges[-1][1] + 1:
                next_ranges[-1][1] = original
            else:
                next_ranges.append([original, original])
        else:
            different += 1
            intermediate.add((right_neighbor.marker, sample.picture))

    # Count only changes after each anchor, through the next complete second.
    # A missing marker or a timestamp tie can lower this observed rate without
    # implying a missed physical refresh. Report both for the same window.
    if span >= 1:
        times = [s.timestamp for s in samples]
        markers = [s.marker for s in captures]
        cumulative = [0]
        for a, b in pairs:
            cumulative.append(cumulative[-1] + (a.picture != b.picture))
        def window(i):
            j = bisect_right(times, times[i] + frequency) - 1
            return cumulative[j] - cumulative[i], i, j

        low, i, j = min(window(i) for i in range(bisect_right(times, times[-1] - frequency)))
        left, right = samples[i].marker, samples[j].marker
        observed = bisect_right(markers, right) - bisect_right(markers, left)
        gap_metrics.update(
            min_picture_changes_in_one_second=low,
            min_changes_start_original=submissions[left - 1].original,
            min_changes_end_original=submissions[right - 1].original,
            min_changes_missing_markers=right - left - observed,
            min_changes_tied_markers=observed - (j - i))

    if original_range is not None:
        # Rates and missing-marker counts describe only the sampled span.
        # Surface an uncovered transition even if the remaining sample looks smooth.
        begin, end = original_range
        gap_metrics["range_leading_originals_without_timing"] = first_original - begin
        gap_metrics["range_trailing_originals_without_timing"] = end - 1 - last_original

    return {
        "verified_markers": len(captures),
        "marker_span": captures[-1].marker - captures[0].marker + 1,
        "timestamps": len(samples),
        "first_capture_present_age_ms": (
            captures[0].timestamp * 1_000_000 / frequency -
            submissions[captures[0].marker - 1].host_us) / 1000,
        "vrr_surface_active": probes.count("active"),
        "vrr_surface_inactive": probes.count("inactive"),
        "vrr_surface_unknown": probes.count("unknown"),
        "captured_foreground_vrr_active": captured_foreground.count("active"),
        "captured_foreground_vrr_inactive": captured_foreground.count("inactive"),
        "captured_foreground_vrr_unknown": captured_foreground.count("unknown"),
        "seconds": span,
        "picture_changes_per_second": changes / span,
        "guest_speed_percent": 100 * guest / original_span,
        "interval_p95_ms": quantiles(intervals, n=20, method="inclusive")[18],
        "interval_max_ms": intervals[longest],
        "interval_max_original_start": gap_originals[0],
        "interval_max_original_end": gap_originals[1],
        "interval_max_source_delta_ms": gap_ticks / 486_000,
        "supplemental_markers": len(supplemental),
        **gap_metrics,
        "supplemental_compared": compared,
        "supplemental_different": different,
        "supplemental_unique_within_gaps": len(intermediate),
        "supplemental_matches_previous_only": matches_previous,
        "supplemental_matches_next_only": matches_next,
        "supplemental_matches_both": matches_both,
        "next_match_original_ranges_inclusive": next_ranges,
        "early_original_crops": len(holds),
        "early_original_max_lead_ms": max((lead for lead, _ in holds.values()), default=0.0),
        "early_original_repeated_at_next_indices": [i for i, (_, repeated) in holds.items() if repeated],
    }


def verify_gpu_crops(submissions, captures, crops, original_range=None):
    """Require independently captured evidence for each selected compositor crop."""
    def selected(original):
        return original_range is None or original_range[0] <= original < original_range[1]

    expected = {}
    for lane, original, digest in crops:
        if not selected(original):
            continue
        key = lane, original
        if key in expected:
            raise ValueError(f"duplicate GPU crop for lane and original {key}")
        if len(digest) != 16 or any(c not in "0123456789abcdefABCDEF" for c in digest):
            raise ValueError(f"invalid GPU crop hash for lane and original {key}")
        expected[key] = digest.lower()
    if not expected:
        raise ValueError("no GPU crops in selected interval")

    submitted = set()
    for sub in submissions:
        key = sub.lane, sub.original
        if key in expected:
            if key in submitted:
                raise ValueError(f"ambiguous submission for lane and original {key}")
            submitted.add(key)
    observed = set()
    for sample in independent_samples(captures):
        sub = submissions[sample.marker - 1]
        key = sub.lane, sub.original
        if key not in expected:
            continue
        if sample.picture.lower() != expected[key]:
            raise ValueError(f"capture differs from GPU crop for lane and original {key}")
        observed.add(key)
    if len(observed) != len(expected):
        raise ValueError(f"missing independent captures for {len(expected) - len(observed)} GPU crops")
    return len(observed)


def correlate_refreshes(rows, submissions, captures, original_range=None):
    """Check adjacent captured pictures against directly sampled DXGI media records."""
    ids, media = [], {}
    qpc_frequency = None
    for row in rows:
        if row[:1] == ["queue"]:
            present, lane, original = map(int, row[1:])
            if len(ids) >= len(submissions) or present <= 0:
                raise ValueError("invalid queue entry")
            sub = submissions[len(ids)]
            if (lane, original) != (sub.lane, sub.original):
                raise ValueError("queue and submission order differ")
            ids.append(present)
        elif row[:1] == ["display_media"]:
            present, refresh, sync, timestamp, _ = map(int, row[1:])
            if present in media:
                raise ValueError("ambiguous DXGI present ID")
            media[present] = (refresh, sync, timestamp)
        elif row[:1] == ["display_summary"]:
            _, _, _, frequency = row
            if qpc_frequency is not None or int(frequency) <= 0:
                raise ValueError("invalid DXGI QPC frequency")
            qpc_frequency = int(frequency)
    if len(ids) != len(submissions) or len(set(ids)) != len(ids):
        raise ValueError("missing or ambiguous queue IDs")

    result = dict(tied_distinct_refresh_changes=0, tied_same_refresh=0,
                  tied_repeated_picture=0, tied_unknown_refresh=0,
                  consecutive_refresh_changes=0, consecutive_refresh_repeats=0,
                  unconfirmed_refresh_pairs=0)
    refresh_intervals = []
    previous = None
    for sample in captures:
        index = sample.marker - 1
        if original_range and not original_range[0] <= submissions[index].original < original_range[1]:
            previous = None
            continue
        record = media.get(ids[index])
        if previous:
            before = media.get(ids[previous.marker - 1])
            # SyncQPCTime describes SyncRefreshCount. Don't project it onto a different refresh.
            direct = all(r and r[0] == r[1] and r[2] > 0 for r in (before, record))
            if direct and record[0] == before[0] + 1 and record[2] > before[2]:
                refresh_intervals.append(record[2] - before[2])
                if previous.picture == sample.picture:
                    result["consecutive_refresh_repeats"] += 1
                else:
                    result["consecutive_refresh_changes"] += 1
            else:
                result["unconfirmed_refresh_pairs"] += 1
            if previous.timestamp == sample.timestamp:
                if sample.picture == previous.picture:
                    result["tied_repeated_picture"] += 1
                elif not direct:
                    result["tied_unknown_refresh"] += 1
                elif before[0] == record[0]:
                    result["tied_same_refresh"] += 1
                elif before[0] < record[0] and before[2] < record[2]:
                    result["tied_distinct_refresh_changes"] += 1
                else:
                    result["tied_unknown_refresh"] += 1
        previous = sample
    if qpc_frequency and refresh_intervals:
        intervals_ms = [ticks * 1000 / qpc_frequency for ticks in refresh_intervals]
        result.update(
            dxgi_consecutive_interval_samples=len(intervals_ms),
            dxgi_consecutive_interval_median_ms=median(intervals_ms),
            dxgi_consecutive_interval_p95_ms=(
                quantiles(intervals_ms, n=20, method="inclusive")[18]
                if len(intervals_ms) > 1 else intervals_ms[0]),
            dxgi_consecutive_interval_max_ms=max(intervals_ms),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("display_log", type=Path)
    parser.add_argument("capture_csv", type=Path)
    parser.add_argument("source_csv", type=Path)
    parser.add_argument("--original-range", nargs=2, type=int, metavar=("FIRST", "END"),
                        help="Measure a range of original-frame indices, including FIRST and excluding END")
    parser.add_argument("--verify-gpu-crops", action="store_true",
                        help="Require matching window samples for all logged GPU crops in range")
    parser.add_argument("--correlate-refreshes", action="store_true",
                        help="Check tied timestamps against DXGI queue and media records")
    args = parser.parse_args()
    try:
        foreground_probes = []
        with args.display_log.open(newline="", encoding="utf-8") as stream:
            submissions, crops, marker_visibility, probes = read_display_log(
                csv.reader(stream), args.verify_gpu_crops, foreground_probes=foreground_probes)
        with args.source_csv.open(newline="", encoding="utf-8") as stream:
            source_rows = [row for row in csv.reader(stream) if len(row) == 2 and row[0].isdigit()]
        source_ticks = [int(row[0]) for row in source_rows]
        source_host_us = [int(row[1]) for row in source_rows]
        originals = [sub.original for sub in submissions if sub.lane == 0]
        if originals != list(range(len(source_ticks))):
            raise ValueError("original submissions do not match the source frame sequence")
        with args.capture_csv.open(newline="", encoding="utf-8") as stream:
            captures, frequency = verify_capture(stream, submissions,
                                                 marker_covered_at_start=marker_visibility == {"0"})
        result = analyze(submissions, captures, frequency, source_ticks, args.original_range,
                         source_host_us=source_host_us, surface_probes=probes,
                         foreground_probes=foreground_probes)
        if args.correlate_refreshes:
            with args.display_log.open(newline="", encoding="utf-8") as stream:
                result.update(correlate_refreshes(csv.reader(stream), submissions, captures,
                                                  args.original_range))
        if args.verify_gpu_crops:
            result["verified_gpu_crops"] = verify_gpu_crops(submissions, captures, crops,
                                                            args.original_range)
    except (IndexError, KeyError, OSError, ValueError) as error:
        parser.error(str(error))

    for key, value in result.items():
        print(f"{key}={value:.3f}" if isinstance(value, float) else f"{key}={value}")


if __name__ == "__main__":
    main()
