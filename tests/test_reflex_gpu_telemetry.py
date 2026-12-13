import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from reflex_gpu_telemetry import CSV_FIELDS, align


class ReflexGpuTelemetryTests(unittest.TestCase):
    def create_run(self, root, name, offset, ticks, uuid="GPU-A"):
        trace = root / f"{name}.log"
        telemetry = root / f"{name}.csv"
        lines = ["[reflex probe] Vulkan low latency revision=3, scheduling mode=Off"]
        for frame, tick in enumerate(ticks, 1):
            stamp = offset + frame * 100
            lines.append(
                f"[reflex host] id={frame} xfb={frame} fence={frame} guest_tick={tick} "
                f"poll={frame} poll_tick={tick} poll_us={stamp} copy_us={stamp + 10} queue_us={stamp + 15} "
                f"submit={stamp + 20}/{stamp + 25} result=0 present={stamp + 30}/{stamp + 32} result=0"
            )
        trace.write_text("\n".join(lines), encoding="utf-8")
        with telemetry.open("w", encoding="ascii", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(CSV_FIELDS)
            for start, end in ((120, 131), (131, 150), (230, 280), (310, 340)):
                writer.writerow((offset + start, offset + end, uuid, 1695, 7001, "[N/A]", 25))
        return trace, telemetry

    def test_compares_only_queries_within_shared_playback_endpoints(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 220, 300])]
            first, last, present_count, rows = align(runs, 90, 310)
        self.assertEqual((first, last, present_count), (100, 300, 2))
        self.assertEqual([[sample.start for sample in run] for run in rows], [[131, 230], [1131, 1230]])
        self.assertEqual(rows[0][0].values, (1695, 7001, None, 25))

    def test_rejects_a_reload_between_matched_endpoints(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 400, 200, 300])]
            with self.assertRaisesRegex(ValueError, "guest clock reset"):
                align(runs, 100, 300)

    def test_rejects_readings_from_different_adapters(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            runs = [self.create_run(root, "control", 0, [100, 200, 300]),
                    self.create_run(root, "trial", 1000, [100, 200, 300], uuid="GPU-B")]
            with self.assertRaisesRegex(ValueError, "same NVIDIA adapter"):
                align(runs, 100, 300)
