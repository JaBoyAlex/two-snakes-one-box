"""Check process-loopback continuity through high-refresh worker restarts."""

import argparse
import csv
import json
from pathlib import Path
import re


def audio_span(rows, rate):
    """Use 100 ns QPC timestamps. Silent packets still advance the device clock."""
    start = end = None
    count = peak = max_error = 0
    for row in rows:
        stamp, frames, flags = (int(row[k]) for k in ("qpc_100ns", "frames", "flags"))
        if stamp <= 0 or frames <= 0 or rate <= 0 or flags & ~2:
            raise ValueError("invalid audio packet, discontinuity or unreliable timestamp")
        if start is None:
            start = stamp
        else:
            error = abs(stamp - end)
            if stamp <= previous or error > 20_000:
                raise ValueError("audio packet timing error over 2 ms or clock reversal")
            max_error = max(max_error, error)
        if not flags & 2:
            peak = max(peak, int(row["peak"]))
        end = stamp + round(frames * 10_000_000 / rate)
        previous = stamp
        count += 1
    if count < 2 or peak <= 1:
        raise ValueError("insufficient loopback data or no signal above the noise floor")
    return start, end, count, max_error


def check(session, workers, audio, rate=48_000):
    start, end, count, error = audio_span(audio, rate)
    frames = {}
    stops = []
    for line in session:
        match = re.search(r"lane=0 seq=(\d+) host_us=(\d+) guest_ticks=(\d+)", line)
        if match:
            seq, host, tick = map(int, match.groups())
            if seq in frames:
                raise ValueError("duplicate original sequence")
            frames[seq] = (host, tick)
        stop = re.search(r"capture retired\] game speed pressure at original=(\d+)", line)
        if stop:
            stops.append(int(stop[1]))
    if not stops or len(workers) != 2:
        raise ValueError("expected pressure stops and two worker traces")
    lanes = []
    for lane, worker in enumerate(workers, 1):
        pattern = re.compile(rf"lane={lane} seq=(\d+) host_us=(\d+)")
        lanes.append([(int(m[1]), int(m[2])) for line in worker if (m := pattern.search(line))])

    recoveries = []
    for index, seq in enumerate(stops):
        if seq not in frames:
            raise ValueError("missing retirement timestamp")
        begin = frames[seq][0]
        limit = stops[index + 1] if index + 1 < len(stops) else max(frames) + 1
        resumed = []
        for lane in lanes:
            first = next((host for original, host in lane if seq < original < limit), None)
            if first is None or first <= begin:
                raise ValueError("worker failed to resume before the next stop")
            resumed.append(first)
        if begin * 10 < start or max(resumed) * 10 > end:
            raise ValueError("loopback does not cover the entire recovery")
        recoveries.append({"original": seq, "both_workers_ms": (max(resumed) - begin) / 1000})

    span = [(h, t) for h, t in frames.values() if start <= h * 10 < end]
    if len(span) < 2 or any(h <= ph or t < pt for (ph, pt), (h, t) in zip(span, span[1:])):
        raise ValueError("missing or discontinuous game clock")
    wall = span[-1][0] - span[0][0]
    guest = (span[-1][1] - span[0][1]) / 486
    return {"packets": count, "max_packet_error_us": error / 10,
            "clock_span_seconds": wall / 1_000_000, "speed_percent": round(100 * guest / wall, 3),
            "recoveries": recoveries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--rate", type=int, default=48_000)
    args = parser.parse_args()
    case = args.case
    session, = (case / "fresh-profile/logs").glob("session-*.log")
    with (session.open(errors="replace") as game, (case / "worker-1.log").open(errors="replace") as a,
          (case / "worker-2.log").open(errors="replace") as b,
          (case / "windows-audio.csv").open(newline="") as audio):
        print(json.dumps(check(game, [a, b], csv.DictReader(audio), args.rate), indent=2))


if __name__ == "__main__":
    main()
