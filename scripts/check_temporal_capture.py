"""Compare private Vulkan temporal captures at identical guest ticks and XFB IDs."""

import argparse
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from check_reflex_trace import HOST, require_continuous_playback, validate


@dataclass(frozen=True)
class Frame:
    stage: str
    tick: int
    xfb: int
    extent: tuple
    reset: int
    jitter: str
    draws: int
    inputs: dict


def indexed(pattern, text):
    rows = {}
    for match in re.finditer(pattern, text):
        key = int(match[1])
        if key in rows:
            raise ValueError(f"Ambiguous record for {match[0]}")
        rows[key] = match.groups()[1:]
    return rows


def surface(folder, index, suffix, pixels):
    path = folder / f"{index}-{suffix}"
    size = pixels * (8 if suffix.endswith(".motion16") else 4)
    if path.stat().st_size != size:
        raise ValueError(f"Expected {size} bytes in {path}")
    return path.read_bytes()


def read_capture(folder):
    path = folder / "runtime.log"
    text = path.read_text(encoding="utf-8", errors="replace")
    presents = {}
    validate(path, windowed=True, require_driver=False, present_samples=presents)
    host = {}
    for row in HOST.finditer(text):
        identifier, xfb = int(row[1]), int(row[2])
        if identifier in presents:
            host.setdefault(xfb, []).append(identifier)

    selected = indexed(r"\[GPU XFB\] presenter selected frame=(\d+) id=(\d+) source=composed size=(\d+)x(\d+)", text)
    guard = indexed(r"\[temporal guard\] source=(\d+) stage=(\S+) capture=(\d+) admitted=1", text)
    scene = indexed(r"\[transition audit\] source=(\d+) tick=(\d+) stage=(\S+) [^\r\n]*? size=(\d+)x(\d+)", text)
    dispatch = indexed(r"\[(?:fsr audit|DLSS probe)\] dispatch=(\d+) reset=([01]) output=(\d+x\d+) "
                       r"[^\r\n]*?jitter=\(([^)]+)\)", text)
    hud = indexed(r"\[GPU HUD\] frame=(\d+) mirrored indexed draws=(\d+) size=(\d+x\d+)", text)
    if not selected or selected.keys() != dispatch.keys() or sorted(selected) != list(range(len(selected))):
        raise ValueError(f"{folder}: expected consecutive composed frames for every dispatch starting at zero")
    sources = {int(index): (source, stage) for source, (stage, index) in guard.items()}
    if len(sources) != len(guard) or sources.keys() != selected.keys():
        raise ValueError(f"{folder}: expected one admitted source per composite")

    frames = []
    matched = []
    for index in sorted(selected):
        source, stage = sources[index]
        if source not in scene or index not in hud:
            raise ValueError(f"{folder}: missing scene or HUD for frame {index}")
        tick, name, width, height = scene[source]
        tick, width, height = int(tick), int(width), int(height)
        xfb, out_w, out_h = selected[index]
        xfb = int(xfb)
        if name != stage or len(host.get(xfb, ())) != 1 or presents[host[xfb][0]].tick != tick:
            raise ValueError(f"{folder}: no unique successful present for frame {index} at tick {tick}")
        matched.append(host[xfb][0])
        reset, extent, jitter = dispatch[index]
        draws, hud_extent = hud[index]
        if extent != f"{out_w}x{out_h}" or hud_extent != extent or not int(draws):
            raise ValueError(f"{folder}: inconsistent HUD or output extent at frame {index}")
        if min(width, height, int(out_w), int(out_h)) <= 0:
            raise ValueError(f"{folder}: empty surface at frame {index}")
        pixels = int(out_w) * int(out_h)
        post = surface(folder, index, "gpu-post.rgba", pixels)
        output = surface(folder, index, "source-fsr-xfb.rgba", pixels)
        if any(post[c::4] != output[c::4] for c in range(3)):
            raise ValueError(f"{folder}: post-HUD RGB differs from composed XFB at frame {index}")
        inputs = {suffix: sha256(surface(folder, index, suffix, width * height)).digest()
                  for suffix in ("before.rgba", "before.depth", "before.motion16", "source-native-xfb.rgba")}
        frames.append(Frame(stage, tick, xfb, (width, height), int(reset), jitter, int(draws), inputs))
    require_continuous_playback(path, presents, matched)
    if any(a.tick >= b.tick for a, b in zip(frames, frames[1:])):
        raise ValueError(f"{folder}: expected increasing guest ticks")
    return frames


def compare(folders):
    baseline = read_capture(folders[0])
    for folder in folders[1:]:
        frames = read_capture(folder)
        if len(frames) != len(baseline):
            raise ValueError(f"{folder}: expected {len(baseline)} frames, found {len(frames)}")
        for index, (a, b) in enumerate(zip(baseline, frames)):
            for field in ("tick", "xfb", "stage", "extent", "reset", "jitter", "draws"):
                if getattr(a, field) != getattr(b, field):
                    raise ValueError(f"{folder}: {field} differs at frame {index} "
                                     f"({getattr(a, field)} vs {getattr(b, field)})")
            for suffix in a.inputs:
                if a.inputs[suffix] != b.inputs[suffix]:
                    raise ValueError(f"{folder}: {suffix} differs at frame {index} tick {a.tick}")
    return baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("trial", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        frames = compare([args.reference, *args.trial])
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(frames)} matched composites across {1 + len(args.trial)} captures, "
          f"guest ticks {frames[0].tick} to {frames[-1].tick}")
    print("Scene color, depth, motion and original XFB matched. Each composed XFB matched its post-HUD RGB.")


if __name__ == "__main__":
    main()
