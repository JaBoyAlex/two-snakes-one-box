import csv
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_preview_pacing import measure


def trace():
    return list(csv.reader("""original_grid_slot,0,0
scheduled_image,0,0,486000,0000000000000000
submit,0,0,1000,1100,1120,0
submit,1,1,1200,1500,1550,0
submit,2,1,1500,1800,1820,0
original_grid_slot,1,3
scheduled_image,0,1,972000,0000000000000000
submit,0,1,2000,2100,2120,0
original_grid_slot,2,3003
scheduled_image,0,2,486972000,0000000000000000
submit,0,2,1003000,1003100,1003200,0
producer_drained,3
live_summary,3,2,1""".splitlines()))


class PreviewPacingTests(unittest.TestCase):
    def test_exact_original_boundaries_and_interpolated_cpu(self):
        cpu = [[0, 1, 0, 0, 0, 0], [2000, 1, .002, .001, .001, .001]]
        report = measure(trace(), 0, 1, cpu)
        self.assertEqual(report["guest_speed_percent"], 100)
        self.assertEqual(report["submissions_per_second"], 3000)
        self.assertEqual(report["supplemental"], 2)
        self.assertEqual(report["p99_us"], 400)
        self.assertIsNone(report["slowest_half_second"])
        self.assertEqual(report["cpu_ms_per_guest_second"], {"producer": 1000, "combined": 2500})

    def test_reports_guest_load_without_counting_previous_poses(self):
        report = measure(trace(), 1, 2)
        self.assertEqual(report["supplemental"], 0)
        self.assertEqual(report["largest_source_gap"], dict(sequence=2, host_us=1001000, guest_us=1000000))
        self.assertEqual(report["max_us"], 1001000)

    def test_catchup_cannot_hide_a_slow_window(self):
        rows = trace()
        rows[6][3] = str(251000 * 486)
        rows[7][3:6] = ["501000", "501100", "501120"]
        rows[9][3] = str(1003000 * 486)
        report = measure(rows, 0, 2)
        self.assertEqual(report["guest_speed_percent"], 100)
        self.assertEqual(report["slowest_half_second"],
                         dict(first=0, last=1, host_us=500000, percent=50))

    def test_missing_or_duplicate_records_never_improve_pacing(self):
        for index in range(len(trace())):
            for copies in (0, 2):
                rows = trace()
                rows[index:index + 1] = [rows[index]] * copies
                with self.subTest(index=index, copies=copies), self.assertRaises(ValueError):
                    measure(rows, 0, 2)

    def test_forward_save_restore_is_also_a_clock_boundary(self):
        rows = trace()
        rows.insert(5, ["held_restored_clock", "1", "2"])
        with self.assertRaisesRegex(ValueError, "restored clock"):
            measure(rows, 0, 2)
        self.assertEqual(measure(rows, 1, 2)["supplemental"], 0)

    def test_reject_clock_reset_and_incomplete_cpu_coverage(self):
        rows = trace()
        rows[9][3] = "0"
        with self.assertRaisesRegex(ValueError, "continuous"):
            measure(rows, 0, 2)
        with self.assertRaisesRegex(ValueError, "cover"):
            measure(trace(), 0, 2, [[1000, 0, 1, 2, 3, 4]])
        with self.assertRaisesRegex(ValueError, "backwards"):
            measure(trace(), 0, 1, [[1000, 0, 1, 2, 3, 4], [2000, 0, 1, 1, 3, 4]])
