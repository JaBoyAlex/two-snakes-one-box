"""Collect a bounded, shareable summary from the runtime's local status file."""

from collections import deque
from configparser import ConfigParser, Error as ConfigError
import json
import math
from operator import attrgetter
import os
import platform
import re
import statistics
import subprocess
import time
from typing import NamedTuple


class Sample(NamedTuple):
    host_time: float
    guest_ticks: int
    frames: int
    presents: int
    throttle: int
    speed: float
    fps: float
    active_backend: str | None = None
    efb_resolution: str | None = None
    runner_cpu_time_100ns: int | None = None
    state_load_generation: int | None = None
    new_xfb_count: int | None = None


PAUSED = object()
BACKENDS = {'vulkan': 'Vulkan', 'd3d': 'Direct3D 11', 'd3d11': 'Direct3D 11',
            'direct3d 11': 'Direct3D 11', 'd3d12': 'Direct3D 12',
            'ogl': 'OpenGL', 'opengl': 'OpenGL', 'metal': 'Metal'}
DISPLAY_MODES = {'auto': 'automatic', 'false': 'windowed', 'true': 'borderless'}
DISPLAY_LOG_BYTES = 64 * 1024
BORDERLESS_EVENT = re.compile(
    rb'\[display\] borderless monitor=-?\d{1,10},-?\d{1,10} (\d{1,5}x\d{1,5}) '
    rb'client=(\d{1,5}x\d{1,5}) dpi=(\d{1,5}) result=(\d{1,10})'
)
VULKAN_EVENT = re.compile(
    rb'\[display\] Vulkan client=(\d{1,5}x\d{1,5}) surface=(\d{1,10}x\d{1,10}) '
    rb'min=(\d{1,10}x\d{1,10}) max=(\d{1,10}x\d{1,10}) '
    rb'swapchain=(\d{1,5}x\d{1,5}) dpi=(\d{1,5})'
)


def report_settings(config, *, default_backend='vulkan'):
    settings = {}
    for line in config.splitlines():
        key, separator, value = line.partition('=')
        if separator:
            name = key.strip().lower()
            settings['backend' if name == 'graphics_backend' else name] = value.strip().lower()
    backend = settings.get('backend', default_backend)
    resolution = settings.get('resolution', '')
    return {
        'enabled': settings.get('performance_report') == 'true',
        'requested_backend': 'Automatic' if backend == 'auto' else BACKENDS.get(backend),
        'requested_display_mode': DISPLAY_MODES.get(settings.get('fullscreen', 'auto')),
        'requested_resolution': (resolution
                                 if re.fullmatch(r'auto|[0-9]{1,5}x[0-9]{1,5}', resolution) else None),
    }


def display_events(log, start):
    """Read only bounded parts of this launch's log and export allowlisted geometry."""
    path = getattr(log, 'name', None)
    if not isinstance(path, (str, os.PathLike)):
        return []
    try:
        log.flush()
        with open(path, 'rb') as stream:
            end = stream.seek(0, os.SEEK_END)
            stream.seek(start)
            if end - start <= 2 * DISPLAY_LOG_BYTES:
                lines = stream.read(max(0, end - start)).splitlines()
            else:
                head = stream.read(DISPLAY_LOG_BYTES)
                lines = head.splitlines() if head.endswith(b'\n') else head.splitlines()[:-1]
                stream.seek(end - DISPLAY_LOG_BYTES)
                lines.extend(stream.read(DISPLAY_LOG_BYTES).splitlines()[1:])
    except OSError:
        return []

    events = deque(maxlen=12)
    for line in lines:
        match = BORDERLESS_EVENT.fullmatch(line)
        if match:
            monitor, client, dpi, result = match.groups()
            event = {'type': 'borderless', 'monitor_size': monitor.decode('ascii'),
                     'client_size': client.decode('ascii'), 'dpi': int(dpi), 'win32_result': int(result)}
        else:
            match = VULKAN_EVENT.fullmatch(line)
            if not match:
                continue
            client, surface, minimum, maximum, swapchain, dpi = match.groups()
            event = {'type': 'vulkan_swapchain', 'client_size': client.decode('ascii'),
                     'surface_size': ('application-selected' if surface == b'4294967295x4294967295'
                                      else surface.decode('ascii')),
                     'min_surface_size': minimum.decode('ascii'), 'max_surface_size': maximum.decode('ascii'),
                     'swapchain_size': swapchain.decode('ascii'), 'dpi': int(dpi)}
        if not events or events[-1] != event:
            events.append(event)
    return list(events)


