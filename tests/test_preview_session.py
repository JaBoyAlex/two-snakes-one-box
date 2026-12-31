import io
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_session import (PreviewDisplayStartupError, PreviewSession, display_environment,
                             fixed_refresh_vsync, monitor_probe_arguments, producer_environment,
                             session_environment)


class PreviewSessionTests(unittest.TestCase):
    def test_scale_is_shared_and_not_inherited(self):
        base = {"TSOB_CAPTURE_SCALE": "3"}
        for scale in (1, 2):
            env = session_environment(base, Path("test"), "bus", 74889, True, scale)
            self.assertEqual(display_environment(env, True, "auto")["TSOB_CAPTURE_SCALE"], str(scale))
            self.assertEqual(producer_environment(env, True)["TSOB_CAPTURE_SCALE"], str(scale))
        for invalid in (True, 0, "2", 3):
            with self.assertRaises(ValueError):
                session_environment(base, Path("test"), "bus", 74889, True, invalid)

    def test_preview_uses_runtime_jit_profile_only_for_producer(self):
        env = session_environment({}, Path("test"), "bus", 165000, True)
        producer = producer_environment(env, True)
        self.assertNotIn("STATICRECOMP_PROFILE_FALLBACK_RANGES", env)
        self.assertNotIn("STATICRECOMP_FALLBACK_RANGES", producer)
        self.assertNotIn("TSOB_PREVIEW_RESTART_EVENT", env)
        self.assertEqual(producer["TSOB_PREVIEW_RESTART_EVENT"], "1")
        self.assertNotIn("TSOB_PREVIEW_DETERMINISTIC_FIFO", env)
        self.assertEqual(producer["TSOB_PREVIEW_DETERMINISTIC_FIFO"], "1")
        self.assertEqual(producer_environment(env, False)["TSOB_PREVIEW_DETERMINISTIC_FIFO"], "1")
        self.assertEqual(producer["STATICRECOMP_PROFILE_FALLBACK_RANGES"].split(","), [
            "80003100-80020000", "80025090-8002515c", "80025220-800252a4",
            "80025c04-80025fd8", "80030000-8004be00",
        ])
        self.assertIn("TSOB_QA_STATE_CHECKSUMS", producer)
        self.assertNotIn("TSOB_QA_WINDOWS_AUDIO", producer)

    def test_only_scripted_hidden_producer_relinquishes_manual_input(self):
        for hidden in (True, False):
            env = session_environment({}, Path("test"), "bus", 165000, hidden)
            for scripted in (True, False):
                producer = producer_environment(env, hidden, scripted_input=scripted)
                if hidden and scripted:
                    self.assertNotIn("TSOB_MANUAL_INPUT_BUS", producer)
                    self.assertIn("TSOB_QA_STATE_CHECKSUMS", producer)
                else:
                    self.assertEqual(producer["TSOB_MANUAL_INPUT_BUS"], "bus-input")
                self.assertEqual(env["TSOB_MANUAL_INPUT_BUS"], "bus-input")
                self.assertEqual(display_environment(env, hidden, "auto")["TSOB_MANUAL_INPUT_BUS"],
                                 "bus-input")

    def test_neutral_preview_uses_separate_session_local_mapping(self):
        for bus in ("first", "second"):
            env = session_environment({}, Path("test"), bus, 165000, True)
            producer = producer_environment(env, True, scripted_input=True, neutral_input=True)
            self.assertEqual(producer["TSOB_MANUAL_INPUT_BUS"], bus + "-input-neutral")
            self.assertEqual(display_environment(env, True, "auto")["TSOB_MANUAL_INPUT_BUS"],
                             bus + "-input")
            self.assertNotIn("TSOB_MANUAL_INPUT_BUS",
                             producer_environment(env, True, scripted_input=True))
            for hidden, scripted in ((False, False), (False, True), (True, False)):
                with self.assertRaises(ValueError):
                    producer_environment(env, hidden, scripted_input=scripted, neutral_input=True)

    def test_visible_audio_does_not_apply_probe_volume(self):
        base = {"TSOB_QA_WINDOWS_AUDIO": "1", "TSOB_PREVIEW_WINDOWS_AUDIO": "1"}
        for hidden in (True, False):
            env = session_environment(base, Path("test"), "bus", 165000, hidden)
            producer = producer_environment(env, hidden)
            self.assertNotIn("TSOB_QA_WINDOWS_AUDIO", producer)
            self.assertNotIn("TSOB_PREVIEW_WINDOWS_AUDIO", env)
            self.assertEqual(producer.get("TSOB_PREVIEW_WINDOWS_AUDIO"), None if hidden else "1")

    def test_isolate_rate_and_visibility(self):
        base = {"PATH": "tools", "TSOB_PLAYTEST_HIDE_WINDOW": "1", "TSB_TEST_FIFO_SINGLE_POSE": "1"}
        env = session_environment(base, Path("test"), "bus", 165000, False)
        self.assertEqual(env["PATH"], "tools")
        self.assertEqual(env["TSOB_TEST_POSE_BUDGET_CLOCK"], "165000")
        self.assertNotIn("TSOB_PLAYTEST_HIDE_WINDOW", env)
        self.assertNotIn("TSB_TEST_FIFO_SINGLE_POSE", env)
        self.assertNotIn("TSOB_QA_WINDOWS_AUDIO", base)
        hidden = session_environment(base, Path("test"), "bus", 119880, True)
        self.assertEqual(hidden["TSB_TEST_FIFO_SINGLE_POSE"], "1")
        self.assertEqual(hidden["TSOB_MANUAL_TEST_SILENT"], "1")

    def test_display_mode_is_local_to_the_compositor(self):
        flag = "TSB_COMPOSE_MONITOR_SIZE"
        for launcher in ("desktop", "bigpicture"):
            for hidden in (False, True):
                base = {flag: "1", "RECOMPLAUNCHER_MODE": launcher}
                env = session_environment(base, Path("test"), "bus", 165000, hidden)
                for mode, expected in (("auto", launcher == "bigpicture"), ("true", True),
                                       ("false", False)):
                    with self.subTest(launcher=launcher, hidden=hidden, mode=mode):
                        display = display_environment(env, hidden, mode)
                        self.assertEqual(flag in display, expected)
                        self.assertEqual("TSOB_CONTINUOUS_TRACE" in display, hidden)
                        self.assertEqual(display["TSOB_TEST_ENABLE_VARIABLE_REFRESH"], "1")
                        self.assertNotIn(flag, env)
                        self.assertNotIn(flag, producer_environment(env, hidden))

    def test_monitor_probe_matches_saved_display_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "Dolphin.ini"
            self.assertEqual(monitor_probe_arguments(config), ["primary"])
            config.write_text("[Display]\nRenderWindowMonitor = DISPLAY2\n", encoding="utf-8-sig")
            self.assertEqual(monitor_probe_arguments(config), ["DISPLAY2"])
            config.write_text("[Display]\nRenderWindowMonitor = last\n"
                              "RenderWindowXPos = -1500\nRenderWindowYPos = 660\n", encoding="utf-8")
            self.assertEqual(monitor_probe_arguments(config), ["last", "-1500", "660"])
            config.write_text("[Display]\nRenderWindowMonitor = last\n"
                              "RenderWindowXPos = 4294967295\n", encoding="utf-8")
            self.assertEqual(monitor_probe_arguments(config), ["primary"])

    def test_fps_preference_is_local_to_the_compositor(self):
        flag = "TSB_COMPOSE_HIDE_FPS"
        env = session_environment({flag: "1"}, Path("test"), "bus", 165000, False)
        self.assertNotIn(flag, display_environment(env, False, "auto"))
        self.assertEqual(display_environment(env, False, "auto", show_fps=False)[flag], "1")
        self.assertNotIn(flag, producer_environment(env, False))

    def test_saved_vsync_only_affects_the_compositor(self):
        flag = "TSB_COMPOSE_FIXED_VSYNC_OFF"
        env = session_environment({flag: "1"}, Path("test"), "bus", 165000, False)
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / "GFX.ini"
            self.assertTrue(fixed_refresh_vsync(config))
            for value, enabled in (("False", False), ("True", True), ("invalid", True)):
                with self.subTest(value=value):
                    config.write_text(f"[Hardware]\nVSync = {value}\n", encoding="utf-8-sig")
                    vsync = fixed_refresh_vsync(config)
                    self.assertEqual(vsync, enabled)
                    display = display_environment(env, False, "auto", vsync=vsync)
                    self.assertEqual(flag in display, not enabled)
                    self.assertEqual(display["TSOB_TEST_ENABLE_VARIABLE_REFRESH"], "1")
                    self.assertNotIn(flag, producer_environment(env, False))

    def test_incomplete_install_never_launches_display(self):
        with tempfile.TemporaryDirectory() as tmp, patch("preview_session.subprocess.Popen") as spawn:
            with self.assertRaises(FileNotFoundError):
                with PreviewSession(Path(tmp), Path(tmp), "GGSEA4", {}, io.StringIO()):
                    self.fail()
            spawn.assert_not_called()

    def test_shader_damage_and_standard_refresh_fall_back_before_startup(self):
        with tempfile.TemporaryDirectory() as tmp, patch("preview_session.windows_kernel") as kernel, \
                patch("preview_session.subprocess.CREATE_NO_WINDOW", 0, create=True), \
                patch("preview_session.subprocess.check_output") as probe, \
                patch("preview_session.subprocess.Popen") as spawn:
            root = Path(tmp)
            for name in ("moderngekko-run.exe", "tsob-compositor.exe", "worker.exe"):
                (root / name).write_bytes(b"exe")
            seed = root / "worker-shaders"
            seed.mkdir()
            data = b"DCAC\x04\x00\x01\x00" + b"a" * 40 + struct.pack("<II4sI", 4, 1, b"DXBC", 1)
            for stage in ("gs", "uber-vs", "uber-ps"):
                path = seed / f"D3D-sm40-{stage}-24612340.cache"
                path.write_bytes(data)

            def start():
                with PreviewSession(root, root, "GGSEA4", {}, io.StringIO()):
                    self.fail("unexpected preview launch")

            path.unlink()
            with self.assertRaises(FileNotFoundError):
                start()
            for damaged in (b"", data[:-1], data.replace(b"a" * 40, b"b" * 40)):
                path.write_bytes(damaged)
                with self.assertRaises(ValueError):
                    start()
            probe.assert_not_called()
            path.write_bytes(data)
            for rate in ("60,1,60000,DISPLAY1", "60000,1001,59940,DISPLAY1", "0,0,0,DISPLAY1"):
                probe.return_value = rate
                with self.assertRaisesRegex(ValueError, "No high-refresh target"):
                    start()
            kernel.assert_not_called()
            spawn.assert_not_called()

    def test_close_requests_orderly_stop_before_worker_start(self):
        with tempfile.TemporaryDirectory() as tmp, patch("preview_session.time.sleep"):
            control = Path(tmp)
            (control / "commands").mkdir()
            (control / "status.txt").write_text("frame_count=10\n")
            session = PreviewSession(control, control, "GGSEA4", {}, io.StringIO(), control)
            session.kernel = Mock()
            session.stopped = 1
            session.display = Mock(returncode=0)
            session.display.poll.return_value = 0
            session.workers = Mock(processes=[])
            game = Mock(returncode=0)
            request = control / "commands/preview-stop.txt"

            def finish():
                if game.poll.call_count == 1:
                    return None
                self.assertEqual(request.read_text(), "command=stop\n")
                return 0

            game.poll.side_effect = finish
            self.assertEqual(session.wait(game), 0)
            session.workers.start.assert_not_called()
            session.kernel.SetEvent.assert_called_once_with(1)
            self.assertFalse(request.exists())
            game.terminate.assert_not_called()

    def test_display_error_can_retry_only_before_the_first_frame(self):
        for frames in (0, 1):
            with self.subTest(frames=frames), tempfile.TemporaryDirectory() as tmp, \
                    patch("preview_session.time.sleep"):
                control = Path(tmp)
                commands = control / "commands"
                commands.mkdir()
                (control / "status.txt").write_text(f"frame_count={frames}\n", encoding="ascii")
                (commands / "next-input.txt").write_text("command=pause\n", encoding="ascii")
                session = PreviewSession(control, control, "GGSEA4", {}, io.StringIO(), control)
                session.kernel = Mock()
                session.stopped = 1
                session.display = Mock(returncode=4)
                session.display.poll.return_value = 4
                session.workers = Mock(processes=[])
                game = Mock(returncode=0)
                game.poll.side_effect = [None, 0]
                with self.assertRaisesRegex(OSError, "Preview display exited with code 4") as failure:
                    session.wait(game)
                self.assertEqual(isinstance(failure.exception, PreviewDisplayStartupError), frames == 0)
                self.assertFalse((commands / "preview-stop.txt").exists())
                self.assertTrue((commands / "next-input.txt").is_file())
                session.workers.close.assert_called_once()
                game.terminate.assert_not_called()

    def test_producer_startup_error_clears_stop_request_before_fallback(self):
        with tempfile.TemporaryDirectory() as tmp, patch("preview_session.time.sleep"):
            control = Path(tmp)
            commands = control / "commands"
            commands.mkdir()
            user_command = commands / "input.txt"
            user_command.write_text("command=pause\n")
            session = PreviewSession(control, control, "GGSEA4", {}, io.StringIO(), control)
            session.kernel = Mock()
            session.stopped = 1
            session.display = Mock(returncode=4)
            session.display.poll.return_value = 4
            session.workers = Mock(processes=[])
            game = Mock(returncode=3)
            game.poll.side_effect = [None, 3]
            self.assertEqual(session.wait(game), 3)
            self.assertFalse((commands / "preview-stop.txt").exists())
            self.assertEqual(user_command.read_text(), "command=pause\n")

    def test_worker_failures_fail_automation_after_drain_but_preserve_visible_play(self):
        for hidden in (False, True):
            with self.subTest(hidden=hidden):
                log = io.StringIO()
                session = PreviewSession(Path(), Path(), "GGSEA4", {}, log, hidden=hidden)
                session.kernel = Mock()
                session.stopped = 1
                session.display = Mock(returncode=0)
                late = Mock(returncode=None)
                session.workers = Mock(processes=[None, late])
                session.workers.close.side_effect = lambda: setattr(late, "returncode", -1073740940)
                game = Mock(returncode=0)
                game.poll.return_value = 0
                if hidden:
                    with self.assertRaisesRegex(OSError, "Replay worker failure"):
                        session.wait(game)
                else:
                    self.assertEqual(session.wait(game), 0)
                session.display.wait.assert_called_once()
                self.assertIn("lane 1 failed to start", log.getvalue())
                self.assertIn("lane 2 exited with 0xC0000374", log.getvalue())
                game.terminate.assert_not_called()

    def test_replay_supervision_failure_keeps_game_running_until_exit(self):
        for hidden, game_code in ((False, 0), (True, 0), (True, 0xC0000005)):
            with self.subTest(hidden=hidden, game_code=game_code), tempfile.TemporaryDirectory() as tmp, \
                    patch("preview_session.time.sleep"):
                log = io.StringIO()
                session = PreviewSession(Path(), Path(), "GGSEA4", {}, log, Path(tmp), hidden=hidden)
                session.kernel = Mock()
                session.stopped = 1
                session.display = Mock(returncode=0)
                session.display.poll.return_value = None
                session.workers = Mock(processes=[Mock(returncode=0)])
                session.workers.poll.side_effect = OSError("Cannot reserve replacement ring")
                game = Mock(returncode=game_code)
                game.poll.side_effect = [None, None, game_code]
                if hidden and game_code == 0:
                    with self.assertRaisesRegex(OSError, "Cannot reserve replacement ring"):
                        session.wait(game)
                else:
                    self.assertEqual(session.wait(game), game_code)
                session.workers.poll.assert_called_once()
                session.workers.close.assert_called_once()
                session.display.wait.assert_called_once()
                self.assertIn("Replay stream supervision failed", log.getvalue())
                self.assertEqual(game.poll.call_count, 3)
                game.terminate.assert_not_called()

    def test_reused_status_does_not_control_startup_failure(self):
        for fresh_frame in (False, True):
            with self.subTest(fresh_frame=fresh_frame), tempfile.TemporaryDirectory() as tmp, \
                    patch("preview_session.time.sleep"):
                control = Path(tmp)
                (control / "commands").mkdir()
                status = control / "status.txt"
                status.write_text("frame_count=100\n", encoding="ascii")
                session = PreviewSession(control, control, "GGSEA4", {}, io.StringIO(), control)
                session.status_before_launch = status.stat().st_mtime_ns
                self.assertEqual(session.status("frame_count"), 0)
                if fresh_frame:
                    status.write_text("frame_count=1\n", encoding="ascii")
                    timestamp = session.status_before_launch + 2_000_000_000
                    os.utime(status, ns=(timestamp, timestamp))
                session.kernel = Mock()
                session.stopped = 1
                session.display = Mock(returncode=4)
                session.display.poll.return_value = 4
                session.workers = Mock(processes=[])
                game = Mock(returncode=0)

                def finish():
                    if game.poll.call_count == 1:
                        return None
                    if fresh_frame:
                        status.write_text("frame_count=0\n", encoding="ascii")
                    return 0

                game.poll.side_effect = finish
                with self.assertRaisesRegex(OSError, "Preview display exited with code 4") as failure:
                    session.wait(game)
                self.assertEqual(isinstance(failure.exception, PreviewDisplayStartupError), not fresh_frame)
                session.workers.start.assert_not_called()
