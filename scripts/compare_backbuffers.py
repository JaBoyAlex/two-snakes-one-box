"""Measure temporal changes in matching private Vulkan PNG sequences."""

import argparse
from pathlib import Path
import re

from check_reflex_trace import HOST

CAPTURE = re.compile(
    r"\[backbuffer capture\] xfb=(\d+) tick=(\d+) size=(\d+)x(\d+) source_bits=(\d+)"
)


def sequence(log):
    rows = [tuple(map(int, match.groups())) for match in CAPTURE.finditer(log)]
    if len(rows) < 2 or any(b[1] <= a[1] for a, b in zip(rows, rows[1:])):
        raise ValueError("Need at least two captures with strictly increasing guest ticks")
    if len({row[2:] for row in rows}) != 1:
        raise ValueError("Capture size or bit depth changed")
    presents = [(int(m[2]), int(m[4])) if int(m[12]) == 0 and int(m[13]) > 0
                 and int(m[15]) in (0, 1000001003) else None for m in HOST.finditer(log)]
    keys = [row[:2] for row in rows]
    if keys[0] not in presents:
        raise ValueError("Missing successful host presentation for first capture")
    start = presents.index(keys[0])
    if presents[start:start + len(keys)] != keys:
        raise ValueError("Captures must match consecutive successful presentations")
    return rows


def rectangle(rows, region):
    width, height = rows[0][2:4]
    x, y, w, h = region or (0, 0, width, height)
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
        raise ValueError("Region outside capture")
    return x, y, x + w, y + h


def frames(rows, folders, region=None):
    from PIL import Image

    box = rectangle(rows, region)
    for _, tick, width, height, _ in rows:
        current = []
        for folder in folders:
            with Image.open(folder / f"{tick}.png", formats=["PNG"]) as image:
                if image.size != (width, height) or image.mode != "RGB":
                    raise ValueError(f"Unexpected image size or format at tick {tick}")
                current.append(image.crop(box))
        yield tick, current


def check_hud(rows, folders, region):
    from PIL import ImageChops

    x, y, right, bottom = rectangle(rows, region)
    if (x, y, right, bottom) == rectangle(rows, None):
        raise ValueError("HUD region must leave some of the scene outside")
    changed = [0] * (len(folders) - 1)
    for tick, (reference, *trials) in frames(rows, folders):
        for i, image in enumerate(trials):
            bounds = ImageChops.difference(reference, image).getbbox()
            if bounds is None:
                continue
            left, top, end_x, end_y = bounds
            if left < x or top < y or end_x > right or end_y > bottom:
                raise ValueError(f"Trial {i + 1} changed outside HUD at tick {tick}, bounds {bounds}")
            changed[i] += 1
    for i, count in enumerate(changed, 1):
        if not count:
            raise ValueError(f"Trial {i} had no HUD changes")
    return changed


def compare(rows, folders, region):
    import numpy as np

    previous = None
    steady = moving = 0
    changes = [0] * len(folders)
    prior = [0] * len(folders)
    for _, images in frames(rows, folders, region):
        current = [np.asarray(image, dtype=np.int16) for image in images]
        if previous is not None:
            delta = abs(current[0] - previous[0]).max(axis=2)
            still = delta < 3
            motion = delta >= 24
            steady += np.count_nonzero(still)
            moving += np.count_nonzero(motion)
            for i, frame in enumerate(current[1:], 1):
                changes[i] += np.count_nonzero(still & (abs(frame - previous[i]).max(axis=2) >= 6))
                closer = abs(frame - previous[0]).sum(axis=2) < abs(frame - current[0]).sum(axis=2)
                prior[i] += np.count_nonzero(motion & closer)
        previous = current
    return [(changes[i], steady, prior[i], moving) for i in range(1, len(folders))]


def before_cut(rows, tick):
    index = next((i for i, row in enumerate(rows) if row[1] == tick), None)
    if not index:
        raise ValueError("Cut tick must be captured with its preceding frame")
    return index - 1


