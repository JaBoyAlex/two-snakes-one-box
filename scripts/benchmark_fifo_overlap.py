"""Compare CPU waits and sampled video decoding over matching original frames."""

import argparse
import csv
import json
from pathlib import Path


def rows(path):
    with path.open(encoding='ascii', newline='') as stream:
        yield from csv.reader(stream)


def source_frames(folder):
    data = rows(folder / 'source-frames.csv')
    header = next(data, [])
    if len(header) != 4 or header[::2] != ['count', 'capacity']:
        raise ValueError('Invalid source frame header')
    frames = [(int(tick), int(us) * 1000) for tick, us in data]
    if len(frames) != int(header[1]) or len(frames) >= int(header[3]):
        raise ValueError('Incomplete or saturated source trace')
    return frames


def window(folder, first, last):
    frames = source_frames(folder)
    starts = [i for i, (tick, _) in enumerate(frames) if tick == first]
    ends = [i for i, (tick, _) in enumerate(frames) if tick == last]
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise ValueError('Need unique, ordered original tick boundaries')
    selected = frames[starts[0]:ends[0] + 1]
    if any(a >= b or x >= y for (a, x), (b, y) in zip(selected, selected[1:])):
        raise ValueError('Source clock did not advance')
    return selected


def samples(path, start, end, *, cpu):
    spans = []
    previous_end = previous_counter = count = 0
    first = None
    capacity = 64_000 if cpu else 250_000
    for a, b, x, y in rows(path):
        a, b, x, y = map(int, (a, b, x, y))
        if a < previous_end or b < a or min(x, y) < 0:
            raise ValueError('Invalid or overlapping thread samples')
        if cpu and (x < previous_counter or y < x):
            raise ValueError('CPU cycle counter went backwards')
        if first is None:
            first = a
        count += 1
        previous_end, previous_counter = b, y
        if count >= capacity:
            raise ValueError('Saturated thread trace')
        if a < end and b > start:
            spans.append((a, b, x, y))
    if not spans or first > start or previous_end < end:
        raise ValueError('Missing thread trace coverage')
    return spans


def summarize(cpu, video, start, end):
    def length(a, b):
        return max(0, min(end, b) - max(start, a))

    wait = sum(length(a, b) for a, b, *_ in cpu)
    decode = sum(length(a, b) for a, b, *_ in video)
    i = j = overlap = 0
    while i < len(cpu) and j < len(video):
        a, b, *_ = cpu[i]
        x, y, *_ = video[j]
        overlap += length(max(a, x), min(b, y))
        if b <= y:
            i += 1
        if y <= b:
            j += 1

    # Whole samples only. Never apportion cycles by elapsed wall time.
    inside = [(a, b, x, y) for a, b, x, y in cpu if start <= a and b <= end]
    if len(inside) < 2:
        raise ValueError('Need two complete CPU waits for a cycle comparison')
    waited = sum(y - x for _, _, x, y in inside)
    return dict(wall_ns=end - start, cpu_wait_ns=wait, sampled_decode_ns=decode,
                overlap_ns=overlap, outside_both_ns=end - start - wait - decode + overlap,
                cpu_sample_ns=inside[-1][1] - inside[0][0],
                cycles_between_waits=inside[-1][3] - inside[0][2] - waited,
                cycles_in_waits=waited, complete_waits=len(inside),
                sampled_video_cycles=sum(x for a, b, x, _ in video if start <= a and b <= end))


def worst_window(frames, width):
    """Find the lowest guest speed over a rolling number of original intervals."""
    if not 1 <= width < len(frames):
        raise ValueError('Window width must fit the selected original intervals')

    def speed(i):
        tick, host = frames[i]
        end_tick, end_host = frames[i + width]
        return (end_tick - tick) * 1_000 / (486 * (end_host - host))

    first = min(range(len(frames) - width), key=speed)
    return first, 100 * speed(first)


