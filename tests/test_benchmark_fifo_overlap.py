from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from benchmark_fifo_overlap import compare, compare_capture, summarize, worst_window


class FifoOverlapTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.folder = Path(root.name)
        (self.folder / 'source-frames.csv').write_text('count,3,capacity,10\n1,1\n2,2\n4,4\n')
        (self.folder / 'fifo-phases.csv.cpu').write_text(
            '0,1500,0,10\n2000,2500,25,30\n3000,3500,50,60\n3800,4500,65,75\n')
        (self.folder / 'fifo-phases.csv.cycles').write_text(
            '0,1200,10,1\n1500,2100,11,2\n2100,3400,12,2\n3800,4500,13,3\n')

    def test_clips_time_without_prorating_cycles(self):
        result, = compare([self.folder], 1, 4)
        self.assertEqual(result, dict(wall_ns=3000, cpu_wait_ns=1700, sampled_decode_ns=2300,
                                      overlap_ns=1300, outside_both_ns=300, complete_waits=2,
                                      cpu_sample_ns=1500, cycles_between_waits=20, cycles_in_waits=15,
                                      sampled_video_cycles=23))

    def test_capture_control_skips_retired_intervals_and_clips_edges(self):
        session = [
            '[gx capture start] observed=486',
            '[capture drain] original=4 accepted=4 published=4 queued=0 failed=0',
            '[gx capture start] observed=2916',
            '[capture drain] original=9 accepted=4 published=4 queued=0 failed=0',
        ]
        control = self.folder / 'control'
        control.mkdir()
        for folder, scale in [(self.folder, 1), (control, 2)]:
            (folder / 'source-frames.csv').write_text('count,10,capacity,11\n' + ''.join(
                f'{486*i},{scale*i}\n' for i in range(1, 11)))
            for suffix in ['cpu', 'cycles']:
                (folder / f'fifo-phases.csv.{suffix}').write_text(''.join(
                    f'{i},{i+500},{i},{i+1}\n' for i in range(0, 21000, 500)))
        result = compare_capture([self.folder, control], 1458, 4374, session)
        self.assertEqual([(s['first_tick'], s['last_tick']) for s in result['spans']],
                         [(1458, 2430), (3402, 4374)])
        self.assertEqual([t['wall_ns'] for t in result['totals']], [4000, 8000])
        self.assertEqual([t['speed_percent'] for t in result['totals']], [100, 50])
        with self.assertRaisesRegex(ValueError, 'No recorded'):
            compare_capture([self.folder], 2430, 3402, session)
        with self.assertRaisesRegex(ValueError, 'missing capture drain'):
            compare_capture([self.folder], 1458, 4374, session[:-1])
        second = ['[gx capture start] observed=972',
                  '[capture drain] original=7 accepted=6 published=6 queued=0 failed=0']
        both = compare_capture([self.folder, control], 1458, 4374, session, second)
        self.assertEqual([(s['first_tick'], s['last_tick']) for s in both['spans']],
                         [(1458, 2430), (3402, 3888)])
        self.assertEqual((both['matched_intervals'], both['selected_intervals']), (3, 6))
        for stop, logs in [(4374, [session, second]), (2430, [session])]:
            with self.assertRaisesRegex(ValueError, 'uninterrupted'):
                compare_capture([self.folder, control], 1458, stop, *logs, sustained=True)
        full = compare_capture([self.folder, control], 1458, 2430, session, second, sustained=True)
        self.assertEqual((full['matched_intervals'], full['selected_intervals']), (2, 2))
        self.assertEqual([t['wall_ns'] for t in both['totals']], [3000, 6000])
        with self.assertRaisesRegex(ValueError, 'More capture sessions'):
            compare_capture([self.folder], 1458, 4374, session, second)
        with self.assertRaisesRegex(ValueError, 'No recorded'):
            compare_capture([self.folder, control], 1458, 4374, session, [])
        path = control / 'source-frames.csv'
        path.write_text(path.read_text().replace('1944,', '1945,'))
        with self.assertRaisesRegex(ValueError, 'timestamps differ'):
            compare_capture([self.folder, control], 1458, 4374, session)

    def test_paused_control_excludes_transitions_and_one_frame_restarts(self):
        (self.folder / 'source-frames.csv').write_text('count,16,capacity,17\n' + ''.join(
            f'{486*i},{i}\n' for i in range(1, 17)))
        for suffix in ['cpu', 'cycles']:
            (self.folder / f'fifo-phases.csv.{suffix}').write_text(''.join(
                f'{i},{i+500},{i},{i+1}\n' for i in range(0, 17000, 500)))

        def session(*ranges):
            lines = []
            for start, end in ranges:
                count = end - start + 1
                lines.extend([f'[gx capture start] observed={486*start}',
                              f'[capture drain] original={end} accepted={count} published={count} '
                              'queued=0 failed=0'])
            return lines

        active = session((1, 15))
        paused = session((2, 3), (8, 8), (13, 14))
        args = ([self.folder, self.folder], 486, 7776, active)
        result = compare_capture(*args, paused, paused_control=True)
        self.assertEqual([(s['first_tick'], s['last_tick']) for s in result['spans']],
                         [(486*5, 486*7), (486*10, 486*12)])
        self.assertEqual(result['matched_intervals'], 4)
        self.assertEqual([t['wall_ns'] for t in result['totals']], [4000, 4000])
        with self.assertRaisesRegex(ValueError, 'No recorded'):
            compare_capture(*args, active, paused_control=True)
        with self.assertRaisesRegex(ValueError, 'missing capture drain'):
            compare_capture(*args, paused[:-1], paused_control=True)
        with self.assertRaisesRegex(ValueError, 'Paused control'):
            compare_capture(*args, paused_control=True)
        with self.assertRaisesRegex(ValueError, 'Paused control'):
            compare_capture(*args, paused, paused_control=True, sustained=True)

    def test_touching_and_equal_ends(self):
        spans = [(1, 3, 0, 1), (4, 6, 3, 4)]
        result = summarize(spans, [(3, 4, 2, 0), (4, 6, 1, 1)], 0, 7)
        self.assertEqual(result['overlap_ns'], 2)
        self.assertEqual(result['outside_both_ns'], 2)

    def test_rejects_different_middle_tick(self):
        other = self.folder / 'different'
        other.mkdir()
        (other / 'source-frames.csv').write_text('count,3,capacity,10\n1,1\n3,2\n4,4\n')
        with self.assertRaisesRegex(ValueError, 'timestamps differ'):
            compare([self.folder, other], 1, 4)

    def test_rejects_unreliable_samples(self):
        for text in ('0,1800,0,10\n1500,4500,15,30\n',
                     '0,1200,0,10\n1500,4500,9,30\n',
                     '0,1200,0,10\n1500,3500,15,30\n',
                     '0,4500,0,30\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                (self.folder / 'fifo-phases.csv.cpu').write_text(text)
                compare([self.folder], 1, 4)

    def test_rejects_truncated_source_and_nonadvancing_clock(self):
        for text in ('count,4,capacity,10\n1,1\n2,2\n4,4\n',
                     'count,3,capacity,10\n1,1\n2,1\n4,4\n',
                     'count,3,capacity,3\n1,1\n2,2\n4,4\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                (self.folder / 'source-frames.csv').write_text(text)
                compare([self.folder], 1, 4)

    def test_worst_window_uses_game_speed_and_includes_last_interval(self):
        frames = [(0, 0), (972, 2000), (1458, 3000), (1944, 4500)]
        index, percent = worst_window(frames, 2)
        self.assertEqual(index, 1)
        self.assertAlmostEqual(percent, 80)
        for invalid in (-1, 0, len(frames)):
            with self.assertRaises(ValueError):
                worst_window(frames, invalid)

    def test_reporting_a_window_preserves_full_trace_totals(self):
        full, = compare([self.folder], 1, 4)
        result, = compare([self.folder], 1, 4, worst_intervals=2)
        worst = result.pop("worst_window")
        self.assertEqual(result, full)
        self.assertEqual(worst["overlap_ns"], full["overlap_ns"])
        self.assertEqual((worst["first_tick"], worst["last_tick"]), (1, 4))
