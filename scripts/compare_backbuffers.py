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


def compare(rows, folders, region):
    import numpy as np
    from PIL import Image

    width, height = rows[0][2:4]
    x, y, w, h = region or (0, 0, width, height)
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > width or y + h > height:
        raise ValueError("Region outside capture")
    previous = None
    steady = moving = 0
    changes = [0] * len(folders)
    prior = [0] * len(folders)
    for _, tick, *_ in rows:
        current = []
        for folder in folders:
            with Image.open(folder / f"{tick}.png", formats=["PNG"]) as image:
                if image.size != (width, height) or image.mode != "RGB":
                    raise ValueError(f"Unexpected image size or format at tick {tick}")
                current.append(np.asarray(image.crop((x, y, x + w, y + h)), dtype=np.int16))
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


def rate(count, total):
    return f"{count}/{total} ({100 * count / total:.4f}%)" if total else "n/a"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", nargs=2, action="append", required=True, type=Path,
                        metavar=("LOG", "PNGS"), help="Reference first, then one or more trials")
    parser.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"))
    parser.add_argument("--skip", type=int, default=0, help="Ignore leading frames before comparison")
    args = parser.parse_args(argv)
    if len(args.run) < 2:
        parser.error("Provide a reference and at least one trial")
    try:
        runs = [sequence(path.read_text(encoding="utf-8", errors="replace")) for path, _ in args.run]
        if any(rows != runs[0] for rows in runs[1:]):
            raise ValueError("Mismatched XFB IDs, guest ticks, sizes or bit depths")
        if not 0 <= args.skip <= len(runs[0]) - 2:
            raise ValueError("Skip must leave at least two frames")
        rows = runs[0][args.skip:]
        results = compare(rows, [folder for _, folder in args.run], args.region)
    except ImportError:
        parser.error("Install the optional Pillow and NumPy versions in docs/GRAPHICS-INTEGRATION.md")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"{len(rows)} frames, ticks {rows[0][1]} through {rows[-1][1]}")
    for index, (changed, steady, prior, moving) in enumerate(results, 1):
        print(f"Trial {index} steady changes {rate(changed, steady)}, previous closer {rate(prior, moving)}")


if __name__ == "__main__":
    main()
