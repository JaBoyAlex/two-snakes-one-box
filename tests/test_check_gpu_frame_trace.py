import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_gpu_frame_trace import frame_spans


class GpuFrameTraceTests(unittest.TestCase):
    def test_gpu_batch_span_accounts_for_overlap_wraparound_and_headless_frames(self):
        maximum = (1 << 36) - 1
        trace = "\n".join((
            "[gpu batches] timestamp_bits=36 period_ns=1",
            f"[gpu batch] fence=2 begin={maximum - 50} end=22 ns=73.000 "
            "uploads=0 frame_end=1 present=1",
            f"[gpu batch] fence=1 begin={maximum - 150} end={maximum - 20} ns=130.000 "
            "uploads=1 frame_end=0 present=0",
            "[gpu batch] fence=3 begin=24 end=30 ns=6.000 uploads=0 frame_end=1 present=0",
            "[gpu batch] fence=4 begin=40 end=50 ns=10.000 uploads=0 frame_end=0 present=0",
            "[gpu batch] fence=5 begin=55 end=75 ns=20.000 uploads=1 frame_end=1 present=1",
        ))
        batches, frames = frame_spans(trace)
        self.assertEqual(batches, 5)
        self.assertEqual(frames, [0.000173, 0.000030])

    def test_missing_timing_data_cannot_produce_a_partial_frame_span(self):
        clock = "[gpu batches] timestamp_bits=64 period_ns=3"
        with self.assertRaisesRegex(ValueError, "unavailable"):
            frame_spans(clock + "\n[gpu batches] unavailable fence=1 result=1")
        with self.assertRaisesRegex(ValueError, "fence sequence"):
            frame_spans(clock + "\n[gpu batch] fence=2 begin=3 end=7 ns=12.000 "
                        "uploads=0 frame_end=1 present=1")


if __name__ == "__main__":
    unittest.main()
