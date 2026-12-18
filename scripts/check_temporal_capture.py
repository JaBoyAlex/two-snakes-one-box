"""Compare private Vulkan temporal captures at identical guest ticks and XFB IDs."""

import argparse
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
from struct import iter_unpack
import re

from check_reflex_trace import HOST, require_continuous_playback, validate


@dataclass(frozen=True)
class Frame:
    stage: str
    tick: int
    xfb: int
    extent: tuple
    reset: int
    jitter: tuple
    draws: int
    inputs: dict
    cut: bool
    dispatch_tick: int | None = None
    elapsed_ms: float | None = None
    source: int | None = None


def projection_error(previous, current, width, offset, x, y):
    """Absolute RGB error sampling the previous scene at a subpixel position."""
    ix, iy = int(x), int(y)
    fx, fy = x - ix, y - iy
    top = 4 * (iy * width + ix)
    bottom = top + 4 * width
    total = 0.0
    for channel in range(3):
        a, b = top + channel, bottom + channel
        upper = previous[a] * (1 - fx) + previous[a + 4] * fx
        lower = previous[b] * (1 - fx) + previous[b + 4] * fx
        total += abs(current[offset + channel] - (upper * (1 - fy) + lower * fy))
    return total


def motion_samples(motion, extent, region):
    if region is None:
        yield from enumerate(iter_unpack("<4e", motion))
        return
    width, height = extent
    x, y, w, h = region
    if min(x, y) < 0 or min(w, h) < 1 or x + w > width or y + h > height:
        raise ValueError(f"Invalid motion region {region} for {extent}")
    # Restrict current samples only. Their previous positions can lie outside the box.
    for row in range(y, y + h):
        start = row * width + x
        yield from enumerate(iter_unpack("<4e", motion[start * 8:(start + w) * 8]), start)


def measure_motion(previous, current, motion, extent, jitter_delta, region=None):
    """Compare vectors with zero and reversed motion on an identical in-bounds mask."""
    width, height = extent
    valid = moving = 0
    errors = [0.0, 0.0, 0.0]
    for pixel, (vx, vy, flag, _) in motion_samples(motion, extent, region):
        if not (isfinite(vx) and isfinite(vy) and flag in (0, 1)):
            raise ValueError(f"Invalid motion sample at pixel {pixel}")
        if not flag:
            continue
        if previous is None:
            raise ValueError(f"History vector on a reset frame at pixel {pixel}")
        valid += 1
        if vx * vx + vy * vy < 0.25 ** 2:
            continue
        y, x = divmod(pixel, width)
        x += jitter_delta[0]
        y += jitter_delta[1]
        # Keep a two-vector margin for comparisons with the doubled-motion diagnostic.
        if not (2 * abs(vx) <= x < width - 1 - 2 * abs(vx) and
                2 * abs(vy) <= y < height - 1 - 2 * abs(vy)):
            continue
        moving += 1
        for i, scale in enumerate((0, 1, -1)):
            errors[i] += projection_error(previous, current, width, pixel * 4, x + scale * vx, y + scale * vy)
    means = tuple(error / (3 * moving) for error in errors) if moving else ()
    return valid, moving, means


