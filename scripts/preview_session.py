"""Local Windows high-refresh Play session. The normal runtime is kept separate."""

from configparser import ConfigParser, Error as ConfigError
from contextlib import ExitStack
import ctypes
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import uuid

from preview_shader_seed import ReplayShaderCache, check_installed_seed
from preview_streams import ReplayStreams, windows_kernel
from preview_worker import ReplayWorkers
from preview_worker_budget import preview_target, replay_lanes


# These switches describe the shared protocol of the prototype binaries.
# Keep them private to this process tree. In particular the renderer's
# unthrottled replay setting must never reach the game.
_SHARED = """
TSOB_SPLIT_NATIVE_ORIGINALS TSOB_SPLIT_ORIGINAL_START TSOB_ORIGINAL_TRANSFER_TRIAL
TSOB_SPARSE_FRAME_BUFFER TSOB_SHARE_ORIGINALS TSOB_CONTINUOUS_PLAYTEST
TSOB_CAPTURE_SCALE_POSE TSOB_START_ON_ORIGINALS TSOB_RETIME_ORIGINALS
TSOB_SOURCE_TIMED_OUTPUT TSOB_KEEP_ALL_ORIGINALS TSOB_PACE_FROM_GUEST_CLOCK
TSOB_FIXED_REFRESH_GRID TSOB_TEST_USE_POSE_BUDGET TSOB_TEST_PUBLISHED_PLAN
TSOB_TEST_DEFER_OFFSCREEN_ORIGINAL_FLUSH TSOB_TEST_NO_COMPOSITOR_PIXEL_DUMP
TSOB_POSE_COMPOSITE_DRAW TSOB_TEST_EARLY_INPUT TSB_COMPOSE_VSYNC TSB_COMPOSE_SWAP_CHAIN_WAIT
TSOB_TEST_DRAIN_ON_PRODUCER_EXIT TSOB_SPLIT_DUAL_CAPTURE TSOB_SPLIT_ROOM_TRIGGER
TSOB_HOLD_ROOM_CHANGE TSOB_HOLD_OCELOT_COMBAT TSOB_TEST_ALL_ROOM_READINESS
TSOB_TEST_RESUME_POSE_STREAM TSOB_TEST_REUSE_POSE_WORKERS TSOB_HOLD_CAMERA_CUT
TSOB_TEST_BOOT_TO_POSES TSOB_TEST_PREWARM_SPEED_GATE TSB_TEST_FIFO_SUSTAINED_CAPTURE
TSB_TEST_FIFO_COMMAND_RING TSB_TEST_FIFO_STREAM_TRANSFER TSB_TEST_FIFO_NARROW_ARRAYS
TSB_TEST_FIFO_USE_LIVE_DECODER TSB_TEST_FIFO_CACHE_LAYOUTS TSB_TEST_FIFO_RESERVE_COMMAND_MAPPING
TSOB_KEEP_SNAPSHOT_PAGES TSOB_TEST_RESERVE_BOUNDARY_MEMORY TSOB_TEST_SHORT_PAGE_CERTIFICATE
TSOB_TEST_STOP_FAILED_CAPTURE TSOB_TEST_TEXTURE_SIMD TSOB_REUSE_TEXTURE_CAPTURES
TSOB_VERIFIED_TEXTURE_SHADOW TSOB_PRESERVE_EQUAL_IMMEDIATES TSOB_SHARED_FIFO_BOOTSTRAP
TSOB_TEST_PREFER_DOUBLE_CADENCE TSOB_SKIP_LATE_POSE TSOB_DROP_EXPIRED_MIDPOINT
TSOB_ABSOLUTE_CADENCE TSOB_PREPARE_DEADLINE_EARLY TSB_DOCK_OWNER_TAG TSB_DOCK_OWNER_AT_BINDING
TSB_DOCK_FIFO_MARKERS TSOB_TEST_TRUE_POSE_FRACTIONS TSOB_HOLD_ORIGINAL_ACROSS_GAP
TSOB_RECORD_ORIGINAL_TICKS TSOB_TEST_PROTECT_GUEST_SPEED TSOB_MANUAL_PLAY TSOB_QUIET_PLAY_TRACE
TSOB_MEASURE_REPEATED_RECOVERY TSOB_QA_DEFER_SHARED_POSE_D3D TSB_TEST_DISPLAY_DEADLINE_TIMER
TSOB_COMPOSITOR_MMCSS TSOB_BUFFER_COMPOSITOR_TRACE TSOB_VULKAN_ORIGINALS
TSOB_POSE_GPU_METADATA_ONLY TSOB_TEST_PAUSE_POSES_WHEN_SLOW TSOB_QA_PACK_FIFO_UPDATES
TSOB_QA_CONTIGUOUS_FIFO_UPDATES TSOB_QA_GAMEPLAY_PRESSURE_PROBE TSOB_TEST_MOVE_BOOTSTRAP_FRAME
TSOB_QA_DIRECT_FIRST_OUTPUT TSB_TEST_FIFO_BATCH_COMMANDS TSB_TEST_FIFO_INLINE_SPAN
TSOB_TEST_QUIET_POSE_PACKETS TSOB_TEST_MOVE_CAPTURE_BOOTSTRAP TSOB_TEST_MOVE_FIRST_BOOTSTRAP_PAYLOAD
TSOB_TEST_GAMEPLAY_PRESSURE_BACKOFF TSOB_TEST_PURSUIT_CUTSCENE TSOB_TEST_PURSUIT_CUTSCENE_FULL
TSOB_TEST_RECOVER_POSE_QUEUE TSOB_TEST_PAUSE_CUTSCENE_CAPTURE_WHEN_SLOW
""".split()


