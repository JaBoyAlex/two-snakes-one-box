from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_preview_audio import check


class PreviewAudioTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(qpc_100ns=100_000 + n * 100_000, frames=480, flags=0, peak=12)
                     for n in range(5)]
        self.session = ["lane=0 seq=5 host_us=11000 guest_ticks=0",
                        "[gx capture retired] game speed pressure at original=5",
                        "lane=0 seq=6 host_us=31000 guest_ticks=9720000",
                        "lane=0 seq=7 host_us=51000 guest_ticks=19440000"]
        self.workers = [["lane=1 seq=6 host_us=32000"], ["lane=2 seq=7 host_us=53000"]]

    def test_waits_for_both_lanes_and_counts_silent_packets(self):
        self.rows[2]["flags"] = 2
        result = check(self.session, self.workers, self.rows)
        self.assertEqual(result["speed_percent"], 100)
        self.assertEqual(result["recoveries"], [{"original": 5, "both_workers_ms": 42}])

    def test_rejects_incomplete_coverage_and_timing_errors(self):
        for rows in (self.rows[:-1], self.rows[1:], self.rows[:2] + self.rows[3:],
                     self.rows[::-1], [dict(r, peak=1) for r in self.rows]):
            with self.assertRaises(ValueError):
                check(self.session, self.workers, rows)
        for flag in (1, 4):
            self.rows[2]["flags"] = flag
            with self.assertRaises(ValueError):
                check(self.session, self.workers, self.rows)

    def test_later_restart_cannot_hide_missing_worker(self):
        self.session.append("[gx capture retired] game speed pressure at original=6")
        with self.assertRaisesRegex(ValueError, "worker failed"):
            check(self.session, self.workers, self.rows)
