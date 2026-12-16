from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare_backbuffers import main, rate, sequence


def frame(tick, result=0):
    return (
        f"[backbuffer capture] xfb={tick} tick={tick} size=2x1 source_bits=10\n"
        f"[reflex host] id={tick} xfb={tick} fence=0 guest_tick={tick} poll=0 poll_tick=0 "
        f"poll_us=0 copy_us=0 queue_us=0 submit=1/2 result=0 present=3/4 result={result}\n"
    )


class BackbufferTests(unittest.TestCase):
    def test_require_adjacent_successful_frames(self):
        self.assertEqual(sequence(frame(1) + frame(2, 1000001003))[1], (2, 2, 2, 1, 10))
        skipped = frame(2).split("\n", 1)[1]
        for log in (frame(1), frame(2) + frame(1), frame(1) + frame(1),
                    frame(1) + frame(2, -1), frame(1) + skipped + frame(3),
                    frame(1) + frame(2).replace("bits=10", "bits=8")):
            with self.subTest(log=log), self.assertRaises(ValueError):
                sequence(log)

    def test_mismatch_even_before_skip(self):
        with TemporaryDirectory() as folder:
            a, b = Path(folder) / "a.log", Path(folder) / "b.log"
            a.write_text(frame(1) + frame(3) + frame(4))
            b.write_text(frame(2) + frame(3) + frame(4))
            error = StringIO()
            with redirect_stderr(error), self.assertRaises(SystemExit):
                main(["--run", a.as_posix(), folder, "--run", b.as_posix(), folder, "--skip", "1"])
            self.assertIn("Mismatched XFB", error.getvalue())

    def test_missing_samples(self):
        self.assertEqual(rate(0, 0), "n/a")

    def test_rgb_thresholds_and_unsigned_wraparound(self):
        try:
            import numpy
            from PIL import Image
        except ImportError:
            self.skipTest("Optional PNG analysis dependencies unavailable")
        with TemporaryDirectory() as folder:
            log = Path(folder) / "session.log"
            log.write_text(frame(1) + frame(2))
            args = []
            for name, final in (("reference", [231, 2]), ("trial", [255, 6])):
                path = Path(folder) / name
                path.mkdir()
                args.extend(["--run", str(log), str(path)])
                for tick, values in enumerate(([255, 0], final), 1):
                    image = Image.new("RGB", (2, 1))
                    image.putdata([(v, 0, 0) for v in values])
                    image.save(path / f"{tick}.png")
            output = StringIO()
            with redirect_stdout(output):
                main(args)
                main(args + ["--region", "1", "0", "1", "1"])
            self.assertIn("steady changes 1/1 (100.0000%), previous closer 1/1", output.getvalue())
            self.assertIn("previous closer n/a", output.getvalue())