def check_cut_match(runs, folders, tick):
    """Compare two consecutive outputs across runs that may differ in length."""
    from PIL import ImageChops

    pairs = []
    for rows in runs:
        start = before_cut(rows, tick)
        pairs.append(rows[start:start + 2])
    if any(pair != pairs[0] for pair in pairs[1:]):
        raise ValueError("Mismatched XFB IDs, guest ticks, sizes or bit depths around cut")
    for current, (reference, *trials) in frames(pairs[0], folders):
        for i, trial in enumerate(trials, 1):
            bounds = ImageChops.difference(reference, trial).getbbox()
            if current != tick and not bounds:
                raise ValueError(f"Trial {i} has identical pre-cut RGB")
            if current == tick and bounds:
                raise ValueError(f"Trial {i} changed at tick {tick}, bounds {bounds}")


def compare_cut(rows, folders, region, tick):
    """Freeze the last pre-cut reference rather than following the previous frame."""
    import numpy as np

    samples = frames(rows[before_cut(rows, tick):], folders, region)
    _, previous = next(samples)
    old = np.asarray(previous[0], dtype=np.int16)
    for current_tick, images in samples:
        reference = np.asarray(images[0], dtype=np.int16)
        mask = abs(reference - old).max(axis=2) >= 24
        eligible = np.count_nonzero(mask)
        counts = []
        for image in images[1:]:
            trial = np.asarray(image, dtype=np.int16)
            closer = abs(trial - old).sum(axis=2) < abs(trial - reference).sum(axis=2)
            counts.append(np.count_nonzero(mask & closer))
        yield current_tick, eligible, counts


def rate(count, total):
    return f"{count}/{total} ({100 * count / total:.4f}%)" if total else "n/a"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", nargs=2, action="append", required=True, type=Path,
                        metavar=("LOG", "PNGS"), help="Reference first, then one or more trials")
    area = parser.add_mutually_exclusive_group()
    area.add_argument("--hud-only", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                      help="Require a change inside this rectangle and identical RGB everywhere else")
    area.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    area.add_argument("--match-cut", type=int, metavar="TICK",
                      help="Require different preceding frames and identical full RGB at this tick")
    parser.add_argument("--cut-tick", type=int,
                        help="compare each frame from this guest tick against the last pre-cut reference")
    parser.add_argument("--skip", type=int, default=0, help="Ignore leading frames before comparison")
    args = parser.parse_args(argv)
    if args.cut_tick is not None and args.hud_only:
        parser.error("--cut-tick cannot be combined with --hud-only")
    if args.match_cut is not None and (args.cut_tick is not None or args.skip):
        parser.error("--match-cut cannot be combined with --cut-tick or --skip")
    if len(args.run) < 2:
        parser.error("Provide a reference and at least one trial")
    try:
        runs = [sequence(path.read_text(encoding="utf-8", errors="replace")) for path, _ in args.run]
        if args.match_cut is not None:
            check_cut_match(runs, [folder for _, folder in args.run], args.match_cut)
            print(f"Tick {args.match_cut} RGB matched across {len(runs)} runs after differing pre-cut frames")
            return
        if any(rows != runs[0] for rows in runs[1:]):
            raise ValueError("Mismatched XFB IDs, guest ticks, sizes or bit depths")
        if not 0 <= args.skip <= len(runs[0]) - 2:
            raise ValueError("Skip must leave at least two frames")
        rows = runs[0][args.skip:]
        folders = [folder for _, folder in args.run]
        if args.hud_only:
            for index, count in enumerate(check_hud(rows, folders, args.hud_only), 1):
                print(f"Trial {index} HUD changed in {count}/{len(rows)} frames, no changes outside")
            return
        if args.cut_tick is not None:
            for tick, total, counts in compare_cut(rows, folders, args.region, args.cut_tick):
                for index, count in enumerate(counts, 1):
                    print(f"Tick {tick} trial {index} pre-cut closer {rate(count, total)}")
            return
        results = compare(rows, folders, args.region)
    except ImportError:
        parser.error("Install the optional Pillow and NumPy versions in docs/GRAPHICS-INTEGRATION.md")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{len(rows)} frames, ticks {rows[0][1]} through {rows[-1][1]}")
    for index, (changed, steady, prior, moving) in enumerate(results, 1):
        print(f"Trial {index} steady changes {rate(changed, steady)}, previous closer {rate(prior, moving)}")


if __name__ == "__main__":
    main()
