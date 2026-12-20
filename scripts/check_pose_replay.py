"""Compare two private pose workers configured for the same replay fraction and budget."""

import argparse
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        with (args.directory / "worker-1.log").open(encoding="utf-8", errors="replace") as first, \
             (args.directory / "worker-2.log").open(encoding="utf-8", errors="replace") as second:
            packets, images, bootstrap = compare(first, second)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"matched_packets={packets} matched_images={images} bootstrap_images={bootstrap}")


if __name__ == "__main__":
    main()
