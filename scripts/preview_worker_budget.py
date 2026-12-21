"""Optional startup CPU policy for the two private replay workers."""

import math


class WorkerStartupBudget:
    """Use existing process CPU samples. The supervisor owns affinity and cleanup.

    The caller supplies monotonic microseconds and cumulative CPU seconds per
    worker. Only request a temporary limit after two busy samples. Never
    reapply it during normal play, on stale telemetry, or after a timeout.
    """

    def __init__(self):
        self.start = self.previous = None
        self.busy = self.quiet = 0
        self.limited = self.finished = False

    def observe(self, now_us, early, late):
        if self.finished:
            return False
        if not all(math.isfinite(v) and v >= 0 for v in (now_us, early, late)):
            return self.finish()
        if self.start is None:
            self.start = now_us
            self.previous = now_us, early, late
            return False

        then, a, b = self.previous
        elapsed = now_us - then
        if (elapsed <= 0 or elapsed > 250_000 or early < a or late < b or
                now_us - self.start >= (8_000_000 if self.limited else 1_000_000)):
            return self.finish()
        if elapsed < 100_000:
            return self.limited
        self.previous = now_us, early, late
        load = ((early - a) + (late - b)) * 1_000_000 / elapsed
        if self.limited:
            self.quiet = self.quiet + 1 if load < 2 else 0
            if self.quiet >= 2:
                return self.finish()
        else:
            self.busy = self.busy + 1 if load > 5 else 0
            self.limited = self.busy >= 2
        return self.limited

    def finish(self):
        self.finished = True
        self.limited = False
        return False
