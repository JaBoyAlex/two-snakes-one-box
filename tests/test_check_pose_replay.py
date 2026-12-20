from pathlib import Path
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_pose_replay import compare, main, source_ticks, texture_overlap, timed_images


def replay(lane):
    lines = []
    for segment, start in [(1, 10), (2, 20)]:
        for packet in range(3):
            i = start + packet
            if packet:
                lines.append(f"[pose packet proof] original={i} segment={segment} packet={packet} "
                             f"bytes=123 digest={i:016x} start_us=100")
            if packet != 1:
                lines.append(f"[pose gpu startup audit] lane={lane} sequence={i} digest={i:016x}")
                lines.append(f"[gx display bus] lane={lane} seq={i} host_us=110")
    return lines + ["[pose producer completed] consumed=3"]


class PoseReplayTests(unittest.TestCase):
    def test_checks_held_packets_and_bootstrap_images_across_restarts(self):
        self.assertEqual(compare(replay(1), replay(2)), (4, 4, 2))

    def test_later_segment_cannot_hide_earlier_regression(self):
        changed = replay(2)
        changed[4] = changed[4].replace("000c", "000d")
        with self.assertRaisesRegex(ValueError, "first at original 12"):
            compare(replay(1), changed)

    def test_different_held_input_invalidates_comparison(self):
        changed = replay(2)
        changed[2] = changed[2].replace("bytes=123", "bytes=456")
        with self.assertRaisesRegex(ValueError, "input packets differ"):
            compare(replay(1), changed)

    def test_rejects_matching_incomplete_or_sparse_traces(self):
        for index in (2, 4, 5, -1):
            left, right = replay(1), replay(2)
            del left[index], right[index]
            with self.subTest(index=index), self.assertRaises(ValueError):
                compare(left, right)

    def test_cross_run_compares_same_tick_and_segment_including_bootstraps(self):
        ticks = source_ticks([f"[gx display bus] lane=0 seq={i} host_us=123 guest_ticks={i * 10}"
                              for i in (10, 12, 20, 22)])
        images = timed_images(replay(1), 1, ticks)
        self.assertEqual(set(images), {(1, 100, "bootstrap"), (1, 120, "regular"),
                                       (2, 200, "bootstrap"), (2, 220, "regular")})
        changed = dict(images)
        changed[1, 100, "bootstrap"] = "different"
        changed[2, 120, "regular"] = changed.pop((1, 120, "regular"))
        report = texture_overlap(images, changed)
        self.assertEqual(report["paired"], 3)
        self.assertEqual(report["different"], 1)
        self.assertEqual(report["first_difference"], (1, 100, "bootstrap"))
        self.assertEqual((report["left_only"], report["right_only"]), (1, 1))
        self.assertEqual(report["distinct_left"], 3)

    def test_bootstrap_is_not_a_regular_pose_even_with_matching_tick_and_pixels(self):
        ticks = {10: 100, 12: 120, 20: 200, 22: 220}
        left = timed_images(replay(1), 1, ticks)
        right = dict(left)
        right[2, 200, "regular"] = right.pop((2, 200, "bootstrap"))
        report = texture_overlap(left, right)
        self.assertEqual(report["paired"], 3)
        self.assertEqual(report["bootstrap_changes"], 1)
        self.assertEqual((report["left_only"], report["right_only"]), (1, 1))

    def test_overlap_cli_requires_complete_and_varied_images_in_both_lanes(self):
        with TemporaryDirectory() as root:
            left, right = (Path(root) / name for name in ("left", "right"))
            for folder in (left, right):
                logs = folder / "fresh-profile/logs"
                logs.mkdir(parents=True)
                (logs / "session-1.log").write_text("\n".join(
                    f"[refresh plan] original={i} slot={i} exclude=0\n"
                    f"[gx display bus] lane=0 seq={i} host_us=11 guest_ticks={i}" for i in range(10, 23)))
                for lane in (1, 2):
                    (folder / f"worker-{lane}.log").write_text("\n".join(replay(lane)))
            with patch.object(sys, "argv", ["check", str(left), "--overlap", str(right)]), patch("builtins.print"):
                self.assertEqual(main(), 0)
                lines = replay(2)
                del lines[4:6]
                (right / "worker-2.log").write_text("\n".join(lines))
                self.assertEqual(main(), 1)
                for folder in (left, right):
                    (folder / "worker-2.log").write_text("\n".join(
                        line.split("digest=")[0] + "digest=0000000000000001"
                        if line.startswith("[pose gpu") else line for line in replay(2)))
                self.assertEqual(main(), 1)

    def test_second_lane_midpoints_require_matching_refresh_plans(self):
        plans = {}
        ticks = source_ticks([line for i in (10, 12, 20, 22) for line in (
            f"[refresh plan] original={i} slot={i} exclude=18",
            f"[gx display bus] lane=0 seq={i} host_us=11 guest_ticks={i}")], plans)
        left = timed_images(replay(2), 2, ticks, plans)
        plans[12] = 0
        report = texture_overlap(left, timed_images(replay(2), 2, ticks, plans))
        self.assertEqual(report["paired_midpoints"], 1)
        self.assertEqual(report["paired_bootstraps"], 2)
        self.assertEqual(report["phase_changes"], 1)
        self.assertEqual((report["paired"], report["left_only"], report["right_only"]), (3, 1, 1))
        del plans[12]
        with self.assertRaisesRegex(ValueError, "missing refresh plan"):
            timed_images(replay(2), 2, ticks, plans)
        with self.assertRaisesRegex(ValueError, "duplicate refresh plan"):
            source_ticks(["[refresh plan] original=10 slot=1 exclude=0"], plans)

    def test_missing_or_ambiguous_source_data_invalidates_overlap(self):
        line = "[gx display bus] lane=0 seq=10 host_us=123 guest_ticks=42"
        with self.assertRaisesRegex(ValueError, "duplicate source"):
            source_ticks([line, line])
        with self.assertRaisesRegex(ValueError, "missing segment or source tick"):
            timed_images(replay(1), 1, source_ticks([line]))
        with self.assertRaisesRegex(ValueError, "ambiguous GPU"):
            timed_images(replay(1), 1, {10: 1, 12: 1, 20: 2, 22: 3})

    def test_lost_image_and_wrong_lane_fail(self):
        right = replay(2)
        del right[4:6]
        with self.assertRaisesRegex(ValueError, "unpaired"):
            compare(replay(1), right)
        with self.assertRaisesRegex(ValueError, "invalid GPU"):
            compare(replay(1), replay(1))
