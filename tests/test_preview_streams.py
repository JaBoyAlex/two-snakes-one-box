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
        self.reserve = Mock(side_effect=lambda *args: Mock())
        self.streams = ReplayStreams(self.first, "bus", (1, 2), self.kernel, self.reserve)
        self.addCleanup(self.streams.close)
        self.workers = [Mock(), Mock()]
        for worker in self.workers:
            worker.poll.return_value = None

    def request(self):
        (self.first / "restart-request").write_text("2\n", encoding="ascii")
        self.streams.poll(self.workers)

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
        with self.assertRaises(RuntimeError):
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

    def test_graphics_process_uses_only_generic_shaders_and_never_records(self):
        for stage in ("gs", "uber-ps", "uber-vs"):
            (self.root / f"D3D-sm40-{stage}-24612340.cache").touch()
        (self.root / "specialized.cache").touch()
        env = dict(TSB_TEST_FIFO_STREAM_WRITE=str(self.root), TSOB_POSE_COMMAND_BASE="bus",
                   TSB_TEST_FIFO_RECORD="private", MODERNGEKKO_STATICRECOMP="1",
                   MODERNGEKKO_ALTERNATE_DISC="disc2")
        with patch.object(subprocess, "CREATE_NO_WINDOW", 1, create=True), \
                patch.object(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 2, create=True), \
                patch("preview_worker.subprocess.Popen") as spawn:
            for lane, lanes in [(1, (1,)), (2, (1, 2))]:
                _, control = launch_worker(self.root, "worker.exe", self.root, "game", "GGSEA4",
                                           env, lane, lanes)
                shaders = control.parent / "user/Cache/Shaders"
                self.assertEqual(len(list(shaders.iterdir())), 3)
                self.assertFalse((shaders / "specialized.cache").exists())
                child = spawn.call_args.kwargs["env"]
                self.assertNotIn("MODERNGEKKO_ALTERNATE_DISC", child)
                self.assertEqual(env["MODERNGEKKO_ALTERNATE_DISC"], "disc2")
                self.assertEqual(child["TSB_TEST_FIFO_PLAY"], "twin-snakes-live-fifo:GGSEA4")
                self.assertNotIn("TSB_TEST_FIFO_RECORD", child)
                self.assertNotIn("TSB_TEST_FIFO_STREAM_WRITE", child)
                self.assertEqual(child["TSB_TEST_FIFO_STREAM_READ"], str(self.first))
                self.assertEqual(child["TSB_TEST_FIFO_REPLAY_FRACTION"], str(lane / (1 + len(lanes))))
                self.assertEqual(child["MODERNGEKKO_STATICRECOMP"], "0")
                self.assertEqual(env["MODERNGEKKO_STATICRECOMP"], "1")

    def pool(self):
        pool = ReplayWorkers(self.streams, self.root, "worker.exe", self.root, "game", "GGSEA4", {})
        self.addCleanup(pool.close)
        return pool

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
        (self.first / "restart-request").write_text("2", encoding="ascii")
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
        pool.close()
        self.assertEqual(self.kernel.CloseHandle.call_count, 2)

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
