"""Record GPU clocks and power and align them with windowed Reflex traces."""

import argparse
import csv
import ctypes
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
import math
import os
from pathlib import Path
import re
import subprocess
import time

from check_reflex_trace import (
    REFLEX_MODES, describe, describe_mode, mode_expectations, require_continuous_playback,
    unique_present_ticks, validate,
)

QUERY_FIELDS = ("uuid", "clocks.gr", "clocks.mem", "power.draw", "utilization.gpu")
METRICS = ("graphics_mhz", "memory_mhz", "power_watts", "utilization_percent")
CSV_FIELDS = ("query_start_us", "query_end_us", "uuid", *METRICS)
RENDER_ADAPTER = "[reflex adapter] uuid="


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


NVML_SUCCESS = 0
NVML_ERROR_NOT_SUPPORTED = 3
NVML_ERROR_NO_PERMISSION = 4
NVML_CLOCK_GRAPHICS = 0
NVML_CLOCK_MEM = 2
LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x00000800
GPU_UUID = re.compile(r"GPU-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)


class NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


def nvml_function(library, name, *args, result=ctypes.c_int):
    function = getattr(library, name)
    function.argtypes = args
    function.restype = result
    return function


class Nvml:
    def __init__(self, library):
        uint_ptr = ctypes.POINTER(ctypes.c_uint)
        device = ctypes.c_void_p
        device_ptr = ctypes.POINTER(device)
        self.init = nvml_function(library, "nvmlInit_v2")
        self.shutdown = nvml_function(library, "nvmlShutdown")
        self.error_string = nvml_function(library, "nvmlErrorString", ctypes.c_int, result=ctypes.c_char_p)
        self.device_count = nvml_function(library, "nvmlDeviceGetCount_v2", uint_ptr)
        self.handle_by_index = nvml_function(library, "nvmlDeviceGetHandleByIndex_v2", ctypes.c_uint, device_ptr)
        self.handle_by_uuid = nvml_function(library, "nvmlDeviceGetHandleByUUID", ctypes.c_char_p, device_ptr)
        self.device_uuid = nvml_function(library, "nvmlDeviceGetUUID", device,
                                         ctypes.POINTER(ctypes.c_char), ctypes.c_uint)
        self.clock = nvml_function(library, "nvmlDeviceGetClockInfo", device, ctypes.c_int, uint_ptr)
        self.power = nvml_function(library, "nvmlDeviceGetPowerUsage", device, uint_ptr)
        self.utilization = nvml_function(library, "nvmlDeviceGetUtilizationRates", device,
                                          ctypes.POINTER(NvmlUtilization))

    def check(self, result, operation):
        if result != NVML_SUCCESS:
            error = self.error_string(result).decode("ascii", errors="replace")
            raise ValueError(f"NVML {operation} failed: {error}")

    def select(self, gpu):
        handle = ctypes.c_void_p()
        if gpu is not None and GPU_UUID.fullmatch(gpu):
            self.check(self.handle_by_uuid(gpu.encode("ascii"), ctypes.byref(handle)), "GPU selection")
        else:
            count = ctypes.c_uint()
            self.check(self.device_count(ctypes.byref(count)), "device count")
            if gpu is None and count.value != 1:
                raise ValueError("Expected readings for one NVIDIA adapter. Select it with --gpu.")
            index = 0 if gpu is None else int(gpu)
            if index >= count.value:
                raise ValueError(f"NVIDIA adapter index {index} was not found")
            self.check(self.handle_by_index(index, ctypes.byref(handle)), "GPU selection")
        uuid = ctypes.create_string_buffer(96)
        self.check(self.device_uuid(handle, uuid, len(uuid)), "GPU UUID")
        value = uuid.value.decode("ascii")
        if not GPU_UUID.fullmatch(value):
            raise ValueError("NVIDIA did not return a GPU UUID")
        return handle, value

    def read(self, metric, function, output, *args):
        result = function(*args, ctypes.byref(output))
        if result in {NVML_ERROR_NOT_SUPPORTED, NVML_ERROR_NO_PERMISSION}:
            return None
        self.check(result, metric)
        return output

    def sample(self, handle, uuid):
        # On Windows, perf_counter shares the Vulkan probe's QPC clock.
        start = time.perf_counter_ns() // 1000
        graphics = self.read("graphics clock", self.clock, ctypes.c_uint(), handle, NVML_CLOCK_GRAPHICS)
        memory = self.read("memory clock", self.clock, ctypes.c_uint(), handle, NVML_CLOCK_MEM)
        power = self.read("power", self.power, ctypes.c_uint(), handle)
        utilization = self.read("utilization", self.utilization, NvmlUtilization(), handle)
        end = time.perf_counter_ns() // 1000
        return GpuSample(start, end, uuid, (
            None if graphics is None else graphics.value,
            None if memory is None else memory.value,
            None if power is None else power.value / 1000,
            None if utilization is None else utilization.gpu,
        ))


def load_nvml():
    try:
        return Nvml(ctypes.CDLL("nvml.dll", winmode=LOAD_LIBRARY_SEARCH_SYSTEM32))
    except (OSError, AttributeError):
        directory = os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles")
        if directory and Path(directory).is_absolute():
            library = Path(directory) / "NVIDIA Corporation/NVSMI/nvml.dll"
            try:
                return Nvml(ctypes.CDLL(str(library)))
            except (OSError, AttributeError):
                pass
    return None


@contextmanager
def gpu_sampler(gpu):
    # Keep the existing CLI path for other nvidia-smi selectors, including PCI addresses.
    direct_selector = gpu is None or GPU_UUID.fullmatch(gpu) or re.fullmatch(r"[0-9]+", gpu)
    nvml = load_nvml() if direct_selector else None
    if nvml is None:
        yield partial(query_gpu, gpu), "nvidia-smi"
        return
    nvml.check(nvml.init(), "initialization")
    try:
        handle, uuid = nvml.select(gpu)
        yield partial(nvml.sample, handle, uuid), "NVML"
    finally:
        nvml.shutdown()


def record(path, gpu, samples, interval):
    if os.name != "nt":
        raise ValueError("Recording uses the Windows performance counter")
    if samples < 1 or not math.isfinite(interval) or interval <= 0:
        raise ValueError("Use a positive sample count and interval")
    with gpu_sampler(gpu) as (sample_gpu, source), path.open("x", encoding="ascii", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(CSV_FIELDS)
        for index in range(samples):
            deadline = time.perf_counter() + interval
            sample = sample_gpu()
            writer.writerow((sample.start, sample.end, sample.uuid, *sample.values))
            output.flush()
            if index + 1 < samples:
                time.sleep(max(0, deadline - time.perf_counter()))
    print(f"Recorded {samples} device-wide GPU samples via {source} in {path}")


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


def check_render_adapter(trace, recorded_uuid, required):
    has_probe = False
    render_uuids = set()
    with trace.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if line.startswith("[reflex probe] Vulkan low latency revision="):
                has_probe = True
            if line.startswith(RENDER_ADAPTER):
                uuid = line[len(RENDER_ADAPTER):].rstrip().lower()
                if not re.fullmatch(r"[0-9a-f]{32}", uuid) or uuid == "0" * 32:
                    raise ValueError(f"Invalid Vulkan render adapter UUID in {trace}")
                render_uuids.add(uuid)
    if not has_probe:
        raise ValueError(f"Expected a trace from the NVIDIA Vulkan probe in {trace}")
    if not render_uuids:
        if required:
            raise ValueError(f"No Vulkan render adapter UUID in {trace}; capture with the updated probe")
        return "render adapter unverified"
    if render_uuids != {recorded_uuid.removeprefix("GPU-").replace("-", "").lower()}:
        raise ValueError(f"Telemetry GPU does not match the Vulkan render adapter in {trace}; check --gpu")
    return "render adapter verified"


def align(runs, first, last, *, expected_modes=None, mode_labels=None,
          require_render_adapter=False, adapter_labels=None, min_metric_samples=0):
    if not 0 <= first < last:
        raise ValueError("The guest tick range must be increasing")
    expected = mode_expectations(len(runs), expected_modes)
    captured = []
    adapters = []
    for trace, telemetry in runs:
        trace = Path(trace)
        recording = read_samples(Path(telemetry))
        adapters.append(check_render_adapter(trace, recording[0].uuid, require_render_adapter))
        samples = {}
        validate(trace, windowed=True, require_driver=False, present_samples=samples)
        eligible = unique_present_ticks(samples, first, last)
        captured.append((eligible, recording))
    if len({recording[0].uuid for _, recording in captured}) != 1:
        raise ValueError("Use the same NVIDIA adapter for all runs")
    common = set.intersection(*(set(trace) for trace, _ in captured))
    if len(common) < 2:
        raise ValueError("The traces need at least two shared unique successful present ticks")

    # Use the identical guest endpoints in each run and include only complete queries.
    first, last = min(common), max(common)
    aligned = []
    modes = []
    for (path, _), (trace, recording), wanted in zip(runs, captured, expected):
        require_continuous_playback(path, trace[first], trace[last])
        begin, end = trace[first].present_begin_us, trace[last].present_end_us
        if begin >= end:
            raise ValueError("The matched endpoints do not form a forward playback interval")
        inside = [sample for sample in recording if begin <= sample.start <= sample.end <= end]
        if not inside:
            raise ValueError("One run has no complete GPU queries inside the matched playback interval")
        if min_metric_samples:
            counts = [sum(value is not None for value in values) for values in zip(*(s.values for s in inside))]
            missing = [f"{key}: {count:,}" for key, count in zip(METRICS, counts) if count < min_metric_samples]
            if missing:
                raise ValueError(f"{path}: expected at least {min_metric_samples:,} readings per GPU metric "
                                 f"inside the matched playback interval. Insufficient coverage: {', '.join(missing)}")
        modes.append(describe_mode(path, trace[first], trace[last], wanted))
        aligned.append(inside)
    if mode_labels is not None:
        mode_labels.extend(modes)
    if adapter_labels is not None:
        adapter_labels.extend(adapters)
    return first, last, len(common), aligned


def compare(runs, first, last, *, expected_modes=None, require_render_adapter=False, min_metric_samples=0):
    modes = []
    adapters = []
    first, last, ticks, aligned = align(runs, first, last, expected_modes=expected_modes, mode_labels=modes,
                                        require_render_adapter=require_render_adapter, adapter_labels=adapters,
                                        min_metric_samples=min_metric_samples)
    print(f"Device-wide telemetry for {ticks:,} matched presents from guest tick {first:,} to {last:,}")
    for index, ((trace, _), samples, mode, adapter) in enumerate(zip(runs, aligned, modes, adapters), 1):
        print(f"Run {index}: {trace} ({len(samples):,} complete GPU queries, {mode}, {adapter})")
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
    summary.add_argument("--expect-mode", action="append", choices=REFLEX_MODES,
                         help="require an accepted Reflex mode for each input run")
    summary.add_argument("--require-render-adapter", action="store_true",
                         help="require a verified Vulkan GPU UUID in each trace")
    summary.add_argument("--min-metric-samples", type=int, metavar="COUNT",
                         help="require this many readings per GPU metric per run inside the matched playback interval")
    args = parser.parse_args()
    try:
        if args.command == "record":
            record(args.output, args.gpu, args.samples, args.interval)
        else:
            if len(args.run) < 2:
                parser.error("Use --run at least twice to compare runs")
            if args.min_metric_samples is not None and args.min_metric_samples < 1:
                parser.error("--min-metric-samples must be positive")
            compare(args.run, *args.guest_ticks, expected_modes=args.expect_mode,
                    require_render_adapter=args.require_render_adapter,
                    min_metric_samples=args.min_metric_samples or 0)
    except subprocess.CalledProcessError as error:
        parser.exit(1, f"NVIDIA GPU query failed: {error.stderr.strip()}\n")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
