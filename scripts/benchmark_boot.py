"""Benchmark CPU modes, graphics backends, runners and modules in isolated profiles."""
import argparse
from bisect import bisect_left
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time


HOST_CPU_FIELDS = ('host_cpu_idle_ticks', 'host_cpu_total_ticks')
STATE_GENERATION_FIELD = 'state_load_generation'
DEFAULT_WARMUP_SECONDS = 3


def verified_jit_ranges(data, prepared, disc, profile_key):
    if 'rel' in prepared.get('identity', {}):
        return None
    metadata = disc.get('metadata', {})
    profiles = Path(__file__).resolve().parents[1] / 'supported-builds.json'
    for profile in json.loads(profiles.read_text(encoding='utf-8'))['builds']:
        if not all(metadata.get(key) == profile[key] for key in ('game_id', 'revision', 'dol_sha256')):
            continue
        dol = data / disc['root'] / 'sys/main.dol'
        if dol.is_file() and hashlib.sha256(dol.read_bytes()).hexdigest() == profile['dol_sha256']:
            return ','.join(profile.get(profile_key, ()))
    return None


def log_size(path):
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def read_static_recomp_shutdown(path):
    pattern = re.compile(rb'\[staticrecomp\] shutdown: native=(\d+) fallback=(\d+) '
                         rb'native_exc=\d+ hook_fb=(\d+)\b')
    mismatch = re.compile(rb'\[staticrecomp\] SMC: chunk \[(0x[\da-fA-F]{1,8}),\s*'
                          rb'(0x[\da-fA-F]{1,8})\) hash mismatch\b')
    ranges = {}
    counters = None
    legacy_batching = False
    with path.open('rb') as log:
        for line in log:
            if b'[staticrecomp] core init' in line:
                # A truncated restart must not inherit a previous run's shutdown.
                counters = None
                ranges = {}
                legacy_batching = False
            if event := mismatch.search(line):
                start, end = (int(address, 16) for address in event.groups())
                if start < end:
                    key = f'[0x{start:08X},0x{end:08X})'
                    ranges[key] = ranges.get(key, 0) + 1
            if b'[staticrecomp] CPU cache batching active' in line:
                legacy_batching = True
            if match := pattern.search(line):
                native, interpreter, instructions = map(int, match.groups())
                counters = {'native_dispatches': native, 'interpreter_fallback_steps': interpreter,
                            'instruction_fallback_instructions': instructions}
                # A failed chunk is a verification state, not a fallback step.
                # Older runners do not report how often they enter the JIT.
                for field, metric in ((b'smc_failed', 'failed_chunks_at_shutdown'),
                                      (b'verifications', 'chunk_verifications'),
                                      (b'reverify_events', 'reverification_events'),
                                      (b'jit_entries', 'jit_fallback_entries')):
                    if value := re.search(rb'\b' + field + rb'=(\d+)\b', line[match.end():]):
                        counters[metric] = int(value[1])
                # Earlier runners included every batched line in hook_fb but only
                # logged activation. Their exact call count cannot be reconstructed.
                batched = re.search(rb'\bbatched_lines=(\d+)\b', line[match.end():])
                if batched:
                    skipped = int(batched[1])
                    if skipped > instructions:
                        raise ValueError('Batched cache lines exceed fallback instruction count')
                    counters['batched_cache_lines'] = skipped
                    counters['instruction_fallback_calls'] = instructions - skipped
                elif not legacy_batching:
                    counters['instruction_fallback_calls'] = instructions
                if ranges:
                    counters['verification_mismatch_ranges'] = ranges
                    counters['verification_mismatch_events'] = sum(ranges.values())
                ranges = {}
                legacy_batching = False
    return counters


def summarize_intervals(path, start, end):
    if end <= start:
        return None
    with path.open('rb') as stream:
        stream.seek(start)
        lines = stream.read(end - start).splitlines()
    intervals = []
    for line in lines:
        try:
            interval = float(line)
        except ValueError:
            continue
        if math.isfinite(interval) and interval > 0:
            intervals.append(interval)
    if not intervals:
        return None
    intervals.sort()
    return {'count': len(intervals), 'p05': round(intervals[math.ceil(len(intervals) * 0.05) - 1], 3),
            'median': round(statistics.median(intervals), 3),
            'p95': round(intervals[math.ceil(len(intervals) * 0.95) - 1], 3),
            'maximum': round(intervals[-1], 3),
            'intervals_over_50ms': sum(interval > 50 for interval in intervals)}


def summarize_speed(speeds):
    ordered = sorted(speeds)
    if not ordered:
        return {}
    return {'median_speed': round(statistics.median(ordered), 3),
            'minimum_speed': round(ordered[0], 3),
            'maximum_speed': round(ordered[-1], 3),
            'speed_p05': round(ordered[math.ceil(len(ordered) * 0.05) - 1], 3),
            'samples_below_95_percent': sum(speed < 0.95 for speed in ordered)}


def summarize_counter_pauses(samples, counter):
    if not samples:
        return {}
    last_change = samples[0]
    longest = 0
    tail = 0
    longest_span = None
    for sample in samples[1:]:
        if sample[counter] != last_change[counter]:
            last_change = sample
        tail = sample['seconds_since_boot'] - last_change['seconds_since_boot']
        if tail > longest:
            longest = tail
            longest_span = last_change, sample

    summary = {'longest_seconds': round(longest, 2), 'ending_seconds': round(tail, 2)}
    if longest_span is None:
        return summary

    start, end = longest_span
    progress = {}
    start_ticks, end_ticks = start.get('guest_ticks'), end.get('guest_ticks')
    if start_ticks is not None and end_ticks is not None and end_ticks >= start_ticks:
        progress['guest_ticks_advanced'] = end_ticks - start_ticks
    start_cpu, end_cpu = start.get('process_cpu_seconds'), end.get('process_cpu_seconds')
    if start_cpu is not None and end_cpu is not None and end_cpu >= start_cpu:
        progress['process_cpu_seconds'] = round(end_cpu - start_cpu, 6)
    if progress:
        if 'host_clock_us' in start and 'host_clock_us' in end:
            progress['host_clock_us'] = {'start': start['host_clock_us'], 'end': end['host_clock_us']}
        summary['longest_span'] = progress
    return summary


