import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_display_capture import Capture, Submission, analyze, correlate_refreshes, read_display_log, verify_capture, verify_gpu_crops


class DisplayCaptureTests(unittest.TestCase):
    def test_phase_reports_missing_edges_separately_from_interior_gaps(self):
        subs = [Submission(0, i, i * 1000) for i in range(10)]
        captures = [Capture(i + 1, i, str(i)) for i in (0, 3, 4, 6, 9)]
        result = analyze(subs, captures, 1000, [i * 486000 for i in range(10)], (1, 9))
        self.assertEqual(result["range_leading_originals_without_timing"], 2)
        self.assertEqual(result["range_trailing_originals_without_timing"], 2)
        self.assertEqual(result["unobserved_originals"], 1)
        self.assertEqual(result["markers_without_capture"], 1)

    def test_refresh_correlation_requires_direct_evidence_for_both_markers(self):
        subs = [Submission(0, i, i) for i in range(7)]
        obs = [Capture(i + 1, 100, picture) for i, picture in enumerate("abcdeff")]
        rows = [["queue", 20 + i, 0, i] for i in range(7)]
        rows.extend([["display_media", 20 + i, r, s, t, 0] for i, (r, s, t) in
                     enumerate([(1, 1, 10), (2, 2, 20), (2, 2, 20), (3, 3, 19), (4, 5, 40)])])
        self.assertEqual(correlate_refreshes(rows, subs, obs),
                         dict(tied_distinct_refresh_changes=1, tied_same_refresh=1,
                              tied_repeated_picture=1, tied_unknown_refresh=3,
                              consecutive_refresh_changes=1, consecutive_refresh_repeats=0,
                              unconfirmed_refresh_pairs=5))
        self.assertEqual(correlate_refreshes(rows, subs, obs, (1, 3))["tied_distinct_refresh_changes"], 0)
        for invalid in (rows[1:], rows + [rows[-1]], rows[:6], [*rows[:6], ["queue", 20, 0, 6]]):
            with self.assertRaises(ValueError):
                correlate_refreshes(invalid, subs, obs)

    def test_consecutive_refresh_changes_require_unbroken_dxgi_timing(self):
        subs = [Submission(0, i, i) for i in range(6)]
        obs = [Capture(i + 1, i, picture) for i, picture in enumerate("abbcde")]
        rows = [["queue", 20 + i, 0, i] for i in range(6)]
        rows.extend([["display_media", 20 + i, r, r, r * 10, 0]
                     for i, r in enumerate((10, 11, 12, 14, 15, 16))])
        result = correlate_refreshes(rows, subs, obs, (1, 5))
        self.assertEqual(result["consecutive_refresh_changes"], 1)
        self.assertEqual(result["consecutive_refresh_repeats"], 1)
        self.assertEqual(result["unconfirmed_refresh_pairs"], 1)
        self.assertEqual(result["tied_distinct_refresh_changes"], 0)

    def test_dxgi_intervals_use_direct_consecutive_refresh_times_even_when_capture_times_tie(self):
        subs = [Submission(0, i, i) for i in range(5)]
        obs = [Capture(i + 1, 100, str(i)) for i in range(5)]
        rows = [["queue", 20 + i, 0, i] for i in range(5)]
        rows.extend([["display_media", 20 + i, r, sync, t, 0]
                     for i, (r, sync, t) in enumerate(
                         ((10, 10, 1000), (11, 11, 1060), (12, 12, 1140),
                          (14, 14, 1260), (15, 16, 1400)))])
        result = correlate_refreshes([*rows, ["display_summary", 0, 0, 10000]], subs, obs)
        self.assertEqual(result["dxgi_consecutive_interval_samples"], 2)
        self.assertEqual(result["dxgi_consecutive_interval_median_ms"], 7)
        self.assertAlmostEqual(result["dxgi_consecutive_interval_p95_ms"], 7.9)
        self.assertEqual(result["dxgi_consecutive_interval_max_ms"], 8)
        self.assertEqual(result["tied_distinct_refresh_changes"], 3)
        with self.assertRaisesRegex(ValueError, "invalid DXGI QPC frequency"):
            correlate_refreshes([*rows, ["display_summary", 0, 0, 0]], subs, obs)

    def test_surface_activity_uses_successful_presents_in_the_selected_phase(self):
        rows = []
        for ms, result, state in [(1, "00000000", "status=0,active=1"),
                                  (2, "00000000", "status=0,active=0"),
                                  (3, "00000000", "status=-1,active=1"),
                                  (4, "00000000", "status=0,active=1"),
                                  (4, "887a000a", "status=0,active=1")]:
            rows.extend([["present_call", "0", "1", "0", str(ms * 1000), result],
                         ["vrr_driver", "possible=1"], ["vrr_surface", *state.split(",")]])
        rows.extend([["vrr_driver"], ["vrr_surface", "status=0", "active=1"]])
        _, _, _, probes = read_display_log(rows)
        self.assertEqual(len(probes), 4)
        submissions = [Submission(0, i, i * 1000) for i in range(5)]
        captures = [Capture(i + 1, i, str(i)) for i in range(5)]
        result = analyze(submissions, captures, 1000, [i * 486000 for i in range(5)],
                         original_range=(2, 5), surface_probes=probes)
        for state in ("active", "inactive", "unknown"):
            self.assertEqual(result["vrr_surface_" + state], 1)

    def test_foreground_vrr_requires_the_same_independently_captured_submission(self):
        rows = []
        for original, foreground, active in [(0, 0, 1), (1, 1, 1), (2, 1, 1),
                                              (3, 1, 0), (4, 1, 0), (5, 1, 1)]:
            start_us = original * 1000
            end_us = start_us + 100
            present_original = original if original != 4 else 3
            rows.extend([["present_call", "0", present_original, start_us, end_us, "00000000"],
                         ["vrr_driver", "status=0", "shown=1", f"foreground={foreground}"],
                         ["vrr_surface", "status=0", f"active={active}"],
                         ["queue", original + 1, "0", original],
                         ["submit", "0", original, start_us, start_us, end_us]])
        foreground_probes = []
        submissions, _, _, probes = read_display_log(rows, foreground_probes=foreground_probes)
        self.assertEqual(foreground_probes, [(2, "active"), (3, "active"),
                                             (4, "inactive"), (6, "active")])
        captures = [Capture(marker, timestamp, str(marker))
                    for marker, timestamp in [(1, 0), (2, 2), (4, 3), (5, 3), (6, 6)]]
        result = analyze(submissions, captures, 1000, [i * 486000 for i in range(6)],
                         surface_probes=probes, foreground_probes=foreground_probes)
        self.assertEqual(result["vrr_surface_active"], 4)
        self.assertEqual(result["vrr_surface_inactive"], 2)
        self.assertEqual(result["captured_foreground_vrr_active"], 2)
        self.assertEqual(result["captured_foreground_vrr_inactive"], 0)
        selected = analyze(submissions, captures, 1000, [i * 486000 for i in range(6)],
                           original_range=(0, 5), foreground_probes=foreground_probes)
        self.assertEqual(selected["captured_foreground_vrr_active"], 1)

    def test_lowest_complete_second_excludes_repeats_and_resolves_ties(self):
        subs = [Submission(0, i, i * 200000) for i in range(10)]
        samples = [Capture(marker, stamp, picture) for marker, stamp, picture in [
            (1, 0, "a"), (2, 250, "b"), (3, 500, "c"), (4, 750, "d"),
            (5, 1000, "e"), (6, 1250, "x"), (7, 1250, "e"),
            (9, 1750, "e"), (10, 2000, "f")]]
        ticks = [i * 97_200_000 for i in range(10)]
        report = analyze(subs, samples, 1000, ticks)
        self.assertEqual(report["min_picture_changes_in_one_second"], 1)
        self.assertEqual(report["min_changes_start_original"], 3)
        self.assertEqual(report["min_changes_end_original"], 8)
        self.assertEqual(report["min_changes_missing_markers"], 1)
        self.assertEqual(report["min_changes_tied_markers"], 1)
        exact = analyze(subs, samples, 1000, ticks, (0, 5))
        self.assertEqual(exact["min_picture_changes_in_one_second"], 4)
        short = analyze(subs, samples, 1000, ticks, (0, 4))
        self.assertNotIn("min_picture_changes_in_one_second", short)

    def test_output_identity_does_not_hide_driver_samples(self):
        rows = []
        for stamp, status in enumerate(("00000000", "887a000a", "00000000")):
            rows.extend([["present_call", "1", "1", "0", stamp, status, "8", "0"],
                         ["vrr_output", "name=display", "id=42"],
                         ["vrr_driver", "status=0"],
                         ["preview_present_mode", "fixed", "driver_change=1"],
                         ["vrr_surface", "status=0", "active=1"]])
        self.assertEqual(read_display_log(rows)[3], [(0, "active"), (2, "active")])
        refresh = [["display_refresh_millihertz", "165003"]]
        self.assertEqual(read_display_log(rows[:2] + refresh + rows[2:])[3],
                         [(0, "active"), (2, "active")])
        self.assertEqual(read_display_log(rows[:2] + refresh + refresh + rows[2:])[3],
                         [(2, "active")])
        self.assertEqual(read_display_log(rows[:1] + rows[1:2] + rows[1:])[3], [(2, "active")])
        rows[1] = ["vrr_output", "invalid"]
        self.assertEqual(read_display_log(rows)[3], [(2, "active")])

    def test_surface_probe_survives_mode_change_but_not_an_unrelated_event(self):
        rows = []
        for tick, event in enumerate((["preview_present_mode", "fixed", "driver_change=1"],
                                      ["preview_present_mode", "tearing-permitted", "driver_change=1"],
                                      ["unrelated"])):
            rows.extend([["present_call", "0", "1", "0", str(tick), "00000000"],
                         ["vrr_driver", "status=0"], event, ["vrr_surface", "status=0", "active=0"]])
        self.assertEqual(read_display_log(rows)[3], [(0, "inactive"), (1, "inactive")])

    def test_gpu_crops_match_lane_and_original_despite_reverse_readback_order(self):
        submissions = [Submission(0, 0, 0), Submission(1, 1, 1), Submission(0, 1, 2)]
        samples = [Capture(2, 1, "a" * 16), Capture(3, 2, "b" * 16)]
        crops = [(0, 1, "B" * 16), (1, 1, "a" * 16), (0, 0, "c" * 16)]
        self.assertEqual(verify_gpu_crops(submissions, samples, crops, (1, 2)), 2)
        with self.assertRaisesRegex(ValueError, "missing independent"):
            verify_gpu_crops(submissions, samples, crops)
        with self.assertRaisesRegex(ValueError, "differs"):
            verify_gpu_crops(submissions, samples, [(1, 1, "b" * 16)])
        with self.assertRaisesRegex(ValueError, "no GPU crops"):
            verify_gpu_crops(submissions, samples, crops, (2, 3))
        with self.assertRaisesRegex(ValueError, "duplicate GPU"):
            verify_gpu_crops(submissions, samples, crops + crops)
        with self.assertRaisesRegex(ValueError, "invalid GPU"):
            verify_gpu_crops(submissions, samples, [(1, 1, "0")])
        with self.assertRaisesRegex(ValueError, "ambiguous submission"):
            verify_gpu_crops(submissions + [submissions[-1]], samples, crops, (1, 2))
        tied = [Capture(2, 2, "a" * 16), samples[-1]]
        with self.assertRaisesRegex(ValueError, "missing independent"):
            verify_gpu_crops(submissions, tied, crops, (1, 2))

    def test_visible_recovery_separates_originals_from_unobserved_markers(self):
        submissions = [Submission(lane, original, i * 1000) for i, (lane, original) in enumerate(
            [(0, 0), (1, 0), (0, 1), (2, 1), (0, 2), (0, 3), (1, 3), (0, 4)])]
        samples = [Capture(i, i, str(i)) for i in (1, 2, 3, 5, 6, 7, 8)]
        ticks = [i * 486_000 for i in range(5)]
        result = analyze(submissions, samples, 1000, ticks)
        self.assertEqual(result["supplemental_max_gap_ms"], 5)
        self.assertEqual(result["supplemental_gaps_over_100ms"], [])
        paused = analyze(submissions, samples, 25, ticks)
        self.assertEqual(paused["supplemental_gaps_over_100ms"], [(0, 3, 200.0)])
        self.assertEqual(result["supplemental_gap_start_original"], 0)
        self.assertEqual(result["supplemental_gap_end_original"], 3)
        self.assertEqual(result["supplemental_gap_observed_originals"], 3)
        self.assertEqual(result["supplemental_gap_unobserved_markers"], 1)
        cropped = analyze(submissions, samples, 1000, ticks, (1, 5))
        self.assertNotIn("supplemental_max_gap_ms", cropped)

    def test_recovery_edges_are_independent_per_worker_and_phase(self):
        submissions = [Submission(lane, original, 0) for lane, original in
                       [(0, 0), (1, 1), (0, 1), (2, 2), (0, 2), (2, 3), (0, 3)]]
        samples = [Capture(i, i * 10, str(i)) for i in range(1, 8)]
        ticks = [i * 8_108_100 for i in range(4)]
        result = analyze(submissions, samples, 1000, ticks)
        self.assertEqual(result["lane_1_markers"], 1)
        self.assertEqual(result["lane_1_trailing_ms"], 50)
        self.assertEqual(result["lane_2_first_after_ms"], 30)
        self.assertEqual(result["lane_2_first_original"], 2)
        self.assertEqual(result["lane_2_last_original"], 3)
        self.assertEqual(result["lane_2_trailing_ms"], 10)
        cropped = analyze(submissions, samples[2:], 1000, ticks, (1, 4))
        self.assertEqual(cropped["lane_1_markers"], 0)
        self.assertNotIn("lane_1_trailing_ms", cropped)
        self.assertEqual(cropped["lane_2_first_after_ms"], 10)

    def test_observation_gaps_use_common_submission_endpoints(self):
        subs = [Submission(lane, original, i * 5000) for i, (lane, original) in enumerate(
            [(0, 0), (0, 1), (1, 2), (0, 2), (2, 3), (0, 3), (0, 4), (0, 5)])]
        samples = [Capture(i, t, str(i)) for i, t in [(1, 0), (2, 5), (5, 23), (6, 25), (7, 30)]]
        result = analyze(subs, samples, 1000, [i * 4860000 for i in range(6)], (1, 5))
        self.assertEqual(result["submitted_in_sample_span"], 6)
        self.assertEqual(result["markers_without_capture"], 2)
        self.assertEqual(result["markers_with_unresolved_time"], 0)
        self.assertEqual(result["submission_to_capture_median_ms"], 0)
        self.assertAlmostEqual(result["submission_to_capture_p95_ms"], 2.55)
        self.assertEqual(result["submitted_per_second"], 200)
        self.assertEqual(result["unobserved_originals"], 1)
        self.assertEqual(result["unobserved_supplemental"], 1)
        self.assertEqual(result["interval_max_unobserved"], 2)
        self.assertEqual(result["interval_max_submit_span_ms"], 15)
        self.assertEqual(result["interval_max_ms"], 18)

    def test_tied_capture_timestamps_count_once(self):
        submissions = [
            Submission(0, 0, 0),
            Submission(1, 0, 9_000),
            Submission(0, 1, 10_000),
            Submission(1, 1, 19_000),
            Submission(2, 1, 24_000),
            Submission(0, 2, 30_000),
        ]
        capture = io.StringIO(
            "qpc,qpc_hz,visible,rgb_hash,image_hash\n"
            "0,1000,1,0100,a\n"
            "10,1000,1,0200,unresolved\n"
            "10,1000,1,0300,b\n"
            "20,1000,1,0400,pose\n"
            "21,1000,1,0400,pose\n"
            "25,1000,1,0500,b\n"
            "30,1000,1,0600,c\n"
        )
        observations, frequency = verify_capture(capture, submissions)
        result = analyze(submissions, observations, frequency, [0, 4_860_000, 14_580_000])
        self.assertEqual(result["verified_markers"], 6)
        self.assertEqual(result["timestamps"], 5)
        self.assertEqual(result["markers_without_capture"], 0)
        self.assertEqual(result["markers_with_unresolved_time"], 1)
        self.assertAlmostEqual(result["picture_changes_per_second"], 4 / 0.03)
        self.assertAlmostEqual(result["guest_speed_percent"], 100)
        self.assertEqual(result["supplemental_compared"], 2)
        self.assertEqual(result["supplemental_different"], 1)

    def test_resolves_timestamp_ties_before_phase_boundary(self):
        submissions = [Submission(0, i, i * 1000) for i in range(5)]
        captures = [Capture(i + 1, min(i, 3), str(i)) for i in range(5)]
        result = analyze(submissions, captures, 1000, [i * 486_000 for i in range(5)], (0, 4))
        self.assertEqual(result["timestamps"], 3)
        self.assertEqual(result["verified_markers"], 4)
        self.assertAlmostEqual(result["seconds"], 0.002)
        self.assertEqual(result["markers_without_capture"], 0)
        self.assertEqual(result["markers_with_unresolved_time"], 0)

    def test_capture_can_start_during_a_long_held_picture(self):
        submissions = [Submission(0, i, wall) for i, wall in enumerate(
            (0, 1_400_000, 1_416_000))]
        capture = io.StringIO(
            "qpc,qpc_hz,visible,rgb_hash,image_hash\n"
            "1124,1000,1,0100,held\n"
            "1403,1000,1,0200,next\n"
            "1419,1000,1,0300,last\n"
        )
        observations, frequency = verify_capture(capture, submissions)
        result = analyze(submissions, observations, frequency, [0, 680_400_000, 688_176_000])
        self.assertEqual(result["verified_markers"], 3)
        self.assertEqual(result["first_capture_present_age_ms"], 1124)
        self.assertEqual(result["interval_max_ms"], 279)
        self.assertEqual(result["guest_speed_percent"], 100)

    def test_rejects_a_stale_initial_marker_after_a_newer_present(self):
        submissions = [Submission(0, 0, 0), Submission(0, 1, 1_010_000)]
        capture = io.StringIO(
            "qpc,qpc_hz,visible,rgb_hash,image_hash\n1124,1000,1,0100,old\n"
        )
        with self.assertRaisesRegex(ValueError, "timestamps do not align"):
            verify_capture(capture, submissions)

    def test_counts_repeated_worker_images_only_once_per_gap(self):
        lanes = [0, 1, 2, 0, 1, 2, 0, 1, 2, 0]
        submissions = [Submission(lane, (i + 2) // 3, i * 1000) for i, lane in enumerate(lanes)]
        captures = [Capture(i + 1, i, picture) for i, picture in enumerate("axxbbccxxc")]
        result = analyze(submissions, captures, 1000, [i * 1_458_000 for i in range(4)])
        self.assertEqual(result["supplemental_different"], 4)
        self.assertEqual(result["supplemental_unique_within_gaps"], 2)
        self.assertEqual(result["supplemental_matches_previous_only"], 1)
        self.assertEqual(result["supplemental_matches_next_only"], 1)
        self.assertEqual(result["next_match_original_ranges_inclusive"], [[2, 2]])
        captures[7] = Capture(8, 7, "c")
        result = analyze(submissions, captures, 1000, [i * 1_458_000 for i in range(4)])
        self.assertEqual(result["supplemental_matches_both"], 1)

    def test_groups_next_matches_by_bounding_original_including_both_workers(self):
        submissions = [Submission(0, 0, 0)]
        pictures = ["0"]
        for i in range(1, 5):
            for lane in (1, 2, 0):
                submissions.append(Submission(lane, i, len(submissions) * 1000))
                pictures.append("other" if i == 3 and lane else str(i))
        captures = [Capture(i + 1, i, picture) for i, picture in enumerate(pictures)]
        result = analyze(submissions, captures, 1000, [i * 1_458_000 for i in range(5)])
        self.assertEqual(result["next_match_original_ranges_inclusive"], [[1, 2], [4, 4]])
        self.assertEqual(result["supplemental_matches_next_only"], 6)

    def test_only_a_trailing_match_advances_the_observed_crop(self):
        lanes = [0, 1, 2, 0, 1, 2, 0, 0]
        submissions = [Submission(lane, (i + 2) // 3, i * 1000) for i, lane in enumerate(lanes)]
        captures = [Capture(i + 1, i, picture) for i, picture in enumerate("abxbcccc")]
        ticks = [i * 1_458_000 for i in range(4)]
        result = analyze(submissions, captures, 1000, ticks)
        self.assertEqual(result["supplemental_matches_next_only"], 3)
        self.assertEqual(result["early_original_crops"], 1)
        self.assertEqual(result["early_original_max_lead_ms"], 2)
        self.assertEqual(result["early_original_repeated_at_next_indices"], [2])
        trimmed = analyze(submissions, captures, 1000, ticks, (0, 3))
        self.assertEqual(trimmed["early_original_repeated_at_next_indices"], [])

    def test_rejects_a_prior_marker_reappearing(self):
        submissions = [Submission(0, i, i * 1000) for i in range(3)]
        capture = io.StringIO(
            "qpc,qpc_hz,visible,rgb_hash,image_hash\n"
            "1,1000,1,0100,a\n"
            "2,1000,1,0200,b\n"
            "3,1000,1,0100,a\n"
        )
        with self.assertRaisesRegex(ValueError, "moved backward"):
            verify_capture(capture, submissions)

    def test_reports_a_covered_marker_when_capture_has_no_observations(self):
        capture = io.StringIO("qpc,qpc_hz,visible,rgb_hash,image_hash\n")
        with self.assertRaisesRegex(ValueError, "covered the marker at fullscreen startup"):
            verify_capture(capture, [], marker_covered_at_start=True)

    def test_rejects_a_backward_timestamp(self):
        submissions = [Submission(0, i, i * 1000) for i in range(3)]
        captures = [Capture(1, 10, "a"), Capture(2, 9, "b"), Capture(3, 12, "c")]
        with self.assertRaisesRegex(ValueError, "moved backward"):
            analyze(submissions, captures, 1000, [0, 486_000, 972_000])

    def test_resolves_wrapped_markers_when_capture_starts_late(self):
        period = 1 << 16
        submissions = [Submission(0, i, i * 6000) for i in range(period + 2)]
        for first in (period - 1, period):
            with self.subTest(first=first):
                markers = range(first, first + 3)
                rows = ["qpc,qpc_hz,visible,rgb_hash,image_hash\n"]
                for marker in markers:
                    low = marker % period
                    token = ((low & 255) << 8) | (low >> 8)
                    rows.append(f"{(marker - 1) * 6},1000,1,{token:04x},image-{marker}\n")
                captures, _ = verify_capture(io.StringIO("".join(rows)), submissions)
                self.assertEqual([capture.marker for capture in captures], list(markers))

    def test_rejects_ambiguous_wrapped_marker(self):
        submissions = [Submission(0, i, i) for i in range((1 << 16) + 1)]
        capture = io.StringIO("qpc,qpc_hz,visible,rgb_hash,image_hash\n100,1000,1,0100,a\n")
        with self.assertRaisesRegex(ValueError, "matches multiple submissions"):
            verify_capture(capture, submissions)

    def test_measures_one_phase_without_adjacent_frames(self):
        submissions = [
            Submission(0, 0, 0),
            Submission(0, 1, 100_000),
            Submission(1, 1, 105_000),
            Submission(0, 2, 110_000),
            Submission(0, 3, 120_000),
            Submission(1, 3, 125_000),
            Submission(0, 4, 240_000),
        ]
        captures = [Capture(marker, submission.host_us // 1000, f"picture-{marker}")
                    for marker, submission in enumerate(submissions, 1)]
        ticks = [frame * 4_860_000 for frame in range(5)]
        result = analyze(submissions, captures, 1000, ticks, original_range=(1, 4))
        self.assertEqual(result["verified_markers"], 5)
        self.assertEqual(result["seconds"], 0.025)
        self.assertAlmostEqual(result["guest_speed_percent"], 100)
        self.assertEqual(result["supplemental_compared"], 1)
        self.assertEqual(result["supplemental_different"], 1)

        with self.assertRaisesRegex(ValueError, "within the source frame sequence"):
            analyze(submissions, captures, 1000, ticks, original_range=(1, 6))

    def test_reports_the_source_interval_for_the_longest_display_gap(self):
        submissions = [Submission(0, i, host_ms * 1000) for i, host_ms in enumerate((0, 17, 230, 247))]
        captures = [Capture(marker, submission.host_us // 1000, f"picture-{marker}")
                    for marker, submission in enumerate(submissions, 1)]
        source_ticks = [time * 486_000 for time in (0, 17, 217, 234)]
        result = analyze(submissions, captures, 1000, source_ticks)
        self.assertEqual(result["interval_max_ms"], 213)
        self.assertEqual(result["interval_max_original_start"], 1)
        self.assertEqual(result["interval_max_original_end"], 2)
        self.assertEqual(result["interval_max_source_delta_ms"], 200)
        result = analyze(submissions, captures, 1000, source_ticks,
                         source_host_us=[0, 17_000, 224_500, 241_500])
        self.assertEqual(result["interval_max_source_host_delta_ms"], 207.5)
        for invalid in ([0, 17_000], [0, 17_000, 16_000, 241_500]):
            with self.assertRaisesRegex(ValueError, "source host timestamps"):
                analyze(submissions, captures, 1000, source_ticks, source_host_us=invalid)


if __name__ == "__main__":
    unittest.main()