def session_environment(base, directory, bus, rate, hidden, scale=1):
    if type(scale) is not int or scale not in (1, 2):
        raise ValueError("Unsupported preview scale")
    env = {key: value for key, value in base.items()
           if not key.upper().startswith(("TSOB_", "TSB_TEST_", "TSB_DOCK_", "TSB_COMPOSE_"))}
    env.update(dict.fromkeys(_SHARED, "1"))
    commands = bus + "-commands-v2"
    env.update(
        MODERNGEKKO_STATICRECOMP="1", TSB_TEST_DISPLAY_BUS=bus, TSB_TEST_DISPLAY_LANE="0",
        TSOB_CAPTURE_SCALE=str(scale), TSOB_TEST_POSE_BUDGET_CLOCK=str(rate),
        TSOB_SPLIT_ROOM_ROUTE="dock-heliport",
        TSB_TEST_FIFO_WRITE_TRACKING="reuse", TSOB_POSE_GPU_BUS=bus + "-gpu",
        TSOB_MANUAL_INPUT_BUS=bus + "-input", TSB_TEST_FIFO_LIVE_MAPPING=commands,
        TSOB_COMPOSITOR_COMMAND_MAPPING=commands + "-late", TSOB_POSE_COMMAND_BASE=commands,
        TSB_TEST_FIFO_STREAM_WRITE=str(directory / "streams"), TSOB_QA_PAGE_GENERATIONS="reuse",
        TSOB_TEST_RECORDER_SHADOW_RESET="sparse", TSOB_QA_DIRECT_BOOTSTRAP="on",
        TSOB_TEST_TEXTURE_RANGE_PLANS="use", TSOB_QA_ADJACENT_VERTEX_INDICES="enabled")
    if len(replay_lanes(rate)) == 1:
        env["TSB_TEST_FIFO_SINGLE_POSE"] = "1"
    if hidden:
        env.update(TSOB_PLAYTEST_HIDE_WINDOW="1", TSOB_MANUAL_TEST_SILENT="1")
    return env


def display_environment(env, hidden, fullscreen, show_fps=True, vsync=True):
    display = dict(env, TSOB_TEST_ENABLE_VARIABLE_REFRESH="1")
    # Match the native runtime's desktop and RecompLauncher Big Picture defaults.
    mode = fullscreen.lower()
    if mode in {"true", "1", "on", "yes"} or (
            mode == "auto" and env.get("RECOMPLAUNCHER_MODE") == "bigpicture"):
        display["TSB_COMPOSE_MONITOR_SIZE"] = "1"
    if hidden:
        display["TSOB_CONTINUOUS_TRACE"] = "1"
    if not vsync:
        display["TSB_COMPOSE_FIXED_VSYNC_OFF"] = "1"
    if not show_fps:
        display["TSB_COMPOSE_HIDE_FPS"] = "1"
    return display


def monitor_probe_arguments(config_path):
    """Use the same named output or saved window position as the standard runner."""
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(config_path, encoding="utf-8-sig")
        selection = config.get("Display", "RenderWindowMonitor", fallback="primary")
        if selection == "last":
            x = config.getint("Display", "RenderWindowXPos", fallback=-1)
            y = config.getint("Display", "RenderWindowYPos", fallback=-1)
            if all(-(2**31) <= coordinate < 2**31 for coordinate in (x, y)):
                return [selection, str(x), str(y)]
        if re.fullmatch(r"DISPLAY[0-9]+", selection):
            return [selection]
    except (ConfigError, OSError, UnicodeError, ValueError):
        pass
    return ["primary"]


def fixed_refresh_vsync(config_path):
    """Read the launcher's graphics setting, retaining the preview default if absent."""
    if config_path is None:
        return True
    config = ConfigParser(interpolation=None, strict=False)
    try:
        config.read(config_path, encoding="utf-8-sig")
        return config.getboolean("Hardware", "VSync", fallback=True)
    except (ConfigError, OSError, UnicodeError, ValueError):
        return True