def filetime_ticks(value):
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


def process_cpu_seconds(pid):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        created, exited, kernel_time, user_time = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                      ctypes.byref(kernel_time), ctypes.byref(user_time)):
            return None
        return (filetime_ticks(kernel_time) + filetime_ticks(user_time)) / 10_000_000
    finally:
        kernel.CloseHandle(handle)


def windows_process_priority(pid):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.windll.kernel32
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel.GetPriorityClass.restype = wintypes.DWORD
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        return {
            subprocess.IDLE_PRIORITY_CLASS: 'idle',
            subprocess.BELOW_NORMAL_PRIORITY_CLASS: 'below-normal',
            subprocess.NORMAL_PRIORITY_CLASS: 'normal',
            subprocess.ABOVE_NORMAL_PRIORITY_CLASS: 'above-normal',
            subprocess.HIGH_PRIORITY_CLASS: 'high',
            subprocess.REALTIME_PRIORITY_CLASS: 'realtime',
        }.get(kernel.GetPriorityClass(handle))
    finally:
        kernel.CloseHandle(handle)


def host_cpu_sample():
    import ctypes
    from ctypes import wintypes

    get_times = ctypes.windll.kernel32.GetSystemTimes
    get_times.argtypes = [ctypes.POINTER(wintypes.FILETIME)] * 3
    get_times.restype = wintypes.BOOL
    idle, kernel, user = [wintypes.FILETIME() for _ in range(3)]
    if not get_times(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return {}
    return {'host_cpu_idle_ticks': filetime_ticks(idle),
            'host_cpu_total_ticks': filetime_ticks(kernel) + filetime_ticks(user)}


def host_cpu_ratios(first, last, *, single_group=False):
    if not all(field in first and field in last for field in HOST_CPU_FIELDS):
        return {}
    idle = last['host_cpu_idle_ticks'] - first['host_cpu_idle_ticks']
    total = last['host_cpu_total_ticks'] - first['host_cpu_total_ticks']
    if total <= 0 or idle < 0 or idle > total:
        return {}
    busy = total - idle
    ratios = {'host_cpu_busy_ratio': round(busy / total, 6)}
    # GetProcessTimes covers the whole runner, while GetSystemTimes may
    # cover just one processor group. Only subtract counters of equal scope.
    if single_group and 'process_cpu_seconds' in first and 'process_cpu_seconds' in last:
        runner = (last['process_cpu_seconds'] - first['process_cpu_seconds']) * 10_000_000
        if 0 <= runner <= busy:
            ratios['runner_cpu_ratio'] = round(runner / total, 6)
            ratios['other_cpu_ratio'] = round((busy - runner) / total, 6)
    return ratios


@contextmanager
def benchmark_cpu_affinity(mask):
    if mask is None:
        yield
        return

    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetActiveProcessorGroupCount.argtypes = []
    kernel.GetActiveProcessorGroupCount.restype = wintypes.WORD
    kernel.GetCurrentProcess.argtypes = []
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    mask_pointer = ctypes.POINTER(ctypes.c_size_t)
    kernel.GetProcessAffinityMask.argtypes = [wintypes.HANDLE, mask_pointer, mask_pointer]
    kernel.GetProcessAffinityMask.restype = wintypes.BOOL
    kernel.SetProcessAffinityMask.argtypes = [wintypes.HANDLE, ctypes.c_size_t]
    kernel.SetProcessAffinityMask.restype = wintypes.BOOL

    if kernel.GetActiveProcessorGroupCount() != 1:
        raise ValueError('--cpu-affinity requires a single Windows processor group')
    process = kernel.GetCurrentProcess()
    previous, system = ctypes.c_size_t(), ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(process, ctypes.byref(previous), ctypes.byref(system)):
        raise ctypes.WinError(ctypes.get_last_error())
    if mask <= 0 or mask & previous.value != mask:
        raise ValueError(f'CPU affinity mask {mask:#x} must be a nonzero subset of {previous.value:#x}')
    if not kernel.SetProcessAffinityMask(process, mask):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # Windows passes the mask to the child at creation, before runner startup.
        yield
    finally:
        if not kernel.SetProcessAffinityMask(process, previous.value):
            raise ctypes.WinError(ctypes.get_last_error())


def draw_counter_for_samples(samples):
    return 'new_xfb_count' if all('new_xfb_count' in sample for sample in samples) else 'frame_count'


def compare_aligned_cpu(runs):
    if len(runs) < 2:
        return None
    draw_counter = draw_counter_for_samples(sample for run in runs.values() for sample in run['samples'])
    counters = (('process_cpu_seconds', 'cpu_ms_per_guest_second', 1000),
                (draw_counter, 'drawn_frames_per_guest_second', 1),
                ('present_count', 'presents_per_guest_second', 1))
    fields = ('guest_ticks', *(counter for counter, _, _ in counters))
    series = {}
    clocks = set()
    for name, run in runs.items():
        samples = run['samples']
        if len({sample.get(STATE_GENERATION_FIELD) for sample in samples}) > 1:
            return None
        clocks.update(sample.get('throttle_clock_hz') for sample in samples)
        points = [sample for sample in samples if all(field in sample for field in fields)]
        if len(points) < 2 or any(right[field] < left[field]
                                  for left, right in zip(points, points[1:]) for field in fields):
            return None
        series[name] = points
    if len(clocks) != 1:
        return None
    clock = next(iter(clocks))
    start = max(points[0]['guest_ticks'] for points in series.values())
    end = min(points[-1]['guest_ticks'] for points in series.values())
    if not clock or clock < 0 or end <= start:
        return None

    # Older reports may have CPU counters without a monotonic host timestamp.
    host_field = 'host_clock_us'
    host_times = [[point.get(host_field) for point in points] for points in series.values()]
    has_host_time = all(all(isinstance(value, int) for value in times) and
                        all(left < right for left, right in zip(times, times[1:]))
                        for times in host_times)
    value_fields = fields[1:] + ((host_field,) if has_host_time else ())
    has_host_cpu = all(all(field in point for field in HOST_CPU_FIELDS)
                       for points in series.values() for point in points)
    if has_host_cpu:
        value_fields += HOST_CPU_FIELDS

    def counters_at_tick(points, tick):
        index = bisect_left(points, tick, key=lambda point: point['guest_ticks'])
        right = points[index]
        right_tick = right['guest_ticks']
        if right_tick == tick:
            return right
        left = points[index - 1]
        left_tick = left['guest_ticks']
        fraction = (tick - left_tick) / (right_tick - left_tick)
        return {field: left[field] + (right[field] - left[field]) * fraction for field in value_fields}

    guest_seconds = (end - start) / clock
    result = {'guest_tick_range': {'start': start, 'end': end},
              'guest_seconds': round(guest_seconds, 6), 'draw_counter': draw_counter}
    for _, metric, _ in counters:
        result[metric] = {}
    if has_host_time:
        result['sustained_guest_speed'] = {}
        result['presents_per_host_second'] = {}
    single_group = all(run.get('processor_groups') == 1 for run in runs.values())
    for name, points in series.items():
        first = counters_at_tick(points, start)
        last = counters_at_tick(points, end)
        for counter, metric, scale in counters:
            result[metric][name] = round((last[counter] - first[counter]) * scale / guest_seconds, 3)
        if has_host_time:
            host_seconds = (last[host_field] - first[host_field]) / 1_000_000
            result['sustained_guest_speed'][name] = round(guest_seconds / host_seconds, 6)
            result['presents_per_host_second'][name] = round(
                (last['present_count'] - first['present_count']) / host_seconds, 3)
        if has_host_cpu:
            for metric, ratio in host_cpu_ratios(first, last, single_group=single_group).items():
                result.setdefault(metric, {})[name] = ratio
    return result


def benchmark(mode, runner, game, module, work, windowed, backend, seconds, load_state, dispatch_samples,
              *, dual_core=None, frame_times=False, internal_scale=1, fullscreen=False,
              alternate_disc=None, shader_cache_seed=None, xfb_copies=None, window_position=None,
              sample_cpu=False, max_video_pause=None, min_guest_speed=None, max_guest_speed=None,
              min_new_frame_rate=None, max_vblank_interval_ms=None, vulkan_present_gap_ms=None, pad_sequence=None,
              reduced_video_polling=None, cache_batching=None, reduced_fifo_writes=None, cpu_affinity=None,
              process_priority=None, warmup_seconds=DEFAULT_WARMUP_SECONDS, cache_ranges=None,
              jit_label='cache'):
    control = work / 'control'
    command_dir = control / 'commands'
    command_dir.mkdir(parents=True)
    user = work / 'user'
    user.mkdir()
    if shader_cache_seed is not None:
        shutil.copytree(shader_cache_seed, user / 'Cache')
    (user / 'config.ini').write_text(f'resolution={640 * internal_scale}x{528 * internal_scale}\n'
                                   f'backend=Vulkan\nfullscreen={str(fullscreen).lower()}\n',
                                   encoding='ascii')
    config = user / 'Config'
    config.mkdir()
    (config / 'GCPadNew.ini').write_text(
        ''.join(f'[GCPad{port}]\nDevice = Replay/0/Unbound\n' for port in range(1, 5)),
        encoding='ascii')
    core_settings = {'CPUThread': dual_core, 'TwinSnakesReducedVideoPolling': reduced_video_polling,
                     'TwinSnakesCacheBatching': cache_batching,
                     'TwinSnakesReducedFifoWrites': reduced_fifo_writes}
    if reduced_fifo_writes is not None:
        core_settings.update({'GPUDeterminismMode': 'none', 'SyncGPU': False})
    core_values = [f'{key} = {value}\n' for key, value in core_settings.items() if value is not None]
    dolphin_settings = '[Core]\n' + ''.join(core_values) if core_values else ''
    if load_state:
        dolphin_settings += '[Interface]\nUsePanicHandlers = False\n'
    if windowed:
        dolphin_settings += '[DSP]\nVolume = 5\n'
        if window_position is not None:
            x, y = window_position
            dolphin_settings += (f'[Display]\nRenderWindowXPos = {x}\nRenderWindowYPos = {y}\n'
                                 'RenderWindowMonitor = last\n')
    if dolphin_settings:
        (config / 'Dolphin.ini').write_text(dolphin_settings, encoding='ascii')
    interval_logs = {}
    graphics_settings = ''
    if frame_times or max_vblank_interval_ms is not None:
        logs = user / 'Logs'
        logs.mkdir()
        graphics_settings = '[Settings]\nLogRenderTimeToFile = True\n'
        interval_logs = {'render': logs / 'render_times.txt', 'vblank': logs / 'vblank_times.txt'}
    if xfb_copies:
        texture_only = xfb_copies == 'texture-only'
        graphics_settings += f'\n[Hacks]\nXFBToTextureEnable = {texture_only}\n'
    if graphics_settings:
        (config / 'GFX.ini').write_text(graphics_settings, encoding='ascii')
    env = dict(os.environ, MODERNGEKKO_STATICRECOMP='1' if mode == 'aot' else '0')
    env.pop('STATICRECOMP_DISPATCH_SAMPLES', None)
    env.pop('STATICRECOMP_TRACE_FILE', None)
    env.pop('STATICRECOMP_FALLBACK_RANGES', None)
    env.pop('STATICRECOMP_PROFILE_FALLBACK_RANGES', None)
    if cache_ranges:
        env['STATICRECOMP_PROFILE_FALLBACK_RANGES'] = cache_ranges
    env.pop('TWIN_SNAKES_VULKAN_PRESENT_GAP_MS', None)
    if vulkan_present_gap_ms is not None:
        env['TWIN_SNAKES_VULKAN_PRESENT_GAP_MS'] = str(vulkan_present_gap_ms)
    if alternate_disc is not None:
        env['MODERNGEKKO_ALTERNATE_DISC'] = str(alternate_disc)
    if dispatch_samples and mode == 'aot':
        env['STATICRECOMP_DISPATCH_SAMPLES'] = '1'
    command = [str(runner), '--game', str(game), '--module', str(module),
               '--user-dir', str(user), '--automation-dir', str(control),
               '--graphics', backend, '--no-mods']
    if not windowed:
        command.append('--headless')
    checkpoint_command = 'load-checkpoint.txt'
    sequence_command = 'benchmark-pad-sequence.txt'
    launch_options = {}
    if process_priority is not None:
        launch_options['creationflags'] = {
            'normal': subprocess.NORMAL_PRIORITY_CLASS,
            'below-normal': subprocess.BELOW_NORMAL_PRIORITY_CLASS,
        }[process_priority]
    active_priority = None

    log_path = work / 'runtime.log'
    with log_path.open('wb') as log:
        start = time.monotonic()
        process = None
        booted_at = None
        began_sampling = None
        checkpoint_error = None
        sequence_error = None
        sequence_completed = False
        sample_start = None
        sample_end = None
        samples = []
        interval_start = {}
        interval_end = {}
        completed = False
        forced_stop = False
        try:
            with benchmark_cpu_affinity(cpu_affinity):
                process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env, **launch_options)
            if os.name == 'nt' and (sample_cpu or process_priority is not None):
                active_priority = windows_process_priority(process.pid)
            while process.poll() is None and time.monotonic() - start < seconds + warmup_seconds + 90:
                time.sleep(0.25)
                try:
                    state = dict(line.split('=', 1) for line in (control / 'status.txt').read_text().splitlines() if '=' in line)
                    speed = float(state['speed'])
                    frame = int(state['frame_count'])
                    presents = int(state['present_count'])
                    new_xfb_count = int(state['new_xfb_count']) if 'new_xfb_count' in state else None
                    guest_ticks = int(state['guest_ticks']) if 'guest_ticks' in state else None
                    throttle_clock = int(state['throttle_clock_hz']) if 'throttle_clock_hz' in state else None
                    generation = int(state[STATE_GENERATION_FIELD]) if STATE_GENERATION_FIELD in state else None
                    if windowed:
                        vps = float(state['vps'])
                        fps = float(state['fps'])
                except (OSError, ValueError, KeyError):
                    continue
                now = time.monotonic()
                host_clock_us = time.perf_counter_ns() // 1000
                command_error = state.get('last_error', '')
                if load_state and began_sampling is None:
                    if command_error.startswith(checkpoint_command + ':'):
                        checkpoint_error = command_error.split(':', 1)[1].strip()
                        break
                if pad_sequence is not None and sample_start is not None and not sequence_completed:
                    if command_error.startswith(sequence_command + ':'):
                        sequence_error = command_error.split(':', 1)[1].strip()
                        break
                    sequence_completed = (control / 'processed' / sequence_command).is_file()
                if (state.get('booted') != '1' or state.get('state') != 'running' or not frame
                        or not math.isfinite(speed)):
                    continue
                if booted_at is None:
                    booted_at = now
                    if load_state:
                        pending = control / 'load-checkpoint.tmp'
                        pending.write_text(f'command=load_state\npath={load_state}\n', encoding='utf-8')
                        pending.rename(command_dir / checkpoint_command)
                if began_sampling is None:
                    if load_state and state.get('last_command') != checkpoint_command:
                        continue
                    began_sampling = now
                if now - began_sampling >= warmup_seconds:
                    if not samples:
                        sample_start = now
                        interval_start = {name: log_size(path) for name, path in interval_logs.items()}
                        if pad_sequence is not None:
                            pending = control / 'benchmark-pad-sequence.tmp'
                            pending.write_text(pad_sequence, encoding='utf-8')
                            pending.rename(command_dir / sequence_command)
                    sample_end = now
                    sample = {'seconds_since_boot': round(now - booted_at, 2),
                              'host_clock_us': host_clock_us, 'speed': speed,
                              'frame_count': frame, 'present_count': presents}
                    if new_xfb_count is not None:
                        sample['new_xfb_count'] = new_xfb_count
                    if guest_ticks is not None:
                        sample['guest_ticks'] = guest_ticks
                    if throttle_clock is not None:
                        sample['throttle_clock_hz'] = throttle_clock
                    if generation is not None:
                        sample[STATE_GENERATION_FIELD] = generation
                    if sample_cpu:
                        cpu_time = process_cpu_seconds(process.pid)
                        if cpu_time is not None:
                            sample['process_cpu_seconds'] = cpu_time
                        sample.update(host_cpu_sample())
                    if windowed:
                        sample.update({'vps': vps, 'fps': fps})
                    samples.append(sample)
                if now - began_sampling >= seconds + warmup_seconds:
                    interval_end = {name: log_size(path) for name, path in interval_logs.items()}
                    completed = True
                    break
        finally:
            if process is not None and process.poll() is None:
                command_file = control / 'stop.tmp'
                command_file.write_text('command=stop\n', encoding='ascii')
                command_file.rename(command_dir / 'stop.txt')
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    forced_stop = True
                    process.terminate()
                    process.wait(timeout=5)

    presents = samples[-1]['present_count'] - samples[0]['present_count'] if samples else 0
    presentation_advanced = presents > 0
    draw_counter = draw_counter_for_samples(samples) if samples else 'frame_count'
    drawn_frames_advanced = bool(samples) and samples[-1][draw_counter] > samples[0][draw_counter]
    replay_advanced = presentation_advanced and drawn_frames_advanced
    counter_pauses = {
        'drawn_frames': summarize_counter_pauses(samples, draw_counter),
        'presents': summarize_counter_pauses(samples, 'present_count'),
    } if samples else {}
    video_pause_exceeded = max_video_pause is not None and any(
        pause['longest_seconds'] >= max_video_pause for pause in counter_pauses.values())
    generations = {sample.get(STATE_GENERATION_FIELD) for sample in samples}
    crossed_state_load = len(generations) > 1
    summary = {'cpu': mode, 'graphics': backend, 'headless': not windowed, 'exit_code': process.returncode,
               'forced_stop': forced_stop,
               'presentation_advanced': presentation_advanced, 'drawn_frames_advanced': drawn_frames_advanced,
               'startup_seconds': round(booted_at - start, 2) if booted_at is not None else None,
               'warmup_seconds': warmup_seconds, 'sample_count': len(samples), 'samples': samples,
               'internal_scale_requested': internal_scale, 'fullscreen_requested': fullscreen}
    if generations - {None}:
        summary['state_load_generations'] = sorted(generations - {None})
        summary['state_load_generation_changed'] = crossed_state_load
    if cpu_affinity is not None:
        summary['cpu_affinity_mask'] = hex(cpu_affinity)
    if process_priority is not None:
        summary['requested_process_priority'] = process_priority
    if active_priority is not None:
        summary['active_process_priority'] = active_priority
    if mode == 'aot':
        summary['static_recomp_shutdown'] = read_static_recomp_shutdown(log_path)
    if max_video_pause is not None:
        summary.update(max_video_pause_seconds=max_video_pause, video_pause_exceeded=video_pause_exceeded)
    if samples:
        if sample_cpu and os.name == 'nt':
            import ctypes
            group_count = ctypes.windll.kernel32.GetActiveProcessorGroupCount
            group_count.argtypes = []
            group_count.restype = ctypes.c_ushort
            summary['processor_groups'] = group_count()
        summary.update(host_cpu_ratios(samples[0], samples[-1],
                                       single_group=summary.get('processor_groups') == 1))
        summary['draw_counter'] = draw_counter
        summary['counter_pauses'] = counter_pauses
        if 'guest_ticks' in samples[0] and 'guest_ticks' in samples[-1]:
            summary['guest_tick_range'] = {
                'start': samples[0]['guest_ticks'], 'end': samples[-1]['guest_ticks'],
            }
            elapsed = sample_end - sample_start
            ticks = [sample.get('guest_ticks') for sample in samples]
            if elapsed > 0 and not crossed_state_load and all(
                    previous is not None and current is not None and previous <= current
                    for previous, current in zip(ticks, ticks[1:])):
                summary['guest_ticks_per_host_second'] = round((ticks[-1] - ticks[0]) / elapsed)
        throttle_clocks = {sample['throttle_clock_hz'] for sample in samples if 'throttle_clock_hz' in sample}
        if throttle_clocks:
            summary['throttle_clocks_hz'] = sorted(throttle_clocks)
        clock = samples[0].get('throttle_clock_hz')
        actual_rate = summary.get('guest_ticks_per_host_second')
        if actual_rate is not None and clock and clock > 0 and all(
                sample.get('throttle_clock_hz') == clock for sample in samples):
            summary['sustained_guest_speed'] = actual_rate / clock
    sustained_speed = summary.get('sustained_guest_speed')
    if min_guest_speed is not None:
        summary['min_guest_speed'] = min_guest_speed
    if max_guest_speed is not None:
        summary['max_guest_speed'] = max_guest_speed
    check_guest_speed = min_guest_speed is not None or max_guest_speed is not None
    if check_guest_speed:
        speed_check = 'unavailable'
        if sustained_speed is not None:
            minimum = min_guest_speed if min_guest_speed is not None else 0
            maximum = max_guest_speed if max_guest_speed is not None else math.inf
            speed_check = 'passed' if minimum <= sustained_speed <= maximum else 'failed'
        summary['guest_speed_check'] = speed_check
    if len(samples) > 1:
        elapsed = sample_end - sample_start
        if elapsed > 0 and all(a[draw_counter] <= b[draw_counter] and a['present_count'] <= b['present_count']
                               for a, b in zip(samples, samples[1:])):
            new_frames = samples[-1][draw_counter] - samples[0][draw_counter]
            summary['drawn_fps'] = round(new_frames / elapsed, 3)
            summary['presents_per_second'] = round(presents / elapsed, 3)
            if presents >= new_frames:
                summary['estimated_repeat_presents'] = presents - new_frames
            if min_new_frame_rate is not None and not crossed_state_load:
                summary['new_frame_rate_check'] = 'passed' if new_frames / elapsed >= min_new_frame_rate else 'failed'
    if min_new_frame_rate is not None:
        summary['min_new_frame_rate'] = min_new_frame_rate
        summary.setdefault('new_frame_rate_check', 'unavailable')
    if pad_sequence is not None:
        summary['pad_sequence_completed'] = sequence_completed
        if not sequence_completed:
            summary['pad_sequence_error'] = sequence_error or 'The runtime did not finish the pad sequence during sampling'
    if interval_end:
        summary['frame_intervals_ms'] = {
            name: summarize_intervals(path, interval_start[name], interval_end[name])
            for name, path in interval_logs.items()
        }
    if max_vblank_interval_ms is not None:
        vblank = summary.get('frame_intervals_ms', {}).get('vblank')
        summary['max_vblank_interval_ms'] = max_vblank_interval_ms
        summary['vblank_interval_check'] = 'unavailable'
        if vblank is not None:
            summary['vblank_interval_check'] = 'passed' if vblank['maximum'] <= max_vblank_interval_ms else 'failed'
    completed = (completed and process.returncode == 0 and not forced_stop and not crossed_state_load and
                 replay_advanced and not video_pause_exceeded and
                 (pad_sequence is None or sequence_completed) and
                 (not check_guest_speed or summary['guest_speed_check'] == 'passed') and
                 (min_new_frame_rate is None or summary['new_frame_rate_check'] == 'passed') and
                 (max_vblank_interval_ms is None or summary['vblank_interval_check'] == 'passed'))
    summary['completed'] = completed
    if load_state:
        summary['checkpoint_ready_seconds'] = round(began_sampling - start, 2) if began_sampling is not None else None
        if began_sampling is None:
            summary['checkpoint_error'] = checkpoint_error or 'No successful load acknowledgement from the runtime'
    if dual_core is not None:
        summary['dual_core_requested'] = dual_core
    if reduced_video_polling is not None:
        summary['reduced_video_polling_requested'] = reduced_video_polling
    if reduced_fifo_writes is not None:
        summary['reduced_fifo_writes_requested'] = reduced_fifo_writes
    if cache_ranges is not None:
        summary[f'jit_{jit_label}_ranges_requested'] = cache_ranges
        counters = summary.get('static_recomp_shutdown') or {}
        # Older runners can silently single-step the requested ranges.
        summary['jit_counters_valid'] = bool(
            counters.get('native_dispatches') and counters.get('jit_fallback_entries')
            and counters.get('interpreter_fallback_steps') == 0)
        completed = completed and summary['jit_counters_valid']
    if cache_batching is not None:
        summary['cache_batching_requested'] = cache_batching
        with log_path.open('rb') as log:
            summary['cache_batching_activated'] = any(b'[staticrecomp] CPU cache batching active' in line
                                                      for line in log)
    if vulkan_present_gap_ms is not None:
        summary['vulkan_present_gap_ms_requested'] = vulkan_present_gap_ms
    if xfb_copies:
        summary['xfb_copies_requested'] = xfb_copies
    if replay_advanced:
        if windowed:
            summary.update({f'median_{key}': round(statistics.median(sample[key] for sample in samples), 3)
                            for key in ('vps', 'fps')})
        summary.update(summarize_speed(sample['speed'] for sample in samples))
    (work / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({key: value for key, value in summary.items() if key != 'samples'}), flush=True)
    return completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    backends = ['Vulkan', 'D3D', 'D3D12', 'OGL']
    parser.add_argument('--data', required=True, type=Path)
    parser.add_argument('--runner', required=True, type=Path)
    parser.add_argument('--module', type=Path, help='Test a candidate module instead of the prepared module')
    comparison = parser.add_mutually_exclusive_group()
    comparison.add_argument('--compare-module', type=Path,
                            help='Compare a candidate against --module or the prepared module in both run orders')
    comparison.add_argument('--compare-runner', type=Path,
                            help='Compare a candidate against --runner in both run orders')
    comparison.add_argument('--compare-threading', action='store_true',
                            help='Compare shared and separate CPU/video threads in both run orders')
    comparison.add_argument('--compare-video-polling', action='store_true',
                            help='Compare standard and reduced video polling with separate threads in both run orders')
    comparison.add_argument('--compare-fifo-writes', action='store_true',
                            help='Compare standard and reduced FIFO writes with separate threads in both run orders')
    comparison.add_argument('--compare-jit-vector', dest='jit_profile', action='store_const',
                            const=('vector', 'jit_vector_math_ranges'),
                            help='Compare standard and verified vector math JIT routing in both orders')
    comparison.add_argument('--compare-jit-25c04', dest='jit_profile', action='store_const',
                            const=('25c04', 'jit_25c04_ranges'),
                            help='Compare standard and JIT execution at 0x80025C04 in both orders')
    comparison.add_argument('--compare-cache-loops', dest='jit_profile', action='store_const',
                            const=('cache', 'jit_cache_loop_ranges'),
                            help='Compare default and verified JIT cache loop routing in both orders')
    comparison.add_argument('--compare-cache-batching', action='store_true',
                            help='Compare standard and batched CPU cache operations in both run orders')
    comparison.add_argument('--compare-cpu', action='store_true',
                            help='Compare hybrid AOT and JIT-only in both run orders')
    comparison.add_argument('--compare-backend', choices=backends,
                            help='Compare another graphics backend in both run orders')
    comparison.add_argument('--compare-scale', type=int, metavar='N',
                            help='Compare another internal render scale in both run orders')
    parser.add_argument('--disc', type=int, choices=[1, 2], default=1,
                        help='Boot the selected prepared disc (default: 1)')
    parser.add_argument('--load-state', type=Path, help='Replay a local save state for the selected disc')
    parser.add_argument('--pad-sequence', type=Path, metavar='FILE',
                        help='Submit a local pad_sequence command at the start of sampling')
    parser.add_argument('--dispatch-samples', action='store_true', help='Log the busiest native dispatch sites on shutdown')
    parser.add_argument('--process-cpu', action='store_true',
                        help='Sample Windows process CPU time and host CPU load over matching guest clock intervals')
    parser.add_argument('--cpu-affinity', type=lambda value: int(value, 0), metavar='MASK',
                        help='Limit the Windows runner to a logical processor mask, such as 0x5')
    parser.add_argument('--process-priority', choices=['normal', 'below-normal'],
                        help='Set the Windows runner priority for this benchmark (default: inherit)')
    parser.add_argument('--output', type=Path,
                        help='Directory for isolated profiles and logs (default: system temporary directory)')
    parser.add_argument('--seconds', type=int, default=20)
    parser.add_argument('--warmup-seconds', type=float, metavar='SECONDS', default=DEFAULT_WARMUP_SECONDS,
                        help='Delay sampling after boot or checkpoint acknowledgement (default: %(default)s)')
    parser.add_argument('--max-video-pause', type=float, metavar='SECONDS',
                        help='Fail if new draws or presents stop advancing for this long during sampling')
    parser.add_argument('--min-guest-speed', type=float, metavar='RATIO',
                        help='Require a sustained guest tick rate of at least this fraction of the throttle clock')
    parser.add_argument('--max-guest-speed', type=float, metavar='RATIO',
                        help='Require a sustained guest tick rate no higher than this multiple of the throttle clock')
    parser.add_argument('--min-new-frame-rate', type=float, metavar='FPS',
                        help='Require this many new framebuffers per host second, excluding repeated presents')
    parser.add_argument('--max-vblank-interval-ms', type=float, metavar='MS',
                        help='Require measured emulated video field intervals no longer than this limit')
    threading = parser.add_mutually_exclusive_group()
    threading.add_argument('--dual-core', action='store_true', default=None,
                           help='Test separate CPU and video threads in the isolated profile')
    threading.add_argument('--shared-thread', dest='dual_core', action='store_false',
                           help='Test a shared CPU and video thread in the isolated profile')
    parser.add_argument('--shader-cache-seed', type=Path, metavar='CACHE_DIR',
                        help='Copy a local Cache directory into every isolated profile before launch')
    parser.add_argument('--frame-times', action='store_true', help='Record render and emulated video field intervals')
    parser.add_argument('--vulkan-present-gap-ms', type=int, metavar='MS',
                        help='Request an experimental 1–16 ms minimum gap on the Vulkan submission worker')
    parser.add_argument('--xfb-copies', choices=('guest-memory', 'texture-only'),
                        help='Override framebuffer copies in the isolated profile')
    parser.add_argument('--internal-scale', type=int, default=1, metavar='N',
                        help='Integer EFB render scale in the isolated profile, from 1 to 12 (default: 1)')
    parser.add_argument('--fullscreen', action='store_true', help='Start the windowed benchmark in borderless fullscreen')
    parser.add_argument('--window-position', nargs=2, type=int, metavar=('X', 'Y'),
                        help='Start the test window at desktop coordinates X Y')
    parser.add_argument('--mode', choices=['aot', 'jit', 'both'],
                        help='Default: both, or aot in a comparison')
    display = parser.add_mutually_exclusive_group()
    display.add_argument('--windowed', nargs='?', const='Vulkan', choices=backends,
                         help='Use a visible window with 5%% audio volume (default backend: Vulkan)')
    display.add_argument('--offscreen', choices=backends,
                         help='Render with the selected backend without a window or audio output')
    display.add_argument('--offscreen-vulkan', dest='offscreen', action='store_const', const='Vulkan',
                         help='Alias for --offscreen Vulkan')
    args = parser.parse_args()
    if not 5 <= args.seconds <= 300:
        parser.error('--seconds must be between 5 and 300')
    if not math.isfinite(args.warmup_seconds) or args.warmup_seconds < 0:
        parser.error('--warmup-seconds must be finite and non-negative')
    if args.max_video_pause is not None and not 0.5 <= args.max_video_pause <= args.seconds:
        parser.error('--max-video-pause must be between 0.5 and --seconds')
    if args.min_guest_speed is not None and not 0 < args.min_guest_speed <= 1:
        parser.error('--min-guest-speed must be greater than 0 and at most 1')
    if args.max_guest_speed is not None and (
            not math.isfinite(args.max_guest_speed) or args.max_guest_speed < 1):
        parser.error('--max-guest-speed must be finite and at least 1')
    if args.min_new_frame_rate is not None and (
            not math.isfinite(args.min_new_frame_rate) or args.min_new_frame_rate <= 0):
        parser.error('--min-new-frame-rate must be finite and greater than 0')
    if args.max_vblank_interval_ms is not None and (
            not math.isfinite(args.max_vblank_interval_ms) or args.max_vblank_interval_ms <= 0):
        parser.error('--max-vblank-interval-ms must be finite and greater than 0')
    if args.vulkan_present_gap_ms is not None:
        if not 1 <= args.vulkan_present_gap_ms <= 16:
            parser.error('--vulkan-present-gap-ms must be between 1 and 16')
        if args.windowed != 'Vulkan' or args.compare_backend is not None:
            parser.error('--vulkan-present-gap-ms requires windowed Vulkan without a backend comparison')
    if not 1 <= args.internal_scale <= 12:
        parser.error('--internal-scale must be between 1 and 12')
    if args.compare_module and args.mode not in (None, 'aot'):
        parser.error('--compare-module requires AOT mode')
    if args.compare_runner and args.mode == 'both':
        parser.error('--compare-runner requires a single CPU mode')
    if args.compare_threading and (args.dual_core is not None or args.mode == 'both'):
        parser.error('--compare-threading requires a single CPU mode and no explicit thread override')
    if args.compare_video_polling and (args.dual_core is False or args.mode == 'both'):
        parser.error('--compare-video-polling requires separate threads and a single CPU mode')
    if args.compare_fifo_writes and (args.dual_core is False or args.mode == 'both'):
        parser.error('--compare-fifo-writes requires separate threads and a single CPU mode')
    if args.jit_profile and (args.mode not in (None, 'aot') or args.dispatch_samples or args.module):
        parser.error('JIT routing comparison requires the prepared AOT module without dispatch sampling')
    if args.compare_cache_batching and (args.mode not in (None, 'aot') or args.dispatch_samples):
        parser.error('--compare-cache-batching requires AOT mode without dispatch sampling')
    if args.compare_cpu and args.mode not in (None, 'both'):
        parser.error('--compare-cpu uses both CPU modes')
    if args.process_cpu and os.name != 'nt':
        parser.error('--process-cpu is available on Windows')
    if args.cpu_affinity is not None and (os.name != 'nt' or args.cpu_affinity <= 0):
        parser.error('--cpu-affinity requires Windows and a positive processor mask')
    if args.process_priority is not None and os.name != 'nt':
        parser.error('--process-priority is available on Windows')
    backend = args.windowed or args.offscreen or 'Null'
    if args.compare_backend and (backend in ('Null', args.compare_backend) or args.mode == 'both'):
        parser.error('--compare-backend requires a different --windowed or --offscreen backend and a single CPU mode')
    if args.compare_scale is not None:
        if not 1 <= args.compare_scale <= 12 or args.compare_scale == args.internal_scale:
            parser.error('--compare-scale must be a different internal scale between 1 and 12')
        if backend == 'Null' or args.mode == 'both':
            parser.error('--compare-scale requires a renderer and a single CPU mode')
    windowed = args.windowed is not None
    if args.fullscreen and not windowed:
        parser.error('--fullscreen requires --windowed')
    if args.window_position and not windowed:
        parser.error('--window-position requires --windowed')
    shader_cache_seed = args.shader_cache_seed.resolve() if args.shader_cache_seed else None
    if shader_cache_seed is not None and not shader_cache_seed.is_dir():
        parser.error('--shader-cache-seed must be an existing Cache directory')
    output = args.output.resolve() if args.output else None
    if shader_cache_seed is not None:
        output_root = output if output else Path(tempfile.gettempdir()).resolve()
        if output_root.is_relative_to(shader_cache_seed):
            parser.error('benchmark output must be outside the shader cache seed')
    pad_sequence = None
    if args.pad_sequence is not None:
        try:
            pad_sequence = args.pad_sequence.read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError) as error:
            parser.error(f'Could not read --pad-sequence ({error})')
        command_values = [value.strip() for key, _, value in
                          (line.partition('=') for line in pad_sequence.splitlines())
                          if key.strip() == 'command']
        if command_values != ['pad_sequence']:
            parser.error('--pad-sequence requires exactly one command=pad_sequence line')
    data = args.data.resolve()
    prepared = json.loads((data / 'prepared.json').read_text())
    discs = prepared['discs']
    if args.disc > len(discs):
        parser.error(f'Disc {args.disc} is missing from the prepared data')
    disc = discs[args.disc - 1]
    ranges_by_case = {}
    if args.jit_profile:
        label, profile_key = args.jit_profile
        ranges = verified_jit_ranges(data, prepared, disc, profile_key)
        if not ranges:
            parser.error('JIT routing comparison requires a verified fixed boot profile with the requested ranges')
        ranges_by_case = {'standard-first': '', f'{label}-jit-second': ranges,
                          f'{label}-jit-first': ranges, 'standard-second': ''}
    alternate_dol = discs[2 - args.disc].get('dol') if len(discs) == 2 else None
    alternate_disc = data / alternate_dol if alternate_dol else None
    module = args.module.resolve(strict=True) if args.module else data / disc['module']
    runner = args.runner.resolve(strict=True)
    load_state = args.load_state.resolve(strict=True) if args.load_state else None
    work = (output / str(time.time_ns()) if output else
            Path(tempfile.mkdtemp(prefix='TwinSnakesRecompBenchmark-')))
    polling_by_case = {}
    batching_by_case = {}
    fifo_writes_by_case = {}
    if args.compare_module or args.compare_runner:
        mode = args.mode or 'aot'
        candidate_module = args.compare_module.resolve(strict=True) if args.compare_module else module
        candidate_runner = args.compare_runner.resolve(strict=True) if args.compare_runner else runner
        cases = [('reference-first', mode, runner, module, args.dual_core, backend, args.internal_scale),
                 ('candidate-second', mode, candidate_runner, candidate_module, args.dual_core, backend, args.internal_scale),
                 ('candidate-first', mode, candidate_runner, candidate_module, args.dual_core, backend, args.internal_scale),
                 ('reference-second', mode, runner, module, args.dual_core, backend, args.internal_scale)]
    elif args.compare_threading:
        mode = args.mode or 'aot'
        cases = [('shared-first', mode, runner, module, False, backend, args.internal_scale),
                 ('separate-second', mode, runner, module, True, backend, args.internal_scale),
                 ('separate-first', mode, runner, module, True, backend, args.internal_scale),
                 ('shared-second', mode, runner, module, False, backend, args.internal_scale)]
    elif args.compare_video_polling or args.compare_fifo_writes:
        mode = args.mode or 'aot'
        reduced_by_case = {'standard-first': False, 'reduced-second': True,
                           'reduced-first': True, 'standard-second': False}
        if args.compare_video_polling:
            polling_by_case = reduced_by_case
        else:
            fifo_writes_by_case = reduced_by_case
        cases = [(label, mode, runner, module, True, backend, args.internal_scale)
                 for label in reduced_by_case]
    elif args.jit_profile:
        cases = [(label, 'aot', runner, module, args.dual_core, backend, args.internal_scale)
                 for label in ranges_by_case]
    elif args.compare_cache_batching:
        batching_by_case = {'standard-first': False, 'batched-second': True,
                            'batched-first': True, 'standard-second': False}
        cases = [(label, 'aot', runner, module, args.dual_core, backend, args.internal_scale)
                 for label in batching_by_case]
    elif args.compare_cpu:
        cases = [(f'{mode}-{order}', mode, runner, module, args.dual_core, backend, args.internal_scale)
                 for mode, order in [('aot', 'first'), ('jit', 'second'),
                                     ('jit', 'first'), ('aot', 'second')]]
    elif args.compare_backend:
        mode = args.mode or 'aot'
        cases = [(f'{graphics.lower()}-{order}', mode, runner, module, args.dual_core, graphics, args.internal_scale)
                 for graphics, order in [(backend, 'first'), (args.compare_backend, 'second'),
                                         (args.compare_backend, 'first'), (backend, 'second')]]
    elif args.compare_scale is not None:
        mode = args.mode or 'aot'
        cases = [(f'{scale}x-{order}', mode, runner, module, args.dual_core, backend, scale)
                 for scale, order in [(args.internal_scale, 'first'), (args.compare_scale, 'second'),
                                      (args.compare_scale, 'first'), (args.internal_scale, 'second')]]
    else:
        modes = ['jit', 'aot'] if args.mode in (None, 'both') else [args.mode]
        cases = [(mode, mode, runner, module, args.dual_core, backend, args.internal_scale) for mode in modes]
    outcomes = []
    for label, mode, selected_runner, selected_module, dual_core, graphics, scale in cases:
        print(f'Running {label}', flush=True)
        outcomes.append(benchmark(mode, selected_runner, data / disc['root'], selected_module,
                                  work / label, windowed, graphics, args.seconds,
                                  load_state, args.dispatch_samples, dual_core=dual_core,
                                  frame_times=args.frame_times, internal_scale=scale,
                                  fullscreen=args.fullscreen, alternate_disc=alternate_disc,
                                  shader_cache_seed=shader_cache_seed, xfb_copies=args.xfb_copies,
                                  window_position=args.window_position, sample_cpu=args.process_cpu,
                                  max_video_pause=args.max_video_pause, min_guest_speed=args.min_guest_speed,
                                  max_guest_speed=args.max_guest_speed,
                                  min_new_frame_rate=args.min_new_frame_rate,
                                  max_vblank_interval_ms=args.max_vblank_interval_ms,
                                  vulkan_present_gap_ms=args.vulkan_present_gap_ms, pad_sequence=pad_sequence,
                                  reduced_video_polling=polling_by_case.get(label),
                                  cache_ranges=ranges_by_case.get(label),
                                  jit_label=args.jit_profile[0] if args.jit_profile else None,
                                  cache_batching=batching_by_case.get(label),
                                  reduced_fifo_writes=fifo_writes_by_case.get(label),
                                  cpu_affinity=args.cpu_affinity, process_priority=args.process_priority,
                                  warmup_seconds=args.warmup_seconds))
    if args.process_cpu and len(cases) > 1:
        runs = {case[0]: json.loads((work / case[0] / 'summary.json').read_text(encoding='utf-8'))
                for case in cases}
        aligned = compare_aligned_cpu(runs)
        if aligned is None:
            print('No comparable guest clock interval for process CPU samples.')
        else:
            (work / 'cpu-comparison.json').write_text(json.dumps(aligned, indent=2) + '\n', encoding='utf-8')
            print(json.dumps(aligned))
    print(f'Private logs and samples: {work}')
    return 0 if all(outcomes) else 1


if __name__ == '__main__':
    raise SystemExit(main())
