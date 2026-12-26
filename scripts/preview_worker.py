"""Start a headless replay renderer in an isolated, disposable profile."""

import os
import shutil
import subprocess

from preview_shader_seed import WORKER_CACHES


def launch_worker(directory, executable, seed, game_root, game_id, environment, lane, lanes, cache=None):
    if tuple(lanes) not in ((1,), (1, 2)) or lane not in lanes or game_id != "GGSEA4":
        raise ValueError("Unsupported replay configuration")
    scale = environment.get("TSOB_CAPTURE_SCALE", "1")
    if scale not in ("1", "2"):
        raise ValueError("Unsupported preview scale")
    resolution = "1280x1056" if scale == "2" else "640x528"
    streams = environment["TSB_TEST_FIFO_STREAM_WRITE"]
    mapping = environment["TSOB_POSE_COMMAND_BASE"]
    root = directory / f"worker-{lane}"
    root.mkdir()
    user = root / "user"
    control = root / "automation"
    config = user / "Config"
    settings = user / "GameSettings"
    config.mkdir(parents=True)
    settings.mkdir()
    (control / "commands").mkdir(parents=True)
    shaders = user / "Cache/Shaders"
    shaders.mkdir(parents=True)
    for name in WORKER_CACHES:
        shutil.copyfile(seed / name, shaders / name)

    if cache is not None:
        cache.transfer(shaders, save=False)

    (config / "Dolphin.ini").write_text(
        "[Core]\nCPUThread = False\nGPUDeterminismMode = auto\nEmulationSpeed = 0\n"
        "[Interface]\nUsePanicHandlers = False\n", encoding="ascii")
    hacks = "ImmediateXFBEnable = True\nCapImmediateXFB = False\nXFBToTextureEnable = True\n"
    (config / "GFX.ini").write_text("[Hardware]\nVSync = False\n[Hacks]\n" + hacks, encoding="ascii")
    for ini in ("GGS.ini", game_id + ".ini"):
        (settings / ini).write_text("[Video_Hacks]\n" + hacks, encoding="ascii")
    (user / "config.ini").write_text(
        f"resolution={resolution}\nfullscreen=false\nbackend=D3D\n", encoding="ascii")

    env = dict(environment)
    for flag in ("MODERNGEKKO_ALTERNATE_DISC", "TSB_TEST_FIFO_STREAM_WRITE",
                 "TSB_TEST_FIFO_RECORD", "TSOB_COLD_SOURCE_FRAMES",
                 "TSOB_TEST_BOOT_TO_POSES", "TSOB_TEST_CAPTURE_PRESENTED_XFB"):
        env.pop(flag, None)
    stream = os.path.join(streams, "late")
    env.update(
        MODERNGEKKO_STATICRECOMP="0", TSB_TEST_DISPLAY_LANE=str(lane),
        TSB_TEST_FIFO_PLAY="twin-snakes-live-fifo:" + game_id, TSB_TEST_FIFO_DIRECT="1",
        TSB_TEST_FIFO_STREAM_READ=stream, TSB_TEST_FIFO_STREAM_WARM=stream,
        TSB_TEST_FIFO_LIVE_MAPPING=mapping + "-late", TSB_DOCK_OWNER_TAG="1",
        TSB_DOCK_OWNER_AT_BINDING="1", TSB_DOCK_OWNER_POSE="1",
        TSB_DOCK_ACTOR_MIDPOINT="affine", TSB_DOCK_MATCH_NORMALS="1",
        TSB_TEST_FIFO_REPLAY_GEOMETRY="1", TSB_DOCK_FIFO_MARKERS="1",
        TSB_DOCK_HIDE_OWNER_LOGS="1", TSB_TEST_FIFO_REPLAY_FRACTION=str(lane / (1 + len(lanes))),
        TSOB_TEST_REUSE_POSE_WORKER="1", TSOB_SKIP_HELD_POSE_READBACK="1",
        TSOB_TEST_REQUIRE_POSE_GEOMETRY="1",
        TSOB_TEST_ALIGN_DISPLAY_COPY="1", TSOB_TEST_PARTIAL_JOINTS="1",
        TSOB_TEST_PRESENTED_HISTORY="1",
        TSOB_POSE_GPU_XFB="1", TSOB_POSE_GPU_XFB_REUSE="1",
        TSOB_TEST_POSE_D3D_FL10="1", TSOB_TEST_LATE_GEOMETRY_BOOTSTRAP="1",
        TSOB_TEST_D3D_DIRECT_BOOTSTRAP="1", TSOB_QA_QUIET_WORKER_XF="1",
        TSOB_TEST_RENDER_SLOT_MIDPOINT="1", TSOB_TEST_PREWARM_SUPERVISOR_PID=str(os.getpid()))
    # The scheduler drops lane 1 when only one of two extra poses fits.
    # Held packets still replay commands and record ordinary joint history.
    if lane == 1:
        env["TSOB_TEST_SKIP_HELD_PALETTE"] = "1"
    else:
        env.pop("TSOB_TEST_SKIP_HELD_PALETTE", None)
    # The diagnostic digest synchronously maps a staging texture on the CPU.
    # The visible compositor consumes the shared texture directly.
    if env.get("TSOB_PLAYTEST_HIDE_WINDOW") == "1":
        env["TSOB_POSE_GPU_AUDIT"] = "1"
    else:
        env.pop("TSOB_POSE_GPU_AUDIT", None)
    command = [executable, "--game", game_root, "--headless", "--user-dir", user,
               "--automation-dir", control, "--graphics", "D3D", "--no-mods",
               "--allow-interpreter", "--title", "Twin Snakes geometry renderer"]
    with (directory / f"worker-{lane}.log").open("xb") as log:
        process = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW |
                                   subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    return process, control