def producer_environment(env, hidden, *, scripted_input=False, neutral_input=False):
    producer = dict(env, TSOB_PREVIEW_RESTART_EVENT="1",
                    TSOB_IMMEDIATE_RANGES="1", TSOB_QA_NARROW_GROUPS="narrow",
                    TSOB_TEST_SUPPRESS_SOURCE_CHECKSUM="1", TSOB_QA_VULKAN_PRODUCER="1",
                    TSOB_QA_BATCH_SUBMIT="1", TSOB_QA_FAST_XF="1",
                    TSOB_TEST_CAPTURE_PRESENTED_XFB="1", TSOB_PREVIEW_DETERMINISTIC_FIFO="1")
    # Route the verified USA rev 0 preview through the standard runtime profile.
    producer["STATICRECOMP_PROFILE_FALLBACK_RANGES"] = (
        "80003100-80020000,80025090-8002515c,80025220-800252a4,"
        "80025c04-80025fd8,80030000-8004be00")
    if neutral_input and not (hidden and scripted_input):
        raise ValueError("Neutral input requires hidden automation")
    if hidden:
        producer["TSOB_QA_STATE_CHECKSUMS"] = "1"
        if neutral_input:
            # A private mapping starts centered and has no compositor writer.
            # Removing the mapping would let physical pad events through.
            producer["TSOB_MANUAL_INPUT_BUS"] += "-neutral"
        elif scripted_input:
            # The hidden compositor would overwrite runtime pad commands with neutral input.
            producer.pop("TSOB_MANUAL_INPUT_BUS", None)
    else:
        producer["TSOB_PREVIEW_WINDOWS_AUDIO"] = "1"
    return producer


class PreviewDisplayStartupError(OSError):
    """The compositor failed before the producer rendered a frame."""


