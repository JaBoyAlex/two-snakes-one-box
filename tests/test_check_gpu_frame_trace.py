from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_gpu_frame_trace import frame_spans, guest_tick_spans, main, post_process_spans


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
        self.assertEqual(frames, {2: 0.000173, 5: 0.000030})

    def test_missing_timing_data_cannot_produce_a_partial_frame_span(self):
        clock = "[gpu batches] timestamp_bits=64 period_ns=3"
        with self.assertRaisesRegex(ValueError, "unavailable"):
            frame_spans(clock + "\n[gpu batches] unavailable fence=1 result=1")
        with self.assertRaisesRegex(ValueError, "fence sequence"):
            frame_spans(clock + "\n[gpu batch] fence=2 begin=3 end=7 ns=12.000 "
                        "uploads=0 frame_end=1 present=1")

    def test_guest_ticks_join_successful_fences_and_exclude_ambiguous_ticks(self):
        def host(fence, tick, present_start=13, result=0):
            return (f"[reflex host] id={fence} xfb={fence} fence={fence} guest_tick={tick} "
                    "poll=1 poll_tick=9 poll_us=4 copy_us=6 queue_us=8 submit=9/10 result=0 "
                    f"present={present_start}/14 result={result}")

        trace = "\n".join((host(1, 10), host(2, 11), host(3, 12, result=1000001003),
                           host(4, 13), host(5, 13), host(6, 14, result=-1000001004),
                           host(7, 15, present_start=0), host(8, 16)))
        spans = {2: 0.7, 3: 0.8, 4: 0.9, 5: 0.91}
        self.assertEqual(guest_tick_spans(trace, spans, 11, 15), {11: 0.7, 12: 0.8})
        with self.assertRaisesRegex(ValueError, "fence 8"):
            guest_tick_spans(trace, spans, 11, 16)

    def test_post_process_wrap_and_out_of_batch_samples(self):
        maximum = (1 << 36) - 1
        trace = "\n".join((
            "[gpu batches] timestamp_bits=36 period_ns=2",
            f"[gpu batch] fence=1 begin={maximum - 50} end=22 ns=146.000 "
            "uploads=0 frame_end=1 present=1",
            f"[gpu post-process] fence=1 shader=fxaa size=1152x324 begin={maximum - 6} end=5",
        ))
        span = post_process_spans(trace)[1]
        self.assertEqual(span.duration, 0.000024)
        self.assertEqual((span.shader, span.width, span.height), ("fxaa", 1152, 324))
        with self.assertRaisesRegex(ValueError, "outside its GPU batch"):
            post_process_spans(trace.replace("end=5", "end=25"))

    def test_paired_deltas_subtract_spans_at_the_same_ticks(self):
        def write_trace(path, samples, shader, *, generations=None):
            trace = ["[gpu batches] timestamp_bits=64 period_ns=1000000"]
            for fence, (tick, ms) in enumerate(samples, 1):
                begin = 20 * fence
                trace.append(f"[gpu batch] fence={fence} begin={begin} end={begin + ms} ns={ms * 1000000}.000 "
                             "uploads=0 frame_end=1 present=1")
                trace.append(f"[gpu post-process] fence={fence} shader={shader} size=756x324 "
                             f"begin={begin} end={begin + 1}")
                generation = f" generation={generations[fence - 1]}" if generations is not None else ""
                trace.append(f"[reflex host] id={fence} xfb={fence} fence={fence} guest_tick={tick} "
                             "poll=1 poll_tick=9 poll_us=4 copy_us=6 queue_us=8 submit=9/10 result=0 "
                             f"present=13/14 result=0{generation}")
            path.write_text("\n".join(trace), encoding="utf-8")

        with TemporaryDirectory() as work, redirect_stdout(StringIO()) as output:
            control, trial = Path(work) / "off.log", Path(work) / "on.log"
            write_trace(control, [(10, 1), (20, 5), (30, 10), (35, 18)], "native")
            write_trace(trial, [(10, 4), (20, 10), (30, 2), (40, 18)], "fxaa")
            main([str(control), str(trial), "--guest-ticks", "10", "40", "--paired-deltas"])
            self.assertIn("3 matched successful present ticks", output.getvalue())
            self.assertIn("paired GPU batch span delta median 3.000 ms, p95 5.000 ms, max 5.000 ms",
                          output.getvalue())
            main([str(control), str(trial), "--guest-ticks", "10", "40", "--post-process",
                  "--paired-deltas"])
            self.assertIn("GPU post-process draw fxaa 756x324 median 1.000 ms", output.getvalue())
            self.assertIn("paired GPU post-process draw delta median 0.000 ms", output.getvalue())

            # The present after the load has no matching tick, but the final sample
            # also belongs to that new playback segment.
            write_trace(trial, [(10, 4), (20, 10), (25, 2), (30, 18)], "fxaa", generations=[0, 0, 1, 1])
            for flags in ([], ["--post-process"]):
                with self.subTest(flags=flags):
                    with self.assertRaises(SystemExit) as failure, redirect_stderr(StringIO()) as error:
                        main([str(control), str(trial), "--guest-ticks", "10", "30", "--paired-deltas", *flags])
                    self.assertEqual(failure.exception.code, 2)
                    self.assertIn("crosses a save-state load or guest clock reset", error.getvalue())
            with redirect_stdout(StringIO()) as after_filter:
                main([str(control), str(trial), "--guest-ticks", "10", "20", "--paired-deltas"])
            self.assertIn("2 matched successful present ticks", after_filter.getvalue())

            write_trace(trial, [(20, 4), (10, 2), (30, 18)], "fxaa")
            for flags in ([], ["--post-process"]):
                with self.subTest(flags=flags):
                    with self.assertRaises(SystemExit), redirect_stderr(StringIO()) as error:
                        main([str(control), str(trial), "--guest-ticks", "10", "30", *flags])
                    self.assertIn("guest clock reset", error.getvalue())

            write_trace(trial, [(10, 4), (25, 10), (20, 2), (30, 18)], "fxaa")
            with self.assertRaises(SystemExit), redirect_stderr(StringIO()) as error:
                main([str(control), str(trial), "--guest-ticks", "10", "30"])
            self.assertIn("crosses a save-state load or guest clock reset", error.getvalue())


if __name__ == "__main__":
    unittest.main()
