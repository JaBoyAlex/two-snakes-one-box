"""Replay worker selection and startup CPU budget for the private preview."""

import math


def preview_target(numerator, denominator):
    """Map a DXGI desktop refresh fraction to the two-worker preview budget.

    Select every Nth refresh above the nominal 180 Hz ceiling. Divide the
    original fraction before rounding to the clocks' shared millihertz unit.
    """
    if any(type(v) is not int or not 0 < v <= 0xFFFFFFFF for v in (numerator, denominator)):
        return 0
    nominal = (2 * numerator + denominator) // (2 * denominator)
    if nominal <= 60:
        return 0
    stride = (nominal + 179) // 180
    scale = denominator * stride
    return min(180_000, (numerator * 1000 + scale // 2) // scale)


def replay_lanes(millihertz):
    """Choose the workers before allocating their streams or starting processes.

    A 59.94 Hz source needs only a midpoint up to nominal 120 Hz.
    Above that, use both thirds. Outside the preview range keep originals.
    """
    if type(millihertz) is not int or not 60_000 < millihertz <= 180_000:
        return ()
    # A nominal 120 Hz mode can report e.g. 120.003 Hz. Keep the measured
    # rate for pacing without starting a second worker for rounding noise.
    return (1,) if millihertz < 120_500 else (1, 2)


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
