import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_streams import CommandRing, ReplayStreams, windows_kernel
from preview_worker import ReplayWorkers, launch_worker


class PreviewStreamTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.first = self.root / "late"
        self.first.mkdir()
        self.future = self.root / "restore-2"
        self.kernel = Mock()
        self.kernel.CreateEventW.side_effect = lambda *args: args[-1]
        self.reserve = Mock(side_effect=lambda *args: Mock(**{"restart_requested.return_value": False}))
        self.streams = ReplayStreams(self.first, "bus", (1, 2), self.kernel, self.reserve)
        self.addCleanup(self.streams.close)
        self.workers = [Mock(), Mock()]
        for worker in self.workers:
            worker.poll.return_value = None

    def request(self):
        self.streams.reservation.restart_requested.return_value = True
        self.streams.poll(self.workers)

    def test_wait_for_restart_does_not_spin_while_readers_attach(self):
        ring = self.streams.reservation
        self.streams.wait_for_restart()
        ring.restart_requested.assert_called_once_with(30)
        self.request()
        ring.restart_requested.reset_mock()
        with patch("preview_streams.time.sleep") as sleep:
            for _ in range(6):
                self.streams.wait_for_restart()
            self.assertEqual([call.args[0] for call in sleep.call_args_list],
                             [.004] * 4 + [.03] * 2)
        ring.restart_requested.assert_not_called()

    def test_live_readers_must_attach_before_releasing_old_ring(self):
        first = self.streams.reservation
        self.request()
        self.reserve.assert_called_with(self.kernel, "bus-restore-2")
        self.assertTrue((self.future / "stream-ready").is_file())
        second = self.streams.next_reservation
        (self.future / "consumer-ready-1").touch()
        self.streams.poll(self.workers)
        self.assertFalse((self.future / "capture-ready").exists())
        first.close.assert_not_called()
        (self.future / "consumer-ready-2").touch()
        self.streams.poll(self.workers)
        self.assertTrue((self.future / "capture-ready").is_file())
        self.assertIs(self.streams.reservation, second)
        self.assertEqual(self.streams.generation, 2)
        first.close.assert_called_once()
        second.close.assert_not_called()

    def test_lost_reader_signaled_on_both_rings_before_capture(self):
        self.workers[1].poll.return_value = 3
        self.request()
        (self.future / "consumer-ready-1").touch()
        self.kernel.SetEvent.side_effect = lambda _: not (self.future / "capture-ready").exists()
        self.streams.poll(self.workers)
        self.kernel.SetEvent.assert_called_with("bus-restore-2-detached-pose-2")
        self.assertEqual(self.streams.lanes, (1,))
        self.assertEqual(self.streams.generation, 2)
        self.assertTrue((self.future / "capture-ready").exists())

    def test_no_live_reader_can_enable_a_replacement(self):
        self.request()
        for lane in (1, 2):
            (self.future / f"consumer-ready-{lane}").touch()
        for worker in self.workers:
            worker.poll.return_value = 0
        self.streams.poll(self.workers)
        self.assertFalse((self.future / "capture-ready").exists())
        self.assertEqual(self.streams.generation, 1)
        with patch("preview_streams.time.sleep") as sleep:
            self.streams.wait_for_restart()
        sleep.assert_called_once_with(.03)

    def test_stuck_reader_cannot_hold_up_live_peer_after_retirement(self):
        self.request()
        ring = self.streams.reservation
        ring.snapshot.return_value = (16, 1, -1, 15) + (0,) * 32
        clock_ns = 1_000_000
        guest_tick = 1
        with patch("preview_streams.time.monotonic_ns", side_effect=lambda: clock_ns):
            for _ in range(70):
                self.streams.poll(self.workers, lambda: guest_tick)
                guest_tick += 48_600_000
                clock_ns += 100_000_000
            self.workers[0].terminate.assert_not_called()
            (self.future / "consumer-ready-2").touch()
            for _ in range(70):
                self.streams.poll(self.workers, lambda: guest_tick)
                clock_ns += 100_000_000
            self.workers[0].terminate.assert_not_called()
            for _ in range(61):
                guest_tick += 48_600_000
                self.streams.poll(self.workers, lambda: guest_tick)
                clock_ns += 100_000_000
        self.workers[0].terminate.assert_called_once()
        self.workers[1].terminate.assert_not_called()
        self.kernel.SetEvent.assert_not_called()
        self.assertFalse((self.future / "capture-ready").exists())
        self.workers[0].poll.return_value = 1
        self.streams.poll(self.workers)
        self.kernel.SetEvent.assert_any_call("bus-late-detached-pose-1")
        self.kernel.SetEvent.assert_any_call("bus-restore-2-detached-pose-1")
        self.assertTrue((self.future / "capture-ready").is_file())
        self.assertEqual(self.streams.lanes, (2,))

    def test_close_pending_stream_is_idempotent(self):
        self.request()
        rings = self.streams.reservation, self.streams.next_reservation
        self.streams.close()
        self.streams.close()
        for ring in rings:
            ring.close.assert_called_once()
        with self.assertRaises(RuntimeError):
            self.streams.poll(self.workers)

    def test_wrong_generation_cannot_create_or_replace_a_ring(self):
        (self.first / "restart-request").write_text("3", encoding="ascii")
        self.streams.poll(self.workers)
        self.assertFalse(self.future.exists())
        self.assertEqual(self.reserve.call_count, 1)

    def test_new_ring_released_on_failed_publication(self):
        pending = Mock()
        self.reserve.side_effect = None
        self.reserve.return_value = pending
        with patch.object(self.streams, "publish", side_effect=OSError), self.assertRaises(OSError):
            self.request()
        pending.close.assert_called_once()
        self.streams.reservation.close.assert_not_called()
        self.assertEqual(self.streams.generation, 1)

    @unittest.skipUnless(os.name == "nt", "Windows shared memory")
    def test_ring_is_exclusive_and_released(self):
        name = "Local\\tsob-test-" + uuid.uuid4().hex
        kernel = windows_kernel()
        first = CommandRing(kernel, name)
        self.addCleanup(first.close)
        self.assertEqual(first.snapshot(), (0,) * 36)
        with self.assertRaises(FileExistsError):
            CommandRing(kernel, name)
        first.close()
        with self.assertRaises(RuntimeError):
            first.snapshot()
        CommandRing(kernel, name).close()

    @unittest.skipUnless(os.name == "nt", "Windows shared events")
    def test_restart_event_survives_sender_and_is_scoped_to_active_ring(self):
        base = "Local\\tsob-test-" + uuid.uuid4().hex
        kernel = windows_kernel()
        streams = ReplayStreams(self.first, base, (1, 2), kernel)
        self.addCleanup(streams.close)
        first = streams.reservation
        self.assertFalse(first.restart_requested())
        sender = kernel.CreateEventW(None, True, False, base + "-late-pose-restart")
        self.assertTrue(sender)
        try:
            self.assertTrue(kernel.SetEvent(sender))
        finally:
            kernel.CloseHandle(sender)
        streams.poll(self.workers)
        self.assertTrue(first.restart_requested())  # compositor can still observe it
        for lane in (1, 2):
            (self.future / f"consumer-ready-{lane}").touch()
        streams.poll(self.workers)
        with self.assertRaises(RuntimeError):
            first.restart_requested()
        streams.poll(self.workers)
        self.assertEqual(streams.generation, 2)
        self.assertIsNone(streams.next_stream)
        self.assertFalse(streams.reservation.restart_requested())

    def create_shader_seed(self):
        for stage in ("gs", "uber-ps", "uber-vs"):
            (self.root / f"D3D-sm40-{stage}-24612340.cache").touch()

    def test_graphics_process_uses_only_generic_shaders_and_never_records(self):
        self.create_shader_seed()
        (self.root / "specialized.cache").touch()
        env = dict(TSB_TEST_FIFO_STREAM_WRITE=str(self.root), TSOB_POSE_COMMAND_BASE="bus",
                   TSB_TEST_FIFO_RECORD="private", MODERNGEKKO_STATICRECOMP="1",
                   MODERNGEKKO_ALTERNATE_DISC="disc2")
        with patch.object(subprocess, "CREATE_NO_WINDOW", 1, create=True), \
                patch.object(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 2, create=True), \
                patch("preview_worker.subprocess.Popen") as spawn:
            for lane, lanes, hidden in [(1, (1,), False), (2, (1, 2), True)]:
                flag = "TSOB_PLAYTEST_HIDE_WINDOW" if hidden else "TSOB_POSE_GPU_AUDIT"
                parent = dict(env, **{flag: "1"})
                if len(lanes) == 2:
                    parent["TSOB_TEST_SKIP_HELD_PALETTE"] = "1"
                if lane == 2:
                    parent["TSOB_CAPTURE_SCALE"] = "2"
                before = parent.copy()
                _, control = launch_worker(self.root, "worker.exe", self.root, "game", "GGSEA4",
                                           parent, lane, lanes)
                shaders = control.parent / "user/Cache/Shaders"
                self.assertEqual(len(list(shaders.iterdir())), 3)
                self.assertFalse((shaders / "specialized.cache").exists())
                child = spawn.call_args.kwargs["env"]
                self.assertEqual(child.get("TSOB_POSE_GPU_AUDIT"), "1" if hidden else None)
                self.assertEqual(parent, before)
                config = (control.parent / "user/config.ini").read_text(encoding="ascii")
                expected = "1280x1056" if lane == 2 else "640x528"
                self.assertIn(f"resolution={expected}\n", config)
                self.assertNotIn("MODERNGEKKO_ALTERNATE_DISC", child)
                self.assertEqual(env["MODERNGEKKO_ALTERNATE_DISC"], "disc2")
                self.assertEqual(child["TSB_TEST_FIFO_PLAY"], "twin-snakes-live-fifo:GGSEA4")
                self.assertNotIn("TSB_TEST_FIFO_RECORD", child)
                self.assertNotIn("TSB_TEST_FIFO_STREAM_WRITE", child)
                self.assertEqual(child["TSB_TEST_FIFO_STREAM_READ"], str(self.first))
                self.assertEqual(child.get("TSOB_TEST_SKIP_HELD_PALETTE"),
                                 "1" if lane == 1 else None)
                self.assertEqual(child["TSB_TEST_FIFO_REPLAY_FRACTION"], str(lane / (1 + len(lanes))))
                for option in ("TSOB_TEST_ALIGN_DISPLAY_COPY", "TSOB_TEST_PARTIAL_JOINTS",
                               "TSOB_TEST_PRESENTED_HISTORY"):
                    self.assertEqual(child[option], "1")
                    self.assertNotIn(option, parent)
                self.assertEqual(child["MODERNGEKKO_STATICRECOMP"], "0")
                self.assertEqual(env["MODERNGEKKO_STATICRECOMP"], "1")

    def test_two_worker_preview_skips_only_held_first_lane_transforms(self):
        self.create_shader_seed()
        env = dict(TSB_TEST_FIFO_STREAM_WRITE=str(self.root), TSOB_POSE_COMMAND_BASE="test")
        with patch.object(subprocess, "CREATE_NO_WINDOW", 1, create=True), \
                patch.object(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 2, create=True), \
                patch("preview_worker.subprocess.Popen") as spawn:
            for lane in (1, 2):
                launch_worker(self.root, "worker.exe", self.root, "game", "GGSEA4",
                              env, lane, (1, 2))
                child = spawn.call_args.kwargs["env"]
                self.assertEqual(child.get("TSOB_TEST_SKIP_HELD_PALETTE"),
                                 "1" if lane == 1 else None)
        self.assertNotIn("TSOB_TEST_SKIP_HELD_PALETTE", env)

    def pool(self):
        pool = ReplayWorkers(self.streams, self.root, "worker.exe", self.root, "game", "GGSEA4", {})
        self.addCleanup(pool.close)
        return pool

    def test_only_clean_workers_update_shared_shader_cache(self):
        pool = self.pool()
        pool.cache = Mock()
        pool.processes = self.workers
        for worker in pool.processes:
            worker.poll.return_value = worker.returncode = 0
        pool.close()
        pool.close()
        pool.cache.transfer.assert_called_once_with(
            self.root / "worker-1/user/Cache/Shaders", save=True)

    def test_failed_renderer_preserves_previous_shader_cache(self):
        pool = self.pool()
        pool.cache = Mock()
        pool.processes = self.workers
        for status, worker in enumerate(pool.processes):
            worker.poll.return_value = worker.returncode = status
        pool.close()
        pool.cache.transfer.assert_not_called()

    def test_launch_failure_detaches_only_failed_lane(self):
        pool = self.pool()
        process = self.workers[1]
        control = self.root / "control"
        (control / "commands").mkdir(parents=True)
        with patch("preview_worker.launch_worker", side_effect=[FileNotFoundError(), (process, control)]):
            pool.start()
        self.assertEqual(pool.environment["TSB_TEST_FIFO_STREAM_WRITE"], str(self.root))
        self.assertEqual(pool.environment["TSOB_POSE_COMMAND_BASE"], "bus")
        self.assertNotIn("TSB_TEST_FIFO_SINGLE_POSE", pool.environment)
        self.assertEqual(self.streams.lanes, (2,))
        self.assertEqual(list(pool.start_errors), [1])
        self.kernel.SetEvent.assert_called_with("bus-late-detached-pose-1")
        self.assertFalse(pool.warmup_finished())
        (self.first / "consumer-ready-2").touch()
        self.assertTrue(pool.warmup_finished())
        self.streams.reservation.restart_requested.return_value = True
        pool.poll()
        (self.future / "consumer-ready-2").touch()
        pool.poll()
        self.assertEqual(self.streams.generation, 2)
        self.kernel.SetEvent.assert_called_with("bus-restore-2-detached-pose-1")
        with self.assertRaises(RuntimeError):
            pool.start()
        pool.close()
        self.assertEqual((control / "commands/stop.txt").read_text(), "command=stop\n")
        process.wait.assert_called_once_with(timeout=9)
        process.terminate.assert_not_called()

    def test_no_processes_created_warmup_never_waits_for_marker(self):
        pool = self.pool()
        with patch("preview_worker.launch_worker", side_effect=OSError):
            pool.start()
        self.assertTrue(pool.warmup_finished())
        self.assertEqual(self.streams.lanes, ())
        self.assertEqual(self.kernel.SetEvent.call_count, 2)
        self.streams.reservation.restart_requested.return_value = True
        pool.poll()
        self.assertFalse(self.future.exists())
        pool.close()
        self.assertEqual(self.kernel.CloseHandle.call_count, 2)

    def test_hidden_shutdown_reports_only_clean_final_ring_exits(self):
        pool = self.pool()
        pool.environment["TSOB_PLAYTEST_HIDE_WINDOW"] = "1"
        pool.processes = self.workers
        self.streams.generation = 4
        self.streams.reservation.snapshot.return_value = (0, 0, 39, 42) + (0,) * 32
        for worker, code in zip(self.workers, (1, 0)):
            worker.poll.return_value = worker.returncode = code
        pool.close()
        pool.close()
        self.assertFalse((self.root / "worker-1.log").exists())
        self.assertEqual((self.root / "worker-2.log").read_text().splitlines(),
                         ["[pose supervisor] exited lane=2 retired=42 segment=4"])

    def test_unresponsive_worker_stopped_after_grace_period(self):
        pool = self.pool()
        process = self.workers[0]
        process.wait.side_effect = [subprocess.TimeoutExpired("worker", 9), 0]
        control = self.root / "control"
        (control / "commands").mkdir(parents=True)
        with patch("preview_worker.launch_worker", side_effect=[(process, control), OSError()]):
            pool.start()
        pool.close()
        process.terminate.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)
        self.assertIsNone(self.streams.reservation)