def motion_report(folder, frames, regions=()):
    for index, *_ in regions:
        if not 0 <= index < len(frames) or frames[index].reset:
            raise ValueError(f"Motion region needs a non-reset frame, got {index}")
    # The inputs have already matched across runs, so sample the reference only.
    previous = None
    for index, frame in enumerate(frames):
        pixels = frame.extent[0] * frame.extent[1]
        current = surface(folder, index, "before.rgba", pixels)
        motion = surface(folder, index, "before.motion16", pixels)
        depth = surface(folder, index, "before.depth", pixels)
        if any(not 0 <= z <= 1 for z, in iter_unpack("<f", depth)):
            raise ValueError(f"Invalid scene depth at frame {index}")
        if frame.reset:
            previous = None
            delta = (0, 0)
        else:
            if not index or frame.extent != frames[index - 1].extent or frame.stage != frames[index - 1].stage:
                raise ValueError(f"No compatible history for frame {index}")
            delta = tuple(a - b for a, b in zip(frames[index - 1].jitter, frame.jitter))
        valid, moving, means = measure_motion(previous, current, motion, frame.extent, delta)
        detail = "no eligible moving samples"
        if means:
            detail = f"RGB error stationary {means[0]:.4f}, projected {means[1]:.4f}, reversed {means[2]:.4f}"
        print(f"Tick {frame.tick} reset={frame.reset} valid={valid} moving={moving}  {detail}")
        for target, *box in regions:
            if target != index:
                continue
            count, eligible, errors = measure_motion(previous, current, motion, frame.extent, delta, box)
            if not eligible:
                raise ValueError(f"No eligible moving samples at frame {index} in {box}")
            stationary, projected, reversed_error = errors
            print(f"Frame {index} region={box} valid={count} moving={eligible} "
                  f"RGB error stationary {stationary:.4f}, projected {projected:.4f}, reversed {reversed_error:.4f}")
            if projected >= min(stationary, reversed_error):
                raise ValueError(f"Motion did not improve alignment at frame {index} in {box}")
        previous = current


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


def check_native_stage(path, stage, scene, guard, cuts, presents, matched):
    """Require successful presents without temporal admission in each observed visit."""
    counts = Counter(int(row[0]) for row in scene.values())
    visits = []
    active = False
    for source, (tick, name, _, _) in sorted(scene.items()):
        if name != stage:
            active = False
            continue
        if source in guard:
            raise ValueError(f"{path}: temporal processing in native stage {stage} at source {source}")
        if not active:
            visits.append({})
            active = True
        visits[-1][int(tick)] = source
    if not visits:
        raise ValueError(f"{path}: missing native stage {stage}")
    by_tick = {}
    for identifier, sample in presents.items():
        by_tick.setdefault(sample.tick, []).append(identifier)
    for number, visit in enumerate(visits, 1):
        ticks = visit.keys() & by_tick.keys()
        if not ticks or any(counts[t] != 1 or len(by_tick[t]) != 1 for t in ticks):
            raise ValueError(f"{path}: missing or ambiguous native presents in {stage} visit {number}")
        matched.extend(by_tick[t][0] for t in ticks)
        print(f"{path.name}  native_stage={stage} visit={number} presented_ticks={len(ticks)} "
              f"presented_cuts={sum(visit[t] in cuts for t in ticks)}")


def tile_means(image, stride, x0, y0, x1, y1):
    count = (x1 - x0) * (y1 - y0)
    return tuple(sum(sum(image[(row * stride + x0) * 4 + c:(row * stride + x1) * 4:4])
                     for row in range(y0, y1)) / count for c in range(3))


