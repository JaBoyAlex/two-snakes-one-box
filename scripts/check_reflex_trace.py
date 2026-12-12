"""Check original-frame attribution in a private Vulkan Reflex trace."""

import argparse
from pathlib import Path
import re

HOST = re.compile(
    r"\[reflex host\] id=(\d+) xfb=(\d+) fence=(\d+) guest_tick=(\d+) poll=(\d+) poll_tick=(\d+) "
    r"poll_us=(\d+) copy_us=(\d+) queue_us=(\d+) submit=(\d+)/(\d+) result=(-?\d+) "
    r"present=(\d+)/(\d+) result=(-?\d+)"
)
DRIVER = re.compile(r"\[reflex driver\] id=(\d+) submit=(\d+)/(\d+) present=(\d+)/(\d+) gpu=(\d+)/(\d+)")


def validate(path, windowed, require_driver):
    host_ids = set()
    polls = {}
    driver_rows = []
    previous_id = previous_fence = presented = 0
    for number, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        if "Validation Error:" in raw or "Validation Warning:" in raw:
            raise ValueError(f"Vulkan validation message on line {number}")
        if raw.startswith("[reflex driver]"):
            row = DRIVER.fullmatch(raw)
            if not row:
                raise ValueError(f"Invalid driver timing on line {number}")
            driver_rows.append(tuple(map(int, row.groups())))
            continue
        if not raw.startswith("[reflex host]"):
            continue
        row = HOST.fullmatch(raw)
        if not row:
            raise ValueError(f"Invalid host timing on line {number}")
        (frame, xfb, fence, guest_tick, poll, poll_tick, poll_time, copy_time, queue_time,
         submit_begin, submit_end, submitted, present_begin, present_end, presented_result) = map(
             int, row.groups()
         )
        if not (frame > previous_id and fence > previous_fence and xfb > 0):
            raise ValueError(f"Frame or GPU submission ordering is invalid on line {number}")
        if submitted != 0 or not (0 < copy_time <= queue_time <= submit_begin <= submit_end):
            raise ValueError(f"GPU submission timing is invalid for frame {frame}")
        previous_id, previous_fence = frame, fence
        host_ids.add(frame)
        if poll:
            if not (0 <= poll_tick <= guest_tick and 0 < poll_time <= copy_time):
                raise ValueError(f"Candidate input follows its original XFB for frame {frame}")
            stamp = (poll_tick, poll_time)
            if polls.setdefault(poll, stamp) != stamp:
                raise ValueError(f"Input poll {poll} has inconsistent timestamps")
        elif poll_tick or poll_time:
            raise ValueError(f"Frame {frame} has an unnamed input poll")
        if present_begin:
            if not (submit_end <= present_begin <= present_end):
                raise ValueError(f"Vulkan present timing is invalid for frame {frame}")
            if presented_result in {0, 1000001003}:
                presented += 1
        elif present_end:
            raise ValueError(f"Vulkan present begins without a timestamp for frame {frame}")

    if len(host_ids) < 2 or not polls:
        raise ValueError("Expected multiple original submissions and at least one candidate input poll")
    if windowed and not presented:
        raise ValueError("Expected successful Vulkan present calls")
    if not windowed and (presented or driver_rows):
        raise ValueError("A headless trace should have no swapchain presents or driver timing reports")

    driver_ids = set()
    for frame, submit_begin, submit_end, present_begin, present_end, gpu_begin, gpu_end in driver_rows:
        if frame not in host_ids or frame in driver_ids:
            raise ValueError(f"Driver frame {frame} has no unique host match")
        if not (0 < submit_begin <= submit_end <= present_begin <= present_end):
            raise ValueError(f"Driver markers are out of order for frame {frame}")
        if gpu_begin and gpu_end and gpu_end < gpu_begin:
            raise ValueError(f"Driver GPU times are out of order for frame {frame}")
        driver_ids.add(frame)
    if require_driver and not driver_ids:
        raise ValueError("Expected driver latency timing reports")
    return len(host_ids), len(polls), presented, len(driver_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--windowed", action="store_true", help="expect successful Vulkan presents")
    parser.add_argument("--require-driver", action="store_true", help="require matched NVIDIA timing reports")
    args = parser.parse_args()
    try:
        submissions, polls, presents, driver = validate(args.log, args.windowed or args.require_driver,
                                                         args.require_driver)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{submissions} original submissions, {polls} candidate input polls, "
          f"{presents} successful Vulkan presents, {driver} matched driver reports")


if __name__ == "__main__":
    main()