def requested_graphics_settings(path):
    """Report only recognized launch settings, never a shader name or asset path."""
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(path, encoding='utf-8-sig')
    except (ConfigError, UnicodeError):
        return {}
    options = {}
    vsync = config.get('Hardware', 'VSync', fallback='').lower()
    if vsync in ('true', 'false'):
        options['vsync'] = vsync == 'true'
    shader = config.get('Enhancements', 'PostProcessingShader', fallback=None)
    if shader is not None and shader.strip().lower() in ('', 'fxaa'):
        options['anti_aliasing'] = 'FXAA' if shader.strip() else 'off'
    if not config.has_section('Settings'):
        return options

    settings = config['Settings']
    for key, name in (
        ('TwinSnakesFullHeightCutscenes', 'full_height_cutscenes'),
        ('TwinSnakesCRTGammaCorrection', 'crt_gamma_correction'),
        ('HiresTextures', 'custom_textures'),
        ('EnableMods', 'graphics_mods'),
    ):
        value = settings.get(key, '').lower()
        if value in ('true', 'false'):
            options[name] = value == 'true'
    aspect = settings.get('AspectRatio')
    wide = settings.get('wideScreenHack', '').lower()
    if wide == 'false' and aspect in ('0', '3'):
        options['screen_fit'] = 'preserve' if aspect == '0' else 'stretch'
    elif wide == 'true' and aspect == '5':
        width = settings.get('CustomAspectRatioWidth')
        height = settings.get('CustomAspectRatioHeight')
        if (width, height) in {('16', '9'), ('21', '9'), ('32', '9'), ('64', '27'), ('43', '18')}:
            options['screen_fit'] = f'{width}:{height}'
    return options


def requested_core_settings(path):
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(path, encoding='utf-8-sig')
    except (ConfigError, UnicodeError):
        return {}
    if not config.has_section('Core'):
        return {}

    core = config['Core']
    values = {}
    for key, name in (
        ('CPUThread', 'separate_cpu_and_video_threads'),
        ('SyncGPU', 'synchronize_gpu'),
        ('TwinSnakesCacheBatching', 'cpu_cache_batching'),
        ('TwinSnakesReducedVideoPolling', 'reduced_video_polling'),
        ('TwinSnakesReducedFifoWrites', 'reduced_fifo_writes'),
    ):
        value = core.get(key, '').strip().lower()
        if value in ('true', 'false'):
            values[name] = value == 'true'
    scheduling = core.get('GPUDeterminismMode', '').strip().lower()
    if scheduling in ('auto', 'none', 'fake-completion'):
        values['gpu_determinism_mode'] = scheduling
    return values


def read_sample(status_path):
    try:
        values = dict(line.split('=', 1) for line in status_path.read_text(encoding='utf-8').splitlines()
                      if '=' in line)
        if values.get('state') == 'paused':
            return PAUSED
        if values.get('state') != 'running' or values.get('booted') != '1':
            return None
        ticks, frames, presents, clock = (int(values[key]) for key in
                                          ('guest_ticks', 'frame_count', 'present_count', 'throttle_clock_hz'))
        speed, fps = (float(values[key]) for key in ('speed', 'fps'))
        if min(ticks, frames) <= 0 or min(presents, clock) < 0:
            return None
        if not all(math.isfinite(value) and value >= 0 for value in (speed, fps)):
            return None
        backend = BACKENDS.get(values.get('active_graphics_backend', '').lower())
        dimensions = [values.get(key, '') for key in ('efb_width', 'efb_height')]
        resolution = None
        if all(re.fullmatch(r'[1-9][0-9]{0,4}', value) for value in dimensions):
            resolution = 'x'.join(dimensions)
        cpu_time = values.get('runner_cpu_time_100ns', '')
        cpu_time = int(cpu_time) if re.fullmatch(r'[0-9]{1,20}', cpu_time) else None
        generation = values.get('state_load_generation', '')
        generation = int(generation) if re.fullmatch(r'[0-9]{1,20}', generation) else None
        new_xfbs = values.get('new_xfb_count', '')
        new_xfbs = int(new_xfbs) if re.fullmatch(r'[0-9]{1,20}', new_xfbs) else None
        if new_xfbs is not None and new_xfbs > presents:
            new_xfbs = None
        return Sample(time.monotonic(), ticks, frames, presents, clock, speed, fps, backend, resolution,
                      cpu_time, generation, new_xfbs)
    except (OSError, UnicodeError, ValueError, KeyError):
        return None


def collect(status_path, samples, stop):
    paused = False
    while not stop.wait(0.5):
        sample = read_sample(status_path)
        if sample is PAUSED:
            paused = True
            continue
        if sample is None:
            continue
        if samples:
            last = samples[-1]
            xfb_reset = (sample.new_xfb_count is not None and last.new_xfb_count is not None
                         and sample.new_xfb_count < last.new_xfb_count)
            # Keep measurements within one continuous stretch of game time.
            if (paused or sample.host_time - last.host_time > 1.5 or sample.throttle != last.throttle
                    or sample.active_backend != last.active_backend
                    or sample.efb_resolution != last.efb_resolution
                    or sample.state_load_generation != last.state_load_generation
                    or xfb_reset
                    or any(current < previous for current, previous in zip(sample[1:4], last[1:4]))):
                samples.clear()
        paused = False
        samples.append(sample)


