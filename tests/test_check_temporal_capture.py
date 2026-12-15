from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_temporal_capture import compare


def capture(folder, scale, tick=100):
    folder.mkdir(exist_ok=True)
    size = f"{scale}x{scale}"
    rows = [
        f"[transition audit] source=7 tick={tick} stage=room event=0 camera=1 size=1x1",
        "[temporal guard] source=7 stage=room capture=0 admitted=1",
        f"[fsr audit] dispatch=0 reset=1 output={size} near=1 jitter=(0,0)",
        f"[GPU HUD] frame=0 mirrored indexed draws=2 size={size}",
        f"[GPU XFB] presenter selected frame=0 id=44 source=composed size={size}",
        f"[reflex host] id=1 xfb=44 fence=1 guest_tick={tick} poll=1 poll_tick=5 poll_us=6 "
        "copy_us=7 queue_us=8 submit=9/10 result=0 present=11/12 result=0",
        "[reflex host] id=2 xfb=45 fence=2 guest_tick=120 poll=2 poll_tick=110 poll_us=15 "
        "copy_us=17 queue_us=18 submit=19/20 result=0 present=21/22 result=0",
    ]
    (folder / "runtime.log").write_text("\n".join(rows), encoding="utf-8")
    for suffix in ("before.rgba", "source-native-xfb.rgba", "before.depth", "before.motion16"):
        (folder / f"0-{suffix}").write_bytes(bytes(8 if suffix.endswith("motion16") else 4))
    (folder / "0-gpu-post.rgba").write_bytes(bytes([scale, 2, 3, 0]) * scale**2)
    (folder / "0-source-fsr-xfb.rgba").write_bytes(bytes([scale, 2, 3, 255]) * scale**2)
    return folder


class TemporalCaptureTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.ref = capture(root / "reference", 2)
        self.trial = capture(root / "trial", 1)

    def test_compares_inputs_at_different_output_scales_and_ignores_output_alpha(self):
        frame, = compare([self.ref, self.trial])
        self.assertEqual((frame.tick, frame.xfb, frame.draws), (100, 44, 2))

    def test_equal_xfb_id_does_not_imply_equal_tick(self):
        capture(self.trial, 1, tick=101)
        with self.assertRaisesRegex(ValueError, "tick differs"):
            compare([self.ref, self.trial])

    def test_requires_all_input_bytes_and_post_hud_rgb(self):
        for suffix in ("before.rgba", "before.depth", "before.motion16", "source-native-xfb.rgba",
                       "source-fsr-xfb.rgba"):
            with self.subTest(suffix=suffix):
                path = self.trial / f"0-{suffix}"
                original = path.read_bytes()
                path.write_bytes(bytes([123]) + original[1:])
                with self.assertRaisesRegex(ValueError, "differs"):
                    compare([self.ref, self.trial])
                path.write_bytes(original)
        (self.trial / "0-before.motion16").write_bytes(bytes(4))
        with self.assertRaisesRegex(ValueError, "Expected 8 bytes"):
            compare([self.ref, self.trial])

    def test_rejects_missing_or_mismatched_metadata(self):
        log = self.trial / "runtime.log"
        original = log.read_text()
        for old, new in (("id=44", "id=45"), ("source=composed", "source=native"),
                         ("admitted=1", "admitted=0"), ("draws=2", "draws=0"),
                         ("jitter=(0,0)", "jitter=(0,1)"), ("reset=1", "reset=0"),
                         ("present=11/12 result=0", "present=11/12 result=-1")):
            with self.subTest(old=old):
                log.write_text(original.replace(old, new))
                with self.assertRaises(ValueError):
                    compare([self.ref, self.trial])