def check_scene_means(folder, index, scene, extent, output, limit, grid):
    """Measure corresponding RGB regions before HUD composition at the provider's scale."""
    if not isfinite(limit) or not 0 <= limit <= 255:
        raise ValueError("Expected a finite mean shift limit between 0 and 255")
    width, height = extent
    out_w, out_h = output
    if not 1 <= grid <= min(width, height):
        raise ValueError(f"Invalid mean grid {grid} for {extent}")
    if grid > 1 and (out_w % width or out_h % height or out_w // width != out_h // height):
        raise ValueError(f"Expected uniform integer scale for tile comparison: {extent} to {output}")
    pre = surface(folder, index, "gpu-pre.rgba", out_w * out_h)
    # Use the same source pixel edges in both images, including partial final tiles.
    peak = -1
    for row in range(grid):
        for col in range(grid):
            x0, x1 = col * width // grid, (col + 1) * width // grid
            y0, y1 = row * height // grid, (row + 1) * height // grid
            before = tile_means(scene, width, x0, y0, x1, y1)
            after = tile_means(pre, out_w, x0 * out_w // width, y0 * out_h // height,
                               x1 * out_w // width, y1 * out_h // height)
            shifts = [a - b for a, b in zip(after, before)]
            if max(map(abs, shifts)) > peak:
                peak = max(map(abs, shifts))
                region = f" tile=({col},{row}) grid={grid}" if grid > 1 else ""
                report = f"{folder.name} frame={index}{region} pre-HUD mean RGB shift=" + ",".join(
                    f"{x:+.5f}" for x in shifts)
    if peak > limit:
        raise ValueError(f"{report} exceeds {limit}")
    print(report)


def centered_halton(index, base):
    offset = -0.5
    weight = 1.0
    while index:
        index, digit = divmod(index, base)
        weight /= base
        offset += digit * weight
    return offset


def check_jitter_sequence(path, text, frames, selected):
    """Check SDK queries against the following dispatch at that mode's render scale."""
    pending = None
    checked = centered = 0
    periods = set()
    events = re.finditer(
        r"\[fsr audit\] jitter phase=(\d+)/(\d+) pixels=\(([^)]+)\)"
        r"|\[(?:fsr audit|DLSS probe)\] dispatch=(\d+) reset=", text)
    for event in events:
        if event[4] is None:
            pending = int(event[1]), int(event[2]), tuple(map(float, event[3].split(",")))
            continue
        index = int(event[4])
        if index != checked + centered or index >= len(frames):
            raise ValueError(f"{path}: unexpected jitter dispatch order at frame {index}")
        frame = frames[index]
        if pending is None and frame.reset and frame.jitter == (0, 0):
            centered += 1
            continue
        if pending is None:
            raise ValueError(f"{path}: missing jitter query for frame {index}")
        phase, count, pixels = pending
        pending = None
        scale, remainder = divmod(int(selected[index][1]), frame.extent[0])
        if remainder or scale not in (1, 2) or count != 8 * scale * scale or phase != index % count:
            raise ValueError(f"{path}: wrong jitter phase {phase}/{count} at frame {index}")
        # The SDK and dispatch both log six significant digits.
        expected = (centered_halton(phase + 1, 2), centered_halton(phase + 1, 3))
        if pixels != frame.jitter or any(abs(a - b) > 1e-6 for a, b in zip(expected, pixels)):
            raise ValueError(f"{path}: jitter offset mismatch at frame {index}")
        periods.add(count)
        checked += 1
    if not checked or checked + centered != len(frames):
        raise ValueError(f"{path}: incomplete jitter evidence")
    print(f"{path.name}  jitter_queries={checked} centered_resets={centered} periods={sorted(periods)}")


def check_guest_intervals(path, text, frames):
    """Validate the provider's milliseconds against the original 486 MHz GameCube clock."""
    provider = r"\[(?:fsr audit|DLSS probe)\] dispatch=(\d+) [^\r\n]*?"
    if not re.search(provider + r" (?:dispatch_tick|elapsed_ms)=", text):
        return frames  # Earlier diagnostic builds did not record these fields.
    rows = indexed(provider + r" dispatch_tick=(\d+) elapsed_ms=(\S+)", text)
    if rows.keys() != set(range(len(frames))):
        raise ValueError(f"{path}: incomplete provider frame intervals")
    intervals = []
    annotated = []
    for index, frame in enumerate(frames):
        tick, elapsed = int(rows[index][0]), float(rows[index][1])
        # Provider evaluation happens before the HUD and the final display copy.
        if tick > frame.tick or (index and tick <= frames[index - 1].tick):
            raise ValueError(f"{path}: dispatch outside the source frame at index {index}")
        expected = 1000 / 60 if frame.reset else (tick - int(rows[index - 1][0])) / 486000
        if elapsed <= 0 or not isclose(elapsed, expected, rel_tol=2e-7, abs_tol=1e-6):
            raise ValueError(f"{path}: frame {index} expected {expected:.9g} ms, found {elapsed:.9g} ms")
        if not frame.reset:
            intervals.append(elapsed)
        annotated.append(replace(frame, dispatch_tick=tick, elapsed_ms=elapsed))
    if intervals:
        print(f"{path.name}  guest_intervals={len(intervals)} range_ms={min(intervals):.6f}..{max(intervals):.6f}")
    return annotated


def read_capture(folder, *, live=False, native_stage=None, max_mean_shift=None, check_jitter=False, mean_grid=1):
    path = folder if live else folder / "runtime.log"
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
        missing = sorted(dispatch.keys() - selected.keys())
        extra = sorted(selected.keys() - dispatch.keys())
        raise ValueError(f"{folder}: expected consecutive composed frames for every dispatch starting at zero, "
                         f"unselected dispatches={missing[:5]}, selections without dispatches={extra[:5]}")
    sources = {int(index): (source, stage) for source, (stage, index) in guard.items()}
    if len(sources) != len(guard) or sources.keys() != selected.keys():
        raise ValueError(f"{folder}: expected one admitted source per composite")

    cuts = {int(source) for source in re.findall(
        r"\[temporal guard\] source=(\d+)(?: generation=\d+)? stage=\S+ reason=camera-cut", text)}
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
        if reset == "0" and (not index or source != sources[index - 1][0] + 1):
            raise ValueError(f"{folder}: nonconsecutive scene history at frame {index}")
        if reset == "0" and (source in cuts or stage != frames[-1].stage):
            raise ValueError(f"{folder}: missing history reset at camera cut or room change on frame {index}")
        jitter = tuple(map(float, jitter.split(",")))
        if len(jitter) != 2 or not all(map(isfinite, jitter)):
            raise ValueError(f"{folder}: invalid jitter for frame {index}")
        draws, hud_extent = hud[index]
        if extent != f"{out_w}x{out_h}" or hud_extent != extent or not int(draws):
            raise ValueError(f"{folder}: inconsistent HUD or output extent at frame {index}")
        if min(width, height, int(out_w), int(out_h)) <= 0:
            raise ValueError(f"{folder}: empty surface at frame {index}")
        inputs = {}
        if not live:
            pixels = int(out_w) * int(out_h)
            post = surface(folder, index, "gpu-post.rgba", pixels)
            output = surface(folder, index, "source-fsr-xfb.rgba", pixels)
            if any(post[c::4] != output[c::4] for c in range(3)):
                raise ValueError(f"{folder}: post-HUD RGB differs from composed XFB at frame {index}")
            if max_mean_shift is not None:
                scene_color = surface(folder, index, "before.rgba", width * height)
                check_scene_means(folder, index, scene_color, (width, height), (int(out_w), int(out_h)),
                                  max_mean_shift, mean_grid)
            inputs = {suffix: sha256(surface(folder, index, suffix, width * height)).digest()
                      for suffix in ("before.rgba", "before.depth", "before.motion16", "source-native-xfb.rgba")}
        frames.append(Frame(stage, tick, xfb, (width, height), int(reset), jitter, int(draws), inputs, source in cuts,
                            source=source))
    frames = check_guest_intervals(path, text, frames)
    if check_jitter:
        check_jitter_sequence(path, text, frames, selected)
    if native_stage:
        check_native_stage(path, native_stage, scene, guard, cuts, presents, matched)
    require_continuous_playback(path, presents, matched)
    if any(a.tick >= b.tick for a, b in zip(frames, frames[1:])):
        raise ValueError(f"{folder}: expected increasing guest ticks")
    return frames


def shared_cut_windows(common, runs, before, after):
    """Count cuts with uninterrupted source frames on both sides in every replay."""
    # Source IDs are local to each trace. A native fallback or an unmatched
    # composite can break continuity even when the remaining guest ticks match.
    left = 0
    pending = None
    count = 0
    for index, tick in enumerate(common):
        frame = runs[0][tick]
        if index:
            previous = common[index - 1]
            if (frame.stage != runs[0][previous].stage or
                    any(run[previous].source is None or run[tick].source != run[previous].source + 1
                        for run in runs)):
                left = index
                pending = None
        if frame.reset:
            pending = index if frame.cut and index - left >= before else None
            left = index
        elif pending is not None and index - pending == after:
            count += 1
            pending = None
    return count


def compare_live(paths, min_shared_cuts=0, native_stage=None, check_jitter=False, min_shared_run=0,
                 match_intervals=False, cut_window=None, centered_resets=False):
    """Check presentation metadata only. Live previews do not export input surfaces."""
    runs = []
    for path in paths:
        frames = read_capture(path, live=True, native_stage=native_stage, check_jitter=check_jitter)
        if centered_resets:
            for index, frame in enumerate(frames):
                if frame.reset and frame.jitter != (0, 0):
                    raise ValueError(f"{path}: reset frame {index} at tick {frame.tick} used jitter {frame.jitter}")
        if match_intervals and not any(f.elapsed_ms is not None and not f.reset for f in frames):
            raise ValueError(f"{path}: missing nonreset provider intervals")
        runs.append({frame.tick: frame for frame in frames})
        print(f"{path.name}  composites={len(frames)} resets={sum(f.reset for f in frames)} "
              f"composed_cuts={sum(f.cut for f in frames)}")
    if len(runs) == 1:
        return
    common = sorted(set.intersection(*(set(run) for run in runs)))
    if not common:
        raise ValueError("No shared guest ticks with presented composites")
    fields = ("stage", "xfb", "extent", "draws", "reset", "cut")
    if match_intervals:
        fields += ("dispatch_tick", "elapsed_ms")
    for tick in common:
        reference = runs[0][tick]
        for path, run in zip(paths[1:], runs[1:]):
            for field in fields:
                if getattr(reference, field) != getattr(run[tick], field):
                    raise ValueError(f"{path}: {field} differs at tick {tick}")
    # A total intersection can include isolated matches separated by different frames.
    positions = [{tick: i for i, tick in enumerate(run)} for run in runs]
    start = best_start = best_end = 0
    for i, tick in enumerate(common):
        if i and any(pos[tick] != pos[common[i - 1]] + 1 for pos in positions):
            start = i
        if i - start > best_end - best_start:
            best_start, best_end = start, i
    longest = best_end - best_start + 1
    print(f"Longest shared sequence: {longest} consecutive composites, "
          f"ticks {common[best_start]} to {common[best_end]}")
    if longest < min_shared_run:
        raise ValueError(f"Expected {min_shared_run} consecutive shared composites, found {longest}")
    if match_intervals:
        matched = sum(not runs[0][tick].reset for tick in common)
        if not matched:
            raise ValueError("No shared nonreset provider intervals")
        print(f"{matched} shared nonreset provider intervals and dispatch ticks matched")
    shared_cuts = sum(runs[0][t].cut for t in common)
    if cut_window:
        before, after = cut_window
        windows = shared_cut_windows(common, runs, before, after)
        required = max(1, min_shared_cuts)
        if windows < required:
            raise ValueError(f"Shared camera cut windows (frames before={before}, after={after}): "
                             f"expected at least {required}, found {windows}")
        print(f"Shared camera cut windows: {windows} (frames before={before}, after={after})")
    if shared_cuts < min_shared_cuts:
        raise ValueError(f"Expected at least {min_shared_cuts} shared composed camera cuts, found {shared_cuts}")
    print(f"{len(common)} shared presented ticks matched by stage, XFB, scene size, HUD draws, cuts and resets "
          f"(shared_cuts={shared_cuts})")


def compare(folders, max_mean_shift=None, check_jitter=False, mean_grid=1):
    def read(folder):
        return read_capture(folder, max_mean_shift=max_mean_shift, check_jitter=check_jitter, mean_grid=mean_grid)

    baseline = read(folders[0])
    for folder in folders[1:]:
        frames = read(folder)
        if len(frames) != len(baseline):
            raise ValueError(f"{folder}: expected {len(baseline)} frames, found {len(frames)}")
        for index, (a, b) in enumerate(zip(baseline, frames)):
            for field in ("tick", "xfb", "stage", "extent", "reset", "jitter", "draws", "cut"):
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
    parser.add_argument("trial", nargs="*", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--live", action="store_true", help="compare presentation metadata from Windows Play log files")
    mode.add_argument("--motion", action="store_true", help="check depth and measure matched motion reprojection")
    parser.add_argument("--motion-region", nargs=5, type=int, action="append", default=[],
                        metavar=("FRAME", "X", "Y", "WIDTH", "HEIGHT"),
                        help="require better projected alignment in a moving input region (repeatable with --motion)")
    parser.add_argument("--centered-resets", action="store_true",
                        help="require zero jitter on every live reset, including after native fallback")
    parser.add_argument("--match-intervals", action="store_true",
                        help="require equal provider dispatch ticks and intervals at shared live frames")
    parser.add_argument("--min-shared-run", type=int,
                        help="require this many matching consecutive composites in every live run")
    parser.add_argument("--cut-window", nargs=2, type=int, metavar=("BEFORE", "AFTER"),
                        help="require uninterrupted shared frames on each side of a live camera cut")
    parser.add_argument("--min-shared-cuts", type=int, help="require this many shared composed cuts with --live")
    parser.add_argument("--native-stage", help="require a presented stage without temporal admission in each live log")
    parser.add_argument("--mean-grid", type=int, help="apply --max-mean-shift to each cell in an N by N grid")
    parser.add_argument("--max-mean-shift", type=float,
                        help="limit the absolute change in each scene channel mean before HUD (8-bit levels)")
    parser.add_argument("--check-jitter", action="store_true",
                        help="match SDK jitter phases and offsets to temporal dispatches at 1x or 2x")
    args = parser.parse_args()
    if args.mean_grid is not None and (args.max_mean_shift is None or args.mean_grid < 1):
        parser.error("--mean-grid requires a positive count and --max-mean-shift")
    if args.motion_region and not args.motion:
        parser.error("--motion-region requires --motion")
    if not (args.trial or args.motion or args.check_jitter or args.centered_resets) and (
            args.live or args.max_mean_shift is None):
        parser.error("provide a trial capture or check one run with --motion, --check-jitter, --centered-resets or --max-mean-shift")
    if args.live and args.max_mean_shift is not None:
        parser.error("--max-mean-shift requires exported surfaces")
    if args.native_stage is not None and (not args.live or not args.native_stage.strip()):
        parser.error("--native-stage requires --live and a stage name")
    if args.centered_resets and not args.live:
        parser.error("--centered-resets requires --live")
    if args.match_intervals and (not args.live or not args.trial):
        parser.error("--match-intervals requires --live and a trial")
    if args.min_shared_run is not None and (not args.live or not args.trial or args.min_shared_run < 1):
        parser.error("--min-shared-run requires --live, a trial and a positive count")
    if args.cut_window and (not args.live or not args.trial or min(args.cut_window) < 1):
        parser.error("--cut-window requires --live, a trial and two positive frame counts")
    if args.min_shared_cuts is not None and (not args.live or not args.trial or args.min_shared_cuts < 1):
        parser.error("--min-shared-cuts requires --live, a trial and a positive count")
    try:
        if args.live:
            compare_live([args.reference, *args.trial], args.min_shared_cuts or 0, args.native_stage, args.check_jitter,
                         args.min_shared_run or 0, args.match_intervals, args.cut_window, args.centered_resets)
            return
        frames = compare([args.reference, *args.trial], args.max_mean_shift, args.check_jitter, args.mean_grid or 1)
        if args.motion:
            motion_report(args.reference, frames, args.motion_region)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    if not args.trial:
        print(f"{len(frames)} composites checked against their scene inputs and post-HUD RGB")
        return
    print(f"{len(frames)} matched composites across {1 + len(args.trial)} captures, "
          f"guest ticks {frames[0].tick} to {frames[-1].tick}")
    print("Scene color, depth, motion and original XFB matched. Each composed XFB matched its post-HUD RGB.")


if __name__ == "__main__":
    main()
