from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from benchmark_frame_readiness import (
    Frame, audit_intermediate_images, audit_source_gaps, compare_delivery, evaluate, read_frames,
    schedule,
)


def frame(lane, sequence, tick, observed, digest):
    return Frame(lane, sequence, tick, 0, observed, (2, 1, 4, digest))


class FrameReadinessTests(unittest.TestCase):
    def test_schedule_uses_actual_guest_frame_intervals(self):
        frames = {(0, 0): frame(0, 0, 200, 0, 'a')}
        for sequence, tick in ((1, 206), (2, 218)):
            for lane in range(3):
                frames[lane, sequence] = frame(lane, sequence, tick, 0, f'{lane}-{sequence}')
        labels = [(entry.lane, entry.sequence) for entry in schedule(frames, 0, 6, 24)]
        self.assertEqual(labels, [(0, 0), (2, 1), (1, 2), (2, 2), (0, 2)])
        self.assertEqual(schedule(frames, 1, 6, 24)[0], frames[0, 1])

    def test_single_pose_models_the_midpoint_and_excludes_native_repeats(self):
        frames = {(0, 0): frame(0, 0, 0, 0, 'a')}
        for sequence, (native, pose) in enumerate((('b', 'midpoint'), ('c', 'b')), 1):
            frames[0, sequence] = frame(0, sequence, 4 * sequence, 0, native)
            frames[1, sequence] = frame(1, sequence, 4 * sequence, 0, pose)
        scheduled = schedule(frames, 0, 2, 4, pose_count=1)
        self.assertEqual([(entry.lane, entry.sequence) for entry in scheduled],
                         [(0, 0), (1, 1), (0, 1), (1, 2), (0, 2)])
        audit = audit_intermediate_images(frames, 0, pose_count=1)
        self.assertEqual(audit['intervals_with_new_pose_images'], 1)
        self.assertEqual(audit['intervals_with_two_distinct_new_pose_images'], 0)

    def test_fractional_refresh_stays_aligned_with_native_and_midpoint_frames(self):
        frames = {(0, 0): frame(0, 0, 0, 0, 'native-0')}
        for sequence in range(1, 1001):
            tick = sequence * 1001
            frames[1, sequence] = frame(1, sequence, tick, 0, f'pose-{sequence}')
            frames[0, sequence] = frame(0, sequence, tick, 0, f'native-{sequence}')
        self.assertEqual(schedule(frames, 0, Fraction(120_000, 1001), 60_000, pose_count=1),
                         list(frames.values()))
        self.assertEqual(len(schedule(frames, 0, 120, 60_000, pose_count=1)), 2003)

    def test_reserved_refreshes_keep_all_originals_in_order(self):
        frames = {(0, 0): frame(0, 0, 0, 0, 'first')}
        for sequence in range(1, 9):
            for lane in range(3):
                frames[lane, sequence] = frame(lane, sequence, sequence * 12, 0,
                                               f'{lane}-{sequence}')
        nearest = schedule(frames, 0, 165, 720)
        reserved = schedule(frames, 0, 165, 720, preserve_originals=True, camera_cut_ticks=[60])
        self.assertNotIn(frames[0, 2], nearest)
        originals = list(dict.fromkeys(item.sequence for item in reserved if item.lane == 0))
        self.assertEqual(originals, list(range(9)))
        self.assertEqual(reserved[11:15], [frames[0, 4]] * 3 + [frames[0, 5]])
        self.assertEqual(len(reserved), 23)
        delivery = compare_delivery(reserved, 165, [0], 0)[0]['skip_late_poses']
        self.assertEqual(delivery['native_submissions'], 9)

    def test_long_original_gap_holds_the_previous_frame_until_the_next_original(self):
        frames = {
            (0, 0): frame(0, 0, 0, 0, 'first'),
            (1, 1): frame(1, 1, 2, 2000, 'midpoint'),
            (0, 1): frame(0, 1, 4, 4000, 'previous'),
            (0, 2): frame(0, 2, 24, 24000, 'next'),
        }
        selected = schedule(frames, 0, 500, 1000, pose_count=1, hold_gap_ticks=4)
        self.assertEqual(selected, [frames[0, 0], frames[1, 1]] + [frames[0, 1]] * 10 + [frames[0, 2]])
        report = evaluate(selected, 500, [0], 0)
        self.assertEqual(report['required_start_buffer_ms'], 0)
        self.assertEqual(report['buffers'][0]['missed_input_deadlines'], 0)
        self.assertEqual(report['ideal_image_changes'], 3)

    def test_camera_cut_holds_only_the_interval_ending_at_the_cut(self):
        frames = {(0, 0): frame(0, 0, 0, 0, 'start')}
        for sequence in range(1, 4):
            tick = sequence * 4
            frames[0, sequence] = frame(0, sequence, tick, 0, f'original-{sequence}')
            frames[1, sequence] = frame(1, sequence, tick - 2, 0, f'pose-{sequence}')
        selected = schedule(frames, 0, 1000, 1000, pose_count=1, camera_cut_ticks=[8, 0])
        self.assertEqual(selected[2], frames[1, 1])
        self.assertEqual(selected[4:9], [frames[0, 1]] * 4 + [frames[0, 2]])
        self.assertEqual(selected[10], frames[1, 3])

    def test_restore_uses_the_wall_gap_and_resumes_the_new_guest_cadence(self):
        frames = {}
        for index, (guest_tick, host_ms) in enumerate(((1000, 0), (1004, 4), (5000, 10),
                                                       (5004, 14), (20, 19), (24, 23))):
            source = host_ms * 1000
            frames[0, index] = Frame(0, index, guest_tick, source, source, (2, 1, 4, str(index)))
            if index in (1, 3, 5):
                frames[1, index] = frame(1, index, guest_tick - 2, source, f'pose-{index}')

        restores = {2, 4}
        selected = schedule(frames, 0, 1000, 1000, pose_count=1, restore_sequences=restores)
        self.assertEqual(len(selected), 24)
        self.assertEqual(selected[4:11], [frames[0, 1]] * 6 + [frames[0, 2]])
        self.assertEqual(selected[14:20], [frames[0, 3]] * 5 + [frames[0, 4]])
        self.assertEqual([selected[i] for i in (2, 12, 21)], [frames[1, i] for i in (1, 3, 5)])
        self.assertEqual(audit_source_gaps(frames, 0, 1000,
                                          restore_sequences=restores)['largest_gap']['wall_ms'], 4.0)
        self.assertEqual(audit_intermediate_images(frames, 0, pose_count=1,
                                                   restore_sequences=restores)['native_intervals'], 3)

    def test_stationary_guest_tick_holds_output_and_resumes_pose_selection(self):
        frames = {}
        for index, (tick, host_ms) in enumerate(((1000, 0), (1004, 4), (1004, 16), (1008, 20))):
            source = host_ms * 1000
            frames[0, index] = Frame(0, index, tick, source, source, (2, 1, 4, str(index)))
            if index:
                frames[1, index] = frame(1, index, tick - 2, source, f'pose-{index}')

        selected = schedule(frames, 0, 1000, 1000, pose_count=1)
        self.assertEqual(selected[4:17], [frames[0, 1]] * 12 + [frames[0, 2]])
        self.assertNotIn(frames[1, 2], selected)
        self.assertEqual(selected[18], frames[1, 3])
        audit = audit_intermediate_images(frames, 0, pose_count=1)
        self.assertEqual(audit['native_intervals'], 3)
        self.assertEqual(audit['stationary_guest_intervals'], 1)
        self.assertEqual(audit['intervals_with_new_pose_images'], 2)
        self.assertEqual(audit_source_gaps(frames, 0, 1000)['largest_gap']['guest_ms'], 0)

    def test_late_and_identical_images_are_counted_separately(self):
        selected = [frame(0, 0, 0, 0, 'a'), frame(1, 1, 1, 5000, 'b'),
                    frame(2, 1, 2, 3000, 'a'), frame(0, 1, 3, 3000, 'c')]
        result = evaluate(selected, 1000, [1, 4], 0)
        self.assertEqual(result['ideal_image_changes'], 3)
        self.assertEqual(result['required_start_buffer_ms'], 4)
        self.assertEqual(result['buffers'], [
            {'buffer_ms': 1, 'missed_input_deadlines': 1, 'image_changes': 1},
            {'buffer_ms': 4, 'missed_input_deadlines': 0, 'image_changes': 3},
        ])

    def test_delivery_skips_a_late_pose_without_skipping_an_original(self):
        native_0 = frame(0, 0, 0, 0, 'a')
        late_pose = frame(1, 1, 1, 3500, 'b')
        native_1 = frame(0, 1, 2, 2500, 'c')
        on_time_pose = frame(1, 2, 3, 5000, 'd')
        native_2 = frame(0, 2, 4, 5200, 'e')
        selected = [native_0, late_pose, native_1, native_1, on_time_pose, native_2]
        report, = compare_delivery(selected, 1000, [1], 0)
        wait = report['wait_for_poses']
        skip = report['skip_late_poses']
        self.assertEqual(wait['native_submissions'], 3)
        self.assertEqual(skip['native_submissions'], 3)
        self.assertEqual(wait['pose_submissions'], 2)
        self.assertEqual(skip['pose_submissions'], 1)
        self.assertEqual(skip['skipped_late_poses'], 1)
        self.assertEqual(wait['refresh_slots'], 7)
        self.assertEqual(skip['refresh_slots'], 6)
        self.assertLess(skip['median_native_source_age_ms'], wait['median_native_source_age_ms'])

    def test_delivery_can_retime_poses_after_a_delayed_original(self):
        selected = [frame(0, 0, 0, 0, 'a'), frame(1, 1, 1, 2000, 'b'),
                    frame(0, 1, 2, 4000, 'c'), frame(1, 2, 3, 5000, 'd'),
                    frame(0, 2, 4, 5500, 'e')]
        report, = compare_delivery(selected, 1000, [0], 0)
        self.assertEqual(report['skip_late_poses']['pose_submissions'], 0)
        retimed = report['retime_after_native_delay']
        self.assertEqual(retimed['pose_submissions'], 1)
        self.assertEqual(retimed['native_submissions'], 3)
        self.assertEqual(retimed['refresh_slots'], 7)

    def test_pose_images_are_compared_with_both_native_neighbors_and_each_other(self):
        frames = {(0, 0): frame(0, 0, 0, 0, 'a')}
        for sequence, images in enumerate((('b', 'a', 'b'), ('c', 'd', 'd'),
                                           ('f', 'g', 'h'), ('f', 'f', 'f'), ('j', 'j', 'j')), 1):
            for lane, digest in enumerate(images):
                frames[lane, sequence] = frame(lane, sequence, sequence, 0, digest)
        self.assertEqual(audit_intermediate_images(frames, 0), {
            'native_intervals': 5,
            'intervals_with_new_pose_images': 2,
            'intervals_with_two_distinct_new_pose_images': 1,
            'intervals_with_pose_matching_next_original': 2,
            'pose_pair_audit': {'observed_pairs': 5, 'matching_pairs': 3},
        })
        del frames[2, 4]
        self.assertEqual(audit_intermediate_images(frames, 0)['pose_pair_audit'],
                         {'observed_pairs': 4, 'matching_pairs': 2})

    def test_trace_requires_matching_image_and_readiness_records(self):
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'composite.csv'
            capture.write_text('image,0,0,2,1,4,a\nready,0,0,8,10,12\n', encoding='ascii')
            self.assertEqual(read_frames(capture), {(0, 0): Frame(0, 0, 8, 10, 12, (2, 1, 4, 'a'))})
            capture.write_text('image,0,0,2,1,4,a\nready,0,1,8,10,12\n', encoding='ascii')
            with self.assertRaisesRegex(ValueError, 'cover different frames'):
                read_frames(capture)

    def test_source_gap_report_distinguishes_guest_time_and_matching_pictures(self):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'benchmark_frame_readiness.py'
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'source-gaps.csv'
            capture.write_text(
                'image,0,0,2,1,4,title\nready,0,0,0,0,0\n'
                'image,0,1,2,1,4,fade\nready,0,1,2000,2000000,2000000\n'
                'image,0,2,2,1,4,fade\nready,0,2,2990,3000000,3001000\n'
                'image,0,3,2,1,4,room\nready,0,3,3010,3090000,3090000\n',
                encoding='ascii',
            )
            command = [sys.executable, str(script), str(capture), '--pose-count', '1',
                       '--guest-tick-hz', '1000', '--refresh-hz', '60', '--first-sequence', '1',
                       '--allow-missing-poses', '--report-source-gaps']
            output = subprocess.check_output(command, text=True)
            gaps = json.loads(output)['source_gaps']
            self.assertEqual(gaps['largest_gap'], {
                'after_sequence': 1, 'before_sequence': 2, 'wall_ms': 1000.0, 'guest_ms': 990.0,
                'wall_minus_guest_ms': 10.0, 'same_image': True,
            })
            self.assertEqual(gaps['largest_gap_same_image'], gaps['largest_gap'])
            self.assertEqual(gaps['largest_gap_changed_image'], {
                'after_sequence': 2, 'before_sequence': 3, 'wall_ms': 90.0, 'guest_ms': 20.0,
                'wall_minus_guest_ms': 70.0, 'same_image': False,
            })
            self.assertEqual(gaps['largest_wall_minus_guest'], gaps['largest_gap_changed_image'])

            output = subprocess.check_output([*command, '--timing-only'], text=True)
            timing = json.loads(output)['source_gaps']
            self.assertEqual(set(timing), {'largest_gap', 'largest_wall_minus_guest'})
            self.assertNotIn('same_image', timing['largest_gap'])

    def test_missing_pose_keeps_its_refresh_slot_and_reduces_coverage(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/benchmark_frame_readiness.py'
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'sparse.csv'
            capture.write_text(
                'image,0,0,2,1,4,a\nready,0,0,0,0,0\n'
                'image,0,1,2,1,4,b\nready,0,1,4,4000,4000\n'
                'image,1,2,2,1,4,midpoint\nready,1,2,6,6000,6000\n'
                'image,0,2,2,1,4,c\nready,0,2,8,8000,8000\n',
                encoding='ascii',
            )
            run = [sys.executable, str(script), str(capture), '--pose-count', '1',
                   '--guest-tick-hz', '1000', '--refresh-hz', '500', '--buffer-ms', '0',
                   '--margin-ms', '0', '--compare-delivery']
            strict = subprocess.run(run, capture_output=True, text=True)
            self.assertEqual(strict.returncode, 2)
            self.assertIn('missing frame in lane 1, sequence 1', strict.stderr)
            sparse = subprocess.run([*run, '--allow-missing-poses', '--min-distinct-pose-coverage', '75'],
                                    capture_output=True, text=True)
            self.assertEqual(sparse.returncode, 1)
            self.assertIn('Distinct pose coverage was 50.00%', sparse.stderr)
            report = json.loads(sparse.stdout)
            self.assertEqual(report['selected_refreshes'], 5)
            self.assertEqual(report['missing_pose_frames'], 1)
            self.assertEqual(report['unavailable_pose_refreshes'], 1)
            self.assertEqual(report['ideal_image_changes'], 3)
            self.assertEqual(report['buffers'][0]['missed_input_deadlines'], 0)
            delivery = report['delivery'][0]['skip_late_poses']
            self.assertEqual(delivery['native_submissions'], 3)
            self.assertEqual(delivery['pose_submissions'], 1)
            self.assertEqual(delivery['refreshes_without_submissions'], 1)

            limited = subprocess.run([*run, '--allow-missing-poses', '--last-sequence', '1'],
                                     capture_output=True, text=True, check=True)
            report = json.loads(limited.stdout)
            self.assertEqual(report['selected_refreshes'], 3)
            self.assertEqual(report['unavailable_pose_refreshes'], 1)
            self.assertEqual(report['intermediate_image_audit'], {
                'native_intervals': 1,
                'intervals_with_new_pose_images': 0,
                'intervals_with_two_distinct_new_pose_images': 0,
                'intervals_with_pose_matching_next_original': 0,
            })
            self.assertEqual(report['delivery'][0]['skip_late_poses']['native_submissions'], 2)

            missing_end = subprocess.run([*run, '--last-sequence', '3'],
                                         capture_output=True, text=True)
            self.assertEqual(missing_end.returncode, 2)
            self.assertIn('the last sequence must name a native frame in the capture', missing_end.stderr)

            frames = read_frames(capture)
            del frames[0, 1]
            with self.assertRaisesRegex(ValueError, 'missing frame in lane 0, sequence 1'):
                schedule(frames, 0, 500, 1000, pose_count=1, allow_missing_poses=True)

    def test_minimum_pose_coverage_rejects_repeated_native_images(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/benchmark_frame_readiness.py'
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'composite.csv'
            rows = ['image,0,0,2,1,4,a\n', 'ready,0,0,0,0,0\n']
            for sequence, hashes in enumerate((('b', 'a', 'b'), ('c', 'd', 'e')), 1):
                for lane, digest in enumerate(hashes):
                    rows.append(f'image,{lane},{sequence},2,1,4,{digest}\n')
                    rows.append(f'ready,{lane},{sequence},{sequence * 8_108_100},0,0\n')
            capture.write_text(''.join(rows), encoding='ascii')

            run = [sys.executable, str(script), str(capture), '--min-distinct-pose-coverage']
            rejected = subprocess.run([*run, '100'], capture_output=True, text=True)
            self.assertEqual(rejected.returncode, 1)
            self.assertIn('Distinct pose coverage was 50.00%', rejected.stderr)
            accepted = subprocess.run([*run, '50'], capture_output=True, text=True)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            timing_only = subprocess.run([*run, '50', '--timing-only'], capture_output=True, text=True)
            self.assertEqual(timing_only.returncode, 2)
            self.assertIn('requires image records', timing_only.stderr)
            single_pose_args = [*run, '50', '--pose-count', '1']
            wrong_lanes = subprocess.run(single_pose_args, capture_output=True, text=True)
            self.assertEqual(wrong_lanes.returncode, 2)
            self.assertIn('lanes outside the configured pose count', wrong_lanes.stderr)
            midpoint_rows = [row for row in rows if row.split(',', 2)[1] != '2']
            capture.write_text(''.join(midpoint_rows), encoding='ascii')
            single_pose = subprocess.run([*single_pose_args, '--refresh-hz', '120000/1001'],
                                         capture_output=True, text=True)
            self.assertEqual(single_pose.returncode, 0, single_pose.stderr)
            invalid_refresh = subprocess.run([*single_pose_args, '--refresh-hz', '120/0'],
                                             capture_output=True, text=True)
            self.assertEqual(invalid_refresh.returncode, 2)
            self.assertIn('expected a positive refresh rate', invalid_refresh.stderr)

    def test_pose_coverage_does_not_credit_frames_across_explicit_holds(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/benchmark_frame_readiness.py'
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'holds.csv'
            cuts = Path(temporary) / 'cuts.txt'
            cuts.write_text('8\n', encoding='ascii')
            rows = []
            for sequence, tick in enumerate((0, 4, 8, 24, 28)):
                for lane in ((0, 1) if sequence in (1, 2, 4) else (0,)):
                    rows.extend((f'image,{lane},{sequence},2,1,4,{lane}-{sequence}\n',
                                 f'ready,{lane},{sequence},{tick},{tick * 1000},{tick * 1000}\n'))
            capture.write_text(''.join(rows), encoding='ascii')

            result = subprocess.run(
                [sys.executable, str(script), str(capture), '--pose-count', '1', '--guest-tick-hz', '1000',
                 '--refresh-hz', '500', '--camera-cut-ticks', str(cuts), '--hold-original-gap-ms', '8',
                 '--allow-missing-poses', '--min-distinct-pose-coverage', '75'],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('Distinct pose coverage was 50.00%', result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['missing_pose_frames'], 0)
            self.assertEqual(report['unavailable_pose_refreshes'], 0)
            audit = report['intermediate_image_audit']
            self.assertEqual(audit['camera_cut_intervals'], 1)
            self.assertEqual(audit['long_original_intervals'], 1)
            self.assertEqual(audit['pose_records_during_holds'], 1)
            self.assertEqual(audit['intervals_with_new_pose_images'], 2)

    def test_timing_only_counts_misses_without_image_change_metrics(self):
        with TemporaryDirectory() as temporary:
            capture = Path(temporary) / 'timing.csv'
            capture.write_text(
                'ready,0,0,0,0,0\n'
                'ready,1,1,1,0,5000\n'
                'ready,2,1,2,0,3000\n'
                'ready,0,1,3,0,3000\n',
                encoding='ascii',
            )
            frames = read_frames(capture, timing_only=True)
            selected = schedule(frames, 0, 1000, 1000)
            self.assertEqual(evaluate(selected, 1000, [1, 4], 0), {
                'selected_refreshes': 4,
                'required_start_buffer_ms': 4,
                'buffers': [
                    {'buffer_ms': 1, 'missed_input_deadlines': 1},
                    {'buffer_ms': 4, 'missed_input_deadlines': 0},
                ],
            })

    def test_misses_are_attributed_using_production_and_observation_times(self):
        native = {
            0: Frame(0, 0, 0, 0, 0, None),
            1: Frame(0, 1, 1, 1200, 1250, None),
            2: Frame(0, 2, 2, 1500, 1600, None),
            3: Frame(0, 3, 3, 2500, 2600, None),
        }
        selected = [native[0], Frame(1, 1, 1, 1500, 1700, None),
                    Frame(1, 2, 2, 2300, 2400, None), Frame(2, 3, 3, 2800, 3300, None)]
        result = evaluate(selected, 1000, [0, 0.4], 0, native_frames=native)
        self.assertEqual(result['buffers'][0]['missed_by_stage'], {
            'native_frame': 1, 'pose_pipeline': 1, 'reader_observation': 1,
        })
        self.assertEqual(result['buffers'][1]['missed_by_stage'], {
            'native_frame': 0, 'pose_pipeline': 1, 'reader_observation': 0,
        })
