from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_reflex_trace import (
    HOST_BUTTON_CHANGE, HOST_BUTTON_COPY, HOST_SPACING, HOST_STICK_CHANGE, HOST_STICK_COPY,
    compare_windowed, main, validate,
)


def host_row(frame, present, result=0, *, guest_tick=None, poll_tick=None, generation=None):
    stamp = frame * 100
    guest_tick = stamp if guest_tick is None else guest_tick
    poll_tick = guest_tick if poll_tick is None else poll_tick
    begin, end = present
    playback = f" generation={generation}" if generation is not None else ""
    return (
        f"[reflex host] id={frame} xfb={frame} fence={frame} guest_tick={guest_tick} "
        f"poll={frame} poll_tick={poll_tick} poll_us={stamp} copy_us={stamp + 10} queue_us={stamp + 15} "
        f"submit={stamp + 20}/{stamp + 25} result=0 present={begin}/{end} result={result}{playback}"
    )


class ReflexTraceTests(unittest.TestCase):
    def compare(self, control_rows, trial_rows, require_driver=False, **options):
        with TemporaryDirectory() as directory:
            control = Path(directory) / "control.log"
            trial = Path(directory) / "trial.log"
            control.write_text("\n".join(control_rows), encoding="utf-8")
            trial.write_text("\n".join(trial_rows), encoding="utf-8")
            output = StringIO()
            with redirect_stdout(output):
                compare_windowed([control, trial], 100, 700, require_driver, **options)
            return output.getvalue()

    def assert_trace(self, rows, windowed, require_driver, reversed_intervals=None, *,
                     conflicting_snapshots=None):
        samples = defaultdict(list)
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.log"
            trace.write_text("\n".join(rows), encoding="utf-8")
            counts = validate(trace, windowed, require_driver, samples, reversed_intervals,
                              conflicting_snapshots=conflicting_snapshots)
            self.assertEqual(counts, validate(trace, windowed, require_driver))
        return counts, samples

    def test_windowed_timings_exclude_failed_presents_and_incomplete_intervals(self):
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)),
            host_row(2, (234, 260), -1000001004),
            host_row(3, (333, 338), 1000001003),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
            "input=101 simulation=100/109 driver=110/113 os_queue=113/119",
            "[reflex driver] id=2 submit=210/211 present=212/260 gpu=215/250 "
            "input=202 simulation=200/207 driver=210/215 os_queue=215/215",
            "[reflex driver] id=3 submit=310/313 present=315/319 gpu=0/0 "
            "input=0 simulation=300/0 driver=310/0 os_queue=0/318",
        ], windowed=True, require_driver=True)

        self.assertEqual(counts, (3, 3, 2, 2))
        self.assertEqual(samples["Host guest poll to XFB copy"], [10, 10, 10])
        self.assertEqual(samples["Host queue handoff to submit start"], [5, 5, 5])
        self.assertEqual(samples["Host present call"], [2, 5])
        self.assertEqual(samples["Host guest poll to present start"], [30, 33])
        self.assertEqual(samples["Host successful original present spacing"], [203])
        self.assertEqual(samples["Driver present markers"], [2, 4])
        self.assertEqual(samples["Driver input sample to render submit"], [9])
        self.assertEqual(samples["Driver simulation markers"], [9])
        self.assertEqual(samples["Driver submission processing"], [3])
        self.assertEqual(samples["OS render queue"], [6])
        self.assertEqual(samples["Driver GPU render"], [8])

    def test_driver_snapshots_keep_late_phase_data_for_each_successful_present(self):
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)), host_row(2, (230, 232)),
            host_row(3, (330, 332), -1000001004),
            host_row(4, (430, 432)), host_row(5, (530, 532)),
            "[reflex driver snapshot] id=2 submit=210/211 present=212/214 gpu=0/0",
            "[reflex driver snapshot] id=4 submit=410/411 present=0/0 gpu=0/0",
            "[reflex driver snapshot] id=5 submit=0/0 present=0/0 gpu=0/0",
            "[reflex driver snapshot] id=2 submit=0/0 present=0/0 gpu=219/227 "
            "input=0 simulation=0/0 driver=0/0 os_queue=214/219",
            "[reflex driver snapshot] id=3 submit=310/311 present=312/314 gpu=319/327",
            "[reflex driver snapshot] id=4 submit=0/0 present=412/416 gpu=418/427",
            "[reflex driver snapshot] id=2 submit=210/211 present=212/214 gpu=0/0",
        ], windowed=True, require_driver=True)

        self.assertEqual(counts, (5, 5, 4, 2))
        self.assertEqual(samples["Driver present markers"], [2, 4])
        self.assertEqual(samples["OS render queue"], [5])
        self.assertEqual(samples["Driver GPU render"], [8, 9])

    def test_driver_snapshots_exclude_only_intervals_with_conflicting_timestamps(self):
        conflicting = set()
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)), host_row(2, (230, 232)),
            host_row(3, (330, 332), -1000001004),
            "[reflex driver snapshot] id=1 submit=110/111 present=112/114 gpu=119/127",
            "[reflex driver snapshot] id=1 submit=110/111 present=112/114 gpu=120/128 "
            "input=101 simulation=0/0 driver=0/0 os_queue=113/119",
            "[reflex driver snapshot] id=1 submit=110/111 present=112/114 gpu=119/127",
            "[reflex driver snapshot] id=2 submit=210/211 present=212/214 gpu=219/227",
            "[reflex driver snapshot] id=2 submit=210/211 present=212/215 gpu=219/227",
            "[reflex driver snapshot] id=3 submit=310/311 present=312/314 gpu=319/327",
            "[reflex driver snapshot] id=3 submit=310/311 present=312/314 gpu=320/328",
        ], windowed=True, require_driver=True, conflicting_snapshots=conflicting)

        self.assertEqual(counts, (3, 3, 2, 1))
        self.assertEqual(conflicting, {1, 2})
        self.assertEqual(samples["Driver present markers"], [2])
        self.assertEqual(samples["Driver input sample to render submit"], [9])
        self.assertEqual(samples["OS render queue"], [6])
        self.assertNotIn("Driver GPU render", samples)

    def test_counts_reversed_driver_queue_interval_and_keeps_other_timings(self):
        reversed_intervals = Counter()
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)), host_row(2, (230, 232)),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
            "input=0 simulation=0/0 driver=110/113 os_queue=119/113",
        ], windowed=True, require_driver=True, reversed_intervals=reversed_intervals)

        self.assertEqual(counts, (2, 2, 2, 1))
        self.assertEqual(reversed_intervals, {"OS render queue": 1})
        self.assertNotIn("OS render queue", samples)
        self.assertEqual(samples["Driver submission processing"], [3])
        self.assertEqual(samples["Driver GPU render"], [8])

    def test_require_driver_rejects_reports_only_for_failed_presents(self):
        with self.assertRaisesRegex(ValueError, "reports for successful Vulkan presents"):
            self.assert_trace([
                host_row(1, (130, 132)),
                host_row(2, (234, 260), -1000001004),
                "[reflex driver] id=2 submit=210/211 present=212/260 gpu=215/250",
            ], windowed=True, require_driver=True)

    def test_rejects_reversed_host_present_starts_without_timing_report(self):
        with TemporaryDirectory() as directory:
            trace = Path(directory) / "trace.log"
            trace.write_text("\n".join([host_row(1, (230, 232)), host_row(2, (228, 230))]),
                             encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "present starts are out of order"):
                validate(trace, windowed=True, require_driver=False)

    def test_headless_timings_end_at_submission(self):
        counts, samples = self.assert_trace([host_row(1, (0, 0)), host_row(2, (0, 0))],
                                            windowed=False, require_driver=False)

        self.assertEqual(counts, (2, 2, 0, 0))
        self.assertEqual(samples["Host submit call"], [5, 5])
        self.assertNotIn("Host guest poll to present start", samples)
        self.assertNotIn("Driver GPU render", samples)

    def test_button_changes_count_once_after_the_first_successful_present(self):
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)),
            host_row(2, (230, 232), -1000001004),
            "[reflex input] id=2 poll=2 tick=200 sampled_us=202",
            host_row(3, (330, 332)),
            "[reflex input] id=3 poll=2 tick=200 sampled_us=202",
            host_row(4, (430, 432)),
            "[reflex input] id=4 poll=2 tick=200 sampled_us=202",
            host_row(5, (530, 532)),
            "[reflex input] id=5 poll=5 tick=500 sampled_us=502",
        ], windowed=True, require_driver=False)
        self.assertEqual(counts, (5, 5, 4, 0))
        self.assertEqual(samples[HOST_BUTTON_COPY], [108, 8])
        self.assertEqual(samples[HOST_BUTTON_CHANGE], [128, 28])

    def test_stick_changes_are_independent_of_buttons_and_count_once(self):
        counts, samples = self.assert_trace([
            host_row(1, (130, 132)),
            host_row(2, (230, 232), -1000001004),
            "[reflex stick] id=2 poll=2 tick=200 sampled_us=202 x=-1 y=0",
            host_row(3, (330, 332)),
            "[reflex stick] id=3 poll=2 tick=200 sampled_us=202 x=-1 y=0",
            "[reflex input] id=3 poll=2 tick=200 sampled_us=202",
            host_row(4, (430, 432)),
            "[reflex stick] id=4 poll=2 tick=200 sampled_us=202 x=-1 y=0",
            host_row(5, (530, 532)),
            "[reflex stick] id=5 poll=5 tick=500 sampled_us=502 x=0 y=0",
        ], windowed=True, require_driver=False)
        self.assertEqual(counts, (5, 5, 4, 0))
        self.assertEqual(samples[HOST_STICK_COPY], [108, 8])
        self.assertEqual(samples[HOST_STICK_CHANGE], [128, 28])
        self.assertEqual(samples[HOST_BUTTON_CHANGE], [128])

    def test_compare_requires_matching_stick_direction_and_poll_tick(self):
        control = [host_row(1, (130, 132)), host_row(2, (230, 232)),
                   "[reflex stick] id=2 poll=2 tick=200 sampled_us=202 x=-1 y=0"]
        trial = [host_row(1, (130, 132)), host_row(2, (234, 237)),
                 "[reflex stick] id=2 poll=2 tick=200 sampled_us=202 x=-1 y=0"]
        self.assertIn(f"{HOST_STICK_CHANGE} (1 of 2 matched ticks", self.compare(control, trial))
        trial[-1] = "[reflex stick] id=2 poll=2 tick=200 sampled_us=202 x=1 y=0"
        self.assertIn(f"{HOST_STICK_CHANGE} (0 of 2 matched ticks", self.compare(control, trial))
        trial[1] = host_row(2, (234, 237), poll_tick=195)
        trial[-1] = "[reflex stick] id=2 poll=2 tick=195 sampled_us=202 x=-1 y=0"
        self.assertIn(f"{HOST_STICK_CHANGE} (0 of 2 matched ticks", self.compare(control, trial))

    def test_rejects_inconsistent_stick_direction_for_the_same_poll(self):
        with self.assertRaisesRegex(ValueError, "Input change poll 1 has inconsistent data"):
            self.assert_trace([
                host_row(1, (130, 132)),
                "[reflex stick] id=1 poll=1 tick=100 sampled_us=102 x=-1 y=0",
                host_row(2, (230, 232)),
                "[reflex stick] id=2 poll=1 tick=100 sampled_us=102 x=1 y=0",
            ], windowed=True, require_driver=False)

    def test_compare_requires_matching_button_change_ticks(self):
        control = [host_row(1, (130, 132)), host_row(2, (230, 232)),
                   "[reflex input] id=2 poll=2 tick=200 sampled_us=202"]
        trial = [host_row(1, (130, 132)), host_row(2, (234, 237)),
                 "[reflex input] id=2 poll=2 tick=200 sampled_us=202"]
        self.assertIn(f"{HOST_BUTTON_CHANGE} (1 of 2 matched ticks", self.compare(control, trial))
        trial[1] = host_row(2, (234, 237), poll_tick=195)
        trial[-1] = "[reflex input] id=2 poll=2 tick=195 sampled_us=202"
        self.assertIn(f"{HOST_BUTTON_CHANGE} (0 of 2 matched ticks", self.compare(control, trial))

    def test_compare_requires_matching_button_transitions_when_recorded(self):
        presents = [host_row(1, (130, 132)), host_row(2, (230, 232))]
        row = "[reflex input] id=2 poll=2 tick=200 sampled_us=202"
        control = [*presents, f"{row} before=0 after=256"]
        for transition in ("before=0 after=512", "before=256 after=0", "before=512 after=256", ""):
            with self.subTest(transition=transition):
                trial = [*presents, f"{row} {transition}".rstrip()]
                self.assertIn(f"{HOST_BUTTON_CHANGE} (0 of 2 matched ticks", self.compare(control, trial))
        self.assertIn(f"{HOST_BUTTON_CHANGE} (1 of 2 matched ticks", self.compare(control, control))

    def test_rejects_invalid_button_transitions(self):
        presents = [host_row(1, (130, 132)), host_row(2, (230, 232))]
        row = "[reflex input] id=2 poll=2 tick=200 sampled_us=202"
        for transition in ("before=256 after=256", "before=0 after=65536"):
            with self.subTest(transition=transition):
                with self.assertRaisesRegex(ValueError, "Invalid button transition"):
                    self.assert_trace([*presents, f"{row} {transition}"], windowed=True, require_driver=False)

    def test_mode_comparison_reports_the_driver_accepted_modes(self):
        presents = [host_row(1, (130, 132)), host_row(2, (230, 232))]
        off = ["[reflex probe] set Off result=0", *presents]
        boost = ["[reflex probe] set On + Boost result=0", *presents]
        output = self.compare(off, boost, expected_modes=["Off", "On + Boost"])
        self.assertIn("Reflex Off confirmed", output)
        self.assertIn("Reflex On + Boost confirmed", output)
        with self.assertRaisesRegex(ValueError, r"expected Reflex On.*confirmed On \+ Boost"):
            self.compare(off, boost, expected_modes=["Off", "On"])

    def test_driver_phase_minimum_counts_only_paired_complete_intervals(self):
        presents = [host_row(1, (130, 132)), host_row(2, (230, 232))]
        driver = [
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
            "input=100 simulation=100/109 driver=110/113 os_queue=113/119",
            "[reflex driver] id=2 submit=210/211 present=212/214 gpu=219/227 "
            "input=200 simulation=200/209 driver=210/213 os_queue=213/219",
        ]
        complete = presents + driver
        self.assertIn("OS render queue (2 of 2 matched ticks",
                      self.compare(complete, complete, min_driver_phase_samples=2))
        for left, right in (("113/119", "0/0"), ("213/219", "0/0")):
            with self.subTest(left=left, right=right):
                trial = presents + [row.replace(left, right) for row in driver]
                with self.assertRaisesRegex(ValueError, r"per driver phase.*OS render queue: 1"):
                    self.compare(complete, trial, require_driver=True, min_driver_phase_samples=2)
        first_only = presents + [driver[0], driver[1].replace("213/219", "0/0")]
        second_only = presents + [driver[0].replace("113/119", "0/0"), driver[1]]
        with self.assertRaisesRegex(ValueError, r"per driver phase.*OS render queue: 0"):
            self.compare(first_only, second_only, min_driver_phase_samples=1)

    def test_driver_phase_minimum_checks_one_trace_without_enabling_timing_output(self):
        rows = [host_row(1, (130, 132)), host_row(2, (230, 232)),
                "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127 "
                "input=100 simulation=100/109 driver=110/113 os_queue=113/119"]
        with TemporaryDirectory() as directory:
            log = Path(directory) / "replay.log"
            log.write_text("\n".join(rows), encoding="utf-8")
            with (patch.object(sys, "argv", ["check_reflex_trace", str(log), "--min-driver-phase-samples", "1"]),
                  redirect_stdout(StringIO()) as output):
                main()
            self.assertIn("1 matched driver reports", output.getvalue())
            self.assertNotIn("OS render queue", output.getvalue())
            with (patch.object(sys, "argv", ["check_reflex_trace", str(log), "--min-driver-phase-samples", "2"]),
                  redirect_stderr(StringIO()) as output, self.assertRaises(SystemExit) as failure):
                main()
            self.assertEqual(failure.exception.code, 1)
            self.assertIn("OS render queue: 1", output.getvalue())

    def test_mode_comparison_rejects_a_recreated_swapchain(self):
        first = host_row(1, (130, 132))
        second = host_row(2, (230, 232))
        off = ["[reflex probe] set Off result=0", first, second]
        recreated = ["[reflex probe] set Off result=0", first,
                     "[reflex swapchain] presents=1 queries=1 reports=0",
                     "[reflex probe] set Off result=0", second]
        with self.assertRaisesRegex(ValueError, "measured interval crosses a swapchain change"):
            self.compare(off, recreated, expected_modes=["Off", "Off"])
        output = self.compare(off, recreated)
        self.assertIn("Reflex mode unconfirmed", output)
        self.assertIn(f"{HOST_SPACING} (0 of 2 matched ticks", output)

    def test_spacing_starts_again_after_a_swapchain_change_without_driver_markers(self):
        _, samples = self.assert_trace([
            host_row(1, (130, 132)),
            host_row(2, (230, 232)),
            "[display] Vulkan client=1152x324 surface=1152x324 min=1x1 max=16384x16384 swapchain=1152x324 dpi=96",
            host_row(3, (830, 835), -1000001004),
            host_row(4, (900, 906)),
            host_row(5, (1001, 1006)),
        ], windowed=True, require_driver=False)
        self.assertEqual(samples[HOST_SPACING], [100, 101])

    def test_comparison_rejects_a_forward_save_state_load_between_shared_ticks(self):
        control = [host_row(1, (130, 132), guest_tick=100),
                   host_row(2, (230, 232), guest_tick=500)]
        trial = [host_row(1, (130, 132), guest_tick=100, generation=0),
                 host_row(2, (230, 232), guest_tick=200, generation=1),
                 host_row(3, (330, 332), guest_tick=500, generation=1)]
        with self.assertRaisesRegex(ValueError, "crosses a save-state load"):
            self.compare(control, trial)
        _, samples = self.assert_trace(trial, windowed=True, require_driver=False)
        self.assertEqual(samples["Host successful original present spacing"], [100])

    def test_shared_interior_tick_must_come_from_the_same_playback_as_both_endpoints(self):
        def rows(ticks):
            return [host_row(i, (100 * i + 30, 100 * i + 32), guest_tick=tick)
                    for i, tick in enumerate(ticks, 1)]

        for ticks in ([200, 100, 300], [100, 300, 200]):
            with self.subTest(ticks=ticks):
                with self.assertRaisesRegex(ValueError, "guest clock reset"):
                    self.compare(rows([100, 200, 300]), rows(ticks))
                # A tick absent from the other run is outside the comparison.
                self.assertIn("2 matched successful present ticks", self.compare(rows([100, 300]), rows(ticks)))

    def test_comparison_rejects_a_clock_reset_from_a_legacy_trace(self):
        control = [host_row(1, (130, 132), guest_tick=100),
                   host_row(2, (230, 232), guest_tick=500)]
        trial = [host_row(1, (130, 132), guest_tick=100),
                 host_row(2, (230, 232), guest_tick=800),
                 host_row(3, (330, 332), guest_tick=500)]
        with self.assertRaisesRegex(ValueError, "guest clock reset"):
            self.compare(control, trial)

    def test_comparison_matches_present_and_interval_anchors(self):
        output = self.compare([
            host_row(1, (130, 132)),
            host_row(2, (230, 232), poll_tick=195),
            host_row(3, (330, 332), -1000001004),
            host_row(4, (430, 432)),
            host_row(5, (530, 532)),
            host_row(6, (630, 632), guest_tick=500),
            host_row(7, (730, 732), guest_tick=600),
            host_row(8, (830, 832), guest_tick=700),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127",
            "[reflex driver] id=3 submit=310/311 present=312/314 gpu=319/327",
        ], [
            host_row(1, (134, 137)),
            host_row(2, (234, 237), guest_tick=150),
            host_row(3, (334, 337), guest_tick=200, poll_tick=190),
            host_row(4, (434, 437), guest_tick=300),
            host_row(5, (534, 537), guest_tick=400),
            host_row(6, (634, 637), guest_tick=500),
            host_row(7, (734, 737), guest_tick=600),
            host_row(8, (839, 842), guest_tick=700),
            "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/129",
            "[reflex driver] id=4 submit=410/411 present=412/414 gpu=419/429",
        ], require_driver=True)
        self.assertIn("5 matched successful present ticks", output)
        self.assertIn("Host guest poll to present start (4 of 5 matched ticks", output)
        self.assertIn("Host successful original present spacing (1 of 5 matched ticks", output)
        self.assertIn("Driver GPU render (1 of 5 matched ticks", output)
        self.assertIn("Run 2 median 10  p95 10  max 10  paired median delta vs run 1 +2", output)

    def test_driver_required_comparison_rejects_disjoint_reports(self):
        first, second = host_row(1, (130, 132)), host_row(2, (230, 232))
        with self.assertRaisesRegex(ValueError, "no driver timing reports on matched guest ticks"):
            self.compare(
                [first, second, "[reflex driver] id=1 submit=110/111 present=112/114 gpu=119/127"],
                [first, second, "[reflex driver] id=2 submit=210/211 present=212/214 gpu=219/227"],
                require_driver=True,
            )
