"""Compare CPU waits and sampled video decoding over matching original frames."""

import argparse
import csv
import json
from pathlib import Path


def rows(path):
    with path.open(encoding='ascii', newline='') as stream:
        yield from csv.reader(stream)


def window(folder, first, last):
    data = rows(folder / 'source-frames.csv')
    header = next(data, [])
    if len(header) != 4 or header[::2] != ['count', 'capacity']:
        raise ValueError('Invalid source frame header')
    frames = [(int(tick), int(us) * 1000) for tick, us in data]
    if len(frames) != int(header[1]) or len(frames) >= int(header[3]):
        raise ValueError('Incomplete or saturated source trace')
    starts = [i for i, (tick, _) in enumerate(frames) if tick == first]
    ends = [i for i, (tick, _) in enumerate(frames) if tick == last]
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise ValueError('Need unique, ordered original tick boundaries')
    selected = frames[starts[0]:ends[0] + 1]
    if any(a >= b or x >= y for (a, x), (b, y) in zip(selected, selected[1:])):
        raise ValueError('Source clock did not advance')
    return [tick for tick, _ in selected], selected[0][1], selected[-1][1]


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


def compare(folders, first, last):
    reference = None
    results = []
    for folder in folders:
        ticks, start, end = window(folder, first, last)
        if reference is not None and ticks != reference:
            raise ValueError('Original guest timestamps differ between runs')
        reference = ticks
        cpu = samples(folder / 'fifo-phases.csv.cpu', start, end, cpu=True)
        video = samples(folder / 'fifo-phases.csv.cycles', start, end, cpu=False)
        results.append(summarize(cpu, video, start, end))
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first_tick', type=int)
    parser.add_argument('last_tick', type=int)
    parser.add_argument('folder', type=Path, nargs='+')
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.folder, args.first_tick, args.last_tick), indent=2))
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
