from collections import Counter, defaultdict
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_reflex_trace import validate


def host_row(frame, present, result=0):
    stamp = frame * 100
    begin, end = present
    return (
        f"[reflex host] id={frame} xfb={frame} fence={frame} guest_tick={stamp} "
        f"poll={frame} poll_tick={stamp} poll_us={stamp} copy_us={stamp + 10} queue_us={stamp + 15} "
        f"submit={stamp + 20}/{stamp + 25} result=0 present={begin}/{end} result={result}"
    )


class ReflexTraceTests(unittest.TestCase):
    def assert_trace(self, rows, windowed, require_driver, reversed_intervals=None):
        samples = defaultdict(list)
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.log"
            trace.write_text("\n".join(rows), encoding="utf-8")
            counts = validate(trace, windowed, require_driver, samples, reversed_intervals)
            self.assertEqual(counts, validate(trace, windowed, require_driver))
        return counts, samples

    def test_windowed_timings_exclude_failed_presents_and_incomplete_intervals(self):
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)),
            host_row(2, (234, 260), -1000001004),
            host_row(3, (333, 338), 1000001003),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
            "input=101 simulation=100/109 driver=110/113 os_queue=113/119",
            "[reflex driver] id=2 submit=210/211 present=212/260 gpu=215/250 "
            "input=202 simulation=200/207 driver=210/215 os_queue=215/215",
            "[reflex driver] id=3 submit=310/313 present=315/319 gpu=0/0 "
            "input=0 simulation=300/0 driver=310/0 os_queue=0/318",
        ], windowed=True, require_driver=True)

        self.assertEqual(counts, (3, 3, 2, 2))
        self.assertEqual(samples["Host guest poll to XFB copy"], [10, 10, 10])
        self.assertEqual(samples["Host queue handoff to submit start"], [5, 5, 5])
        self.assertEqual(samples["Host present call"], [2, 5])
        self.assertEqual(samples["Host guest poll to present start"], [30, 33])
        self.assertEqual(samples["Host successful original present spacing"], [203])
        self.assertEqual(samples["Driver present markers"], [2, 4])
        self.assertEqual(samples["Driver input sample to render submit"], [9])
        self.assertEqual(samples["Driver simulation markers"], [9])
        self.assertEqual(samples["Driver submission processing"], [3])
        self.assertEqual(samples["OS render queue"], [6])
        self.assertEqual(samples["Driver GPU render"], [8])

    def test_counts_reversed_driver_queue_interval_and_keeps_other_timings(self):
        reversed_intervals = Counter()
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)), host_row(2, (230, 232)),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
            "input=0 simulation=0/0 driver=110/113 os_queue=119/113",
        ], windowed=True, require_driver=True, reversed_intervals=reversed_intervals)

        self.assertEqual(counts, (2, 2, 2, 1))
        self.assertEqual(reversed_intervals, {"OS render queue": 1})
        self.assertNotIn("OS render queue", samples)
        self.assertEqual(samples["Driver submission processing"], [3])
        self.assertEqual(samples["Driver GPU render"], [8])

    def test_require_driver_rejects_reports_only_for_failed_presents(self):
        with self.assertRaisesRegex(ValueError, "reports for successful Vulkan presents"):
            self.assert_trace([
                host_row(1, (130, 132)),
                host_row(2, (234, 260), -1000001004),
                "[reflex driver] id=2 submit=210/211 present=212/260 gpu=215/250",
            ], windowed=True, require_driver=True)

    def test_rejects_reversed_host_present_starts_without_timing_report(self):
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.log"
            trace.write_text("\n".join([host_row(1, (230, 232)), host_row(2, (228, 230))]),
                             encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "present starts are out of order"):
                validate(trace, windowed=True, require_driver=False)

    def test_headless_timings_end_at_submission(self):
        counts, samples = self.assert_trace([host_row(1, (0, 0)), host_row(2, (0, 0))],
                                            windowed=False, require_driver=False)

        self.assertEqual(counts, (2, 2, 0, 0))
        self.assertEqual(samples["Host submit call"], [5, 5])
        self.assertNotIn("Host guest poll to present start", samples)
        self.assertNotIn("Driver GPU render", samples)
