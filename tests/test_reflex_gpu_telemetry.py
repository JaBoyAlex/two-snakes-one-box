import csv
import ctypes
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from reflex_gpu_telemetry import (
    CSV_FIELDS, NVML_ERROR_NOT_SUPPORTED, Nvml, NvmlUtilization, align, gpu_sampler,
)


class ReflexGpuTelemetryTests(unittest.TestCase):
    def create_run(self, root, name, offset, ticks, uuid="GPU-A", mode_lines=(), generations=None,
                   power=("[N/A]",) * 4):
        trace = root / f"{name}.log"
        telemetry = root / f"{name}.csv"
        lines = ["[reflex probe] Vulkan low latency revision=3, scheduling mode=Off"]
        lines.extend(mode_lines)
        for frame, tick in enumerate(ticks, 1):
            stamp = offset + frame * 100
            playback = f" generation={generations[frame - 1]}" if generations else ""
            lines.append(
                f"[reflex host] id={frame} xfb={frame} fence={frame} guest_tick={tick} "
                f"poll={frame} poll_tick={tick} poll_us={stamp} copy_us={stamp + 10} queue_us={stamp + 15} "
                f"submit={stamp + 20}/{stamp + 25} result=0 present={stamp + 30}/{stamp + 32} result=0{playback}"
            )
        trace.write_text("\n".join(lines), encoding="utf-8")
        with telemetry.open("w", encoding="ascii", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_FIELDS)
            for (start, end), watts in zip(((120, 131), (131, 150), (230, 280), (310, 340)), power):
                writer.writerow((offset + start, offset + end, uuid, 1695, 7001, watts, 25))
        return trace, telemetry

    def mock_nvml(self, *, count=1, power_status=0):
        uuid = b"GPU-12345678-1234-1234-1234-123456789abc"

        def write(pointer, kind, value):
            ctypes.cast(pointer, ctypes.POINTER(kind))[0] = value
            return 0

        def device_uuid(handle, output, length):
            self.assertGreater(length, len(uuid))
            output.value = uuid
            return 0

        def power(handle, output):
            return power_status or write(output, ctypes.c_uint, 42125)

        return uuid, SimpleNamespace(
            nvmlInit_v2=Mock(return_value=0),
            nvmlShutdown=Mock(return_value=0),
            nvmlErrorString=Mock(return_value=b"GPU is lost"),
            nvmlDeviceGetCount_v2=Mock(side_effect=lambda out: write(out, ctypes.c_uint, count)),
            nvmlDeviceGetHandleByIndex_v2=Mock(
                side_effect=lambda index, out: write(out, ctypes.c_void_p, index + 1)),
            nvmlDeviceGetHandleByUUID=Mock(side_effect=lambda uid, out: write(out, ctypes.c_void_p, 1)),
            nvmlDeviceGetUUID=Mock(side_effect=device_uuid),
            nvmlDeviceGetClockInfo=Mock(
                side_effect=lambda handle, kind, out: write(out, ctypes.c_uint, {0: 1695, 2: 7001}[kind])),
            nvmlDeviceGetPowerUsage=Mock(side_effect=power),
            nvmlDeviceGetUtilizationRates=Mock(
                side_effect=lambda handle, out: write(out, NvmlUtilization, NvmlUtilization(25, 11))),
        )

    def test_direct_sampling_reuses_adapter_and_converts_milliwatts(self):
        uuid, library = self.mock_nvml()
        with patch("reflex_gpu_telemetry.load_nvml", return_value=Nvml(library)):
            with gpu_sampler(uuid.decode()) as (sample, source):
                self.assertEqual(source, "NVML")
                first, second = sample(), sample()
        self.assertEqual(first.uuid, uuid.decode())
        self.assertEqual(first.values, (1695, 7001, 42.125, 25))
        self.assertLessEqual(first.start, first.end)
        self.assertLessEqual(first.end, second.start)
        library.nvmlInit_v2.assert_called_once()
        library.nvmlDeviceGetHandleByUUID.assert_called_once()
        library.nvmlDeviceGetHandleByIndex_v2.assert_not_called()
        library.nvmlDeviceGetUUID.assert_called_once()
        library.nvmlShutdown.assert_called_once()

    def test_unsupported_metric_preserves_other_readings(self):
        _, library = self.mock_nvml(power_status=NVML_ERROR_NOT_SUPPORTED)
        with patch("reflex_gpu_telemetry.load_nvml", return_value=Nvml(library)):
            with gpu_sampler("0") as (sample, source):
                self.assertEqual(source, "NVML")
                self.assertEqual(sample().values, (1695, 7001, None, 25))
        library.nvmlDeviceGetHandleByIndex_v2.assert_called_once()
        library.nvmlShutdown.assert_called_once()

    def test_ambiguous_adapter_and_query_failures_release_nvml(self):
        _, multiple = self.mock_nvml(count=2)
        _, lost = self.mock_nvml(power_status=15)
        with patch("reflex_gpu_telemetry.load_nvml", side_effect=[Nvml(multiple), Nvml(lost)]):
            with self.assertRaisesRegex(ValueError, "Select it with --gpu"):
                with gpu_sampler(None):
                    self.fail("An ambiguous adapter reached the sampler")
            with self.assertRaisesRegex(ValueError, "GPU is lost"):
                with gpu_sampler("0") as (sample, _):
                    sample()
        multiple.nvmlShutdown.assert_called_once()
        lost.nvmlShutdown.assert_called_once()

    def test_legacy_selectors_and_missing_library_use_the_cli(self):
        with patch("reflex_gpu_telemetry.load_nvml", return_value=None) as load, patch(
                "reflex_gpu_telemetry.query_gpu") as query:
            with gpu_sampler("00000000:01:00.0") as (sample, source):
                self.assertEqual(source, "nvidia-smi")
                sample()
            load.assert_not_called()
            with gpu_sampler(None) as (sample, source):
                self.assertEqual(source, "nvidia-smi")
                sample()
        load.assert_called_once()
        self.assertEqual([entry.args for entry in query.call_args_list], [("00000000:01:00.0",), (None,)])

    def test_compares_only_queries_within_shared_playback_endpoints(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 220, 300])]
            first, last, present_count, rows = align(runs, 90, 310)
        self.assertEqual((first, last, present_count), (100, 300, 2))
        self.assertEqual([[sample.start for sample in run] for run in rows], [[131, 230], [1131, 1230]])
        self.assertEqual(rows[0][0].values, (1695, 7001, None, 25))

    def test_minimum_metric_coverage_requires_readings_inside_each_runs_window(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            control = self.create_run(root, "control", 0, [100, 200, 300], power=(20, 30, 31, 20))
            complete = self.create_run(root, "complete", 1000, [100, 220, 300], power=(20, 32, 33, 20))
            unavailable = self.create_run(root, "unavailable", 1000, [100, 220, 300],
                                          power=(24, 32, "[N/A]", 25))

            self.assertEqual(align([control, complete], 90, 310, min_metric_samples=2)[:3], (100, 300, 2))
            self.assertEqual(align([control, unavailable], 90, 310, min_metric_samples=1)[:3], (100, 300, 2))
            with self.assertRaisesRegex(ValueError, r"unavailable\.log.*power_watts: 1"):
                align([control, unavailable], 90, 310, min_metric_samples=2)

    def test_rejects_a_reload_between_matched_endpoints(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 400, 200, 300])]
            with self.assertRaisesRegex(ValueError, "guest clock reset"):
                align(runs, 100, 300)

    def test_rejects_a_forward_reload_within_the_gpu_query_window(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 200, 300], generations=[0, 1, 1])]
            with self.assertRaisesRegex(ValueError, "crosses a save-state load"):
                align(runs, 100, 300)
            self.assertEqual(align(runs, 200, 300)[:3], (200, 300, 2))

    def test_rejects_shared_tick_outside_the_host_measurement_window(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [200, 100, 300])]
            with self.assertRaisesRegex(ValueError, "guest clock reset"):
                align(runs, 100, 300)

    def test_rejects_readings_from_different_adapters(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 200, 300], uuid="GPU-B")]
            with self.assertRaisesRegex(ValueError, "same NVIDIA adapter"):
                align(runs, 100, 300)

    def test_checks_telemetry_against_the_vulkan_adapter(self):
        gpu = "GPU-12345678-1234-1234-1234-123456789ABC"
        identity = "[reflex adapter] uuid=12345678123412341234123456789abc"
        other = "[reflex adapter] uuid=22345678123412341234123456789abc"
        with TemporaryDirectory() as work:
            root = Path(work)
            control = self.create_run(root, "control", 0, [100, 200, 300], uuid=gpu, mode_lines=[identity])
            matched = self.create_run(root, "matched", 1000, [100, 200, 300], uuid=gpu,
                                      mode_lines=[identity, identity])
            labels = []
            align([control, matched], 100, 300, require_render_adapter=True, adapter_labels=labels)
            self.assertEqual(labels, ["render adapter verified"] * 2)

            for tags in ([other], [identity, other]):
                with self.subTest(tags=tags):
                    mismatch = self.create_run(root, "mismatch", 1000, [100, 200, 300], uuid=gpu,
                                               mode_lines=tags)
                    with self.assertRaisesRegex(ValueError, "does not match the Vulkan render adapter"):
                        align([control, mismatch], 100, 300)

    def test_legacy_adapter_identity_is_optional_and_labeled(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 200, 300])]
            labels = []
            align(runs, 100, 300, adapter_labels=labels)
            self.assertEqual(labels, ["render adapter unverified"] * 2)
            with self.assertRaisesRegex(ValueError, "No Vulkan render adapter UUID"):
                align(runs, 100, 300, require_render_adapter=True)
            for uuid in ("broken", "0" * 32):
                with self.subTest(uuid=uuid):
                    bad = self.create_run(root, "bad", 0, [100, 200, 300],
                                          mode_lines=[f"[reflex adapter] uuid={uuid}"])
                    with self.assertRaisesRegex(ValueError, "Invalid Vulkan render adapter UUID"):
                        align([bad, runs[1]], 100, 300)

    def test_mode_comparison_requires_configuration_success(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            off = self.create_run(root, "control", 0, [100, 200, 300],
                                  mode_lines=["[reflex probe] set Off result=0"])
            rejected = self.create_run(root, "rejected", 1000, [100, 220, 300],
                                       mode_lines=["[reflex probe] set On result=-3"])
            with self.assertRaisesRegex(ValueError, "expected Reflex On.*no accepted mode"):
                align([off, rejected], 90, 310, expected_modes=["Off", "On"])
            accepted = self.create_run(root, "accepted", 1000, [100, 220, 300],
                                       mode_lines=["[reflex probe] set On result=-3",
                                                   "[reflex probe] set On result=0"])
            mode_labels = []
            align([off, accepted], 90, 310, expected_modes=["Off", "On"], mode_labels=mode_labels)
            self.assertEqual(mode_labels, ["Reflex Off confirmed", "Reflex On confirmed"])
