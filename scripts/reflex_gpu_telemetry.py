"""Record GPU clocks and power and align them with windowed Reflex traces."""

import argparse
import csv
from dataclasses import dataclass
import math
import os
from pathlib import Path
import subprocess
import time

from check_reflex_trace import describe, unique_present_ticks, validate

QUERY_FIELDS = ("uuid", "clocks.gr", "clocks.mem", "power.draw", "utilization.gpu")
METRICS = ("graphics_mhz", "memory_mhz", "power_watts", "utilization_percent")
CSV_FIELDS = ("query_start_us", "query_end_us", "uuid", *METRICS)


@dataclass(frozen=True)
class GpuSample:
    start: int
    end: int
    uuid: str
    values: tuple[float | None, ...]


def reading(value):
    value = value.strip()
    if value.strip("[]").casefold() in {"", "n/a", "not supported"}:
        return None
    number = float(value)
    if not math.isfinite(number) or number < 0:
        raise ValueError(f"Invalid GPU reading {value!r}")
    return number


def query_gpu(gpu):
    command = ["nvidia-smi", "--query-gpu=" + ",".join(QUERY_FIELDS), "--format=csv,noheader,nounits"]
    if gpu is not None:
        command += ["--id", gpu]
    # On Windows, perf_counter shares the probe's QPC clock, including on Python 3.11.
    start = time.perf_counter_ns() // 1000
    result = subprocess.run(command, capture_output=True, text=True, timeout=6, check=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    end = time.perf_counter_ns() // 1000
    rows = list(csv.reader(line for line in result.stdout.splitlines() if line.strip()))
    if len(rows) != 1 or len(rows[0]) != len(QUERY_FIELDS):
        raise ValueError("Expected readings for one NVIDIA adapter. Select it with --gpu.")
    uuid, *values = rows[0]
    if not uuid.strip().startswith("GPU-"):
        raise ValueError("NVIDIA did not return a GPU UUID")
    return GpuSample(start, end, uuid.strip(), tuple(map(reading, values)))


def record(path, gpu, samples, interval):
    if os.name != "nt":
        raise ValueError("Recording uses the Windows performance counter")
    if samples < 1 or not math.isfinite(interval) or interval <= 0:
        raise ValueError("Use a positive sample count and interval")
    with path.open("x", encoding="ascii", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(CSV_FIELDS)
        for index in range(samples):
            deadline = time.perf_counter() + interval
            sample = query_gpu(gpu)
            writer.writerow((sample.start, sample.end, sample.uuid, *sample.values))
            output.flush()
            if index + 1 < samples:
                time.sleep(max(0, deadline - time.perf_counter()))
    print(f"Recorded {samples} device-wide GPU samples in {path}")


def read_samples(path):
    with path.open(encoding="ascii", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError(f"Unexpected GPU telemetry columns in {path}")
        rows = []
        previous_end = -1
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Incomplete GPU telemetry at line {reader.line_num} in {path}")
            start, end = int(row["query_start_us"]), int(row["query_end_us"])
            uuid = row["uuid"]
            if not (0 <= start <= end) or start < previous_end or not uuid.startswith("GPU-"):
                raise ValueError(f"Invalid GPU telemetry at line {reader.line_num} in {path}")
            rows.append(GpuSample(start, end, uuid, tuple(reading(row[key]) for key in METRICS)))
            previous_end = end
    if len({sample.uuid for sample in rows}) != 1:
        raise ValueError(f"Expected one captured NVIDIA adapter in {path}")
    return rows


def align(runs, first, last):
    if not 0 <= first < last:
        raise ValueError("The guest tick range must be increasing")
    captured = []
    for trace, telemetry in runs:
        trace = Path(trace)
        with trace.open(encoding="utf-8", errors="replace") as stream:
            if not any(line.startswith("[reflex probe] Vulkan low latency revision=") for line in stream):
                raise ValueError(f"Expected a trace from the NVIDIA Vulkan probe in {trace}")
        samples = {}
        validate(trace, windowed=True, require_driver=False, present_samples=samples)
        eligible = unique_present_ticks(samples, first, last)
        captured.append((eligible, samples.values(), read_samples(Path(telemetry))))
    if len({recording[0].uuid for _, _, recording in captured}) != 1:
        raise ValueError("Use the same NVIDIA adapter for all runs")
    common = set.intersection(*(set(trace) for trace, _, _ in captured))
    if len(common) < 2:
        raise ValueError("The traces need at least two shared unique successful present ticks")

    # Use the identical guest endpoints in each run and include only complete queries.
    first, last = min(common), max(common)
    aligned = []
    for trace, presents, recording in captured:
        begin, end = trace[first].present_begin_us, trace[last].present_end_us
        if begin >= end:
            raise ValueError("The matched endpoints do not form a forward playback interval")
        window = [sample.tick for sample in presents if begin <= sample.present_begin_us < end]
        if any(after < before for before, after in zip(window, window[1:])):
            raise ValueError("The matched playback interval crosses a guest clock reset")
        inside = [sample for sample in recording if begin <= sample.start <= sample.end <= end]
        if not inside:
            raise ValueError("One run has no complete GPU queries inside the matched playback interval")
        aligned.append(inside)
    return first, last, len(common), aligned


def compare(runs, first, last):
    first, last, ticks, aligned = align(runs, first, last)
    print(f"Device-wide telemetry for {ticks:,} matched presents from guest tick {first:,} to {last:,}")
    for index, ((trace, _), samples) in enumerate(zip(runs, aligned), 1):
        print(f"Run {index}: {trace} ({len(samples):,} complete GPU queries)")
        for key, column in zip(METRICS, zip(*(sample.values for sample in samples))):
            values = [value for value in column if value is not None]
            stats = describe(values) if values else "unavailable"
            print(f"  {key} ({len(values)} of {len(samples)} samples) {stats}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("record", help="poll the selected NVIDIA adapter on Windows")
    capture.add_argument("output", type=Path)
    capture.add_argument("--gpu", help="NVIDIA adapter index or UUID")
    capture.add_argument("--samples", type=int, default=60)
    capture.add_argument("--interval", type=float, default=1, help="seconds between queries")
    summary = commands.add_parser("compare", help="summarize device telemetry for matched Reflex runs")
    summary.add_argument("--run", nargs=2, action="append", required=True, metavar=("REFLEX_LOG", "GPU_CSV"))
    summary.add_argument("--guest-ticks", nargs=2, type=int, required=True, metavar=("FIRST", "LAST"))
    args = parser.parse_args()
    try:
        if args.command == "record":
            record(args.output, args.gpu, args.samples, args.interval)
        else:
            if len(args.run) < 2:
                parser.error("Use --run at least twice to compare runs")
            compare(args.run, *args.guest_ticks)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"NVIDIA GPU query failed: {error.stderr.strip()}\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
