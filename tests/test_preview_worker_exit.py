import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_worker_exit import PreviewWorkerExit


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
