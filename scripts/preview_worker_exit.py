"""Keep optional replay workers out of command rings after confirmed exit."""


class PreviewWorkerExit:
    def __init__(self, restart, mapping_base, kernel):
        self.restart = restart
        self.mapping_base = mapping_base
        self.kernel = kernel
        self.lanes = tuple(restart.lanes)
        self.exits = {}
        self.events = {}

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
