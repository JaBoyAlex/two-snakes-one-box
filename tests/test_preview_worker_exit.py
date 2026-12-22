import sys
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_worker_exit import BlockedReader, PreviewWorkerExit


class PreviewWorkerExitTests(unittest.TestCase):
    def setUp(self):
        self.stream = Mock(lanes=(1, 2), generation=1, next_stream=None)
        self.kernel = Mock()
        self.kernel.CreateEventW.side_effect = lambda _, manual, initial, name: name
        self.workers = [Mock(), Mock()]
        for worker in self.workers:
            worker.poll.return_value = None
        self.guard = PreviewWorkerExit(self.stream, "bus", self.kernel)
        self.addCleanup(self.guard.close)

    def test_transition_carries_exit_before_publishing(self):
        self.guard.update(self.workers)
        self.kernel.SetEvent.assert_not_called()
        self.workers[0].poll.return_value = 1
        self.stream.next_stream = "restore-2"

        def check_ready():
            self.assertEqual(self.stream.lanes, (2,))
            self.assertEqual(set(self.guard.events), {(1, 1), (2, 1)})
            self.kernel.SetEvent.assert_called_with("bus-restore-2-detached-pose-1")

        self.stream.update.side_effect = check_ready
        self.guard.update(self.workers)
        self.guard.update(self.workers)
        self.assertEqual(self.kernel.SetEvent.call_count, 2)
        self.stream.update.side_effect = None
        self.stream.generation = 2
        self.stream.next_stream = None
        self.workers[1].poll.return_value = 0
        self.guard.update(self.workers)
        self.assertEqual(self.stream.lanes, ())
        self.assertEqual(self.guard.exits, {1: 1, 2: 0})
        self.stream.generation = 3
        self.guard.update(self.workers)
        self.kernel.CloseHandle.assert_called_once_with("bus-late-detached-pose-1")
        self.guard.close()
        self.guard.close()
        self.assertEqual(self.kernel.CloseHandle.call_count, 5)

    def test_only_worker_lost_while_next_stream_is_being_reserved(self):
        self.stream.lanes = (1,)
        self.guard = PreviewWorkerExit(self.stream, "bus", self.kernel)
        self.addCleanup(self.guard.close)
        self.workers[0].poll.return_value = 1

        def advance():
            if self.stream.next_stream is None:
                self.stream.next_stream = "restore-2"
            else:
                self.kernel.SetEvent.assert_called_with("bus-restore-2-detached-pose-1")
                self.assertEqual(self.stream.lanes, ())
                self.stream.generation += 1
                self.stream.next_stream = None

        self.stream.update.side_effect = advance
        self.guard.update(self.workers[:1])
        self.guard.update(self.workers[:1])
        self.assertEqual(self.stream.generation, 2)
        self.assertEqual(self.kernel.SetEvent.call_count, 2)

    def test_event_creation_failure_keeps_readiness_closed(self):
        self.workers[0].poll.return_value = 0
        self.kernel.CreateEventW.side_effect = None
        self.kernel.CreateEventW.return_value = None
        with self.assertRaises(OSError):
            self.guard.update(self.workers)
        self.kernel.SetEvent.assert_not_called()
        self.kernel.CloseHandle.assert_not_called()
        self.stream.update.assert_not_called()

    def test_no_status_reads_for_healthy_workers(self):
        read_tick = Mock()
        header = [0, 1, 12, 13] + [0] * 32
        self.guard.check_progress(self.workers, 0, read_tick, lambda: header)
        read_tick.assert_not_called()

    def test_warmup_waits_only_for_live_workers(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.assertFalse(self.guard.warmup_finished(root))
            self.workers[1].poll.return_value = 1
            self.guard.update(self.workers)
            self.assertFalse(self.guard.warmup_finished(root))
            marker = root / "consumer-ready-1"
            marker.touch()
            self.assertTrue(self.guard.warmup_finished(root))
            marker.unlink()
            self.workers[0].poll.return_value = 1
            self.guard.update(self.workers)
            self.assertTrue(self.guard.warmup_finished(root))

    def test_missing_handle_is_not_an_exit(self):
        with self.assertRaises(ValueError):
            self.guard.update(self.workers[:1])
        self.kernel.SetEvent.assert_not_called()
        self.stream.update.assert_not_called()

    def test_signal_failure_never_publishes(self):
        self.workers[1].poll.return_value = 5
        self.kernel.SetEvent.return_value = False
        with self.assertRaises(OSError):
            self.guard.update(self.workers)
        self.stream.update.assert_not_called()
        self.kernel.CloseHandle.assert_called_once_with("bus-late-detached-pose-2")
        self.assertEqual(self.stream.lanes, (1, 2))
        self.kernel.SetEvent.return_value = True
        self.guard.update(self.workers)
        self.assertEqual(self.stream.lanes, (1,))


class BlockedReaderTests(unittest.TestCase):
    @staticmethod
    def snapshot(latest=99, lane=2):
        fields = [0, 1024, latest, latest] + [0] * 32
        fields[1 + lane] -= 16
        for packet in range(latest - 15, latest + 1):
            offset = 4 + 2 * (packet % 16)
            fields[offset:offset + 2] = [packet + 1, 128]
        return fields

    def test_requires_six_seconds_with_a_healthy_peer(self):
        for lane in (1, 2):
            monitor = BlockedReader()
            header = self.snapshot(lane=lane)
            for ms in range(0, 6000, 50):
                self.assertIsNone(monitor.observe(ms, 3, 1 + ms * 486000, header))
            self.assertEqual(monitor.observe(6000, 3, 1 + 6000 * 486000, header), lane)

    def test_partial_joint_terminal_or_misaligned_ring(self):
        for index, value in ((0, -1), (0, 100), (2, 83), (3, 84), (4, 0), (6, 100)):
            header = self.snapshot()
            header[index] = value
            monitor = BlockedReader()
            for ms in range(0, 7500, 100):
                self.assertIsNone(monitor.observe(ms, 3, 1 + ms * 486000, header))

    def test_recheck_progress_and_wait_for_confirmed_exit(self):
        for changed in (True, False):
            restart = Mock(lanes=(1, 2), generation=3, next_stream=None)
            kernel = Mock()
            guard = PreviewWorkerExit(restart, "bus", kernel)
            self.addCleanup(guard.close)
            processes = [Mock(), Mock()]
            for proc in processes:
                proc.poll.return_value = None
            header = self.snapshot()
            for ms in range(0, 6000, 100):
                guard.check_progress(processes, ms, lambda: 1 + ms * 486000, lambda: header)
            for ms in range(6000, 6500, 100):
                guard.check_progress(processes, ms, lambda: 1 + 5900 * 486000, lambda: header)
            processes[1].terminate.assert_not_called()
            latest = self.snapshot(100) if changed else header
            guard.check_progress(processes, 6500, lambda: 1 + 6500 * 486000,
                                 Mock(side_effect=[header, latest]))
            processes[0].terminate.assert_not_called()
            if changed:
                processes[1].terminate.assert_not_called()
                continue
            processes[1].terminate.assert_called_once_with()
            guard.update(processes)
            kernel.SetEvent.assert_not_called()
            processes[1].poll.return_value = 1
            guard.update(processes)
            kernel.SetEvent.assert_called_once()
            self.assertEqual(restart.lanes, (1,))

    def test_pause_clock_reset_new_stream_or_reader_progress(self):
        for change in ('pause', 'rewind', 'stream', 'advance', 'gap', 'startup'):
            monitor = BlockedReader()
            for ms in range(0, 7500, 100):
                generation, tick, header = 3, 1 + ms * 486000, self.snapshot()
                if change == 'startup':
                    generation = 1
                if ms >= 3500:
                    if change == 'pause':
                        tick = 1 + 3500 * 486000
                    if change == 'rewind':
                        tick -= 3500 * 486000
                    if change == 'stream':
                        generation += 1
                    if change == 'advance':
                        header = self.snapshot(100)
                    if change == 'gap' and ms < 4000:
                        continue
                self.assertIsNone(monitor.observe(ms, generation, tick, header), change)
