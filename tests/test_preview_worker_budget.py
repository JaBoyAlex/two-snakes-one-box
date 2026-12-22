import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_worker_budget import WorkerStartupBudget, replay_lanes


class WorkerBudgetTests(unittest.TestCase):
    def test_replay_lanes(self):
        for rate in (59_940, 60_000, 180_001, 0, -1, None, "120000", 120000.5):
            self.assertEqual(replay_lanes(rate), (), rate)
        for rate in (75_000, 100_000, 119_880, 120_000):
            self.assertEqual(replay_lanes(rate), (1,), rate)
        for rate in (120_001, 144_000, 165_003, 180_000):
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
