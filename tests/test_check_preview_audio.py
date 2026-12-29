from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_preview_audio import check, envelope_offsets, mixer_window, report, window_audio


class PreviewAudioTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(qpc_100ns=100_000 + n * 100_000, frames=480, flags=0, peak=12)
                     for n in range(5)]
        self.session = ["lane=0 seq=5 host_us=11000 guest_ticks=0",
                        "[gx capture retired] game speed pressure at original=5",
                        "lane=0 seq=6 host_us=31000 guest_ticks=9720000",
                        "lane=0 seq=7 host_us=51000 guest_ticks=19440000"]
        self.workers = [["lane=1 seq=6 host_us=32000"], ["lane=2 seq=7 host_us=53000"]]

    def test_mixer_reports_only_selected_queue_corrections(self):
        rows = [["count", "8", "capacity", "8"], ["us", "queue", "limit", "depth"]]
        for t, dma, stream in [(10, 1, 1), (20, 1, 0), (30, 21, 30), (40, 1, 31)]:
            rows.extend([[t, "dma", 20, dma], [t, "stream", 30, stream]])
        details = mixer_window(rows, 20, 40, source_us=[5, 20, 28, 40])
        self.assertEqual(details["dma"]["corrections"], [
            dict(source=1, after_source_us=0, depth=1, limit=20, kind="empty"),
            dict(source=2, after_source_us=2, depth=21, limit=20, kind="over_limit")])
        self.assertEqual(details["stream"]["corrections"], [
            dict(source=1, after_source_us=0, depth=0, limit=30, kind="no_history")])
        for clock in ([], [21], [10, 10], [20, 15]):
            with self.assertRaises(ValueError):
                mixer_window(rows, 20, 40, source_us=clock)
        result = mixer_window(iter(rows), 20, 40)
        self.assertEqual(result["dma"], dict(samples=2, empty=1, no_history=0, over_limit=1, limits=[20]))
        self.assertEqual(result["stream"], dict(samples=2, empty=0, no_history=1, over_limit=0, limits=[30]))
        for invalid in (rows[:-1], rows + [rows[-1]], rows[1:],
                        [["count", "8", "capacity", "7"], *rows[1:]]):
            with self.assertRaises(ValueError):
                mixer_window(invalid, 20, 40)
        for invalid in ([9, "dma", 20, 10], [20, "unknown", 20, 10],
                        [20, "dma", 3, 1], [20, "dma", 20, 256]):
            with self.assertRaises(ValueError):
                mixer_window([*rows[:4], invalid, *rows[5:]], 20, 40)
        for start, end in ((1, 40), (20, 41), (21, 25), (30, 30)):
            with self.assertRaises(ValueError):
                mixer_window(rows, start, end)

    def test_envelope_delay_is_relative_to_matched_submissions(self):
        def track(start, delay):
            return [dict(qpc_100ns=start * 10 + i * 100000, frames=480, flags=0,
                         rms=(i - delay) ** 3 % 317, peak=400) for i in range(304)]

        anchors = [(10000, 50000, 0), (3030000, 3070000, 1467720000)]
        late, early = track(10000, 4), track(50000, 0)
        self.assertEqual(envelope_offsets(late, early, anchors),
                         [dict(tick=0, correlation=1.0, offset_ms=40.0)])
        self.assertEqual(envelope_offsets(track(10000, -3), early, anchors)[0]["offset_ms"], -30)
        for delay in (25, -25):
            self.assertIsNone(envelope_offsets(track(10000, delay), early, anchors)[0]["offset_ms"])
        # A stalled control picture does not change the measured sound delay.
        # Exclude the next pair once either clock reaches three seconds.
        points = [anchors[0], (110_000, 150_000, 1), (210_000, 480_000, 2),
                  (310_000, 490_000, 3), (2_700_000, 3_050_000, 4), anchors[-1]]
        sample = envelope_offsets(late, early, points)[0]
        self.assertEqual(sample["offset_ms"], 40)
        self.assertEqual(sample["submission_timing"], dict(
            peak_drift_ms=-230, tick=2, preview_max_gap_ms=100, control_max_gap_ms=330))
        swapped = [(b, a, t) for a, b, t in points]
        reverse = envelope_offsets(early, late, swapped)[0]
        self.assertEqual(reverse["submission_timing"]["peak_drift_ms"], 230)
        self.assertEqual(reverse["offset_ms"], -40)
        for point in ((110_000, 480_000, 2), (210_000, 150_000, 2), (210_000, 480_000, 0)):
            with self.assertRaisesRegex(ValueError, "out of order"):
                envelope_offsets(late, early, [*points[:2], point, anchors[-1]])

        periodic = [dict(row, rms=i % 10) for i, row in enumerate(late)]
        periodic_control = [dict(row, rms=i % 10) for i, row in enumerate(early)]
        self.assertIsNone(envelope_offsets(periodic, periodic_control, anchors)[0]["offset_ms"])
        for row in late:
            row["rms"] = 1
        self.assertIsNone(envelope_offsets(late, early, anchors)[0]["offset_ms"])
        for rows in (early[:150] + early[151:], early[:280], early[::-1]):
            with self.assertRaises(ValueError):
                envelope_offsets(late, rows, anchors)
        for key, value in (("rms", "nan"), ("rms", -1), ("flags", 1), ("frames", 479)):
            bad = list(early)
            bad[15] = dict(bad[15], **{key: value})
            with self.assertRaises(ValueError):
                envelope_offsets(late, bad, anchors)

    def test_quiet_intervals_keep_silent_packets_and_clip_edges_to_submissions(self):
        def track(start):
            return [dict(qpc_100ns=(start + i * 10_000) * 10, frames=480, flags=0,
                         rms=i ** 3 % 317, peak=400) for i in range(310)]

        preview, control = track(10_000), track(50_000)
        for i in range(11):
            preview[i].update(peak=1, rms=0)
        for i in range(50, 60):
            preview[i].update(flags=2)
            control[i].update(peak=0, rms=0)
        for i in range(294, 310):
            preview[i].update(peak=1, rms=0)
        for i in range(90, 99):
            control[i].update(peak=1, rms=0)
        anchors = [(15_000, 55_000, 0), (500_000, 540_000, 235_710_000),
                   (3_055_000, 3_095_000, 1_477_440_000)]
        quiet = {}
        envelope_offsets(preview, control, anchors, quiet=quiet)
        shared = dict(tick=235_710_000, after_submission_ms=10, duration_ms=100)
        self.assertEqual(quiet["preview"], [
            dict(tick=0, after_submission_ms=0, duration_ms=105), shared,
            dict(tick=235_710_000, after_submission_ms=2450, duration_ms=105)])
        self.assertEqual(quiet["control"], [shared])

    def sound_clock(self):
        events = ("start", "started", "stop", "stopped", "start", "started",
                  "stop", "stopped", "destroyed")
        times = (100, 200, 300, 400, 500, 600, 62000, 62500, 63000)
        return [f"[sound clock] {event} us={stamp}" for event, stamp in zip(events, times)]

    def test_playback_checks_every_packet_between_stream_events(self):
        clock = self.sound_clock()
        clock[5] = "[sound clock] started us=11000"
        rows = [dict(self.rows[0], qpc_100ns=10000, frames=240, peak=1),
                *self.rows, dict(self.rows[-1], qpc_100ns=600000)]
        result = window_audio(rows, 31000, 51000, sound_clock=clock)
        self.assertIn("full_recording_error", result)
        self.assertEqual(result["playback"], {"packets": 6, "max_packet_error_us": 0})
        rows.pop(2)
        result = window_audio(rows, 31000, 51000, sound_clock=clock)
        self.assertIn("timing error", result["playback_error"])
        self.assertIn("timing error", result["signal_span_error"])
        rows[1]["peak"] = 1
        result = window_audio(rows, 31000, 51000, sound_clock=clock)
        self.assertIn("playback_error", result)
        self.assertEqual(result["signal_span"], {"packets": 4, "max_packet_error_us": 0})

    def test_shutdown_overlap_does_not_clear_recording_failure(self):
        rows = self.rows + [dict(self.rows[-1], qpc_100ns=660000, peak=1)]
        result = window_audio(rows, 11000, 51000, final_original_us=51000,
                              sound_clock=self.sound_clock())
        self.assertIn("timing error", result["full_recording_error"])
        self.assertTrue(result["continuous_through_last_signal"])
        self.assertEqual(result["shutdown"], {
            "stop_call_us": 500, "last_signal_to_stop_ms": 2,
            "first_fault_relative_to_stop_ms": [-2, 4], "first_fault_overlaps_stop": True,
            "fault_counts": dict(before_start=0, playback=0, during_stop=1, after_stop=0),
            "last_fault_relative_to_stop_ms": [-2, 4],
            "stop_faults": [dict(expected_ms=-2, actual_ms=4, previous_peak=12, next_peak=1)]})
        rows.append(dict(self.rows[-1], qpc_100ns=760000))
        resumed = window_audio(rows, 11000, 51000, final_original_us=51000,
                               sound_clock=self.sound_clock())
        self.assertFalse(resumed["continuous_through_last_signal"])
        self.assertEqual(resumed["shutdown"]["last_signal_to_stop_ms"], -24)

    def test_early_fault_does_not_hide_playback_and_stop_gaps(self):
        clock = self.sound_clock()
        clock[5] = "[sound clock] started us=11000"
        quiet = dict(self.rows[0], qpc_100ns=10000, frames=240, peak=1)
        rows = [quiet, *self.rows[:4], dict(self.rows[4], qpc_100ns=510000, frames=240),
                dict(quiet, qpc_100ns=660000), dict(quiet, qpc_100ns=800000)]
        # The first three gameplay packets cover the selected measurement.
        rows[4] = dict(rows[4], qpc_100ns=430000, frames=384)
        rows[5].update(peak=1, device_frames=2400)
        rows[6].update(device_frames=2400)
        result = window_audio(rows, 11000, 31000, sound_clock=clock)
        self.assertIn("full_recording_error", result)
        self.assertIn("playback_error", result)
        self.assertIn("signal_span_error", result)
        report = result["shutdown"]
        self.assertEqual(report["fault_counts"], dict(before_start=1, playback=1,
                                                      during_stop=1, after_stop=1))
        self.assertEqual(report["first_fault_relative_to_stop_ms"], [-56, -52])
        self.assertEqual(report["last_fault_relative_to_stop_ms"], [9, 18])
        self.assertEqual(report["stop_faults"], [
            dict(expected_ms=-6, actual_ms=4, previous_peak=1, next_peak=1,
                 device_frame_repeated=True)])

    def test_lead_in_fault_does_not_hide_a_later_audio_dropout(self):
        quiet = dict(self.rows[0], qpc_100ns=10000, frames=240, peak=1)
        rows = [quiet, *self.rows, dict(self.rows[-1], qpc_100ns=600000)]

        def check_tail():
            result = window_audio(rows, 11000, 31000, final_original_us=51000)
            self.assertIn("full_recording_error", result)
            self.assertFalse(result["continuous_through_final_original"])
            return result["from_selected_start"]

        self.assertEqual(check_tail(), dict(continuous_through_final_original=True,
                                            packets=5, max_packet_error_us=0,
                                            last_signal_end_relative_to_final_original_ms=19,
                                            continuous_through_last_signal=True))
        rows[-1]["qpc_100ns"] += 30000
        self.assertFalse(check_tail()["continuous_through_last_signal"])
        rows.pop(4)
        broken = check_tail()
        self.assertFalse(broken["continuous_through_final_original"])
        self.assertIn("timing error", broken["error"])
        self.assertNotIn("continuous_through_last_signal", broken)

    def test_shutdown_clean_and_separate_gap(self):
        rows = self.rows + [dict(self.rows[-1], qpc_100ns=600000, flags=2)]
        clean = window_audio(rows, 11000, 51000, sound_clock=self.sound_clock())
        self.assertNotIn("first_fault_overlaps_stop", clean["shutdown"])
        rows.append(dict(rows[-1], qpc_100ns=760000))
        separate = window_audio(rows, 11000, 51000, sound_clock=self.sound_clock())
        self.assertFalse(separate["shutdown"]["first_fault_overlaps_stop"])

    def test_shutdown_requires_complete_ordered_events_and_coverage(self):
        clock = self.sound_clock()
        rows = self.rows + [dict(self.rows[-1], qpc_100ns=600000, flags=2)]
        for bad in ([], clock[:-1], clock[1:], clock + clock, ["[sound clock] stop"],
                    clock[:-1] + ["[sound clock] destroyed us=60100"],
                    ["[sound clock] fallback us=1"] + clock,
                    clock[:5] + ["[sound clock] started us=12000"] + clock[6:]):
            with self.assertRaises(ValueError):
                window_audio(rows, 11000, 51000, sound_clock=bad)
        incomplete = window_audio(self.rows, 11000, 51000, sound_clock=clock)
        self.assertIn("coverage through shutdown", incomplete["shutdown_error"])
        self.assertIn("missing loopback at playback start", incomplete["playback_error"])

    def test_capture_cutoff_is_distinct_from_a_gap_spanning_stop(self):
        clock = self.sound_clock()
        clock[5] = "[sound clock] started us=11000"
        short = window_audio(self.rows, 11000, 51000, sound_clock=clock)
        self.assertEqual(short["playback_error"], "loopback capture ends 2.000 ms before playback stop")
        self.assertIn("coverage through shutdown", short["shutdown_error"])

        after_stop = dict(self.rows[-1], qpc_100ns=660000, peak=1)
        resumed = window_audio(self.rows + [after_stop], 11000, 51000, sound_clock=clock)
        self.assertEqual(resumed["playback_error"], "gap of 2.000 ms before playback stop")
        self.assertEqual(resumed["shutdown"]["fault_counts"]["during_stop"], 1)

    def test_shutdown_fault_preserves_successful_playback_check(self):
        clock = self.sound_clock()
        clock[5] = "[sound clock] started us=11000"
        rows = self.rows + [dict(self.rows[-1], qpc_100ns=600000, flags=2),
                            dict(self.rows[-1], qpc_100ns=700000, flags=1)]
        result = window_audio(rows, 11000, 51000, sound_clock=clock)
        self.assertEqual(result["playback"], dict(packets=6, max_packet_error_us=0))
        self.assertIn("invalid audio packet", result["shutdown_error"])
        self.assertIn("discontinuity", result["full_recording_error"])

    def test_incomplete_tail_preserves_playback_failure(self):
        clock = self.sound_clock()
        clock[5] = "[sound clock] started us=11000"
        tail = dict(self.rows[-1], qpc_100ns=700000, flags="")
        result = window_audio(self.rows + [tail], 11000, 51000, sound_clock=clock)
        self.assertIn("before playback stop", result["playback_error"])
        self.assertIn("flags", result["signal_span_error"])
        self.assertIn("flags", result["shutdown_error"])
        self.assertIn("flags", result["full_recording_error"])

    def test_truncated_shutdown_packet_preserves_prefix_and_first_error(self):
        for field in ("frames", "flags", "peak"):
            for value in (None, "", "partial"):
                tail = dict(self.rows[-1], qpc_100ns=600_000)
                tail[field] = value
                result = window_audio(self.rows + [tail], 11_000, 31_000, final_original_us=51_000)
                self.assertIn(field, result["full_recording_error"])
                self.assertTrue(result["continuous_through_final_original"])
                self.assertNotIn("last_signal_end_relative_to_final_original_ms", result)
                self.assertNotIn("continuous_through_last_signal", result)
                tail["qpc_100ns"] = 900_000
                gap = dict(self.rows[-1], qpc_100ns=750_000)
                result = window_audio(self.rows + [gap, tail], 11_000, 31_000,
                                      final_original_us=51_000)
                self.assertIn("timing error", result["full_recording_error"])
                self.assertNotIn("last_signal_end_relative_to_final_original_ms", result)
                self.assertNotIn("continuous_through_last_signal", result)

    def test_last_signal_may_outlast_final_original(self):
        tail = [dict(self.rows[-1], qpc_100ns=600_000),
                dict(self.rows[-1], qpc_100ns=700_000, peak=1),
                dict(self.rows[-1], qpc_100ns=880_000, flags=2)]
        quiet = window_audio(self.rows + tail, 11_000, 31_000, final_original_us=51_000)
        self.assertTrue(quiet["continuous_through_final_original"])
        self.assertTrue(quiet["continuous_through_last_signal"])
        self.assertEqual(quiet["last_signal_end_relative_to_final_original_ms"], 19)
        self.assertIn("timing error", quiet["full_recording_error"])

        # Even if the packet at the gap is silent, later signal rules out a
        # failure confined to the quiet tail.
        tail.append(dict(self.rows[-1], qpc_100ns=980_000))
        resumed = window_audio(self.rows + tail, 11_000, 31_000, final_original_us=51_000)
        self.assertTrue(resumed["continuous_through_final_original"])
        self.assertFalse(resumed["continuous_through_last_signal"])
        self.assertEqual(resumed["full_recording_error"], quiet["full_recording_error"])

    def test_only_signal_packet_precedes_final_original(self):
        rows = [self.rows[0]] + [dict(row, peak=1) for row in self.rows[1:]]
        rows.append(dict(rows[-1], qpc_100ns=700_000))
        result = window_audio(rows, 11_000, 31_000, final_original_us=51_000)
        self.assertTrue(result["continuous_through_last_signal"])
        self.assertEqual(result["last_signal_end_relative_to_final_original_ms"], -31)
        self.assertIn("timing error", result["full_recording_error"])

    def test_invalid_selected_packet_fails_validation(self):
        for field in ("qpc_100ns", "frames", "flags", "peak"):
            with self.assertRaisesRegex(ValueError, field):
                window_audio([dict(self.rows[0], **{field: None}), *self.rows[1:]], 11_000, 31_000)

    def test_waits_for_both_lanes_and_counts_silent_packets(self):
        self.rows[2]["flags"] = 2
        result = check(self.session, self.workers, self.rows)
        self.assertEqual(result["speed_percent"], 100)
        self.assertEqual(result["recoveries"], [{"original": 5, "both_workers_ms": 42}])

    def test_rejects_incomplete_coverage_and_timing_errors(self):
        for rows in (self.rows[:-1], self.rows[1:], self.rows[:2] + self.rows[3:],
                     self.rows[::-1], [dict(r, peak=1) for r in self.rows]):
            with self.assertRaises(ValueError):
                check(self.session, self.workers, rows)
        for flag in (1, 4):
            self.rows[2]["flags"] = flag
            with self.assertRaises(ValueError):
                check(self.session, self.workers, self.rows)

    def test_later_restart_cannot_hide_missing_worker(self):
        self.session.append("[gx capture retired] game speed pressure at original=6")
        with self.assertRaisesRegex(ValueError, "worker failed"):
            check(self.session, self.workers, self.rows)

    def test_settled_finish_requires_coverage_and_two_live_lanes(self):
        rows = [dict(qpc_100ns=i * 100_000, frames=480, flags=0, peak=12)
                for i in range(1, 224)]
        game = ["[gx capture retired] game speed pressure at original=1"]
        game += [f"lane=0 seq={i} host_us={i * 20_000} guest_ticks={i * 9_720_000}"
                 for i in range(1, 112)]
        workers = [[f"lane={lane} seq={i} host_us={i * 20_000 + 3000}"
                    for i in range(2, 111, 2)] for lane in (1, 2)]
        result = check(game, workers, rows, require_settled=True)
        self.assertEqual(result["tail_speed_percent"], 100)
        self.assertEqual(result["tail_worker_frames"], [50, 50])
        with self.assertRaisesRegex(ValueError, "supplemental"):
            check(game, [workers[0], workers[1][:-10]], rows, require_settled=True)
        with self.assertRaisesRegex(ValueError, "loopback ended"):
            check(game, workers, rows[:-4], require_settled=True)
        with self.assertRaisesRegex(ValueError, "active hold"):
            check(game + ["[guest speed guard] original=109 hold=1"], workers, rows,
                  require_settled=True)
        with self.assertRaisesRegex(ValueError, "not enough originals"):
            check(game + ["[guest speed guard] original=105 hold=0"], workers, rows,
                  require_settled=True)
        slow = [f"lane=0 seq={i} host_us={i * 20_000} guest_ticks={i * 8_748_000}"
                for i in range(1, 112)]
        with self.assertRaisesRegex(ValueError, "game speed"):
            check(game[:1] + slow, workers, rows, require_settled=True)

    def test_late_audio_gap_is_reported_and_still_fails(self):
        self.rows.append(dict(qpc_100ns=700_000, frames=480, flags=0, peak=1))
        with self.assertRaisesRegex(ValueError, r"10\.000 ms.*\+9\.000 ms relative"):
            check(self.session, self.workers, self.rows)

        result = report(self.session, self.workers, self.rows)
        self.assertIn("full_recording_error", result)
        self.assertEqual(result["through_last_original"]["packets"], 5)
        self.rows[2]["flags"] = 1
        with self.assertRaisesRegex(ValueError, "discontinuity"):
            report(self.session, self.workers, self.rows)