class ReplayWorkers:
    """Manage the optional renderer processes without touching the game process."""

    def __init__(self, streams, directory, executable, seed, game_root, game_id, environment, cache=None):
        self.cache = cache
        self.streams = streams
        self.directory = directory
        self.executable = executable
        self.seed = seed
        self.game_root = game_root
        self.game_id = game_id
        self.environment = dict(environment, TSB_TEST_FIFO_STREAM_WRITE=str(streams.first.parent),
                                TSOB_POSE_COMMAND_BASE=streams.base)
        if streams.first.name != "late":
            raise ValueError("The initial replay stream must use the late directory")
        if len(streams.guard.lanes) == 1:
            self.environment["TSB_TEST_FIFO_SINGLE_POSE"] = "1"
        else:
            self.environment.pop("TSB_TEST_FIFO_SINGLE_POSE", None)
        self.processes = []
        self.controls = {}
        self.start_errors = {}
        self.closed = False

    def start(self):
        if self.closed or self.processes:
            raise RuntimeError("Replay workers cannot be started twice")
        lanes = self.streams.guard.lanes
        for lane in lanes:
            try:
                process, control = launch_worker(
                    self.directory, self.executable, self.seed, self.game_root, self.game_id,
                    self.environment, lane, lanes, self.cache)
            except OSError as error:
                # The launch failed before a process was returned. Do not wait
                # for its ready marker, or change the other lane's pose phase.
                self.start_errors[lane] = error
                self.streams.guard.exits[lane] = None
                self.processes.append(None)
            else:
                self.processes.append(process)
                self.controls[lane] = control
        self.poll()

    def poll(self, read_tick=None):
        if self.closed:
            raise RuntimeError("Replay workers are closed")
        self.streams.poll(self.processes, read_tick)

    def warmup_finished(self):
        return bool(self.processes) and self.streams.guard.warmup_finished(self.streams.first)

    def close(self):
        if self.closed:
            return
        # Send requests before waiting so workers can finish concurrently.
        for lane, control in self.controls.items():
            process = self.processes[lane - 1]
            if process.poll() is None:
                try:
                    request = control / "stop.tmp"
                    request.write_text("command=stop\n", encoding="ascii")
                    request.replace(control / "commands/stop.txt")
                except OSError:
                    if process.poll() is None:
                        process.terminate()
        for process in self.processes:
            if process is not None and process.poll() is None:
                try:
                    process.wait(timeout=9)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    process.wait(timeout=6)
        try:
            if self.cache is not None and self.processes and all(
                    process is not None and process.returncode == 0 for process in self.processes):
                self.cache.transfer(self.directory / "worker-1/user/Cache/Shaders", save=True)
            if self.environment.get("TSOB_PLAYTEST_HIDE_WINDOW") == "1" and self.streams.generation > 1:
                # Sample the active ring after the readers exit, before unmapping.
                # The final packet index is zero-based, unlike the consumed count.
                counters = self.streams.reservation.snapshot()
                for lane, process in enumerate(self.processes, 1):
                    if process is not None and process.returncode == 0:
                        path = self.directory / f"worker-{lane}.log"
                        with path.open("a", encoding="ascii") as log:
                            print(f"[pose supervisor] exited lane={lane} retired={counters[lane + 1]} "
                                  f"segment={self.streams.generation}", file=log)
        finally:
            self.streams.close()
            self.closed = True
