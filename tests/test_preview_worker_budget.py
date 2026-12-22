import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_worker_budget import WorkerStartupBudget, preview_target, replay_lanes


class WorkerBudgetTests(unittest.TestCase):
    def test_monitor_fraction_to_worker_schedule(self):
        for numerator, denominator, target, workers in (
            (60_000, 1001, 0, 0), (60, 1, 0, 0), (75, 1, 75_000, 1),
            (165_003, 1000, 165_003, 2), (180_003, 1000, 180_000, 2),
            (200, 1, 100_000, 1), (240_000, 1001, 119_880, 1),
            (240_006, 1000, 120_003, 1), (300, 1, 150_000, 2),
            (360, 1, 180_000, 2), (480, 1, 160_000, 2),
            (500, 1, 166_667, 2), (540, 1, 180_000, 2),
            (600, 1, 150_000, 2),
        ):
            with self.subTest(rate=(numerator, denominator)):
                actual = preview_target(numerator, denominator)
                self.assertEqual(actual, target)
                self.assertEqual(len(replay_lanes(actual)), workers)

    def test_bad_monitor_fraction_disables_preview(self):
        for bad in (0, -1, 2**32, None, True, 1.5, '120'):
            self.assertEqual(preview_target(bad, 1), 0)
            self.assertEqual(preview_target(240, bad), 0)

    def test_replay_lanes(self):
        for rate in (59_940, 60_000, 180_001, 0, -1, None, "120000", 120000.5):
            self.assertEqual(replay_lanes(rate), (), rate)
        for rate in (75_000, 100_000, 119_880, 120_000, 120_003, 120_499):
            self.assertEqual(replay_lanes(rate), (1,), rate)
        for rate in (120_500, 144_000, 165_003, 180_000):
            self.assertEqual(replay_lanes(rate), (1, 2), rate)

    def busy(self):
        budget = WorkerStartupBudget()
        self.assertFalse(budget.observe(0, 10, 10))
        self.assertFalse(budget.observe(125000, 10.5, 10.5))
        self.assertTrue(budget.observe(250000, 11, 11))
        return budget

    def test_temporary_limit_and_no_reentry(self):
        budget = self.busy()
        self.assertTrue(budget.observe(375000, 11, 11))
        self.assertTrue(budget.observe(500000, 11.25, 11.25))
        self.assertTrue(budget.observe(625000, 11.25, 11.25))
        self.assertFalse(budget.observe(750000, 11.25, 11.25))
        self.assertFalse(budget.observe(875000, 12, 12))
        self.assertFalse(budget.observe(1000000, 13, 13))

    def test_isolated_spike_and_late_work_do_not_trigger(self):
        budget = WorkerStartupBudget()
        for i in range(15):
            count = 0.5 * (i // 2 if i <= 8 else i - 4)
            self.assertFalse(budget.observe(i * 125000, count, count))

    def test_releases_on_bad_counter_or_timeout(self):
        for sample in [(250000, 12, 12), (510000, 12, 12), (375000, 10, 15),
                       (375000, 12, float("nan")), (375000, 12, -1)]:
            self.assertFalse(self.busy().observe(*sample))
        budget = self.busy()
        for i in range(3, 65):
            self.assertEqual(budget.observe(i * 125000, 11 + i, 11 + i), i < 64)

    def test_rapid_polls_do_not_multiply_samples(self):
        budget = WorkerStartupBudget()
        for i in range(20):
            self.assertFalse(budget.observe(i * 10000, i / 20, i / 20))
        self.assertTrue(budget.observe(200000, 1, 1))
        self.assertFalse(budget.finish())
