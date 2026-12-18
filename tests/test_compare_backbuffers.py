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

    def test_match_cut_checks_both_presentations_and_exact_pixels(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Optional PNG analysis dependency unavailable")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            args = ["--match-cut", "3"]
            for name, ticks in (("warm", (1, 2, 3, 4)), ("cold", (2, 3))):
                path = root / name
                path.mkdir()
                log = path / "session.log"
                log.write_text("".join(frame(t) for t in ticks))
                args.extend(["--run", str(log), str(path)])
                for tick in (2, 3):
                    Image.new("RGB", (2, 1)).save(path / f"{tick}.png")

            def reject(reason):
                error = StringIO()
                with redirect_stderr(error), self.assertRaises(SystemExit):
                    main(args)
                self.assertIn(reason, error.getvalue())

            reject("identical pre-cut")
            changed = Image.new("RGB", (2, 1))
            changed.putpixel((1, 0), (0, 0, 1))
            changed.save(root / "cold/2.png")
            output = StringIO()
            with redirect_stdout(output):
                main(args)
            self.assertIn("Tick 3 RGB matched", output.getvalue())
            changed.save(root / "cold/3.png")
            reject("changed at tick 3")
            log.write_text(frame(1) + frame(3))
            reject("Mismatched XFB")
            log.write_text(frame(3) + frame(4))
            reject("preceding frame")

    def test_missing_samples(self):
        self.assertEqual(rate(0, 0), "n/a")

    def test_hud_changes_are_local_and_nonempty_for_every_trial(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Optional PNG analysis dependency unavailable")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / "session.log"
            log.write_text((frame(1) + frame(2) + frame(3)).replace("2x1", "4x4"))
            args = []
            for name in ("reference", "trial", "second"):
                path = root / name
                path.mkdir()
                args.extend(["--run", str(log), str(path)])
                for tick in range(1, 4):
                    image = Image.new("RGB", (4, 4))
                    if name != "reference" and tick == 1:
                        image.putpixel((1, 1), (1, 0, 0))
                        image.putpixel((2, 2), (0, 0, 1))
                    image.save(path / f"{tick}.png")
            local = args + ["--hud-only", "1", "1", "2", "2"]
            output = StringIO()
            with redirect_stdout(output):
                main(local)
            self.assertIn("Trial 2 HUD changed in 1/3", output.getvalue())

            def reject(command, reason):
                error = StringIO()
                with redirect_stderr(error), self.assertRaises(SystemExit):
                    main(command)
                self.assertIn(reason, error.getvalue())

            reject(local + ["--skip", "1"], "no HUD changes")
            reject(args + ["--hud-only", "0", "0", "4", "4"], "leave some")
            reject(args + ["--hud-only", "1", "1", "4", "2"], "outside capture")
            Image.new("RGB", (4, 4)).save(root / "second/1.png")
            reject(local, "Trial 2 had no HUD changes")
            for point in ((0, 1), (3, 2), (2, 0), (1, 3)):
                image = Image.new("RGB", (4, 4))
                image.putpixel(point, (0, 1, 0))
                image.save(root / "second/3.png")
                reject(local, "Trial 2 changed outside HUD at tick 3")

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

    def test_cut_uses_fixed_reference_and_excludes_ties_and_small_changes(self):
        try:
            from PIL import Image
            import numpy
        except ImportError:
            self.skipTest("Optional image analysis dependencies unavailable")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            log = root / "session.log"
            log.write_text(frame(1) + frame(2) + frame(3))
            args = []
            for name, pixels in (("reference", [(255, 0), (0, 23), (1, 24)]),
                                 ("trial", [(0, 0), (255, 0), (128, 0)])):
                path = root / name
                path.mkdir()
                args.extend(["--run", str(log), str(path)])
                for tick, values in enumerate(pixels, 1):
                    image = Image.new("RGB", (2, 1))
                    image.putdata([(v, 0, 0) for v in values])
                    image.save(path / f"{tick}.png")
            with redirect_stdout(StringIO()) as report:
                main(args + ["--cut-tick", "2"])
            self.assertIn("Tick 2 trial 1 pre-cut closer 1/1", report.getvalue())
            self.assertIn("Tick 3 trial 1 pre-cut closer 1/2", report.getvalue())
            with redirect_stdout(StringIO()) as report:
                main(args + ["--cut-tick", "2", "--region", "1", "0", "1", "1"])
            self.assertIn("Tick 2 trial 1 pre-cut closer n/a", report.getvalue())
            for extra in (["--skip", "1"], ["--hud-only", "0", "0", "1", "1"]):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    main(args + ["--cut-tick", "2", *extra])
            for tick in ("1", "4"):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    main(args + ["--cut-tick", tick])
