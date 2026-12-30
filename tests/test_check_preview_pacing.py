import csv
import json
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from check_preview_pacing import (capture_profile, check_cadence_control,
                                  check_gameplay_retry, check_poll_control, check_source_pairs,
                                  compare_gameplay_polls,
                                  guest_interval, measure, session_log)


def trace():
    return list(csv.reader("""original_grid_slot,0,0
scheduled_image,0,0,486000,0000000000000000
submit,0,0,1000,1100,1120,0
submit,1,1,1200,1500,1550,0
submit,2,1,1500,1800,1820,0
original_grid_slot,1,3
scheduled_image,0,1,972000,0000000000000000
submit,0,1,2000,2100,2120,0
original_grid_slot,2,3003
scheduled_image,0,2,486972000,0000000000000000
submit,0,2,1003000,1003100,1003200,0
producer_drained,3
live_summary,3,2,1""".splitlines()))


class PreviewPacingTests(unittest.TestCase):
    def test_original_retirement_cost_and_missing_samples(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                rows.append(["retire_complete", *row[1:3], int(row[5]) + 10 + int(row[2])])
            rows.append(row)
        self.assertEqual(measure(rows, 0, 2)["original_send_through_retire_us"],
                         dict(count=2, median=71.5, p99=112, maximum=112))
        last = next(r for r in rows if r[:3] == ["retire_complete", "0", "2"])
        first = next(r for r in rows if r[:3] == ["retire_complete", "0", "0"])
        first[-1] = 1501
        with self.assertRaisesRegex(ValueError, "invalid submission retirement"):
            measure(rows, 0, 2)
        first[-1] = 1130
        last[-1] = 1003199
        with self.assertRaisesRegex(ValueError, "invalid submission retirement"):
            measure(rows, 0, 2)
        rows.remove(last)
        with self.assertRaisesRegex(ValueError, "missing submission retirement"):
            measure(rows, 0, 2)

    def test_source_stall_matches_earlier_draw_by_time(self):
        rows = trace()
        rows.insert(7, ["send_stall", 0, 1, 1800, 1850, 1880, 1900, 4200])
        rows.insert(11, ["send_stall", 0, 2, 1003000, 1003000, 1003000, 1003001, 1005800])
        gap = measure(rows, 0, 2)["largest_source_gap"]
        self.assertEqual(gap["overlapping_sends"], [
            dict(lane=0, sequence=1, overlap_us=2200, upload_us=50,
                 setup_us=30, draw_us=20, flush_us=2300)])
        rows[7][-1] = 1801
        with self.assertRaisesRegex(ValueError, "invalid compositor stall"):
            measure(rows, 0, 2)

    def test_launcher_trace_must_identify_one_session(self):
        with TemporaryDirectory() as folder:
            case = Path(folder)
            with self.assertRaisesRegex(ValueError, "found 0"):
                session_log(case)
            for profile in ("data", "fresh-profile"):
                path = case / profile / "logs/session-test.log"
                path.parent.mkdir(parents=True)
                path.touch()
                if profile == "data":
                    self.assertEqual(session_log(case), path)
            with self.assertRaisesRegex(ValueError, "found 2"):
                session_log(case)

    def test_grid_budget_reserves_a_slot_for_each_original(self):
        rows = trace()
        rows[5][2] = "2"
        with self.assertRaisesRegex(ValueError, "original 1 and 2 extra frames exceed 2 grid slots"):
            measure(rows, 0, 2)

    def test_grid_coverage_separates_planned_slots_from_accepted_draws(self):
        rows = trace()
        rows[8][2] = "5"
        rows.insert(8, ["submit", "1", "2", "2300", "2650", "2670", "0"])
        del rows[4]
        result = measure(rows, 0, 2)
        self.assertEqual(result["grid_slots"], 5)
        self.assertEqual(result["extras_per_interval"], {1: 2})
        self.assertEqual(result["grid_coverage"], [
            dict(slots=2, supplemental=1, intervals=1),
            dict(slots=3, supplemental=1, intervals=1),
        ])
        self.assertEqual(measure(rows, 1, 2)["grid_slots"], 2)

    def test_submission_gap_tracks_actual_lanes_and_selected_window(self):
        rows = trace()
        rows[3][1] = "2"
        del rows[4]
        rows[-1][2] = "1"
        self.assertEqual(measure(rows, 0, 1)["largest_submission_gap"],
                         dict(first=0, last=1, from_lane=2, to_lane=0, host_us=600, source_us=1000,
                              guest_us=1000, grid_slots=3, supplemental=1))
        self.assertEqual(measure(rows, 1, 2)["largest_submission_gap"],
                         dict(first=1, last=2, from_lane=0, to_lane=0,
                              host_us=1001000, source_us=1001000,
                              guest_us=1000000, grid_slots=3000, supplemental=0))

    def test_slowest_source_and_slowest_submission_can_differ(self):
        rows = trace()
        rows[3][4:6] = ["1250", "1270"]
        rows[4][4:6] = ["2050", "2070"]
        rows[10][3:6] = ["3100", "3200", "3220"]
        # Keep the source gap larger in the second interval but split it
        # with another pose so its individual submissions are closer.
        rows.insert(8, ["submit", "1", "2", "2300", "2650", "2670", "0"])
        rows[-1][2] = "3"
        report = measure(rows, 0, 2)
        self.assertEqual(report["largest_source_gap"]["sequence"], 2)
        self.assertEqual(report["largest_submission_gap"],
                         dict(first=0, last=1, from_lane=1, to_lane=2, host_us=800, source_us=1000,
                              guest_us=1000, grid_slots=3, supplemental=2))

    def test_manual_close_requires_explicit_terminal_marker_and_complete_originals(self):
        rows = trace()
        rows[-2:-1] = [["original_grid_slot", "3", "3004"], ["manual_window_closed"]]
        report = measure(rows, 0, 2, manual_close=True)
        self.assertEqual(report["manual_close"], dict(submitted_originals=3, producer_drained=False))
        with self.assertRaises(ValueError):
            measure(rows, 0, 2)
        for bad in (trace(), rows[:-1], rows + [rows[-1]], rows[:-2] + rows[-1:],
                    rows[:-2] + [["scheduled_image", "0", "3", "487458000"]] + rows[-2:],
                    rows[:-2] + [["original_grid_slot", "4", "3005"]] + rows[-2:]):
            with self.assertRaises(ValueError):
                measure(bad, 0, 2, manual_close=True)
        with self.assertRaisesRegex(ValueError, "worker drains"):
            measure(rows, 0, 2, manual_close=True, workers=[], capture=[])

    def test_source_decode_clips_elapsed_but_counts_only_complete_samples(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cycles"
            path.write_text("900000,1200000,999,20\n1300000,1700000,400,7\n"
                            "1900000,2200000,888,30\n", encoding="ascii")
            gap = measure(trace(), 0, 1, source_decode=path)["largest_source_gap"]
            self.assertEqual(gap["video_decode"], dict(
                sampled_ns=700000, outside_samples_ns=300000, longest_overlap_ns=400000,
                complete_samples=1, complete_cycles=400, complete_gathers=7))
            with self.assertRaisesRegex(ValueError, "Missing thread trace coverage"):
                measure(trace(), 0, 2, source_decode=path)

    def test_producer_scopes_clip_and_merge_nested_intervals(self):
        header = ["count", "6", "capacity", "12"]
        spans = [["fifo-decode", 900, 1250], ["efb-copy", 1200, 1275],
                 ["fifo-decode", 1120, 1230], ["fifo-other-wait", 1550, 1900],
                 ["fifo-decode", 1900, 2200], ["fifo-decode", 2600, 2770]]
        gap = measure(trace(), 0, 1, producer_spans=[header, *spans])["largest_source_gap"]
        self.assertEqual(gap["producer_scopes"], dict(
            timed_us=725, outside_scopes_us=275,
            by_scope_us={"efb-copy": 75, "fifo-decode": 350, "fifo-other-wait": 350}))
        for malformed in ([], [header, *spans[:-1]], [["count", "6", "capacity", "5"], *spans],
                          [header, *spans[:-1], ["fifo-decode", 2900, 2800]]):
            with self.assertRaisesRegex(ValueError, "producer timing"):
                measure(trace(), 0, 1, producer_spans=malformed)

    def test_gpu_clocks_bracket_original_sources_not_presents(self):
        clocks = [[900, 950, 300, 405], [1900, 2000, 345, 405], [2010, 2020, 380, 405],
                  [1002990, 1003010, 430, 810], [1003050, 1003070, 510, 810]]
        gap = measure(trace(), 0, 2, gpu_clocks=clocks)["largest_source_gap"]
        self.assertEqual(gap["sequence"], 2)
        samples = gap["gpu_clocks"]
        self.assertEqual(samples["complete_queries_inside"], 1)
        self.assertEqual(samples["before"]["graphics_mhz"], 345)
        self.assertEqual(samples["before"]["end_offset_us"], 0)
        self.assertEqual(samples["after"]["memory_mhz"], 810)
        self.assertEqual(samples["after"]["begin_offset_us"], 50)
        for bad in (clocks[2:], clocks[:-1], clocks[::-1], clocks + [[1003080, 1003090, 0, 405]]):
            with self.assertRaisesRegex(ValueError, "GPU clock"):
                measure(trace(), 0, 2, gpu_clocks=bad)

    def test_inactive_drain_requires_complete_readers_and_original_tail(self):
        session = ["[gx capture start] requested=1 observed=486000",
                   "[inactive gameplay] retiring at original=2",
                   "[capture drain] original=1 accepted=1 published=1 queued=0 failed=0"]
        worker = ["[capture segment] worker display offset=1",
                  "[gx live read] complete frames=1 rendered=1",
                  "[pose producer completed] before snapshot"]
        workers = [worker, worker]
        result = measure(trace(), 0, 2, capture=session, workers=workers, inactive_drain=True)
        self.assertEqual(result["capture"]["streams"], [dict(first=1, last=1, submissions=[1, 1])])
        for frame in (0, 1):
            for health in ("fff9", "ffff", "0000"):
                state = f"[state408] {frame} 810a0270 {health} 668f60ad75a3ade4 26734433652b9587"
                with self.assertRaisesRegex(ValueError, "nonpositive health"):
                    measure(trace(), 0, 2, capture=iter([state, *session]), workers=workers,
                            inactive_drain=True)
            live = f"[state408] {frame} 810a0270 0001 668f60ad75a3ade4 26734433652b9587"
            self.assertEqual(result, measure(trace(), 0, 2, capture=iter([live, *session]),
                                             workers=workers, inactive_drain=True))
        receipts = [worker + [f"[pose supervisor] exited lane={lane} retired=0 segment=2"]
                    for lane in (1, 2)]
        self.assertEqual(result, measure(trace(), 0, 2, capture=session, workers=receipts,
                                         inactive_drain=True))
        for bad in ("retired=1 segment=2", "retired=0 segment=3"):
            malformed = worker + ["[pose supervisor] exited lane=2 " + bad]
            with self.assertRaisesRegex(ValueError, "worker 2 inactive drain"):
                measure(trace(), 0, 2, capture=session, workers=[worker, malformed], inactive_drain=True)
        with self.assertRaisesRegex(ValueError, "replacement recording"):
            measure(trace(), 0, 2, capture=session, workers=workers)
        with self.assertRaisesRegex(ValueError, "needs worker logs"):
            measure(trace(), 0, 2, capture=session, inactive_drain=True)
        for bad in (session[::2], session + session[1:2], session[::-1],
                    [session[0], session[1].replace("=2", "=1"), session[2]],
                    [session[0], session[1].replace("=2", "=3"), session[2].replace("=1 ", "=2 ")]):
            with self.assertRaises(ValueError):
                measure(trace(), 0, 2, capture=bad, workers=workers, inactive_drain=True)
        for bad in (worker[:-1], worker[::-1], worker + worker[:1],
                    [worker[0], worker[1].replace("frames=1", "frames=2"), worker[2]],
                    [worker[0], worker[1].replace("rendered=1", "rendered=0"), worker[2]]):
            with self.assertRaisesRegex(ValueError, "worker 2 inactive drain"):
                measure(trace(), 0, 2, capture=session, workers=[worker, bad], inactive_drain=True)

    def test_queue_recovery_before_inactive_drain(self):
        session = ["[gx capture start] observed=10",
                   "[gx capture queue retired] original=3 packet=2 pending=1",
                   "[capture drain] original=2 accepted=2 published=2 queued=0 failed=0",
                   "[gx capture start] observed=50",
                   "[inactive gameplay] retiring at original=7",
                   "[capture drain] original=6 accepted=2 published=2 queued=0 failed=0"]
        worker = ["[capture segment] worker display offset=1",
                  "[gx live read] complete frames=2 rendered=2",
                  "[capture segment] worker display offset=5",
                  "[pose worker reused] lane=1 segment=2 pid=42",
                  "[gx live read] complete frames=2 rendered=4",
                  "[pose producer completed] before snapshot",
                  "[pose supervisor] exited lane=1 retired=0 segment=3"]

        def check(lines=session, events=worker, second=6):
            ticks = {i: (i + 1) * 10 for i in range(8)}
            return capture_profile(lines, ticks, [(0, i) for i in ticks], 0, 7,
                                   streams=([events], [(2, 5)], [(1, 2, 1), (2, second, 1)]),
                                   inactive_drain=True)

        self.assertEqual(len(check()["streams"]), 2)
        retry = "[gameplay retry] original=3 delay_ms=1600"
        speed = "[gx capture retired] game speed pressure at original=3"
        self.assertEqual(len(check([session[0], retry, speed, *session[2:]])["streams"]), 2)
        for events in ([retry], [speed], [speed, retry], [retry, speed, speed],
                       [retry, speed, session[1]], [retry, speed.replace("=3", "=4")],
                       [retry.replace("=3", "=4"), speed.replace("=3", "=4")],
                       [retry.replace("1600", "0"), speed]):
            with self.assertRaises(ValueError):
                check([session[0], *events, *session[2:]])
        for bad in ("", session[1].replace("packet=2", "packet=1"),
                    session[1].replace("pending=1", "pending=0"),
                    session[1].replace("original=3", "original=4")):
            with self.assertRaises(ValueError):
                check([session[0], bad, *session[2:]])
        for index, old, new in ((1, "frames=2", "frames=1"), (3, "segment=2", "segment=3"),
                                (4, "rendered=4", "rendered=2"), (4, "rendered=4", "rendered=5"),
                                (6, "segment=3", "segment=2")):
            bad = worker.copy()
            bad[index] = bad[index].replace(old, new)
            with self.assertRaisesRegex(ValueError, "inactive drain"):
                check(events=bad)
        with self.assertRaisesRegex(ValueError, "outside"):
            check(second=3)

    def test_restart_history_includes_streams_outside_measurement_window(self):
        rows = trace()
        rows[8:8] = [["pose_stream_restarted", "2"],
                     ["submit", "1", "2", "2500", "2600", "2610", "0"],
                     ["submit", "2", "2", "2700", "2800", "2810", "0"]]
        rows[-1][2] = "4"
        session = []
        for seq in (1, 2):
            session.extend([f"[gx capture start] requested=1 observed={486000 * seq}",
                            f"[capture drain] original={seq} accepted=1 published=1 queued=0 failed=0"])
        workers = [[
            "[capture segment] worker display offset=1",
            "[capture segment] worker display offset=2",
            f"[pose worker reused] lane={lane} segment=2 pid=123",
            "[pose producer completed] consumed=1",
            f"[pose recovery] reader relinquished lane={lane} at sequence=1 segment=2",
        ] for lane in (1, 2)]
        result = measure(rows, 0, 1, capture=session, workers=workers)
        self.assertEqual(result["capture"]["streams"], [
            dict(first=1, last=1, submissions=[1, 1]), dict(first=2, last=2, submissions=[1, 1])])
        with self.assertRaisesRegex(ValueError, "unconfigured worker"):
            measure(rows, 0, 1, capture=session, workers=workers[:1])
        single = [row[:] for row in rows if row[:2] != ["submit", "2"]]
        single[-1][2] = "2"
        checked = measure(single, 0, 1, capture=session, workers=workers[:1])
        self.assertEqual(checked["capture"]["streams"][-1]["submissions"], [1])
        receipt = "[pose supervisor] exited lane=1 retired=0 segment=2"
        prefix = workers[0][:-1]
        self.assertEqual(checked, measure(single, 0, 1, capture=session, workers=[prefix + [receipt]]))
        for bad in (receipt.replace("lane=1", "lane=2"), receipt.replace("retired=0", "retired=1"),
                    receipt.replace("segment=2", "segment=3")):
            with self.assertRaisesRegex(ValueError, "worker 1"):
                measure(single, 0, 1, capture=session, workers=[prefix + [bad]])
        with self.assertRaisesRegex(ValueError, "worker 1"):
            measure(single, 0, 1, capture=session, workers=[prefix[:-1] + [receipt]])
        with self.assertRaisesRegex(ValueError, "resume before shutdown"):
            measure(single, 0, 1, capture=session, workers=workers)
        with self.assertRaisesRegex(ValueError, "worker 1"):
            measure(single, 0, 1, capture=session, workers=[workers[0][:-1]])
        for invalid in (rows[:8] + rows[9:], rows[:8] + [["pose_stream_restarted", "3"]] + rows[9:]):
            with self.assertRaisesRegex(ValueError, "display restart"):
                measure(invalid, 0, 1, capture=session, workers=workers)
        with self.assertRaisesRegex(ValueError, "outside its recording"):
            measure(rows[:8] + [rows[9], rows[8]] + rows[10:], 0, 1, capture=session, workers=workers)
        for invalid in (workers[1][1:], workers[1][:-1], workers[0]):
            with self.assertRaisesRegex(ValueError, "worker 2"):
                measure(rows, 0, 1, capture=session, workers=[workers[0], invalid])

    def test_gameplay_poll_comparison_checks_order_state_and_coverage(self):
        def poll(tick, health="0050"):
            return f"[poll410] {tick} 80004000 {health} 0123456789abcdef fedcba9876543210 0 206 162"

        data = [poll(9), poll(10), poll(12), poll(21), poll(25, "003c"), poll(30)]
        self.assertEqual(compare_gameplay_polls(data, data[1:-1], 10, 30, 10),
                         dict(matched=4, health_changes=1, actor_states=1, camera_states=1, off_center=4))
        for old, new, field in ((" 12 ", " 13 ", "tick"), ("0050", "003c", "health"),
                                ("012345", "112345", "actor"), ("fedcba", "aedcba", "camera"),
                                (" 206 ", " 128 ", "stick X"), (" 0 ", " 1 ", "buttons")):
            changed = data.copy()
            changed[2] = changed[2].replace(old, new)
            with self.assertRaisesRegex(ValueError, f"poll 1 differs in {field}"):
                compare_gameplay_polls(data, changed, 10, 30, 10)
        for invalid in (data[:-2], data[2:], data[:2] + data[1:], [poll(10), poll(21), poll(22), poll(23)],
                        [poll(10).replace("206", "256")], ["[poll410] truncated"]):
            with self.assertRaises(ValueError):
                compare_gameplay_polls(invalid, invalid, 10, 30, 10)

    def test_aim_sweep_rejects_identical_lost_input_in_both_runs(self):
        rows = []
        for field in range(180):
            buttons = 256 if field // 30 % 2 == 0 else 0
            x = 188 - abs(120 - (field % 120) * 2)
            y = 152 if field < 90 else 104
            for tick in (field * 10, field * 10 + 1):
                rows.append(f"[poll410] {tick} 80004000 0050 0123456789abcdef fedcba9876543210 "
                            f"{buttons} {x} {y}")
        report = compare_gameplay_polls(rows, rows, 0, 1800, 10, aim_sweep=True)
        self.assertEqual(report["aim_sweep"], dict(fields=180, button_transitions=5))
        with self.assertRaisesRegex(ValueError, "180 fields"):
            compare_gameplay_polls(rows, rows, 0, 1790, 10, aim_sweep=True)
        for index in (1, 60, 180):
            bad = rows.copy()
            bad[index] = bad[index].rsplit(" ", 3)[0] + " 0 128 128"
            with self.assertRaisesRegex(ValueError, f"aim sweep differs at poll {index}"):
                compare_gameplay_polls(bad, bad, 0, 1800, 10, aim_sweep=True)

    def test_source_pairs_require_distinct_pixels_and_complete_readback(self):
        probe = ["source_rgb", "1", "229376", "20", "5", "45"]
        rows = trace() + [probe, ["source_rgb", "3", "229376", "0", "0", "0"]]
        self.assertEqual(check_source_pairs(rows, 0, 2),
                         {"distinct_pairs": 1, "minimum_changed_pixels": 20})
        with self.assertRaisesRegex(ValueError, "identical"):
            check_source_pairs(trace() + [probe[:3] + ["0", "0", "0"]], 0, 2)
        for incomplete in (trace(), rows[:3] + rows[4:], rows[:4] + rows[5:]):
            with self.assertRaisesRegex(ValueError, "cover exactly"):
                check_source_pairs(incomplete, 0, 2)
        for bad in (probe, ["source_rgb", "2", "2", "3", "1", "3"],
                    ["source_rgb", "2", "2", "2", "5", "5"],
                    ["source_rgb", "2", "2", "1", "1", "4"]):
            with self.assertRaisesRegex(ValueError, "duplicate or invalid"):
                check_source_pairs(rows + [bad], 0, 2)

    def failed_audio_report(self, *, preview_skip=None, control_skip=None, invalid_rms=False,
                            preview_packets=410):
        with TemporaryDirectory() as folder:
            preview = Path(folder)
            control = preview / "control"
            for directory, skip in ((preview, preview_skip), (control, control_skip)):
                logs = directory / "fresh-profile/logs"
                logs.mkdir(parents=True)
                (logs / "session-test.log").write_text(
                    "[sound clock] start us=100\n[sound clock] started us=200\n"
                    "[sound clock] stop us=4050000\n[sound clock] stopped us=4051000\n"
                    "[sound clock] destroyed us=4052000\n")
                rows = trace()
                for row in rows:
                    if row[:3] == ["submit", "0", "2"]:
                        row[3:6] = ["4003000", "4003100", "4003200"]
                if directory == control:
                    del rows[3:5]
                    rows[-1][2] = "0"
                with (directory / "display.log").open("w", newline="") as f:
                    csv.writer(f).writerows(rows)
                with (directory / "windows-audio.csv").open("w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(["qpc_100ns", "frames", "flags", "peak", "rms"])
                    for packet in range(preview_packets if directory == preview else 410):
                        if packet == skip:
                            continue
                        rms = -1 if invalid_rms and directory == control and packet == 10 else 5
                        writer.writerow([1000 + 100000 * packet, 480, 0, 12, rms])
            (preview / "mixer.csv").write_text(
                "count,6,capacity,10\nus,queue,limit,depth\n"
                "500,dma,20,4\n500,stream,20,4\n2000,dma,20,4\n2000,stream,20,4\n"
                "4100000,dma,20,4\n4100000,stream,20,4\n")
            script = Path(__file__).resolve().parents[1] / "scripts/check_preview_pacing.py"
            run = subprocess.run([sys.executable, script, preview, "0", "2", "--audio-offsets",
                                  "--cadence-control", control, "--audio-shutdown", "--mixer"],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            return json.loads(run.stdout)

    def test_audio_offsets_report_control_tail_failure(self):
        report = self.failed_audio_report(control_skip=405)
        self.assertNotIn("full_recording_error", report["audio"])
        self.assertIn("full_recording_error", report["control_audio"])
        self.assertTrue(report["control_audio"]["continuous_through_final_original"])
        self.assertIn("envelope_windows", report["audio"])

    def test_selected_dropout_keeps_cadence_mixer_and_playback_checks(self):
        for key, other, options in (("audio", "control_audio", {"preview_skip": 10}),
                                    ("control_audio", "audio", {"control_skip": 10})):
            with self.subTest(key=key):
                report = self.failed_audio_report(**options)
                self.assertEqual(report["matched_original_intervals"], 2)
                self.assertEqual(report["mixer"]["dma"]["samples"], 1)
                self.assertIn("10.000 ms", report[key]["selected_error"])
                self.assertIn("+99.100 ms", report[key]["selected_error"])
                self.assertNotIn("packets", report[key])
                self.assertIn("playback_error", report[key])
                self.assertEqual(report[key]["shutdown"]["fault_counts"]["playback"], 1)
                self.assertIn("playback", report[other])
                self.assertIn("envelope_error", report["audio"])
                self.assertNotIn("envelope_windows", report["audio"])
                self.assertNotIn("quiet_intervals", report["audio"])

    def test_truncated_selected_recording_keeps_gameplay_and_mixer_results(self):
        report = self.failed_audio_report(preview_packets=399)
        self.assertEqual(report["matched_original_intervals"], 2)
        self.assertEqual(report["mixer"]["dma"]["samples"], 1)
        self.assertIn("before final submission", report["audio"]["selected_error"])
        self.assertNotIn("packets", report["audio"])
        self.assertIn("shutdown_error", report["audio"])
        self.assertIn("playback", report["control_audio"])

    def test_envelope_failure_alone_still_fails_run(self):
        report = self.failed_audio_report(invalid_rms=True)
        self.assertIn("invalid packet RMS", report["audio"]["envelope_error"])
        for key in ("audio", "control_audio"):
            self.assertNotIn("full_recording_error", report[key])
            self.assertIn("playback", report[key])

    def test_mixed_cadence_requires_order_and_exact_coverage(self):
        with TemporaryDirectory() as folder:
            control = Path(folder)
            logs = control / "fresh-profile/logs"
            logs.mkdir(parents=True)
            (logs / "session-test.log").touch()
            rows = trace()
            del rows[3:5]
            rows[-1][2] = "0"
            with (control / "display.log").open("w", newline="") as f:
                csv.writer(f).writerows(rows)
            cadence, marks, reference = [], [], []
            source_marks, reference_source = [], []
            result = measure(trace(), 0, 2, cadence=cadence, audio_marks=marks,
                             source_audio_marks=source_marks)
            self.assertEqual(check_cadence_control(
                control, result, cadence, reference, source_audio_marks=reference_source), 2)
            self.assertEqual(marks, [1100, 2100, 1003100])
            self.assertEqual(source_marks, [1000, 2000, 1003000])
            self.assertEqual(reference_source, source_marks)
            self.assertEqual(reference, marks)
            # Swapping the short and long intervals preserves the histogram.
            with self.assertRaisesRegex(ValueError, "offset 1 .*mismatched_offsets=1 last_offset=1 "
                                        "missing=1 first_missing=972000 extra=1 first_extra=486486000"):
                check_cadence_control(control, result, [486000, 486486000, 486972000])
            with self.assertRaisesRegex(ValueError, "count .*missing=0 .*extra=1 first_extra=972000"):
                check_cadence_control(control, result, [*cadence[:2], *cadence[1:]])
            with self.assertRaisesRegex(ValueError, "count .*missing=1 first_missing=972000"):
                check_cadence_control(control, result, cadence[::2])
            with self.assertRaisesRegex(ValueError, "exact original"):
                measure(trace(), 486001, 486972000, guest_ticks=True, cadence=[])

    def test_two_polls_even_when_one_picture_spans_two_fields(self):
        field = 8_108_100
        with TemporaryDirectory() as folder:
            active, control = Path(folder) / "active", Path(folder) / "control"
            for directory in (active, control):
                logs = directory / "fresh-profile/logs"
                logs.mkdir(parents=True)
                polls = logs / "session-test.log"
                lines = [f"[poll410] {field + i * field // 2} 80004000 0050 "
                         "0123456789abcdef fedcba9876543210 0 128 128\n" for i in range(6)]
                polls.write_text("".join(lines), encoding="ascii")
                rows = trace()
                for row in rows:
                    if row[0] == "scheduled_image":
                        row[3] = str(field * (1, 2, 4)[int(row[2])])
                if directory == control:
                    del rows[3:5]
                    rows[-1][2] = "0"
                with (directory / "display.log").open("w", newline="") as f:
                    csv.writer(f).writerows(rows)
            script = Path(__file__).resolve().parents[1] / "scripts/check_preview_pacing.py"
            args = [sys.executable, script, active, "0", "2", "--cadence-control", control,
                    "--poll-control", control]
            run = subprocess.run(args, text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(json.loads(run.stdout)["gameplay_polls"]["matched"], 6)
            strict = subprocess.run([*args, "--original-step", str(field)], text=True, capture_output=True)
            self.assertIn("advanced 16216200 ticks", strict.stderr)
            other = subprocess.run([*args[:-1], active], text=True, capture_output=True)
            self.assertIn("same --cadence-control", other.stderr)
            polls.write_text("".join(lines[:3] + lines[4:]), encoding="ascii")
            missing = subprocess.run(args, text=True, capture_output=True)
            self.assertIn("expected two gameplay polls", missing.stderr)

    def test_gameplay_control_requires_originals_only_and_no_recording(self):
        result = measure(trace(), 0, 1, original_step=486000)
        with TemporaryDirectory() as folder:
            active, control = Path(folder) / "active", Path(folder) / "control"
            for path in (active, control):
                logs = path / "fresh-profile/logs"
                logs.mkdir(parents=True)
                (logs / "session-test.log").write_text("".join(
                    f"[poll410] {tick} 80004000 0050 0123456789abcdef fedcba9876543210 0 128 128\n"
                    for tick in (500000, 700000)), encoding="ascii")
            display = control / "display.log"
            with display.open("w", newline="") as f:
                csv.writer(f).writerows(trace())
            with self.assertRaisesRegex(ValueError, "supplemental submissions in"):
                check_poll_control(active, control, result, 486000)
            rows = trace()
            del rows[3:5]
            rows[-1][2] = "0"
            with display.open("w", newline="") as f:
                csv.writer(f).writerows(rows)
            self.assertEqual(check_poll_control(active, control, result, 486000)["matched"], 2)
            with (control / "fresh-profile/logs/session-test.log").open("a") as f:
                f.write("[gx capture start] requested=1 observed=486000\n")
            with self.assertRaisesRegex(ValueError, "recording enabled"):
                check_poll_control(active, control, result, 486000)

    def test_original_cadence_is_independent_of_game_speed_and_extra_poses(self):
        rows = trace()
        rows[-3][3] = "1002000"  # Exact guest speed despite the long second gap.
        report = measure(rows, 0, 2)
        self.assertEqual(report["guest_speed_percent"], 100)
        self.assertEqual(report["original_intervals"], 2)
        self.assertEqual(report["original_tick_steps"], {486000: 1, 486000000: 1})
        self.assertEqual(measure(rows, 0, 1, original_step=486000)["supplemental"], 2)
        with self.assertRaisesRegex(ValueError, "original 2 advanced"):
            measure(rows, 0, 2, original_step=486000)
        with self.assertRaisesRegex(ValueError, "positive"):
            measure(rows, 0, 1, original_step=0)
        for begin, end in [(486001, 486972000), (486000, 486971999)]:
            with self.assertRaisesRegex(ValueError, "exact original"):
                measure(rows, begin, end, guest_ticks=True, original_step=486000)

    def test_repeated_original_tick_is_reported_without_assuming_a_cadence(self):
        rows = trace()
        rows[6][3] = rows[1][3]
        report = measure(rows, 0, 2)
        self.assertEqual(report["original_tick_steps"], {0: 1, 486486000: 1})
        with self.assertRaisesRegex(ValueError, "advanced 0 ticks"):
            measure(rows, 0, 2, original_step=486000)

    def test_guest_deficit_excludes_catch_up_on_either_side(self):
        rows = trace()
        self.assertIsNone(measure(rows, 0, 1)["largest_guest_deficit"])
        self.assertEqual(measure(rows, 0, 2)["largest_guest_deficit"],
                         dict(first=1, last=2, deficit_us=1000))
        rows[6][3] = str(486000 + 100 * 486 - 1)
        rows[9][3] = str(486000 + 1002000 * 486)
        self.assertEqual(measure(rows, 0, 2)["largest_guest_deficit"],
                         dict(first=0, last=1, deficit_us=900))
        rows[6][3] = str(486000 + 1900 * 486)
        self.assertEqual(measure(rows, 0, 2)["largest_guest_deficit"],
                         dict(first=1, last=2, deficit_us=900))

    def test_capture_clips_streams_and_excludes_restarts(self):
        lines = ["[gx capture start] requested=1 observed=0",
                 "[capture drain] original=3 accepted=3 published=3 queued=0 failed=0",
                 "[gx capture start] requested=1 observed=2430000",
                 "[capture drain] original=8 accepted=3 published=3 queued=0 failed=0"]
        ticks = {i: i * 486000 for i in range(9)}
        originals = list(enumerate([0, 1000, 2000, 4000, 6000, 8000, 9000, 10000, 11000]))
        result = capture_profile(lines, ticks, originals, 2, 7)
        self.assertEqual(result["host_us"], 3000)
        self.assertEqual(result["guest_speed_percent"], 66.667)
        self.assertEqual([span["guest_speed_percent"] for span in result["spans"]], [50, 100])
        self.assertEqual(result["between_recordings"],
                         dict(spans=[dict(first=4, last=5, host_us=2000, guest_speed_percent=50)],
                              host_us=2000, guest_speed_percent=50))
        self.assertEqual(capture_profile(lines, ticks, originals, 5, 7)
                         ["between_recordings"]["spans"], [])
        self.assertIsNone(capture_profile(lines, ticks, originals, 3, 6)["guest_speed_percent"])

    def test_retried_ring_switch_still_requires_exact_tick_and_published_pose(self):
        lines = ["[gx capture start] requested=1 observed=0",
                 "[capture drain] original=1 accepted=1 published=1 queued=0 failed=0",
                 "[gx capture start] requested=1 observed=972000",
                 "[gx retry empty stream] segment=2",
                 "[gx capture start] requested=1 observed=1944000",
                 "[capture drain] original=5 accepted=1 published=1 queued=0 failed=0"]
        ticks = {i: i * 486000 for i in range(6)}
        originals = [(i, i * 1000) for i in range(6)]
        worker = ["[capture segment] worker display offset=1",
                  "[capture segment] worker display offset=5",
                  "[pose worker reused] lane=1 segment=2 pid=123",
                  "[pose producer completed] consumed=1",
                  "[pose supervisor] exited lane=1 retired=0 segment=2"]

        def check(offset, pose):
            return capture_profile(lines, ticks, originals, 0, 5,
                                   streams=([worker], [(2, offset)], [(2, pose, 1)]))

        self.assertEqual(check(3, 5)["streams"][-1]["first"], 5)
        with self.assertRaisesRegex(ValueError, "canceled capture"):
            check(4, 5)
        with self.assertRaisesRegex(ValueError, "outside its recording"):
            check(3, 3)

    def test_empty_retry_requires_unpublished_attempt_and_replacement_drain(self):
        start = "[gx capture start] requested=1 observed=486000"
        retry = "[gx retry empty stream] segment=1"
        packet = "[capture segment] offset=1 first_tick=972000"
        drain = "[capture drain] original=2 accepted=2 published=2 queued=0 failed=0"
        good = [start, retry, start, packet, drain]
        self.assertEqual(measure(trace(), 0, 2, capture=good)["capture"]["host_us"], 1001000)
        for bad in ([start, retry], [retry, start, drain], [start, packet, retry, start, drain],
                    [start, drain, retry], [start, retry + "2", start, drain], good[:-1]):
            with self.assertRaises(ValueError):
                measure(trace(), 0, 2, capture=bad)

    def test_capture_requires_matching_start_and_complete_drain(self):
        start = "[gx capture start] requested=1 observed=486000"
        end = "[capture drain] original=2 accepted=2 published=2 queued=0 failed=0"
        self.assertEqual(measure(trace(), 0, 2, capture=[start, end])["capture"]["host_us"], 1001000)
        for lines in ([start], [end], [start, end, start, end], [start, end.replace("failed=0", "failed=1")],
                      [start, end.replace("published=2", "published=1")],
                      [start, end.replace("original=2", "original=3")],
                      [start.replace("486000", "486001"), end]):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                measure(trace(), 0, 2, capture=lines)

    def test_original_only_runs_respect_selected_boundaries_and_accepted_frames(self):
        rows = trace()
        self.assertIsNone(measure(rows, 0, 1)["longest_original_only"])
        report = measure(rows, 0, 2)
        self.assertEqual(report["extras_per_interval"], {0: 1, 2: 1})
        self.assertEqual(report["longest_original_only"],
                         dict(first=1, last=2, host_us=1001000, guest_ticks=486000000))
        del rows[3:5]
        rows[-1][2] = "0"
        self.assertEqual(measure(rows, 0, 2)["longest_original_only"],
                         dict(first=0, last=2, host_us=1002000, guest_ticks=486486000))
        self.assertEqual(measure(rows, 1, 2)["longest_original_only"], report["longest_original_only"])

    def test_exact_original_boundaries_and_interpolated_cpu(self):
        cpu = [[0, 1, 0, 0, 0, 0], [2000, 1, .002, .001, .001, .001]]
        report = measure(trace(), 0, 1, cpu)
        self.assertEqual(report["guest_speed_percent"], 100)
        self.assertEqual(report["submissions_per_second"], 3000)
        self.assertEqual(report["supplemental"], 2)
        self.assertEqual(report["p99_us"], 400)
        self.assertIsNone(report["slowest_half_second"])
        self.assertEqual(report["cpu_ms_per_guest_second"],
                         dict(producer=1000, compositor=500, workers=1000, combined=2500))

    def test_reports_guest_load_without_counting_previous_poses(self):
        report = measure(trace(), 1, 2)
        self.assertEqual(report["supplemental"], 0)
        self.assertEqual(report["largest_source_gap"], dict(sequence=2, host_us=1001000, guest_us=1000000))
        self.assertEqual(report["max_us"], 1001000)

    def test_catchup_cannot_hide_a_slow_window(self):
        rows = trace()
        rows[6][3] = str(251000 * 486)
        rows[7][3:6] = ["501000", "501100", "501120"]
        rows[9][3] = str(1003000 * 486)
        report = measure(rows, 0, 2)
        self.assertEqual(report["guest_speed_percent"], 100)
        self.assertEqual(report["slowest_half_second"],
                         dict(first=0, last=1, host_us=500000, percent=50))

    def test_busy_optional_requires_confirmed_drop_and_never_counts_as_a_frame(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                if row[1] == "1":
                    index = len(rows)
                    rows.extend([["present_call", 1, 1, 1500, 1520, "887a000a", "8", "0"],
                                 ["pose_present_busy", 1, 1]])
                    continue
                rows.append(["present_call", *row[1:3], row[4], row[5], "00000000",
                             "8" if row[1] != "0" else "0", "0"])
            if row[0] == "live_summary":
                row[2] = "1"
            rows.append(row)
        with self.assertRaises(ValueError):
            measure(rows, 0, 2)
        report = measure(rows, 0, 2, nonblocking_poses=True)
        self.assertEqual(report["busy_pose_drops"], 1)
        self.assertEqual(report["supplemental"], 1)
        self.assertEqual(measure(rows, 1, 2, nonblocking_poses=True)["busy_pose_drops"], 0)
        with self.assertRaisesRegex(ValueError, "require Present telemetry"):
            measure(trace(), 0, 2, nonblocking_poses=True)
        original = next(row for row in rows if row[0] == "present_call")
        original[6] = "8"
        with self.assertRaisesRegex(ValueError, "unexpected nonblocking"):
            measure(rows, 0, 2, nonblocking_poses=True)
        original[6] = "0"
        call, drop = rows[index:index + 2]
        for column, value in ((1, 0), (1, 2), (2, 2), (3, 1110), (4, 1801),
                              (5, "887a0001"), (6, 0), (7, 1)):
            bad = [*call]
            bad[column] = value
            with self.subTest(column=column, value=value), self.assertRaises(ValueError):
                measure(rows[:index] + [bad] + rows[index + 1:], 0, 2, nonblocking_poses=True)
        probe = [["vrr_output"], ["display_refresh_millihertz", "165003"], ["vrr_driver"],
                 ["preview_present_mode"], ["vrr_surface"], ["surface_capability"]]
        interleaved = rows[:index + 1] + probe + rows[index + 1:]
        self.assertEqual(measure(interleaved, 0, 2, nonblocking_poses=True), report)
        for replacement in ([call], [drop], [call, drop, drop], [call, ["pose_present_busy", 2, 1]],
                            [call, *probe, ["submit"], drop]):
            with self.assertRaises(ValueError):
                measure(rows[:index] + replacement + rows[index + 2:], 0, 2, nonblocking_poses=True)

    def test_surface_activity_needs_same_present_window_state(self):
        rows = []
        probes = iter([(1, 1, 0), (None, None, 0), (0, 0, 0), (1, 0, -1), (1, 1, 0)])
        for row in trace():
            if row[0] == "submit":
                shown, focus, status = next(probes)
                rows.append(["present_call", *row[1:3], row[4], row[4], "00000000"])
                if shown is not None:
                    rows.append(["vrr_driver", "in_mode=1", f"shown={shown}", f"foreground={focus}"])
                    rows.append(["preview_present_mode", "fixed", "driver_change=1"])
                rows.append(["vrr_surface", f"status={status}", "active=1"])
            rows.append(row)
        self.assertEqual(measure(rows, 0, 2)["vrr_surface_by_window"], {
            "foreground": {"active": 1}, "unclassified": {"active": 1},
            "hidden": {"active": 1}, "background": {"unknown": 1}})
        self.assertEqual(measure(rows, 1, 2)["vrr_surface_by_window"],
                         {"background": {"unknown": 1}})
        i = next(i for i, row in enumerate(rows) if row[0] == "vrr_surface")
        rows.insert(i, rows[i])
        with self.assertRaisesRegex(ValueError, "duplicate surface probe"):
            measure(rows, 0, 2)

    def test_surface_probe_cost_is_after_present_and_excludes_closing_frame(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                rows.append(["present_call", *row[1:3], row[4], row[4], "00000000"])
                if row[1] == "0":
                    rows.append(["vrr_surface", "status=0", "active=0"])
            rows.append(row)
        report = measure(rows, 0, 1)
        self.assertEqual(report["present_duration"]["max_us"], 0)
        self.assertEqual(report["post_present"]["surface_probe"],
                         dict(count=1, median_us=20, max_us=20, over_3ms=0))
        self.assertEqual(report["post_present"]["ordinary"]["count"], 2)
        self.assertIsNone(measure(rows, 1, 2)["post_present"]["ordinary"])

    def test_original_age_uses_selected_originals_and_present_entry(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                # Large ages on extra draws and the excluded first original.
                if row[2] == "0":
                    row[3] = "200"
                entered = int(row[4]) + (10 if row[2] == "1" else 5)
                rows.append(["present_call", *row[1:3], str(entered), row[5], "00000000", "0", "0"])
            rows.append(row)
        self.assertEqual(measure(rows, 1, 2)["original_present_age"],
                         dict(count=2, median_us=107.5, p95_us=110, max_us=110))
        self.assertNotIn("original_present_age", measure(trace(), 1, 2))

    def test_present_entry_is_distinct_and_requires_complete_success(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                rows.append(["present_call", *row[1:3], row[5], row[5], "00000000", "0", "0"])
            rows.append(row)
        report = measure(rows, 0, 1)
        self.assertEqual(report["present_entry"], dict(p99_us=430, max_us=430))
        self.assertEqual(report["max_us"], 400)
        for i, row in enumerate(rows):
            if row[0] != "present_call":
                continue
            for replacement in ([], [row, row], [[*row[:5], "00000001"]], [[row[0], 9, *row[2:]]],
                                [[*row[:3], 0, *row[4:]]]):
                with self.subTest(i=i, replacement=replacement), self.assertRaises(ValueError):
                    measure(rows[:i] + replacement + rows[i + 1:], 0, 1)

    def test_decode_overlap_uses_call_boundaries_and_whole_sample_counters(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                rows.append(["present_call", *row[1:3], row[4], row[5], "00000000"])
            rows.append(row)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cycles"
            # One sample spans two calls. The last call covers two samples.
            path.write_text("900000,1530500,123,42\n1700000,1810000,7,2\n"
                            "1810000,2200000,93,9\n", encoding="ascii")
            report = measure(rows, 0, 1, decode_path=path)["present_decode_overlap"]
            self.assertEqual(report, dict(total_ns=70500, largest_pair=dict(
                submission=1, overlap_ns=30500, present_us=50, sample_ns=630500,
                sample_cycles=123, sample_gathers=42)))
            with self.assertRaisesRegex(ValueError, "Present telemetry"):
                measure(trace(), 0, 1, decode_path=path)
            path.write_text("1000000,1100000,0,0\n1200000,1499000,0,0\n"
                            "1820000,2100000,0,0\n", encoding="ascii")
            self.assertEqual(measure(rows, 0, 1, decode_path=path)["present_decode_overlap"],
                             dict(total_ns=0, largest_pair=None))
            with self.assertRaisesRegex(ValueError, "coverage"):
                measure(rows, 0, 2, decode_path=path)

    def test_present_duration_counts_only_calls_before_the_closing_original(self):
        rows = []
        for row in trace():
            if row[0] == "submit":
                rows.append(["present_call", *row[1:3], row[4], row[5], "00000000"])
            rows.append(row)
        report = measure(rows, 0, 1)
        self.assertEqual(report["present_duration"],
                         dict(p99_us=50, max_us=50, total_us=90, min_return_to_submit_us=250))
        rows[2][4] = rows[3][5] = "1501"
        with self.assertRaisesRegex(ValueError, "match submission"):
            measure(rows, 0, 1)

    def test_guest_speed_holds_count_lanes_and_intervals_separately(self):
        rows = trace() + [["held_guest_speed", "2", lane] for lane in ("1", "2")]
        self.assertEqual(measure(rows, 1, 2)["guest_speed_holds"], dict(intervals=1, lanes=2))
        self.assertEqual(measure(rows, 0, 1)["guest_speed_holds"], dict(intervals=0, lanes=0))
        for entry in (["2", "1"], ["2", "0"], ["3", "1"]):
            with self.assertRaisesRegex(ValueError, "guest speed hold"):
                measure(rows + [["held_guest_speed", *entry]], 0, 2)

    def test_audio_covers_first_publication_through_final_submit_return(self):
        rows = [dict(qpc_100ns=i * 5_000, frames=24, flags=0, peak=15) for i in range(1, 6)]
        audio = measure(trace(), 0, 1, audio=iter(rows))["audio"]
        self.assertEqual(audio["packets"], 3)
        self.assertEqual(audio["max_packet_error_us"], 0)
        self.assertIn("final original", audio["full_recording_error"])
        self.assertFalse(audio["continuous_through_final_original"])
        # Last source publication is at 2 ms but the submission ends at 2.12 ms.
        truncated = measure(trace(), 0, 1, audio=rows[:3])["audio"]
        self.assertIn("ended before", truncated["selected_error"])
        self.assertNotIn("packets", truncated)
        self.assertFalse(truncated["continuous_through_final_original"])
        with self.assertRaisesRegex(ValueError, "gap at first"):
            measure(trace(), 0, 1, audio=rows[:1] + rows[2:])
        with self.assertRaisesRegex(ValueError, "cover"):
            measure(trace(), 0, 1, audio=rows[2:])
        rows[3]["flags"] = 1
        with self.assertRaisesRegex(ValueError, "discontinuity"):
            measure(trace(), 0, 1, audio=rows)

    def test_audio_must_cover_final_original_return_even_after_selected_interval(self):
        rows = [dict(qpc_100ns=i * 5_000, frames=24, flags=0, peak=15) for i in range(1, 2007)]
        self.assertEqual(measure(trace(), 0, 1, audio=rows)["audio"],
                         dict(packets=3, max_packet_error_us=0))
        # Last packet begins at 1003 ms. Ending at the 1003.2 ms return
        # leaves the return instant outside the half-open packet interval.
        rows[-1]["qpc_100ns"] -= 3000
        result = measure(trace(), 0, 1, audio=rows)["audio"]
        self.assertIn("final original", result["full_recording_error"])
        self.assertFalse(result["continuous_through_final_original"])

    def test_audio_does_not_hide_full_recording_failures(self):
        rows = [dict(qpc_100ns=i * 5_000, frames=24, flags=0, peak=15) for i in range(1, 6)]
        rows.append(dict(qpc_100ns=100_000, frames=24, flags=0, peak=1))
        result = measure(trace(), 0, 1, audio=rows)["audio"]
        self.assertEqual(result["packets"], 3)
        self.assertIn("timing error", result["full_recording_error"])
        self.assertFalse(result["continuous_through_final_original"])
        with self.assertRaisesRegex(ValueError, "reversal"):
            measure(trace(), 0, 1, audio=rows + rows[-2:-1])

    def test_audio_shutdown_gap_preserves_failure_and_checks_entire_prefix(self):
        rows = [dict(qpc_100ns=i * 5_000, frames=24, flags=0, peak=15) for i in range(1, 2008)]
        rows.append(dict(qpc_100ns=10_100_000, frames=24, flags=0, peak=15))
        result = measure(trace(), 0, 1, audio=rows)["audio"]
        self.assertIn("full_recording_error", result)
        self.assertTrue(result["continuous_through_final_original"])
        key = "last_signal_end_relative_to_final_original_ms"
        self.assertEqual(result[key], 7.3)
        rows[-1]["flags"] = 2
        rows[-2]["peak"] = 1
        quiet = measure(trace(), 0, 1, audio=rows)["audio"]
        self.assertEqual(quiet[key], 0.3)
        self.assertIn("timing error", quiet["full_recording_error"])
        del rows[100:110]
        self.assertFalse(measure(trace(), 0, 1, audio=rows)["audio"]["continuous_through_final_original"])

    def test_gameplay_retry_needs_fresh_submissions_from_both_workers(self):
        session = [
            "[inactive gameplay] retiring at original=2",
            "[capture room] return sequence=3 tick=123 room=area01a",
            "[capture room ready] frame=4 room=area01a",
            "[gx pose restart] capture armed at original=5",
        ]
        rows = []
        for i in range(7):
            if i == 3:
                rows.append(["held_room_change", "3"])
            if i == 6:
                rows.append(["pose_stream_restarted", "2"])
            for lane in ([1, 2, 0] if i in (1, 6) else [0]):
                if not lane:
                    rows.extend([["original_grid_slot", i, 3 * i],
                                 ["scheduled_image", "0", i, 486000 * i]])
                t = 1000 * i + (lane or 3) * 100
                rows.append(["submit", lane, i, t, t, t, 0])
        rows.extend([["producer_drained", 7], ["live_summary", 7, 4]])
        result = check_gameplay_retry(iter(rows), session)
        self.assertEqual(result["originals_to_resume"], 3)
        self.assertEqual(result["first_submissions"], [6, 6])
        self.assertEqual(result["recovery"], {
            "originals": 1,
            "largest_source_gap": {"sequence": 6, "host_us": 1000, "guest_us": 1000},
            "max_submission_gap_us": 800,
        })
        workers = [[
            "[capture segment] worker display offset=0",
            "[capture segment] worker display offset=6",
            f"[pose worker reused] lane={lane} segment=2 pid=123",
            "[pose producer completed] consumed=1",
            f"[pose recovery] reader relinquished lane={lane} at sequence=1 segment=2",
        ] for lane in (1, 2)]
        drain = "[capture drain] original=6 accepted=1 published=1 queued=0 failed=0"
        for invalid in ([], [drain, drain], [drain.replace("queued=0", "queued=1")],
                        [drain.replace("failed=0", "failed=1")],
                        [drain.replace("published=1", "published=0")]):
            with self.assertRaisesRegex(ValueError, "capture drain|recorder"):
                check_gameplay_retry(rows, session + invalid, workers)
        with_drain = session + [drain]
        verified = check_gameplay_retry(rows, with_drain, workers)
        tail = rows[:-2] + [
            ["original_grid_slot", 7, 21], ["scheduled_image", "0", 7, 486000 * 7],
            ["submit", 0, 7, 7300, 7300, 7300, 0], ["producer_drained", 8], ["live_summary", 8, 4],
        ]
        with self.assertRaisesRegex(ValueError, "through original 6, but display ended at original 7"):
            check_gameplay_retry(tail, with_drain, workers)
        self.assertEqual(verified["recovery"]["packets_per_worker"], 1)
        for invalid in (workers[0], workers[1][:-1], workers[1][::-1],
                        [line.replace("consumed=1", "consumed=10") for line in workers[1]],
                        [line.replace("segment=2", "segment=3") for line in workers[1]]):
            with self.assertRaisesRegex(ValueError, "worker 2"):
                check_gameplay_retry(rows, with_drain, [workers[0], invalid])
        timed = []
        for row in rows:
            if row[0] == "submit":
                _, lane, seq, source, start, _, late = row
                duration = 10 if seq < 5 else 5
                timed.append(["present_call", lane, seq, start, start + duration, "00000000"])
                row = ["submit", lane, seq, source, start, start + duration, late]
            timed.append(row)
        recovery = check_gameplay_retry(timed, session)["recovery"]
        self.assertEqual(recovery["max_present_gap_us"], 800)
        self.assertEqual(recovery["max_present_duration_us"], 5)
        # A rejected optional pose is not a submission and cannot count
        # toward a successful restart. Both internal measurements must use
        # the same Present validation mode as the main trace.
        nonblocking = []
        for row in timed:
            if row[0] == "present_call":
                if row[2] == 2:
                    nonblocking.extend([["present_call", 1, 2, 2100, 2110, "887a000a", 8, "0"],
                                        ["pose_present_busy", 1, 2]])
                row = [*row, 8 if row[1] else 0, "0"]
            nonblocking.append(row)
        with self.assertRaisesRegex(ValueError, "unsuccessful Present"):
            check_gameplay_retry(nonblocking, session)
        self.assertEqual(check_gameplay_retry(nonblocking, session, nonblocking_poses=True)["recovery"],
                         recovery)
        for invalid in (session[:-1], session + ["[tick start] active=1"],
                        session[:2] + [session[2].replace("01a", "01b")] + session[3:]):
            with self.assertRaises(ValueError):
                check_gameplay_retry(rows, invalid)
        for extra in (["held_restored_clock", 2, 1], ["held_room_change", 4],
                      ["submit", 1, 3, 123, 124, 125, 0]):
            with self.assertRaises(ValueError):
                check_gameplay_retry(rows + [extra], session)
        with self.assertRaisesRegex(ValueError, "stale"):
            check_gameplay_retry([r for r in rows if r[0] != "pose_stream_restarted"], session)
        with self.assertRaisesRegex(ValueError, "worker"):
            check_gameplay_retry([r for r in rows if r[:3] != ["submit", 1, 6]], session)

    def test_host_load_excludes_idle_and_preview_during_slowdown(self):
        rows = trace()
        rows[6][3] = str(251000 * 486)
        rows[7][3:6] = ["501000", "501100", "501120"]
        rows[9][3] = str(1003000 * 486)
        # Two preview CPUs, plus three busy outside CPUs for the first 500 ms.
        cpu = [[1000 + i * 100000, 0, i / 10, i / 20, i / 20, 0,
                i / 10, i / 10, i / 5 + min(i, 5) * .3] for i in range(12)]
        report = measure(rows, 0, 2, iter(cpu))
        load = report["cpu_seconds_per_host_second"]
        self.assertEqual(load["slowest_half_second"],
                         dict(producer=1, compositor=.5, workers=.5, preview=2, outside_preview=3))
        self.assertEqual(load["interval"]["outside_preview"], 1.497)
        self.assertEqual(load["largest_guest_deficit"], load["slowest_half_second"])
        # A short deficit still appears in the timing report, but should not
        # be assigned CPU costs based on a fraction of a polling interval.
        rows[7][3:6] = ["201000", "201100", "201120"]
        rows[6][3] = str(101000 * 486)
        short = measure(rows, 0, 2, cpu)
        self.assertEqual(short["largest_guest_deficit"]["deficit_us"], 100000)
        self.assertNotIn("largest_guest_deficit", short["cpu_seconds_per_host_second"])
        self.assertEqual(report["cpu_ms_per_guest_second"]["combined"], 2000)
        sparse = measure(rows, 0, 2, cpu[:1] + cpu[3:])
        self.assertEqual(sparse["max_cpu_sample_gap_us"], 300000)
        self.assertNotIn("cpu_seconds_per_host_second", sparse)

    def test_invalid_host_samples(self):
        for tail in ([1], [1, 2], [1, 2, 3], [1, 2, 3, 4]):
            with self.assertRaisesRegex(ValueError, "layout"):
                measure(trace(), 0, 1, [[0] * 6, [2000, 0, 1, 2, 3, 4, *tail]])
        with self.assertRaisesRegex(ValueError, "backwards"):
            measure(trace(), 0, 1, [[0] * 8 + [1], [2000] + [0] * 8])

    def test_missing_or_duplicate_records_never_improve_pacing(self):
        for index in range(len(trace())):
            for copies in (0, 2):
                rows = trace()
                rows[index:index + 1] = [rows[index]] * copies
                with self.subTest(index=index, copies=copies), self.assertRaises(ValueError):
                    measure(rows, 0, 2)

    def test_guest_range_uses_only_covered_originals(self):
        rows = trace()
        self.assertEqual(measure(rows, 486001, 486972000, guest_ticks=True), measure(rows, 1, 2))
        for start, end in [(485999, 972000), (486000, 486972001), (486001, 971999)]:
            with self.assertRaises(ValueError):
                measure(rows, start, end, guest_ticks=True)
        rows.insert(5, ["held_restored_clock", "1", "1"])
        rows.insert(5, ["held_restored_clock", "1", "2"])
        with self.assertRaisesRegex(ValueError, "exactly one"):
            measure(rows, 486000, 486972000, guest_ticks=True)
        self.assertEqual(measure(rows, 972000, 486972000, guest_ticks=True), measure(rows, 1, 2))

    def test_guest_interval_rejects_ambiguous_restores_and_unmarked_rewinds(self):
        ticks = [0, 10, 20, 5, 15, 25]
        with self.assertRaisesRegex(ValueError, "exactly one"):
            guest_interval(ticks, {3}, 5, 20)
        with self.assertRaisesRegex(ValueError, "reversed"):
            guest_interval(ticks, set(), 0, 20)
        self.assertEqual(guest_interval(ticks, {3}, 5, 25), (3, 5))
        self.assertEqual(guest_interval([0, 0, 1, 1], set(), 0, 1), (0, 3))

    def test_forward_save_restore_is_also_a_clock_boundary(self):
        rows = trace()
        rows.insert(5, ["held_restored_clock", "1", "2"])
        with self.assertRaisesRegex(ValueError, "restored clock"):
            measure(rows, 0, 2)
        self.assertEqual(measure(rows, 1, 2)["supplemental"], 0)

    def test_reject_clock_reset_and_incomplete_cpu_coverage(self):
        rows = trace()
        rows[9][3] = "0"
        with self.assertRaisesRegex(ValueError, "continuous"):
            measure(rows, 0, 2)
        with self.assertRaisesRegex(ValueError, "cover"):
            measure(trace(), 0, 2, [[1000, 0, 1, 2, 3, 4]])
        with self.assertRaisesRegex(ValueError, "backwards"):
            measure(trace(), 0, 1, [[1000, 0, 1, 2, 3, 4], [2000, 0, 1, 1, 3, 4]])
