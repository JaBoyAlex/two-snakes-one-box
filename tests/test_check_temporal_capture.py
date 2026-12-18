from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_temporal_capture import check_guest_intervals, check_scene_means, compare, compare_live, main, measure_motion, motion_report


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

    def test_single_export_reports_only_scene_checks_and_live_still_requires_trials(self):
        (self.ref / "0-gpu-pre.rgba").write_bytes(bytes(16))
        with patch.object(sys, "argv", ["check", "--max-mean-shift", "1", str(self.ref)]):
            with redirect_stdout(StringIO()) as report:
                main()
            self.assertIn("checked against their scene inputs", report.getvalue())
            self.assertNotIn("matched composites", report.getvalue())
        for flags in ([], ["--live"], ["--live", "--max-mean-shift", "1", str(self.trial)]):
            with patch.object(sys, "argv", ["check", *flags, str(self.ref)]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)

    def test_pre_hud_mean_shift_checks_all_modes_at_their_output_scale(self):
        for folder, pixels in ((self.ref, 4), (self.trial, 1)):
            (folder / "0-before.rgba").write_bytes(bytes([10, 20, 30, 255]))
            (folder / "0-gpu-pre.rgba").write_bytes(bytes([10, 20, 30, 0]) * pixels)
        with redirect_stdout(StringIO()) as report:
            compare([self.ref, self.trial], max_mean_shift=0)
            self.assertEqual(report.getvalue().count("pre-HUD mean RGB shift"), 2)
            (self.trial / "0-gpu-pre.rgba").write_bytes(bytes([10, 18, 31, 0]))
            with self.assertRaisesRegex(ValueError, "trial.*exceeds"):
                compare([self.ref, self.trial], max_mean_shift=1)
            for invalid in (float("nan"), float("inf"), -1, 256):
                with self.assertRaisesRegex(ValueError, "finite mean shift"):
                    compare([self.ref, self.trial], max_mean_shift=invalid)

    def test_local_shifts_can_cancel_across_the_frame(self):
        scene = bytes([50, 40, 20, 255]) * 6
        pre = self.ref / "0-gpu-pre.rgba"
        # Three columns split into tiles one and two source pixels wide, scaled 2x.
        row = bytes([70, 40, 20, 0]) * 2 + bytes([40, 40, 20, 0]) * 4
        pre.write_bytes(row * 4)
        with redirect_stdout(StringIO()):
            check_scene_means(self.ref, 0, scene, (3, 2), (6, 4), 0, 1)
            with self.assertRaisesRegex(ValueError, r"tile=\(0,0\).*20[.]00000.*exceeds"):
                check_scene_means(self.ref, 0, scene, (3, 2), (6, 4), 19, 2)
            check_scene_means(self.ref, 0, scene, (3, 2), (6, 4), 20, 2)
            pre.write_bytes(row * 2 + bytes([50, 40, 20, 0]) * 10 + bytes([50, 40, 104, 0]) * 2)
            with self.assertRaisesRegex(ValueError, r"tile=\(1,1\).*21[.]00000"):
                check_scene_means(self.ref, 0, scene, (3, 2), (6, 4), 20, 2)
        with self.assertRaisesRegex(ValueError, "uniform integer"):
            check_scene_means(self.ref, 0, scene, (3, 2), (6, 2), 1, 2)

    def test_mean_grid_needs_a_limit_and_nonempty_tiles(self):
        for flags, code in ((["--mean-grid", "2"], 2),
                            (["--mean-grid", "0", "--max-mean-shift", "1"], 2),
                            (["--mean-grid", "2", "--max-mean-shift", "1"], 1)):
            with patch.object(sys, "argv", ["check", *flags, str(self.ref)]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, code)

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

    def test_subpixel_jitter_and_motion_use_the_same_interior_pixels(self):
        # A horizontal ramp, with a half-pixel jitter offset and one pixel of motion.
        prior = bytes([c for _ in range(3) for x in range(7) for c in (10 * x,) * 4])
        current = bytes([45] * len(prior))
        vectors = bytearray(7 * 3 * 8)
        for pixel in (7, 10):
            vectors[8 * pixel:8 * (pixel + 1)] = pack("<4e", 1, 0, 1, 0)
        self.assertEqual(measure_motion(prior, current, vectors, (7, 3), (0.5, 0)),
                         (2, 1, (10.0, 0.0, 20.0)))

    def test_moving_regions_retain_full_scene_coordinates_and_reject_bad_alignment(self):
        frame, = compare([self.ref, self.trial])
        first = replace(frame, extent=(7, 3), jitter=(0.5, 0))
        second = replace(frame, extent=(7, 3), reset=0, tick=120)
        prior = bytes([c for _ in range(3) for x in range(7) for c in (10 * x,) * 4])
        for index, color in enumerate((prior, bytes([45] * len(prior)))):
            (self.ref / f"{index}-before.rgba").write_bytes(color)
            (self.ref / f"{index}-before.depth").write_bytes(bytes(7 * 3 * 4))
            (self.ref / f"{index}-before.motion16").write_bytes(bytes(7 * 3 * 8))
        vectors = self.ref / "1-before.motion16"
        box = (1, 3, 1, 1, 1)
        with redirect_stdout(StringIO()) as report:
            for vx, error in ((1, None), (-1, "did not improve"), (0, "No eligible")):
                vectors.write_bytes(bytes(80) + pack("<4e", vx, 0, 1, 0) + bytes(80))
                if error:
                    with self.assertRaisesRegex(ValueError, error):
                        motion_report(self.ref, [first, second], [box])
                else:
                    motion_report(self.ref, [first, second], [box])
                    self.assertIn("region=[3, 1, 1, 1] valid=1 moving=1", report.getvalue())
                    self.assertIn("projected 0.0000", report.getvalue())
            for region in ((0, 1, 1, 1, 1), (2, 1, 1, 1, 1), (1, -1, 0, 1, 1),
                           (1, 1, 1, 0, 1), (1, 6, 2, 2, 1), (1, 6, 2, 1, 2)):
                with self.subTest(region=region), self.assertRaisesRegex(ValueError, "[Mm]otion region"):
                    motion_report(self.ref, [first, second], [region])

    def test_identical_invalid_inputs_are_not_valid_motion_evidence(self):
        for suffix, data, error in (
                ("before.motion16", pack("<4e", 1, 0, 1, 0), "reset frame"),
                ("before.motion16", pack("<4e", float("inf"), 0, 0, 0), "Invalid motion"),
                ("before.motion16", pack("<4e", 0, 0, 0.5, 0), "Invalid motion"),
                ("before.depth", pack("<f", float("nan")), "Invalid scene depth"),
                ("before.depth", pack("<f", 1.01), "Invalid scene depth")):
            with self.subTest(data=data):
                for folder in (self.ref, self.trial):
                    (folder / f"0-{suffix}").write_bytes(data)
                frames = compare([self.ref, self.trial])
                with self.assertRaisesRegex(ValueError, error):
                    motion_report(self.ref, frames)

    def test_native_stage_requires_unique_present_in_each_visit_and_no_admission(self):
        logs = [folder / "runtime.log" for folder in (self.ref, self.trial)]
        for path in logs:
            with path.open("a") as trace:
                trace.write("""
[transition audit] source=8 tick=120 stage=movie event=1 camera=1 size=1x1
[temporal guard] source=8 generation=1 stage=movie reason=camera-cut
""")
        with redirect_stdout(StringIO()) as report:
            compare_live(logs, native_stage="movie")
            self.assertEqual(report.getvalue().count("presented_ticks=1 presented_cuts=1"), 2)
            with self.assertRaisesRegex(ValueError, "temporal processing"):
                compare_live(logs, native_stage="room")
            with self.assertRaisesRegex(ValueError, "missing native stage"):
                compare_live(logs, native_stage="other")
            with logs[1].open("a") as trace:
                trace.write("\n[transition audit] source=9 tick=130 stage=room event=1 camera=1 size=1x1")
                trace.write("\n[transition audit] source=10 tick=140 stage=movie event=1 camera=1 size=1x1")
            with self.assertRaisesRegex(ValueError, "movie visit 2"):
                compare_live(logs, native_stage="movie")

    def test_centered_resets_after_native_gap(self):
        log = self.ref / "runtime.log"
        with log.open("a") as trace:
            trace.write("""
[transition audit] source=9 tick=120 stage=room event=0 camera=1 size=1x1
[DLSS probe] dispatch=1 reset=1 output=2x2 near=1 jitter=(0,0)
[GPU HUD] frame=1 mirrored indexed draws=2 size=2x2
[temporal guard] source=9 stage=room capture=1 admitted=1
[GPU XFB] presenter selected frame=1 id=45 source=composed size=2x2
""")
        args = ["check", "--live", "--centered-resets", str(log)]
        with redirect_stdout(StringIO()), patch.object(sys, "argv", args):
            main()
            log.write_text(log.read_text().replace("near=1 jitter=(0,0)\n[GPU HUD] frame=1",
                                                   "near=1 jitter=(-0.25,0.166667)\n[GPU HUD] frame=1"))
            with redirect_stderr(StringIO()) as message, self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, 1)
            self.assertIn("reset frame 1 at tick 120", message.getvalue())
        with redirect_stderr(StringIO()), patch.object(sys, "argv", ["check", "--centered-resets", str(log)]):
            with self.assertRaises(SystemExit) as error:
                main()
            self.assertEqual(error.exception.code, 2)

    def test_jitter_queries_follow_output_scale_phase_and_centered_resets(self):
        logs = [folder / "runtime.log" for folder in (self.ref, self.trial)]
        for path, scale, count in zip(logs, (2, 1), (32, 8)):
            size = f"{scale}x{scale}"
            with path.open("a") as trace:
                trace.write(f"""
[transition audit] source=8 tick=120 stage=room event=0 camera=1 size=1x1
[fsr audit] jitter phase=1/{count} pixels=(-0.25,0.166667)
[DLSS probe] dispatch=1 reset=0 output={size} near=1 jitter=(-0.25,0.166667)
[GPU HUD] frame=1 mirrored indexed draws=2 size={size}
[temporal guard] source=8 stage=room capture=1 admitted=1
[GPU XFB] presenter selected frame=1 id=45 source=composed size={size}
""")
        with redirect_stdout(StringIO()) as report:
            compare_live(logs, check_jitter=True)
            self.assertEqual(report.getvalue().count("centered_resets=1"), 2)
            with patch.object(sys, "argv", ["check", "--live", "--check-jitter", str(logs[0])]):
                main()
            with patch.object(sys, "argv", ["check", "--live", "--check-jitter", "--min-shared-cuts",
                                            "1", str(logs[0])]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit):
                    main()
            original = logs[1].read_text()
            for old, new, error in (
                    ("phase=1/8", "phase=1/32", "wrong jitter phase"),
                    ("phase=1/8", "phase=0/8", "wrong jitter phase"),
                    ("jitter phase=", "missing phase=", "missing jitter query"),
                    ("jitter=(-0.25", "jitter=(0.25", "jitter offset mismatch"),
                    ("0.166667", "0.25", "jitter offset mismatch")):
                with self.subTest(old=old, new=new):
                    logs[1].write_text(original.replace(old, new))
                    with self.assertRaisesRegex(ValueError, error):
                        compare_live(logs, check_jitter=True)

    def test_live_sequence_cannot_bridge_an_unmatched_composite_in_any_run(self):
        logs = [self.ref, self.trial, self.ref]
        template, = compare([self.ref, self.trial])
        def sequence(*ticks):
            return [replace(template, tick=t, xfb=t, reset=0) for t in ticks]

        runs = [sequence(10, 20, 30, 40), sequence(10, 15, 20, 30, 40), sequence(10, 20, 30, 35, 40)]
        for order in (runs, runs[::-1]):
            with redirect_stdout(StringIO()) as report:
                with patch("check_temporal_capture.read_capture", side_effect=order):
                    compare_live(logs, min_shared_run=2)
                self.assertIn("2 consecutive composites, ticks 20 to 30", report.getvalue())
                with patch("check_temporal_capture.read_capture", side_effect=order):
                    with self.assertRaisesRegex(ValueError, "consecutive shared composites, found 2"):
                        compare_live(logs, min_shared_run=3)

    def test_shared_cut_window_requires_adjacent_sources_and_stable_history(self):
        template, = compare([self.ref, self.trial])
        frames = [replace(template, source=i, tick=10*i, cut=i in (1, 5), reset=int(i in (0, 1, 5)))
                  for i in range(8)]
        trial = [replace(frame, source=i+50) for i, frame in enumerate(frames)]

        def check(first, second, minimum=2):
            with redirect_stdout(StringIO()), patch("check_temporal_capture.read_capture",
                                                    side_effect=[first, second]):
                compare_live([self.ref, self.trial], min_shared_cuts=minimum, cut_window=(1, 2))

        check(frames, trial)
        for index in (0, 2, 3, 4, 6, 7):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "found 1"):
                check(frames, trial[:index] + trial[index+1:])
        gap = [replace(f, source=f.source + (i >= 1)) for i, f in enumerate(trial)]
        check(frames, gap, minimum=1)
        with self.assertRaisesRegex(ValueError, "found 1"):
            check(frames, gap)
        for changes in ({"reset": 1}, {"stage": "next"}):
            changed = frames.copy()
            changed[2] = replace(changed[2], **changes)
            with self.assertRaisesRegex(ValueError, "found 1"):
                check(changed, changed)

    def test_cut_window_cli_requires_live_trials_and_positive_counts(self):
        for args in (["ref", "trial", "--cut-window", "1", "1"],
                     ["--live", "ref", "--cut-window", "1", "1"],
                     ["--live", "ref", "trial", "--cut-window", "0", "1"]):
            with patch.object(sys, "argv", ["check", *args]), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)

    def test_cut_window_cli_rejects_isolated_cut_without_explicit_minimum(self):
        template, = compare([self.ref, self.trial])
        frames = [replace(template, tick=i, source=i, cut=i == 1, reset=int(i < 2)) for i in range(4)]
        for length in (2, 3):
            argv = ["check", "--live", "ref", "trial", "--cut-window", "1", str(length)]
            with patch.object(sys, "argv", argv), patch("check_temporal_capture.read_capture", return_value=frames):
                with redirect_stdout(StringIO()) as report, redirect_stderr(StringIO()) as errors:
                    if length == 2:
                        main()
                        self.assertIn("Shared camera cut windows: 1 (frames before=1, after=2)", report.getvalue())
                    else:
                        with self.assertRaises(SystemExit):
                            main()
                        self.assertIn("found 0", errors.getvalue())

    def test_provider_intervals_use_guest_ticks_and_restart_at_cuts(self):
        frame, = compare([self.ref, self.trial])
        frames = [frame, replace(frame, tick=frame.tick + 9722000, reset=0),
                  replace(frame, tick=frame.tick + 30000000, cut=True, reset=1)]
        trace = ("[fsr audit] dispatch=0 reset=1 dispatch_tick=65 elapsed_ms=16.666666\n"
                 "[fsr audit] dispatch=1 reset=0 dispatch_tick=9720065 elapsed_ms=20\n"
                 "[DLSS probe] dispatch=2 reset=1 dispatch_tick=29999200 elapsed_ms=16.666666\n")
        with redirect_stdout(StringIO()) as report:
            check_guest_intervals(self.ref, trace, frames)
            self.assertIn("guest_intervals=1 range_ms=20.000000", report.getvalue())
        for value in ("16.666666", "nan", "inf", "0", "-20"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "frame 1 expected"):
                check_guest_intervals(self.ref, trace.replace("=20", "=" + value), frames)
        for invalid in ("99", "9722101"):
            with self.assertRaisesRegex(ValueError, "outside the source frame"):
                check_guest_intervals(self.ref, trace.replace("9720065", invalid), frames)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            check_guest_intervals(self.ref, trace.replace(" elapsed_ms=20", ""), frames)

    def test_matching_present_ticks_can_hide_different_provider_times(self):
        frame, = compare([self.ref, self.trial])
        paths = [self.ref, self.trial]
        sample = replace(frame, reset=0, dispatch_tick=95, elapsed_ms=17.5)
        with redirect_stdout(StringIO()):
            for changed, error in ((replace(sample, dispatch_tick=96), "dispatch_tick differs"),
                                   (replace(sample, elapsed_ms=17.4), "elapsed_ms differs"),
                                   (frame, "missing nonreset")):
                with patch("check_temporal_capture.read_capture", side_effect=[[sample], [changed]]):
                    with self.assertRaisesRegex(ValueError, error):
                        compare_live(paths, match_intervals=True)

    def test_live_cuts_must_reset_and_match_at_the_same_tick(self):
        logs = [folder / "runtime.log" for folder in (self.ref, self.trial)]
        for path in logs:
            for image in path.parent.glob("0-*"):
                image.unlink()
            size = "2x2" if path == logs[0] else "1x1"
            with path.open("a") as trace:
                trace.write(f"""
[transition audit] source=8 tick=120 stage=room event=0 camera=1 size=1x1
[temporal guard] source=8 generation=1 stage=room reason=camera-cut
[fsr audit] dispatch=1 reset=1 output={size} near=1 jitter=(0,0)
[GPU HUD] frame=1 mirrored indexed draws=2 size={size}
[temporal guard] source=8 stage=room capture=1 admitted=1
[GPU XFB] presenter selected frame=1 id=45 source=composed size={size}
""")
        with redirect_stdout(StringIO()) as report:
            compare_live(logs, min_shared_cuts=1)
            self.assertIn("shared_cuts=1", report.getvalue())
            trial = logs[1].read_text()
            for old, new, error in (
                    ("dispatch=1 reset=1", "dispatch=1 reset=0", "missing history reset"),
                    ("reason=camera-cut", "reason=room-change", "cut differs"),
                    ("draws=2", "draws=3", "draws differs"),
                    ("tick=120", "tick=121", "found 0")):
                with self.subTest(old=old):
                    logs[1].write_text(trial.replace(old, new))
                    with self.assertRaisesRegex(ValueError, error):
                        compare_live(logs, min_shared_cuts=1)
