"""Compare paired pose workers or measure same-lane texture overlap across two launches."""

import argparse
import json
from pathlib import Path
import re


PACKET = re.compile(r"\[pose packet proof\] original=(\d+) segment=(\d+) packet=(\d+) "
                    r"bytes=(\d+) digest=([0-9a-f]{16})\b")
IMAGE = re.compile(r"\[pose gpu startup audit\] lane=(\d+) sequence=(\d+) digest=([0-9a-f]{16})$")
PUBLISHED = re.compile(r"\[gx display bus\] lane=(\d+) seq=(\d+)\b")
COMPLETE = re.compile(r"\[pose producer completed\] consumed=(\d+)$")


def read_worker(lines, lane):
    packets, images = [], {}
    published = []
    consumed = None
    for line in lines:
        if line.startswith("[pose packet proof]"):
            match = PACKET.match(line)
            if not match or consumed is not None:
                raise ValueError("invalid packet record")
            original, segment, packet, size = map(int, match.groups()[:4])
            if packets:
                previous, prior_segment, prior_packet = packets[-1][:3]
                if original <= previous or segment < prior_segment:
                    raise ValueError("reordered packets")
                if segment == prior_segment and (packet != prior_packet + 1 or original != previous + 1):
                    raise ValueError("missing packet")
            if (not packets or segment != packets[-1][1]) and packet != 1:
                raise ValueError("missing first packet after bootstrap")
            packets.append((original, segment, packet, size, match[5]))
        elif line.startswith("[pose gpu startup audit]"):
            match = IMAGE.match(line)
            if not match or int(match[1]) != lane or not int(match[3], 16) or consumed is not None:
                raise ValueError("invalid GPU image record")
            original = int(match[2])
            if original in images:
                raise ValueError("duplicate GPU image")
            images[original] = match[3]
        elif line.startswith("[gx display bus]"):
            match = PUBLISHED.match(line)
            if not match or int(match[1]) != lane or consumed is not None:
                raise ValueError("invalid publication record")
            published.append(int(match[2]))
        elif line.startswith("[pose producer completed]"):
            match = COMPLETE.match(line)
            if not match or consumed is not None:
                raise ValueError("invalid completion record")
            consumed = int(match[1])
    if not packets or consumed != packets[-1][2] + 1:
        raise ValueError("incomplete pose replay")
    if published != sorted(images):
        raise ValueError("GPU audits must cover every published image in order")
    return packets, images


def compare(first, second):
    packets, left = read_worker(first, 1)
    other, right = read_worker(second, 2)
    if packets != other:
        raise ValueError("worker input packets differ")
    if left.keys() != right.keys():
        raise ValueError("unpaired GPU images")
    # Packet zero is an expanded bootstrap without a packet proof.
    paired = {i for i, _, _, _, _ in packets}
    bootstrap = {i - 1 for i, _, packet, _, _ in packets if packet == 1}
    if left.keys() - paired - bootstrap:
        raise ValueError("image outside replay")
    if not paired.intersection(left):
        raise ValueError("no images with packet proofs")
    differences = sorted(i for i in left if left[i] != right[i])
    if differences:
        raise ValueError(f"{len(differences)} of {len(left)} GPU images differ, "
                         f"first at original {differences[0]}")
    return len(packets), len(left), len(left.keys() - paired)


SOURCE = re.compile(r"\[gx display bus\] lane=0 seq=(\d+) host_us=\d+ guest_ticks=(\d+)\b")
PLAN = re.compile(r"\[refresh plan\] original=(\d+) slot=\d+ exclude=(\d+)\b")
MIDPOINT = 1 << 4  # PoseFramePlan::Midpoint


def source_ticks(lines, plans=None):
    ticks = {}
    for line in lines:
        if plans is not None and (match := PLAN.match(line)):
            sequence, flags = map(int, match.groups())
            if sequence in plans or flags > 255:
                raise ValueError("invalid or duplicate refresh plan")
            plans[sequence] = flags
        if match := SOURCE.match(line):
            sequence, tick = map(int, match.groups())
            if sequence in ticks:
                raise ValueError("duplicate source sequence")
            ticks[sequence] = tick
    return ticks


