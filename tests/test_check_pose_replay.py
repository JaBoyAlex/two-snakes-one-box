from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_pose_replay import compare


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

    def test_lost_image_and_wrong_lane_fail(self):
        right = replay(2)
        del right[4:6]
        with self.assertRaisesRegex(ValueError, "unpaired"):
            compare(replay(1), right)
        with self.assertRaisesRegex(ValueError, "invalid GPU"):
            compare(replay(1), replay(1))