def compare(folders, first, last, *, worst_intervals=None):
    reference = None
    results = []
    for folder in folders:
        frames = window(folder, first, last)
        ticks = [tick for tick, _ in frames]
        start, end = frames[0][1], frames[-1][1]
        if reference is not None and ticks != reference:
            raise ValueError('Original guest timestamps differ between runs')
        reference = ticks
        cpu = samples(folder / 'fifo-phases.csv.cpu', start, end, cpu=True)
        video = samples(folder / 'fifo-phases.csv.cycles', start, end, cpu=False)
        result = summarize(cpu, video, start, end)
        if worst_intervals is not None:
            i, speed = worst_window(frames, worst_intervals)
            left, right = frames[i], frames[i + worst_intervals]
            result["worst_window"] = dict(
                first_tick=left[0], last_tick=right[0], speed_percent=speed,
                **summarize(cpu, video, left[1], right[1]))
        results.append(result)
    return results


def recording_windows(source, first, last, session, *, paused=False):
    if __package__:
        from .check_preview_pacing import capture_ranges
    else:
        from check_preview_pacing import capture_ranges

    selected = window(source, first, last)
    frames = source_frames(source)
    begin = frames.index(selected[0])
    ticks = dict(enumerate(tick for tick, _ in frames))
    originals = [(i, ns // 1000) for i, (_, ns) in enumerate(frames)]
    ranges = capture_ranges(session, ticks, originals)
    if paused:
        # Exclude both transitions and unbounded gaps at startup and shutdown.
        ranges = [(end + 1, start - 2) for (_, end), (start, _) in zip(ranges, ranges[1:])]
    finish = begin + len(selected) - 1
    return [(ticks[max(begin, a)], ticks[min(finish, b)]) for a, b in ranges
            if max(begin, a) < min(finish, b)]


def compare_capture(folders, first, last, session, *others, sustained=False, paused_control=False):
    """Intersect accepted intervals by guest tick. Remaining folders are controls."""
    if paused_control and (sustained or len(folders) != 2 or len(others) != 1):
        raise ValueError('Paused control requires two folders and two sessions without --sustained')
    if len(others) >= len(folders):
        raise ValueError('More capture sessions than trace folders')
    windows = recording_windows(folders[0], first, last, session)
    for folder, lines in zip(folders[1:], others):
        active = recording_windows(folder, first, last, lines, paused=paused_control)
        windows = [(max(a, x), min(b, y)) for a, b in windows for x, y in active
                   if max(a, x) < min(b, y)]
    if sustained and (len(others) + 1 != len(folders) or windows != [(first, last)]):
        raise ValueError('Sustained comparison requires uninterrupted capture in every run')
    if not windows:
        raise ValueError('No recorded intervals in the selected window')

    selected = window(folders[0], first, last)
    positions = {tick: i for i, (tick, _) in enumerate(selected)}
    intervals = 0
    spans = []
    totals = [{} for _ in folders]
    guest = 0
    for left, right in windows:
        results = compare(folders, left, right)
        guest += right - left
        intervals += positions[right] - positions[left]
        spans.append(dict(first_tick=left, last_tick=right, results=results))
        for total, result in zip(totals, results):
            for key, value in result.items():
                total[key] = total.get(key, 0) + value
    for total in totals:
        total['speed_percent'] = round(guest * 100_000 / (486 * total['wall_ns']), 3)
    return dict(spans=spans, totals=totals, matched_intervals=intervals,
                selected_intervals=len(selected) - 1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first_tick', type=int)
    parser.add_argument('last_tick', type=int)
    parser.add_argument('folder', type=Path, nargs='+')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--capture-session', type=Path, action='append',
                      help='repeat in folder order to require simultaneous capture at matching guest ticks')
    mode.add_argument('--worst-intervals', type=int,
                        help='also measure each run at its slowest rolling window of N intervals')
    parser.add_argument('--sustained', action='store_true',
                        help='require uninterrupted recording of the full window in every run')
    parser.add_argument('--paused-control', action='store_true',
                        help='match active capture in the first run to bounded pauses in the second')
    args = parser.parse_args()
    if args.paused_control and not args.capture_session:
        parser.error('--paused-control requires two capture sessions')
    if args.sustained and not args.capture_session:
        parser.error('--sustained requires --capture-session for each folder')
    try:
        if args.capture_session:
            sessions = [path.read_text(encoding='utf-8', errors='replace').splitlines()
                        for path in args.capture_session]
            result = compare_capture(args.folder, args.first_tick, args.last_tick, *sessions,
                                     sustained=args.sustained, paused_control=args.paused_control)
        else:
            result = compare(args.folder, args.first_tick, args.last_tick,
                             worst_intervals=args.worst_intervals)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
