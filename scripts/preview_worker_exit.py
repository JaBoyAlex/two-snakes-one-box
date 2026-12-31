"""Keep optional replay workers out of command rings after confirmed exit."""


class PreviewWorkerExit:
    def __init__(self, restart, mapping_base, kernel):
        self.restart = restart
        self.mapping_base = mapping_base
        self.kernel = kernel
        self.lanes = tuple(restart.lanes)
        self.exits = {}
        self.events = {}
        self.blocked = BlockedReader()

    def warmup_finished(self, directory):
        """Only wait for renderer slots that have not reported an exit."""
        return all(lane in self.exits or (directory / f"consumer-ready-{lane}").is_file()
                   for lane in self.lanes)

    def check_progress(self, processes, now_ms, read_tick, snapshot):
        # Only the private, disposable renderers are eligible. Never release a
        # reader slot until update() has observed the actual process exit.
        if self.lanes != (1, 2) or len(processes) != 2 or self.exits:
            return
        header = snapshot()
        replacement = self.restart.next_stream
        if replacement is not None and len(header) == 36 and header[0] > 0:
            paths = tuple(replacement / f"consumer-ready-{lane}" for lane in self.lanes)
            ready = tuple(path.is_file() for path in paths)
            if ready[0] == ready[1]:
                self.blocked.pending = None
                return
            lane = ready.index(False) + 1
            identity = self.restart.generation, lane, header[0], header[lane + 1]
            if (self.blocked.confirm_stall(now_ms, read_tick(), identity) and
                    all(p.poll() is None for p in processes) and snapshot() == header and
                    not paths[lane - 1].is_file()):
                processes[lane - 1].terminate()
                print(f"Stopping stalled replay worker {lane} during stream {self.restart.generation} "
                      "handoff.", flush=True)
            return
        # Reading the guest clock can require opening the status file. Most
        # frames can reject a full-ring stall from the mapped counters alone.
        if len(header) != 36 or abs(header[2] - header[3]) != 16:
            self.blocked.pending = None
            return
        lane = self.blocked.observe(now_ms, self.restart.generation, read_tick(), header)
        if lane and all(p.poll() is None for p in processes) and snapshot() == header:
            processes[lane - 1].terminate()
            print(f"Stopping stalled replay worker {lane} on stream {self.restart.generation}.",
                  flush=True)

    def _signal(self, generation, lane):
        key = generation, lane
        if key in self.events:
            return
        suffix = "late" if generation == 1 else f"restore-{generation}"
        name = f"{self.mapping_base}-{suffix}-detached-pose-{lane}"
        event = self.kernel.CreateEventW(None, True, False, name)
        if not event:
            raise OSError("Cannot create replay worker exit event")
        if not self.kernel.SetEvent(event):
            self.kernel.CloseHandle(event)
            raise OSError("Cannot signal replay worker exit")
        # Keep the signal alive even if the producer has yet to open it.
        self.events[key] = event

    def update(self, processes):
        if len(processes) != len(self.lanes):
            raise ValueError("Missing replay process handle")
        stream = self.restart
        for lane, process in zip(self.lanes, processes):
            if lane not in self.exits:
                code = process.poll()
                if code is None:
                    continue
                self.exits[lane] = code
                print(f"Replay worker {lane} exited with code {code} on stream {stream.generation}.",
                      flush=True)
            self._signal(stream.generation, lane)
            if stream.next_stream is not None:
                self._signal(stream.generation + 1, lane)
        # A failed worker will never write its next consumer-ready marker.
        # Publish only after its replacement stream has the exit signal.
        stream.lanes = tuple(lane for lane in self.lanes if lane not in self.exits)
        stream.update()
        for key in tuple(self.events):
            if key[0] < stream.generation - 1:
                self.kernel.CloseHandle(self.events.pop(key))

    def close(self):
        for event in self.events.values():
            self.kernel.CloseHandle(event)
        self.events.clear()


class BlockedReader:
    """Detect one wedged reader before the 16-slot writer times out at 8 s."""

    def __init__(self):
        self.pending = None

    def observe(self, now_ms, generation, guest_tick, header):
        """Read a snapshot of SharedStreams and its sixteen tag/length pairs."""
        if generation < 2 or len(header) != 36 or header[0] != 0 or guest_tick <= 0:
            self.pending = None
            return None
        # Tags are one-based. Require a complete ring of consecutive packets,
        # one established reader stuck exactly a ring behind, and its peer
        # caught up. Empty streams, initial warmup and joint stalls do not count.
        tags = header[4::2]
        latest = max(tags) - 1
        if latest < 17 or any(tag <= latest - 15 or (tag - 1) % 16 != slot
                              for slot, tag in enumerate(tags)):
            self.pending = None
            return None
        retired = tuple(header[2:4])
        if sorted(retired) != [latest - 16, latest]:
            self.pending = None
            return None
        lane = retired.index(latest - 16) + 1
        return lane if self.confirm_stall(now_ms, guest_tick, (generation, lane, latest)) else None

    def confirm_stall(self, now_ms, guest_tick, identity):
        previous, self.pending = self.pending, None
        if guest_tick <= 0:
            return False
        start, first_tick, last_tick = now_ms, guest_tick, guest_tick
        if previous:
            key, since, first, last_ms, last_tick = previous
            if key == identity and 0 < now_ms - last_ms <= 250 and guest_tick >= last_tick:
                start, first_tick = since, first
        self.pending = identity, start, first_tick, now_ms, guest_tick
        # No action while the whole game is paused or making little progress.
        if (now_ms - start >= 6000 and guest_tick - first_tick >= 5 * 486_000_000
                and guest_tick > last_tick):
            self.pending = None
            return True
        return False