class PreviewSession(ExitStack):
    def __init__(self, runtime, game_root, game_id, environment, log, control=None, hidden=False,
                 fullscreen="auto", shader_cache=None, scale=1, neutral_input=False,
                 monitor_config=None, show_fps=True, graphics_config=None):
        self.neutral_input = neutral_input
        self.scale = scale
        self.shader_cache = shader_cache
        super().__init__()
        self.runtime = runtime
        self.game_root = game_root
        self.game_id = game_id
        self.environment = environment
        self.log = log
        self.control = control
        self.status_before_launch = None
        self.hidden = hidden
        self.fullscreen = fullscreen
        self.monitor_config = monitor_config
        self.show_fps = show_fps
        self.graphics_config = graphics_config

    def __enter__(self):
        try:
            self.start()
        except BaseException:
            self.close()
            raise
        return self

    def start(self):
        compositor = self.runtime / "tsob-compositor.exe"
        worker = self.runtime / "worker.exe"
        self.producer = self.runtime / "moderngekko-run.exe"
        seed = self.runtime / "worker-shaders"
        if not all(path.is_file() and path.stat().st_size for path in (self.producer, compositor, worker)):
            raise FileNotFoundError("High-refresh components are missing")
        revision = check_installed_seed(seed)
        cache = ReplayShaderCache(self.shader_cache, revision) if self.shader_cache else None
        flags = subprocess.CREATE_NO_WINDOW
        selection = monitor_probe_arguments(self.monitor_config) if self.monitor_config else ["primary"]
        output = subprocess.check_output([compositor, "--monitor-refresh", *selection], text=True,
                                         timeout=10, creationflags=flags)
        numerator, denominator, display_rate, device = output.strip().split(",")
        if not re.fullmatch(r"DISPLAY[0-9]+", device):
            raise ValueError("Compositor could not identify the selected monitor")
        rate = preview_target(int(numerator), int(denominator))
        lanes = replay_lanes(rate)
        if not lanes:
            raise ValueError("No high-refresh target for this monitor")
        directory = Path(self.enter_context(tempfile.TemporaryDirectory(prefix="tsob-preview-")))
        scripted_input = self.control is not None
        if self.control is None:
            self.control = directory / "control"
        (self.control / "commands").mkdir(parents=True, exist_ok=True)
        # Play may reuse an automation directory from an earlier process.
        try:
            self.status_before_launch = (self.control / "status.txt").stat().st_mtime_ns
        except FileNotFoundError:
            pass
        bus = "Local\\TwinSnakesPreview-" + uuid.uuid4().hex
        env = session_environment(self.environment, directory, bus, rate, self.hidden, self.scale)
        self.kernel = windows_kernel()
        self.stopped = self.kernel.CreateEventW(None, True, False, bus + "-producer-stopped")
        if not self.stopped:
            raise ctypes.WinError(ctypes.get_last_error())
        self.callback(self.kernel.CloseHandle, self.stopped)
        late = directory / "streams/late"
        late.mkdir(parents=True)
        streams = ReplayStreams(late, env["TSOB_POSE_COMMAND_BASE"], lanes)
        self.callback(streams.close)
        self.workers = ReplayWorkers(streams, directory, worker, seed, self.game_root, self.game_id, env, cache)
        self.callback(self.workers.close)
        display_env = display_environment(env, self.hidden, self.fullscreen, self.show_fps,
                                          fixed_refresh_vsync(self.graphics_config))
        display_env.update(TSB_COMPOSE_DISPLAY=device, TSB_COMPOSE_REFRESH=str(int(display_rate)))
        display_log = self.enter_context((directory / "display.log").open("xb"))
        self.display = subprocess.Popen([compositor, bus, f"{rate / 1000:.3f}", "2"],
                                        env=display_env, stdout=display_log, stderr=subprocess.STDOUT,
                                        creationflags=flags)
        self.callback(self.stop_display)
        deadline = time.monotonic() + 12
        with (directory / "display.log").open("rb") as ready:
            tail = b""
            while True:
                if self.display.poll() is not None or time.monotonic() >= deadline:
                    raise OSError("Compositor did not become ready")
                chunk = tail + ready.read(65536)
                if b"display_ready" in chunk:
                    break
                tail = chunk[-12:]
                time.sleep(.02)
        self.env = producer_environment(env, self.hidden, scripted_input=scripted_input,
                                        neutral_input=self.neutral_input)
        self.log.write(f"[preview] {rate} mHz with {len(lanes)} replay workers\n")
        self.log.flush()

    def stop_display(self):
        if self.display.poll() is None:
            self.display.terminate()
            self.display.wait(timeout=5)

    def status(self, key):
        try:
            with (self.control / "status.txt").open(encoding="utf-8") as status:
                if self.status_before_launch is not None:
                    if os.fstat(status.fileno()).st_mtime_ns == self.status_before_launch:
                        return 0
                    self.status_before_launch = None
                for line in status:
                    if line.startswith(key + "="):
                        return int(line.split("=", 1)[1])
        except (OSError, ValueError):
            pass
        return 0

    def wait(self, game):
        closing = None
        stop_request = None
        frames_seen = 0
        replay_error = None
        while game.poll() is None:
            if frames_seen < 5:
                frames_seen = max(frames_seen, self.status("frame_count"))
            if self.display.poll() is not None and closing is None:
                pending = self.control / "preview-stop.tmp"
                stop_request = self.control / "commands/preview-stop.txt"
                pending.write_text("command=stop\n", encoding="ascii")
                pending.replace(stop_request)
                closing = time.monotonic()
            if closing is not None and time.monotonic() - closing > 30:
                raise OSError("Game did not respond to window close")
            if replay_error is None:
                try:
                    if self.workers.processes:
                        self.workers.poll(lambda: self.status("guest_ticks"))
                    elif closing is None and frames_seen >= 5:
                        self.workers.start()
                        if self.workers.start_errors:
                            self.log.write(f"[preview] unavailable workers {list(self.workers.start_errors)}\n")
                            self.log.flush()
                    if self.workers.processes:
                        self.workers.streams.wait_for_restart()
                        continue
                except OSError as error:
                    # The producer can keep publishing originals without a new
                    # replay ring. Keep existing mappings until the usual drain.
                    replay_error = f"Replay stream supervision failed: {error}"
                    self.log.write(f"[preview] {replay_error}\n")
                    self.log.flush()
            time.sleep(.03)
        # A failed producer can exit before consuming its stop request. A
        # startup fallback may reuse this directory for the original renderer.
        if stop_request is not None:
            stop_request.unlink(missing_ok=True)
        display_failed = bool(self.display.poll())
        if not self.kernel.SetEvent(self.stopped):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            self.display.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.stop_display()
        # ExitStack also closes workers on exceptional startup. On a normal
        # exit collect final codes before the disposable profiles disappear.
        self.workers.close()
        failures = []
        for lane, process in enumerate(self.workers.processes, 1):
            if process is None:
                failures.append(f"lane {lane} failed to start")
            elif process.returncode:
                failures.append(f"lane {lane} exited with 0x{process.returncode & 0xffffffff:08X}")
        if failures:
            message = "Replay worker failure: " + ", ".join(failures)
            self.log.write(f"[preview] {message}\n")
            self.log.flush()
            if self.hidden and game.returncode == 0 and self.display.returncode == 0:
                raise OSError(message)
        if self.display.returncode and game.returncode == 0:
            message = f"Preview display exited with code {self.display.returncode}"
            if (display_failed and not self.workers.processes and
                    not (frames_seen or self.status("frame_count"))):
                raise PreviewDisplayStartupError(message)
            raise OSError(message)
        if replay_error is not None and self.hidden and game.returncode == 0:
            raise OSError(replay_error)
        return game.returncode