def longest_sampled_pause(samples, counter):
    last_advance = samples[0]
    longest = 0.0
    for sample in samples:
        if counter(sample) != counter(last_advance):
            last_advance = sample
        longest = max(longest, sample.host_time - last_advance.host_time)
    return round(longest, 2)


def summarize(samples):
    result = {'samples': len(samples)}
    if samples:
        last = samples[-1]
        if last.active_backend is not None:
            result['active_graphics_backend'] = last.active_backend
        if last.efb_resolution is not None:
            result['active_internal_resolution'] = last.efb_resolution
    if len(samples) < 2:
        return result
    first, last = samples[0], samples[-1]
    seconds = last.host_time - first.host_time
    guest_ticks = last.guest_ticks - first.guest_ticks
    speeds = [sample.speed for sample in samples]
    exact_render_count = all(sample.new_xfb_count is not None for sample in samples)
    render_count = attrgetter('new_xfb_count' if exact_render_count else 'frames')
    result.update({
        'sample_seconds': round(seconds, 2),
        'render_counter': 'new_xfb_count' if exact_render_count else 'frame_count',
        'rendered_frames_per_second': round((render_count(last) - render_count(first)) / seconds, 2),
        'presents_per_second': round((last.presents - first.presents) / seconds, 2),
        'median_reported_render_fps': round(statistics.median(sample.fps for sample in samples), 2),
        'samples_below_95_percent': sum(speed < 0.95 for speed in speeds),
        'median_game_speed_percent': round(100 * statistics.median(speeds), 2),
        'minimum_game_speed_percent': round(100 * min(speeds), 2),
        'guest_clock_hz': round(guest_ticks / seconds),
        'throttle_clock_hz': last.throttle,
        'longest_guest_pause_seconds': longest_sampled_pause(samples, lambda sample: sample.guest_ticks),
        'longest_render_pause_seconds': longest_sampled_pause(samples, render_count),
        'longest_present_pause_seconds': longest_sampled_pause(samples, lambda sample: sample.presents),
    })
    start_cpu, end_cpu = first.runner_cpu_time_100ns, last.runner_cpu_time_100ns
    if start_cpu is not None and end_cpu is not None and end_cpu >= start_cpu:
        cpu_seconds = (end_cpu - start_cpu) / 10_000_000
        result['runner_average_cpu_cores'] = round(cpu_seconds / seconds, 3)
        if guest_ticks > 0 and last.throttle > 0:
            result['runner_cpu_ms_per_guest_second'] = round(1000 * cpu_seconds * last.throttle / guest_ticks, 1)
    return result


def windows_graphics_adapters():
    system_root = os.environ.get('SystemRoot')
    if not system_root:
        return []
    powershell = os.path.join(system_root, 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
    command = (
        '[Console]::OutputEncoding = [Text.Encoding]::UTF8; '
        'ConvertTo-Json -Compress -InputObject @(Get-CimInstance -ClassName Win32_VideoController '
        '-Property Name,DriverVersion -ErrorAction Stop | Select-Object Name,DriverVersion)'
    )
    try:
        output = subprocess.run([powershell, '-NoProfile', '-NonInteractive', '-Command', command],
                                capture_output=True, encoding='utf-8-sig', check=True, timeout=4,
                                creationflags=subprocess.CREATE_NO_WINDOW).stdout
        devices = json.loads(output)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    if not isinstance(devices, list):
        return []

    adapters = []
    for device in devices:
        if not isinstance(device, dict):
            continue
        name = device.get('Name')
        if not isinstance(name, str):
            continue
        model = name.strip()
        if not re.fullmatch(r'[\w ()+.,\[\]®™-]{1,120}', model):
            continue
        entry = {'model': model}
        driver = device.get('DriverVersion')
        if isinstance(driver, str) and re.fullmatch(r'\d{1,8}(?:\.\d{1,8}){1,4}', driver):
            entry['driver_version'] = driver
        adapters.append(entry)
    return adapters


def host_info():
    info = {'os': platform.system(), 'os_release': platform.release(), 'os_version': platform.version(),
            'architecture': platform.machine(), 'logical_processors': os.cpu_count()}
    if os.name == 'nt':
        import winreg

        try:
            path = r'HARDWARE\DESCRIPTION\System\CentralProcessor\0'
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                brand, _ = winreg.QueryValueEx(key, 'ProcessorNameString')
                if isinstance(brand, str):
                    info['cpu'] = brand.strip()
        except OSError:
            pass
        adapters = windows_graphics_adapters()
        if adapters:
            info['installed_graphics_adapters'] = adapters
    return info


def new_sample_buffer():
    return deque(maxlen=120)
