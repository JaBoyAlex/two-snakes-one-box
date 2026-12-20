import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import benchmark_boot


class BenchmarkTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows processor affinity')
    def test_benchmark_affinity_is_inherited_and_restored_after_failure(self):
        query_child = [sys.executable, '-c', """
import ctypes as c
from ctypes import wintypes as w

kernel = c.WinDLL('kernel32', use_last_error=True)
kernel.GetCurrentProcess.restype = w.HANDLE
kernel.GetProcessAffinityMask.argtypes = [
    w.HANDLE, c.POINTER(c.c_size_t), c.POINTER(c.c_size_t)]
kernel.GetActiveProcessorGroupCount.restype = w.WORD
mask, system = c.c_size_t(), c.c_size_t()
if not kernel.GetProcessAffinityMask(kernel.GetCurrentProcess(), c.byref(mask), c.byref(system)):
    raise c.WinError(c.get_last_error())
print(kernel.GetActiveProcessorGroupCount(), mask.value)
"""]
        groups, original = map(int, subprocess.check_output(query_child).split())
        if groups != 1:
            self.skipTest('Benchmark affinity requires one processor group')
        constrained = original & -original
        with self.assertRaisesRegex(RuntimeError, 'test launch failure'):
            with benchmark_boot.benchmark_cpu_affinity(constrained):
                self.assertEqual(subprocess.check_output(query_child).split(),
                                 [b'1', str(constrained).encode()])
                raise RuntimeError('test launch failure')
        self.assertEqual(subprocess.check_output(query_child).split(), [b'1', str(original).encode()])

    def test_static_recomp_shutdown_separates_fallback_steps_from_instruction_hooks(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'runtime.log'
            path.write_bytes(b'[staticrecomp] core init\r\n')
            self.assertIsNone(benchmark_boot.read_static_recomp_shutdown(path))
            with path.open('ab') as log:
                log.write(b'other diagnostic [staticrecomp] shutdown: native=23 fallback=0 native_exc=1 hook_fb=98\r\n')
            self.assertEqual(benchmark_boot.read_static_recomp_shutdown(path), {
                'native_dispatches': 23, 'interpreter_fallback_steps': 0,
                'instruction_fallback_calls': 98, 'instruction_fallback_instructions': 98,
            })

    def test_verification_state_is_independent_of_jit_and_interpreter_work(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'runtime.log'
            prefix = b'[staticrecomp] shutdown: native=40 fallback=0 native_exc=0 hook_fb=98 '
            path.write_bytes(prefix + b'smc_failed=1 verifications=153 reverify_events=11\n')
            result = benchmark_boot.read_static_recomp_shutdown(path)
            self.assertEqual(result['failed_chunks_at_shutdown'], 1)
            self.assertEqual(result['chunk_verifications'], 153)
            self.assertEqual(result['reverification_events'], 11)
            self.assertNotIn('jit_fallback_entries', result)
            with path.open('ab') as stream:
                stream.write(prefix + b'smc_failed=0 jit_entries=62119668 batched_lines=40\n')
            result = benchmark_boot.read_static_recomp_shutdown(path)
            self.assertEqual(result['failed_chunks_at_shutdown'], 0)
            self.assertEqual(result['jit_fallback_entries'], 62119668)
            self.assertEqual(result['interpreter_fallback_steps'], 0)
            self.assertEqual(result['instruction_fallback_calls'], 58)
            self.assertNotIn('chunk_verifications', result)

    def test_mismatch_ranges_are_per_run_and_independent_of_shutdown_state(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'runtime.log'
            chunk = b'[staticrecomp] SMC: chunk '
            shutdown = b'[staticrecomp] shutdown: native=2 fallback=0 native_exc=0 hook_fb=0 smc_failed=1\n'
            events = (chunk + b'[0x8000a000,0x8000b000) hash mismatch; interpreter until next invalidation\n'
                      + chunk + b'[0x8000A000, 0x8000B000) hash mismatch. Using JIT fallback\n'
                      + chunk + b'[0x8000B000,0x8000C000) hash mismatch. Using JIT fallback\n'
                      + chunk + b'[0x8000C000,0x8000B000) hash mismatch\n')
            path.write_bytes(events + shutdown)
            result = benchmark_boot.read_static_recomp_shutdown(path)
            self.assertEqual(result['verification_mismatch_ranges'], {
                '[0x8000A000,0x8000B000)': 2, '[0x8000B000,0x8000C000)': 1})
            self.assertEqual(result['verification_mismatch_events'], 3)
            self.assertEqual(result['failed_chunks_at_shutdown'], 1)
            self.assertNotIn('jit_fallback_entries', result)
            init = b'[staticrecomp] core init\n'
            for boundary in (init, shutdown):
                path.write_bytes(events + boundary + shutdown)
                self.assertNotIn('verification_mismatch_ranges', benchmark_boot.read_static_recomp_shutdown(path))
            path.write_bytes(shutdown + init + events)
            self.assertIsNone(benchmark_boot.read_static_recomp_shutdown(path))

    def test_cache_batches_count_guest_instructions_separately_from_hook_calls(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'runtime.log'
            prefix = (b'[staticrecomp] CPU cache batching active\n'
                      b'[staticrecomp] shutdown: native=40 fallback=2 native_exc=0 hook_fb=98 cycles=300')
            path.write_bytes(prefix + b'\n')
            legacy = benchmark_boot.read_static_recomp_shutdown(path)
            self.assertEqual(legacy['instruction_fallback_instructions'], 98)
            self.assertNotIn('instruction_fallback_calls', legacy)
            for count in (0, 75):
                path.write_bytes(prefix + f' batched_lines={count}\n'.encode())
                result = benchmark_boot.read_static_recomp_shutdown(path)
                self.assertEqual(result['instruction_fallback_calls'], 98 - count)
                self.assertEqual(result['batched_cache_lines'], count)
                self.assertEqual(result['interpreter_fallback_steps'], 2)
            path.write_bytes(prefix + b' batched_lines=99\n')
            with self.assertRaisesRegex(ValueError, 'Batched cache lines'):
                benchmark_boot.read_static_recomp_shutdown(path)

    @unittest.skipUnless(os.name == 'nt', 'Windows process priority')
    def test_benchmark_requests_and_records_the_runner_priority(self):
        for priority, flag in (('normal', subprocess.NORMAL_PRIORITY_CLASS),
                               ('below-normal', subprocess.BELOW_NORMAL_PRIORITY_CLASS)):
            with (self.subTest(priority=priority), TemporaryDirectory() as directory,
                  patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                  patch.object(benchmark_boot, 'windows_process_priority', return_value=priority) as read,
                  patch('builtins.print')):
                work = Path(directory)
                process = launch.return_value
                process.pid = 123
                process.poll.return_value = 0
                process.returncode = 0
                benchmark_boot.benchmark('aot', 'runner', 'disc', 'module', work,
                                         True, 'D3D', 1, None, False, process_priority=priority)
                self.assertEqual(launch.call_args.kwargs['creationflags'], flag)
                read.assert_called_once_with(123)
                summary = json.loads((work / 'summary.json').read_text(encoding='utf-8'))
                self.assertEqual(summary['requested_process_priority'], priority)
                self.assertEqual(summary['active_process_priority'], priority)

    def test_cpu_shares_require_consistent_windows_counters(self):
        first = dict(host_cpu_total_ticks=10, host_cpu_idle_ticks=2, process_cpu_seconds=1.0)
        last = dict(host_cpu_total_ticks=40_000_010, host_cpu_idle_ticks=10_000_002,
                    process_cpu_seconds=1.5)
        busy = {'host_cpu_busy_ratio': 0.75}
        self.assertEqual(benchmark_boot.host_cpu_ratios(first, last), busy)
        self.assertEqual(benchmark_boot.host_cpu_ratios(first, last, single_group=True),
                         dict(busy, runner_cpu_ratio=0.125, other_cpu_ratio=0.625))
        for value in (0.5, 5.0, float('nan')):
            self.assertEqual(benchmark_boot.host_cpu_ratios(
                first, dict(last, process_cpu_seconds=value), single_group=True), busy)
        self.assertEqual(benchmark_boot.host_cpu_ratios(last, first, single_group=True), {})

    def test_cpu_comparison_aligns_guest_time_across_replays(self):
        def run(points):
            return {'samples': [{'guest_ticks': tick, 'process_cpu_seconds': cpu,
                                 'throttle_clock_hz': 100, 'frame_count': frames, 'present_count': presents}
                                for tick, cpu, frames, presents in points]}

        runs = {'reference': run([(100, 1.0, 20, 40), (300, 3.0, 80, 160)]),
                'candidate': run([(150, 5.0, 100, 200), (250, 5.5, 160, 260)])}
        self.assertEqual(benchmark_boot.compare_aligned_cpu(runs), {
            'guest_tick_range': {'start': 150, 'end': 250},
            'guest_seconds': 1.0,
            'draw_counter': 'frame_count',
            'cpu_ms_per_guest_second': {'reference': 1000.0, 'candidate': 500.0},
            'drawn_frames_per_guest_second': {'reference': 30.0, 'candidate': 60.0},
            'presents_per_guest_second': {'reference': 60.0, 'candidate': 60.0},
        })

        for sample, timestamp in zip(runs['reference']['samples'], (50_000_000, 54_000_000)):
            sample['host_clock_us'] = timestamp
        for sample, timestamp in zip(runs['candidate']['samples'], (20_000_000, 21_000_000)):
            sample['host_clock_us'] = timestamp
        aligned = benchmark_boot.compare_aligned_cpu(runs)
        self.assertEqual(aligned['sustained_guest_speed'], {'reference': 0.5, 'candidate': 1.0})
        self.assertEqual(aligned['presents_per_host_second'], {'reference': 30.0, 'candidate': 60.0})

        for sample, count in zip(runs['candidate']['samples'], (20, 50)):
            sample['new_xfb_count'] = count
        self.assertEqual(benchmark_boot.compare_aligned_cpu(runs)['draw_counter'], 'frame_count')
        for sample, count in zip(runs['reference']['samples'], (10, 50)):
            sample['new_xfb_count'] = count
        exact = benchmark_boot.compare_aligned_cpu(runs)
        self.assertEqual(exact['draw_counter'], 'new_xfb_count')
        self.assertEqual(exact['drawn_frames_per_guest_second'], {'reference': 20.0, 'candidate': 30.0})

        for name, counters in {'reference': [(100, 1000), (160, 1200)],
                               'candidate': [(300, 4000), (330, 4400)]}.items():
            for sample, (idle, total) in zip(runs[name]['samples'], counters):
                sample.update(host_cpu_idle_ticks=idle, host_cpu_total_ticks=total)
        with_load = benchmark_boot.compare_aligned_cpu(runs)
        self.assertEqual(with_load['host_cpu_busy_ratio'], {'reference': 0.7, 'candidate': 0.925})
        self.assertNotIn('other_cpu_ratio', with_load)
        for run_data in runs.values():
            run_data['processor_groups'] = 1
            for sample in run_data['samples']:
                sample['host_cpu_total_ticks'] *= 1_000_000
                sample['host_cpu_idle_ticks'] *= 1_000_000
        split = benchmark_boot.compare_aligned_cpu(runs)
        self.assertEqual(split['runner_cpu_ratio'], {'reference': 0.1, 'candidate': 0.0125})
        self.assertEqual(split['other_cpu_ratio'], {'reference': 0.6, 'candidate': 0.9125})
        runs['candidate']['processor_groups'] = 2
        self.assertNotIn('runner_cpu_ratio', benchmark_boot.compare_aligned_cpu(runs))
        del runs['reference']['samples'][0]['host_cpu_idle_ticks']
        self.assertNotIn('host_cpu_busy_ratio', benchmark_boot.compare_aligned_cpu(runs))

        runs['candidate']['samples'][1]['host_clock_us'] = 20_000_000
        legacy_metrics = benchmark_boot.compare_aligned_cpu(runs)
        self.assertNotIn('sustained_guest_speed', legacy_metrics)
        self.assertEqual(legacy_metrics['cpu_ms_per_guest_second'], aligned['cpu_ms_per_guest_second'])

        for run_data, generation in zip(runs.values(), (0, 2)):
            for sample in run_data['samples']:
                sample['state_load_generation'] = generation
        self.assertIsNotNone(benchmark_boot.compare_aligned_cpu(runs))
        runs['candidate']['samples'][1]['state_load_generation'] = 4
        self.assertIsNone(benchmark_boot.compare_aligned_cpu(runs))
        runs['candidate']['samples'][1]['state_load_generation'] = 2

        runs['candidate']['samples'][1]['throttle_clock_hz'] = 200
        self.assertIsNone(benchmark_boot.compare_aligned_cpu(runs))
        runs['candidate'] = run([(350, 5.0, 100, 200), (450, 5.5, 160, 260)])
        self.assertIsNone(benchmark_boot.compare_aligned_cpu(runs))

    def test_compare_scale_runs_in_both_orders_with_the_same_backend(self):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            runner = work / 'runner'
            runner.touch()
            (work / 'prepared.json').write_text(json.dumps({'discs': [{'root': 'disc', 'module': 'module'}]}))
            sequence = work / 'sequence.txt'
            sequence_text = 'command=pad_sequence\nport=0\nstep.1.fields=10\n'
            sequence.write_text(sequence_text, encoding='utf-8-sig')
            argv = ['benchmark_boot', '--data', directory, '--runner', str(runner), '--output', directory,
                    '--windowed', 'Vulkan', '--internal-scale', '1', '--compare-scale', '4', '--shared-thread',
                    '--pad-sequence', str(sequence), '--warmup-seconds', '0']
            with (patch.object(sys, 'argv', argv), patch.object(benchmark_boot, 'benchmark', return_value=True) as run,
                  patch('builtins.print')):
                self.assertEqual(benchmark_boot.main(), 0)
            self.assertEqual([call.args[4].name for call in run.call_args_list],
                             ['1x-first', '4x-second', '4x-first', '1x-second'])
            self.assertEqual([call.kwargs['internal_scale'] for call in run.call_args_list], [1, 4, 4, 1])
            self.assertTrue(all(call.kwargs['dual_core'] is False for call in run.call_args_list))
            self.assertTrue(all(call.kwargs['warmup_seconds'] == 0 for call in run.call_args_list))
            self.assertTrue(all(call.kwargs['pad_sequence'] == sequence_text for call in run.call_args_list))
            self.assertTrue(all(call.args[6] == 'Vulkan' and call.args[0] == 'aot' for call in run.call_args_list))

    def test_compare_backend_accepts_opengl_in_both_run_orders(self):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            runner = work / 'runner'
            runner.touch()
            (work / 'prepared.json').write_text(json.dumps({'discs': [{'root': 'disc', 'module': 'module'}]}))
            argv = ['benchmark_boot', '--data', directory, '--runner', str(runner), '--output', directory,
                    '--windowed', 'Vulkan', '--compare-backend', 'OGL']
            with (patch.object(sys, 'argv', argv),
                  patch.object(benchmark_boot, 'benchmark', return_value=True) as run,
                  patch('builtins.print')):
                self.assertEqual(benchmark_boot.main(), 0)
            self.assertEqual([call.args[6] for call in run.call_args_list], ['Vulkan', 'OGL', 'OGL', 'Vulkan'])
            self.assertTrue(all(call.args[5] for call in run.call_args_list))

    def test_xfb_override_keeps_frame_interval_logging(self):
        for mode, texture_only in (('guest-memory', 'False'), ('texture-only', 'True')):
            with (self.subTest(mode=mode), TemporaryDirectory() as directory,
                  patch.object(benchmark_boot.subprocess, 'Popen') as launch, patch('builtins.print')):
                work = Path(directory)
                process = launch.return_value
                process.poll.return_value = 0
                process.returncode = 0
                benchmark_boot.benchmark('aot', 'runner', 'disc', 'module', work,
                                         True, 'D3D', 1, None, False,
                                         frame_times=True, xfb_copies=mode, window_position=(-1500, 660))
                graphics = (work / 'user/Config/GFX.ini').read_text()
                self.assertIn('[Settings]\nLogRenderTimeToFile = True', graphics)
                self.assertIn(f'[Hacks]\nXFBToTextureEnable = {texture_only}', graphics)
                dolphin = (work / 'user/Config/Dolphin.ini').read_text()
                self.assertIn('[DSP]\nVolume = 5\n', dolphin)
                self.assertIn('[Display]\nRenderWindowXPos = -1500\nRenderWindowYPos = 660\n'
                              'RenderWindowMonitor = last\n', dolphin)
                summary = json.loads((work / 'summary.json').read_text())
                self.assertEqual(summary['xfb_copies_requested'], mode)

    def test_compare_video_polling_writes_both_options_in_both_orders(self):
        self.check_reduced_setting_comparison('--compare-video-polling', 'Vulkan',
                                              'TwinSnakesReducedVideoPolling',
                                              'reduced_video_polling_requested')

    def test_compare_fifo_writes_uses_separate_threads_in_both_orders(self):
        self.check_reduced_setting_comparison('--compare-fifo-writes', 'OGL',
                                              'TwinSnakesReducedFifoWrites',
                                              'reduced_fifo_writes_requested',
                                              'GPUDeterminismMode = none\nSyncGPU = False\n')

    def check_reduced_setting_comparison(self, comparison, backend, setting, report_field, extra_core=''):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            runner = work / 'runner'
            runner.touch()
            (work / 'prepared.json').write_text(json.dumps({'discs': [{'root': 'disc', 'module': 'module'}]}))
            argv = ['benchmark_boot', '--data', directory, '--runner', str(runner), '--output', directory,
                    '--windowed', backend, comparison]
            with (patch.object(sys, 'argv', argv),
                  patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                  patch('builtins.print')):
                process = launch.return_value
                process.poll.return_value = 0
                process.returncode = 0
                self.assertEqual(benchmark_boot.main(), 1)
            self.assertEqual(launch.call_count, 4)
            cases = [('standard-first', False), ('reduced-second', True),
                     ('reduced-first', True), ('standard-second', False)]
            for call, (label, enabled) in zip(launch.call_args_list, cases):
                argv = call.args[0]
                profile = Path(argv[argv.index('--user-dir') + 1])
                self.assertEqual(profile.parent.name, label)
                self.assertIn(f'[Core]\nCPUThread = True\n{setting} = {enabled}\n{extra_core}',
                              (profile / 'Config/Dolphin.ini').read_text())
                self.assertEqual(argv[argv.index('--graphics') + 1], backend)
                self.assertEqual(call.kwargs['env']['MODERNGEKKO_STATICRECOMP'], '1')
                summary = json.loads((profile.parent / 'summary.json').read_text())
                self.assertIs(summary[report_field], enabled)

    def test_jit_profiles_check_disc_bytes_and_reject_rel(self):
        for key in ('jit_cache_loop_ranges', 'jit_25c04_ranges', 'jit_vector_math_ranges'):
            with self.subTest(key=key):
                self.check_jit_profile(key)

    def check_jit_profile(self, key):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            dol = data / 'disc/sys/main.dol'
            dol.parent.mkdir(parents=True)
            dol.write_bytes(b'changed')
            profile = json.loads((Path(benchmark_boot.__file__).resolve().parents[1] /
                                  'supported-builds.json').read_text(encoding='utf-8'))['builds'][0]
            disc = {'root': 'disc', 'metadata': profile}
            self.assertIsNone(benchmark_boot.verified_jit_ranges(data, {}, disc, key))
            with patch.object(benchmark_boot.hashlib, 'sha256') as sha:
                sha.return_value.hexdigest.return_value = profile['dol_sha256']
                self.assertEqual(benchmark_boot.verified_jit_ranges(data, {}, disc, key),
                                 ','.join(profile[key]))
                self.assertIsNone(benchmark_boot.verified_jit_ranges(data, {'identity': {'rel': {}}}, disc, key))
                disc['metadata'] = dict(profile, revision=99)
                self.assertIsNone(benchmark_boot.verified_jit_ranges(data, {}, disc, key))

    def test_jit_comparisons_isolate_overrides_and_check_counters(self):
        for option, label in (('--compare-cache-loops', 'cache'), ('--compare-jit-25c04', '25c04'),
                              ('--compare-jit-vector', 'vector')):
            with self.subTest(option=option):
                self.check_jit_comparison(option, label)

    def check_jit_comparison(self, option, label):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            runner = root / 'runner'
            runner.touch()
            (root / 'prepared.json').write_text(json.dumps({'discs': [{'root': 'disc', 'module': 'module'}]}))
            argv = ['benchmark_boot', '--data', directory, '--runner', str(runner),
                    '--output', directory, option]
            key = 'STATICRECOMP_PROFILE_FALLBACK_RANGES'
            override = 'STATICRECOMP_FALLBACK_RANGES'
            with (patch.object(sys, 'argv', argv), patch.dict(os.environ, {key: 'bad', override: 'bad'}),
                  patch.object(benchmark_boot, 'verified_jit_ranges', return_value='100-200') as verified,
                  patch.object(benchmark_boot.subprocess, 'Popen') as launch, patch('builtins.print')):
                process = launch.return_value
                process.poll.return_value = process.returncode = 0
                logs = iter([(0, ''), (1, 'jit_entries=3'), (0, 'jit_entries=3'), (0, 'jit_entries=0')])

                def run(command, **kwargs):
                    steps, jit = next(logs)
                    kwargs['stdout'].write(f'[staticrecomp] shutdown: native=9 fallback={steps} '
                                           f'native_exc=0 hook_fb=4 {jit}\n'.encode())
                    return process

                launch.side_effect = run
                self.assertEqual(benchmark_boot.main(), 1)
            self.assertEqual(launch.call_count, 4)
            if label == 'vector':
                self.assertEqual(verified.call_args.args[-1], 'jit_vector_math_ranges')
            for call, expected, valid in zip(launch.call_args_list, (None, '100-200', '100-200', None),
                                             (False, False, True, False)):
                command = call.args[0]
                self.assertNotIn(override, call.kwargs['env'])
                self.assertEqual(call.kwargs['env'].get(key), expected)
                case = Path(command[command.index('--user-dir') + 1]).parent
                summary = json.loads((case / 'summary.json').read_text())
                self.assertEqual(summary[f'jit_{label}_ranges_requested'], expected or '')
                self.assertIs(summary['jit_counters_valid'], valid)

    def test_compare_cache_batching_writes_both_options_and_reports_activation(self):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            runner = work / 'runner'
            runner.touch()
            (work / 'prepared.json').write_text(json.dumps({'discs': [{'root': 'disc', 'module': 'module'}]}))
            argv = ['benchmark_boot', '--data', directory, '--runner', str(runner), '--output', directory,
                    '--windowed', 'OGL', '--shared-thread', '--compare-cache-batching']
            with (patch.object(sys, 'argv', argv),
                  patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                  patch('builtins.print')):
                process = launch.return_value
                process.poll.return_value = 0
                process.returncode = 0

                def run(command, **kwargs):
                    if Path(command[command.index('--user-dir') + 1]).parent.name == 'batched-first':
                        kwargs['stdout'].write(b'[staticrecomp] CPU cache batching active\n')
                    return process

                launch.side_effect = run
                self.assertEqual(benchmark_boot.main(), 1)
            self.assertEqual(launch.call_count, 4)
            cases = [('standard-first', False), ('batched-second', True),
                     ('batched-first', True), ('standard-second', False)]
            for call, (label, enabled) in zip(launch.call_args_list, cases):
                args = call.args[0]
                profile = Path(args[args.index('--user-dir') + 1])
                self.assertEqual(profile.parent.name, label)
                self.assertIn(f'[Core]\nCPUThread = False\nTwinSnakesCacheBatching = {enabled}\n',
                              (profile / 'Config/Dolphin.ini').read_text())
                self.assertEqual(args[args.index('--graphics') + 1], 'OGL')
                self.assertEqual(call.kwargs['env']['MODERNGEKKO_STATICRECOMP'], '1')
                summary = json.loads((profile.parent / 'summary.json').read_text())
                self.assertIs(summary['cache_batching_requested'], enabled)
                self.assertIs(summary['cache_batching_activated'], label == 'batched-first')

    def test_reports_input_completion_separately_from_replay_success(self):
        for outcome in ('completed', 'rejected', 'pending', 'crashed-after-input', 'forced-after-input'):
            with self.subTest(outcome=outcome), TemporaryDirectory() as directory:
                input_completed = outcome not in ('rejected', 'pending')
                work = Path(directory)
                control = work / 'control'
                command = control / 'commands/benchmark-pad-sequence.txt'
                sequence = 'command=pad_sequence\nport=0\nstep.1.fields=30\nstep.1.main_x=0.5\n'
                elapsed = 0.0
                requests = []
                error = ''

                def poll_status(interval):
                    nonlocal elapsed, error
                    elapsed += interval
                    if command.is_file() and not requests:
                        requests.append((elapsed, command.read_text()))
                        if input_completed:
                            processed = control / 'processed'
                            processed.mkdir()
                            command.rename(processed / command.name)
                        elif outcome == 'rejected':
                            error = f'{command.name}: invalid test input'
                    frame = int(elapsed * 60)
                    (control / 'status.txt').write_text(
                        f'booted=1\nstate=running\nspeed=1\nframe_count={frame}\n'
                        f'present_count={frame}\nlast_command=load-checkpoint.txt\nlast_error={error}\n')

                with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                      patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                      patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                      patch('builtins.print')):
                    process = launch.return_value
                    process.poll.return_value = None
                    process.returncode = 0xc0000005 if outcome == 'crashed-after-input' else 0
                    if outcome == 'forced-after-input':
                        process.wait.side_effect = [benchmark_boot.subprocess.TimeoutExpired('runner', 20), 0]
                    succeeded = benchmark_boot.benchmark(
                        'aot', 'runner', 'disc', 'module', work, False, 'Vulkan', 2,
                        'checkpoint', False, pad_sequence=sequence)

                self.assertEqual(requests, [(3.5, sequence)])
                summary = json.loads((work / 'summary.json').read_text())
                self.assertEqual(succeeded, outcome == 'completed')
                self.assertEqual(summary['completed'], succeeded)
                self.assertEqual(summary['pad_sequence_completed'], input_completed)
                self.assertEqual(summary['forced_stop'], outcome == 'forced-after-input')
                if outcome == 'rejected':
                    self.assertEqual(summary['pad_sequence_error'], 'invalid test input')
                elif outcome == 'pending':
                    self.assertIn('did not finish', summary['pad_sequence_error'])

    def test_reports_ending_draw_pause_while_duplicate_presents_continue(self):
        for limit, expected_success in ((None, True), (1.5, True), (1.0, False)):
            with self.subTest(limit=limit):
                self.check_ending_draw_pause(limit, expected_success)

    def test_zero_warmup_checks_for_a_draw_pause_as_soon_as_checkpoint_loads(self):
        for warmup, expected_pause in ((3, 0.0), (0, 1.5)):
            with self.subTest(warmup=warmup), TemporaryDirectory() as directory:
                work = Path(directory)
                elapsed = 0.0

                def poll_status(interval):
                    nonlocal elapsed
                    elapsed += interval
                    checkpoint = 'load-checkpoint.txt' if elapsed >= 0.75 else ''
                    frame = 1 + max(0, int((elapsed - 2.25) * 4))
                    (work / 'control/status.txt').write_text(
                        f'booted=1\nstate=running\nspeed=1\nlast_command={checkpoint}\n'
                        f'frame_count={frame}\npresent_count={int(elapsed * 60)}\n')

                with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                      patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                      patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                      patch('builtins.print')):
                    launch.return_value.poll.return_value = None
                    launch.return_value.returncode = 0
                    succeeded = benchmark_boot.benchmark(
                        'jit', 'runner', 'disc', 'module', work, False, 'D3D', 5, 'checkpoint', False,
                        max_video_pause=1.0, warmup_seconds=warmup)

                summary = json.loads((work / 'summary.json').read_text())
                self.assertEqual(summary['warmup_seconds'], warmup)
                self.assertEqual(summary['samples'][0]['seconds_since_boot'], 0.5 + warmup)
                self.assertEqual(summary['checkpoint_ready_seconds'], 0.75)
                self.assertEqual(summary['counter_pauses']['drawn_frames']['longest_seconds'], expected_pause)
                self.assertEqual(succeeded, expected_pause < 1.0)

    def test_longest_draw_pause_keeps_guest_and_cpu_progress_from_the_same_samples(self):
        samples = [
            {'seconds_since_boot': 3.0, 'new_xfb_count': 10, 'guest_ticks': 120,
             'host_clock_us': 3_000_000, 'process_cpu_seconds': 2.0},
            {'seconds_since_boot': 4.25, 'new_xfb_count': 10, 'guest_ticks': 120,
             'host_clock_us': 4_250_000, 'process_cpu_seconds': 2.046875},
            {'seconds_since_boot': 4.5, 'new_xfb_count': 11, 'guest_ticks': 130,
             'host_clock_us': 4_500_000, 'process_cpu_seconds': 2.12},
            {'seconds_since_boot': 5.0, 'new_xfb_count': 11, 'guest_ticks': 150,
             'host_clock_us': 5_000_000, 'process_cpu_seconds': 2.35},
        ]
        self.assertEqual(benchmark_boot.summarize_counter_pauses(samples, 'new_xfb_count'), {
            'longest_seconds': 1.25, 'ending_seconds': 0.5,
            'longest_span': {
                'guest_ticks_advanced': 0,
                'process_cpu_seconds': 0.046875,
                'host_clock_us': {'start': 3_000_000, 'end': 4_250_000},
            },
        })

    def check_ending_draw_pause(self, limit, expected_success):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            elapsed = 0.0

            def poll_status(interval):
                nonlocal elapsed
                elapsed += interval
                # Draw once after sampling begins, pause and recover, then freeze.
                frame = 3 if elapsed >= 4.25 else 2 if elapsed >= 3.5 else 1
                (work / 'control/status.txt').write_text(
                    f'booted=1\nstate=running\nspeed=1\nvps=60\nfps=30\n'
                    f'frame_count={frame}\npresent_count={int(elapsed * 60)}\n')

            with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                  patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                  patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                  patch('builtins.print')):
                process = launch.return_value
                process.poll.return_value = None
                process.returncode = 0
                succeeded = benchmark_boot.benchmark('jit', 'runner', 'disc', 'module',
                                                     work, True, 'D3D', 2, None, False,
                                                     max_video_pause=limit)

            summary = json.loads((work / 'summary.json').read_text())
            self.assertEqual(succeeded, expected_success)
            self.assertEqual(summary['completed'], expected_success)
            if limit is not None:
                self.assertEqual(summary['max_video_pause_seconds'], limit)
                self.assertEqual(summary['video_pause_exceeded'], not expected_success)
            self.assertTrue(summary['drawn_frames_advanced'])
            self.assertEqual(summary['counter_pauses'], {
                'drawn_frames': {'longest_seconds': 1.0, 'ending_seconds': 1.0},
                'presents': {'longest_seconds': 0.0, 'ending_seconds': 0.0},
            })

    def test_vblank_limit_excludes_render_holds_and_requires_interval_data(self):
        for interval, expected in ((25, 'passed'), (50, 'failed'), (None, 'unavailable')):
            with self.subTest(interval=interval), TemporaryDirectory() as directory:
                work = Path(directory)
                elapsed = 0.0

                def poll_status(sleep):
                    nonlocal elapsed
                    elapsed += sleep
                    frame = int(elapsed * 60)
                    (work / 'control/status.txt').write_text(
                        f'booted=1\nstate=running\nspeed=1\nframe_count={frame}\npresent_count={frame}\n')
                    logs = work / 'user/Logs'
                    with (logs / 'render_times.txt').open('a', encoding='ascii') as stream:
                        stream.write('482\n')
                    if interval is not None:
                        with (logs / 'vblank_times.txt').open('a', encoding='ascii') as stream:
                            stream.write('180\n' if elapsed < 3.25 else f'{interval}\n')

                with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                      patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                      patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                      patch('builtins.print')):
                    process = launch.return_value
                    process.poll.return_value = None
                    process.returncode = 0
                    succeeded = benchmark_boot.benchmark('aot', 'runner', 'disc', 'module', work,
                                                         False, 'Vulkan', 5, None, False,
                                                         max_vblank_interval_ms=25)

                summary = json.loads((work / 'summary.json').read_text())
                self.assertEqual(summary['max_vblank_interval_ms'], 25)
                self.assertEqual(summary['vblank_interval_check'], expected)
                self.assertEqual(succeeded, expected == 'passed')
                self.assertEqual(summary['frame_intervals_ms']['render']['maximum'], 482)

    def test_sustained_speed_check_uses_tick_rate_and_requires_constant_throttle(self):
        cases = ((99, 100, None, 'passed'), (85, 100, None, 'failed'),
                 (99, 0, None, 'unavailable'), (99, None, None, 'unavailable'),
                 (100, 100, 1.05, 'passed'), (120, 100, 1.05, 'failed'))
        for rate, throttle, maximum, expected in cases:
            with self.subTest(rate=rate, throttle=throttle, maximum=maximum):
                self.check_sustained_speed(rate, throttle, maximum, expected)

    def test_sustained_speed_check_distinguishes_warmup_load_from_mid_sample_load(self):
        self.check_sustained_speed(100, 100, None, 'passed', load_at=2.0)
        self.check_sustained_speed(100, 100, None, 'unavailable', load_at=4.0)

    def check_sustained_speed(self, rate, throttle, maximum, expected, *, load_at=None):
        with TemporaryDirectory() as directory:
            work = Path(directory)
            elapsed = 0.0

            def poll_status(interval):
                nonlocal elapsed
                elapsed += interval
                frame = int(elapsed * 60)
                clock = f'throttle_clock_hz={throttle if throttle is not None else frame}\n'
                ticks = int(elapsed * rate)
                if load_at is not None:
                    loaded = elapsed >= load_at
                    clock += f'state_load_generation={2 if loaded else 0}\n'
                    ticks += 10_000 if loaded else 0
                (work / 'control/status.txt').write_text(
                    f'booted=1\nstate=running\nspeed=1\nframe_count={frame}\n'
                    f'present_count={frame}\nguest_ticks={ticks}\n' + clock)

            with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                  patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                  patch.object(benchmark_boot.time, 'perf_counter_ns', return_value=123_456_789),
                  patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                  patch('builtins.print')):
                process = launch.return_value
                process.poll.return_value = None
                process.returncode = 0
                succeeded = benchmark_boot.benchmark('aot', 'runner', 'disc', 'module',
                                                     work, False, 'Null', 2, None, False,
                                                     min_guest_speed=0.95, max_guest_speed=maximum)

            summary = json.loads((work / 'summary.json').read_text())
            self.assertEqual(summary['samples'][0]['host_clock_us'], 123_456)
            self.assertEqual(summary['median_speed'], 1.0)
            self.assertEqual(summary['min_guest_speed'], 0.95)
            self.assertEqual(summary.get('max_guest_speed'), maximum)
            self.assertEqual(summary['guest_speed_check'], expected)
            self.assertEqual(summary['completed'], expected == 'passed')
            self.assertEqual(succeeded, expected == 'passed')
            if load_at is not None:
                crossed_state_load = expected == 'unavailable'
                self.assertEqual(summary['state_load_generation_changed'], crossed_state_load)
                self.assertEqual(summary['state_load_generations'], [0, 2] if crossed_state_load else [2])
                self.assertEqual('guest_ticks_per_host_second' in summary, not crossed_state_load)

    def test_distinguishes_new_frames_from_duplicate_presents(self):
        cases = ((False, False, 100, False), (True, False, 100, False), (True, True, 100, False),
                 (True, False, 30, False), (False, False, 30, True), (True, False, 30, True))
        for advancing, reset_clock, threshold, exact_count in cases:
            with self.subTest(advancing=advancing, reset_clock=reset_clock, threshold=threshold,
                              exact_count=exact_count), TemporaryDirectory() as directory:
                work = Path(directory)
                elapsed = 0.0

                def poll_status(interval):
                    nonlocal elapsed
                    elapsed += interval
                    frame = int(elapsed * 30) if advancing else 1
                    raw_frame = int(elapsed * 120) if exact_count else frame
                    xfb_status = f'new_xfb_count={frame}\n' if exact_count else ''
                    ticks = 5_000_000_000 + int(elapsed * 486_000_000)
                    if reset_clock and elapsed >= 4.0:
                        ticks -= 1_000_000_000
                    clock = (f'guest_ticks={ticks}\n'
                             f'throttle_clock_hz={486_000_000 if elapsed < 4.0 else 0}\n') if advancing else ''
                    (work / 'control/status.txt').write_text(
                        f'booted=1\nstate=running\nspeed=1\nvps=60\nfps=30\n'
                        f'frame_count={raw_frame}\npresent_count={int(elapsed * 120)}\n{xfb_status}{clock}')

                with (patch.object(benchmark_boot.subprocess, 'Popen') as launch,
                      patch.object(benchmark_boot.time, 'monotonic', side_effect=lambda: elapsed),
                      patch.object(benchmark_boot.time, 'sleep', side_effect=poll_status),
                      patch('builtins.print')):
                    process = launch.return_value
                    process.poll.return_value = None
                    process.returncode = 0
                    succeeded = benchmark_boot.benchmark('jit', 'runner', 'disc', 'module',
                                                         work, True, 'D3D', 1, None, False,
                                                         min_new_frame_rate=threshold)

                summary = json.loads((work / 'summary.json').read_text())
                self.assertTrue(summary['presentation_advanced'])
                self.assertEqual(summary['drawn_frames_advanced'], advancing)
                self.assertEqual(summary['draw_counter'], 'new_xfb_count' if exact_count else 'frame_count')
                passed = advancing and threshold == 30
                self.assertEqual(summary['completed'], passed)
                self.assertEqual(succeeded, passed)
                self.assertEqual(summary['new_frame_rate_check'], 'passed' if passed else 'failed')
                self.assertEqual(summary['presents_per_second'], 120)
                self.assertEqual(summary['drawn_fps'], 30 if advancing else 0)
                self.assertGreater(summary['estimated_repeat_presents'], 0)
                self.assertEqual('median_speed' in summary, advancing)
                self.assertEqual('guest_ticks' in summary['samples'][0], advancing)
                self.assertEqual('guest_ticks_per_host_second' in summary, advancing and not reset_clock)
                if advancing:
                    expected_end = 6_065_500_000 if reset_clock else 7_065_500_000
                    self.assertEqual(summary['guest_tick_range'], {'start': 6_579_500_000, 'end': expected_end})
                    if not reset_clock:
                        self.assertEqual(summary['guest_ticks_per_host_second'], 486_000_000)
                    self.assertEqual(summary['throttle_clocks_hz'], [0, 486_000_000])
                    self.assertEqual(summary['samples'][0]['throttle_clock_hz'], 486_000_000)
                else:
                    self.assertNotIn('guest_tick_range', summary)
                    self.assertNotIn('throttle_clocks_hz', summary)

    def test_isolates_host_input_and_inherited_fallback_ranges(self):
        ranges = dict.fromkeys(('STATICRECOMP_FALLBACK_RANGES',
                               'STATICRECOMP_PROFILE_FALLBACK_RANGES'), '100-200')
        ranges['TWIN_SNAKES_VULKAN_PRESENT_GAP_MS'] = '6'
        with (TemporaryDirectory() as directory, patch.dict(os.environ, ranges),
              patch.object(benchmark_boot.subprocess, 'Popen') as launch, patch('builtins.print')):
            process = launch.return_value
            process.poll.return_value = 0
            process.returncode = 0
            benchmark_boot.benchmark('aot', 'runner', 'disc', 'module', Path(directory),
                                     False, 'Null', 1, None, False)
            self.assertTrue(ranges.keys().isdisjoint(launch.call_args.kwargs['env']))
            config = Path(directory) / 'user/Config'
            self.assertFalse((config / 'Dolphin.ini').exists())
            self.assertEqual((config / 'GCPadNew.ini').read_text(encoding='ascii').splitlines(),
                             [line for port in range(1, 5)
                              for line in (f'[GCPad{port}]', 'Device = Replay/0/Unbound')])

    def test_passes_explicit_vulkan_worker_spacing_to_the_runner(self):
        with (TemporaryDirectory() as directory,
              patch.object(benchmark_boot.subprocess, 'Popen') as launch, patch('builtins.print')):
            process = launch.return_value
            process.poll.return_value = 0
            process.returncode = 0
            work = Path(directory)
            benchmark_boot.benchmark('jit', 'runner', 'disc', 'module', work,
                                     True, 'Vulkan', 1, None, False, vulkan_present_gap_ms=6)
            self.assertEqual(launch.call_args.kwargs['env']['TWIN_SNAKES_VULKAN_PRESENT_GAP_MS'], '6')
            summary = json.loads((work / 'summary.json').read_text())
            self.assertEqual(summary['vulkan_present_gap_ms_requested'], 6)