def timed_images(lines, lane, ticks, plans=None):
    packets, images = read_worker(lines, lane)
    segments = {i: segment for i, segment, *_ in packets}
    bootstraps = set()
    for i, segment, packet, *_ in packets:
        if packet == 1:
            if i - 1 in segments:
                raise ValueError("ambiguous bootstrap sequence")
            segments[i - 1] = segment
            bootstraps.add(i - 1)
    result = {}
    seen = set()
    for i, digest in images.items():
        if i not in segments or i not in ticks:
            raise ValueError("missing segment or source tick for GPU image")
        # Packet zero publishes the initial framebuffer before normal pose
        # processing starts. Its tick can coincide with a pose in another run.
        phase = "bootstrap" if i in bootstraps else "regular"
        # Lane two switches from its regular fraction to half a frame when
        # there is room for just one pose. These are different render inputs.
        if lane == 2 and plans is not None:
            if i not in plans:
                raise ValueError("missing refresh plan for second-lane image")
            if i not in bootstraps and plans[i] & MIDPOINT:
                phase = "midpoint"
        key = segments[i], ticks[i], phase
        if key[:2] in seen:
            raise ValueError("ambiguous GPU image at source tick")
        seen.add(key[:2])
        result[key] = digest
    return result


def replay_images(directory):
    logs = list((directory / "fresh-profile/logs").glob("session-*.log"))
    if len(logs) != 1:
        raise ValueError("expected one source session per replay")
    with logs[0].open(encoding="utf-8", errors="replace") as stream:
        plans = {}
        ticks = source_ticks(stream, plans)
    result = {}
    for lane in (1, 2):
        with (directory / f"worker-{lane}.log").open(encoding="utf-8", errors="replace") as stream:
            result[lane] = timed_images(stream, lane, ticks, plans)
    return result


def texture_overlap(left, right):
    # Separate launches can publish different subsets. Never shift time to improve a match.
    common = left.keys() & right.keys()
    different = sorted(key for key in common if left[key] != right[key])
    left_only = left.keys() - common
    right_only = right.keys() - common
    right_phases = {key[:2]: key[2] for key in right_only}
    role_changes = [key for key in left_only if key[:2] in right_phases]
    return dict(paired=len(common), different=len(different),
                paired_bootstraps=sum(key[-1] == "bootstrap" for key in common),
                bootstrap_changes=sum("bootstrap" in (key[2], right_phases[key[:2]]) for key in role_changes),
                phase_changes=len(role_changes),
                paired_midpoints=sum(key[-1] == "midpoint" for key in common),
                first_difference=different[0] if different else None,
                left_only=len(left_only), right_only=len(right_only),
                distinct_left=len({left[key] for key in common}),
                distinct_right=len({right[key] for key in common}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--overlap", type=Path, help="Report same-lane texture overlap with another replay")
    args = parser.parse_args()
    try:
        if args.overlap:
            if args.directory.samefile(args.overlap):
                raise ValueError("choose two distinct replay directories")
            left, right = replay_images(args.directory), replay_images(args.overlap)
            report = {lane: texture_overlap(left[lane], right[lane]) for lane in left}
            print(json.dumps(report, sort_keys=True))
            return int(any(row["distinct_left"] < 2 or row["different"] or row["left_only"] or row["right_only"]
                           for row in report.values()))
        with (args.directory / "worker-1.log").open(encoding="utf-8", errors="replace") as first, \
             (args.directory / "worker-2.log").open(encoding="utf-8", errors="replace") as second:
            packets, images, bootstrap = compare(first, second)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"matched_packets={packets} matched_images={images} bootstrap_images={bootstrap}")


if __name__ == "__main__":
    raise SystemExit(main())
