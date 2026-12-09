# Performance and runtime evaluation

The first Windows run reached the title screen on an Intel Core i5-11400 and RTX 3060 Ti. The user reported about 17–18 FPS and drops to 5 FPS with audible stutter. The window title can display rendered FPS and game speed separately. `100% speed` means the GameCube clock is advancing normally.

The hybrid build uses a native C module for `main.dol` and falls back for other guest code. The loader plus game module account for about 97,000 and 1,135,000 PowerPC instructions, respectively, before reachability analysis. The engine module, `mgso.rel`, needs a runtime relocation mapping so compiled code executes at the addresses the game actually loaded. Translation alone establishes neither coverage nor correct runtime behavior.

A diagnostic comparison with video and audio output disabled measured a `1.00` median speed over 13 JIT samples and a `0.16` median speed over 9 hybrid C samples. This isolates a significant slowdown to the CPU path for early boot on this machine. The comparison ran while a separate test window was open, so the exact figures need an idle-machine repeat. JIT-only mode is a diagnostic reference for original game timing.

With unused mod callbacks removed, the C module measured `0.34` median speed over 15 samples and `0.33` over 11 samples on repeat. The repeat exited cleanly with a longer shutdown timeout. An experimental LLVM 19 Windows module with the same runtime measured `0.086` over 15 samples and stopped with Windows status `0xC0000409`. The LLVM candidate is excluded from the current build.

Dispatch sampling showed that the GameCube scheduler dominated native dispatch while the dedicated idle thread repeatedly yielded. For USA revision 0, the runtime now calls its existing idle handler after that thread returns from `OSYieldThread`. This advances to the next scheduled hardware event using the original clock. The headless boot comparison measured `0.307` median speed over 23 samples before the idle fix and `0.999` over 20 samples with it, with normal shutdown on both runs. The setting is limited to the supported revision. Both discs share the same DOL.

The staged runtime ran the Disc 1 startup logos and opening video with Vulkan and Cubeb audio. It measured `1.000` median speed, `59.932` video updates per second and `29.984` rendered FPS across 46 samples. Individual clock-speed samples ranged from `0.627` to `1.573` around boot and video transitions. A separate manual test reached the main menu at about 60 FPS with clear audio, then reported frame drops, apparent speed changes and audio stutter during a cutscene. Disc 2 measured `0.999` median speed over 15 headless boot samples and exited normally.

A faster-sampled Disc 1 run with video and audio output disabled measured `1.000` median speed in both CPU modes. The JIT range was `0.976–1.027` over 193 samples and the hybrid range was `0.919–1.100` over 192 samples. These runs cover early boot and the opening video. The worst Vulkan dips were absent in this comparison. The cause of cutscene stutter and the timing of later scenes remain open.

A live Windows capture during the indoor dialogue after the submarine shot measured `21.8–32.0` rendered FPS. The busiest runtime thread was using roughly one full logical core during the worst dips. Windows reported `3.3–6.5%` 3D engine utilization for the game. A later cutscene dropped to `16.7–21.8` FPS with only one game window open and showed the same single-thread saturation.

A headless replay of a local save state from the later cutscene measured `1.000` median speed with the JIT and `0.728` with hybrid native execution over 57 samples per mode. The worst hybrid sample was `0.668`, while the JIT stayed between `1.000` and `1.002`. The scene reproduced the slowdown with no graphics or audio output. A native dispatch profile found repeated data-cache flush and invalidation loops among the busiest sites. Routing those loops to the fallback JIT reduced instruction-level fallbacks from 6.57 million to 0.17 million, with essentially the same median speed of `0.730`.

A replay starting from a later save state in the same cutscene measured `1.000` with the JIT and `0.652` with hybrid execution over 33 samples per mode. The hybrid minimum was `0.552`. Both runs exited normally.

A separate instrumented replay estimated more wall time inside the hybrid fallback JIT than in native dispatch and register-state synchronization combined. The instrumented run was slower, so use the plain replay for speed comparisons. The next CPU investigation is the cost of moving between the native module and the fallback JIT during this scene.

During gameplay with one game window running, 26 live samples ranged from `15.8` to `27.1` FPS. The same runtime thread averaged `99%` of one logical core. Replaying a gameplay save with video and audio output disabled measured `1.000` median speed for the JIT and `0.278` for the hybrid build over 41 samples per mode. The hybrid minimum was `0.171`. This slowdown also affects interactive gameplay and is consistent with the tester's report of slow motion and choppy audio.

Two private x64 experiments bypassed the native-dispatch check for guest addresses above the fixed native code range, then also allowed fallback block linking to those addresses. On the same gameplay state, they measured `0.295` and `0.300` median speed, respectively. Both trials remained far below normal speed and were dropped.

The x64 runtime now allows the fallback JIT to use Dolphin's fast memory mappings. The active CPU core selects the fallback's RAM mapping and forwards memory faults to the existing JIT backpatcher. The hybrid runtime continues to use the game's original timing. In headless replays with video and audio output disabled, the revised build measured `0.647` and `0.671` median speed at two gameplay checkpoints, and `1.004` at the later cutscene checkpoint. The later cutscene stayed within `0.992–1.021` across 33 samples. Repeating the first gameplay checkpoint in the same test session gave `0.332` for the old hybrid runtime, `0.658` with the fix and `1.000` for the JIT reference over 41 samples each. A cold boot on the revised runtime measured `1.000` over 29 samples. Live Vulkan frame pacing and audio at these checkpoints still need verification.

On the first gameplay checkpoint, recompiling the native C module with `-O3 -march=x86-64-v3` moved the median from `0.647` to `0.657` with the fixed runtime. The minimum fell from `0.585` to `0.548`, so the development build keeps its existing compiler settings. A separate experiment to reuse an active CPU timing slice also slowed the gameplay replay when combined with fast memory.

A later gameplay checkpoint ran with Vulkan and normal audio output at a median `45.9` rendered FPS and `0.769` of original game speed over 48 samples. It ranged from `42.1` to `47.7` FPS and `0.706` to `0.801` of original speed. This was a separate checkpoint and provides no matched comparison to the earlier live capture. The telemetry launch disabled automatic controller selection, so the controller test used a regular windowed launch.

The tester reported better pacing, including intervals close to normal speed, with major slowdowns still present. That agrees with the game clock measured during the live checkpoint.

```powershell
python scripts/benchmark_boot.py --data .local/player --runner .local/runtime/moderngekko-run.exe
```

Use an idle machine and the same disc and scene for comparisons. Automated benchmark profiles leave the emulated pads unbound from host devices. Pass `--disc 2 --load-state PATH` for a checkpoint captured on Disc 2. The default headless run isolates the CPU path. `--offscreen Vulkan` (also `--offscreen-vulkan`) exercises rendering without a visible window or audio. `--windowed` adds display presentation and normal audio with Vulkan by default. Pass `D3D` for Direct3D 11 or `D3D12` for Direct3D 12 to either option. `--dual-core` enables separate CPU and video threads in the isolated benchmark profile. Add `--frame-times` to a windowed run for median, 95th-percentile and maximum render and vertical blank intervals after warmup. Runtime presents can include multiple presentations of the same frame. These intervals measure runtime events. Use OS-level tracing to measure when frames reach the display. Generated outputs, logs and capture files stay local.

On Windows, add `--compare-cpu --process-cpu` to replay the same checkpoint in hybrid and JIT-only modes in both run orders. The benchmark samples total process CPU time across all threads. If the replays share a guest clock rate and overlap, `cpu-comparison.json` reports CPU milliseconds, new draws and presentation callbacks per guest second over that common range. Check the draw and present rates alongside CPU cost. A scene change can alter those rates even with the same guest clock. The same sampling option works with the runner, module, backend, scale and threading comparisons.

Use `--compare-fifo-writes --process-cpu` to isolate reduced FIFO writes. The comparison selects separate CPU and video threads with ordinary asynchronous GPU scheduling in both profiles. Synchronized and deterministic modes keep the original watermark updates.

Each status sample includes `host_clock_us`, the host performance clock when the benchmark read that status. On Windows this gives a common clock for comparing the private benchmark log to runtime wait probes and thread snapshots. The field timestamps the sample and does not timestamp individual frames or guest events.

The benchmark reports startup time from process launch to the first poll that observes a running core and an advanced frame counter. For a replay it also reports when the runtime confirms the checkpoint load. A failed load produces no replay samples. Rendered frames and runtime presents use counter changes across the full measurement window, which reduces the effect of the status-file write interval on measured rates. Use these measurements alongside game speed when comparing shader warmup or video backends.

Use `--compare-threading` to run shared and separate CPU/video threads in both orders against the same runner and checkpoint. It defaults to hybrid execution. With `--shader-cache-seed PATH`, every run starts with its own copy of the supplied local `Cache` directory. Seed from a completed run with the same backend and GPU so each case starts with the same pipeline data.

Use `--internal-scale 1 --compare-scale 4` with the same renderer to compare internal resolution in both orders. The speed limit, framebuffer copy mode and window placement use the same settings in all four runs. For a visual test, use `--windowed` with `--window-position X Y`. Windowed benchmarks start at 5% audio volume in their disposable profiles.

Use `--xfb-copies guest-memory` and `--xfb-copies texture-only` on matched runs to measure the cost of framebuffer readback. Without this flag, the benchmark uses the runner's default in its isolated profile.

Use `--load-state PATH` to compare the same scene. Add `--dispatch-samples` to collect native dispatch counts during the replay. Benchmark profiles and logs default to a subdirectory of the system temporary directory. Use `--output PATH` to retain traces elsewhere. One run in a synced workspace failed to replace the test profile's filesystem metadata (`IOS_FS: Failed to rename temporary FST file`). Repeat runs with isolated profiles outside the synced workspace completed successfully.

The benchmark requires both advancing present callbacks and newly drawn frames to report speed and frame-rate statistics. A stalled restore retains its raw status samples. If the renderer keeps presenting the same frame, it reports `presentation_advanced: true` and `drawn_frames_advanced: false` and fails the replay. The summary also reports the longest observed pause and the pause at the end of the window for each counter. Check these when a replay advanced before it froze. The status poll runs about four times per second, so use the interval logs for shorter hitches.

For an order-reversed graphics comparison, pair `--windowed Vulkan` with `--compare-backend D3D`. Use `--offscreen Vulkan` for a headless rendering comparison with audio output disabled. Each leg starts from its own profile. To compare warm runs, pass a `--shader-cache-seed` containing cache files for both backends.

A later Windows test reproduced that warning by holding the existing `fst.bin` without delete sharing. A source handle returned error 32 during an atomic replacement. A destination handle returned error 5. The runtime retries those two errors when committing IOS metadata. Releasing the destination lock after 22 ms let the game boot and shut down normally. Native controls held both kinds of lock through the retry sequence and verified that the existing and temporary files survived. [Windows file sharing](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)

To compare display settings, use `--windowed Vulkan --fullscreen --frame-times` and repeat the same checkpoint with `--internal-scale 1` and `--internal-scale 4`. Fullscreen sets the presentation surface to the current monitor's desktop size. Internal scale controls the GameCube render targets independently. The Windows test runtime opened directly with a 2560 × 1440 client area, restored its windowed geometry, and returned to a 2560 × 1440 client area. Other monitors, DPI settings, HUD placement, and graphics effects remain to be checked.

Use `--compare-module PATH` to compare a native module against the prepared module on the same runner. Add `--module PATH` to supply a different reference. Use `--compare-runner PATH` to compare two runtime executables with the same module. Both comparisons run reference, candidate, candidate, reference in separate profiles. A run that exits before the requested sampling window ends is marked incomplete even if it exits normally.

The summary includes the speed at the fifth percentile and the number of samples below 95% of the original game speed. With `--frame-times`, it also counts render and vertical blank intervals longer than 50 ms. A held scene can suppress duplicate presents while the game clock and vertical blanks continue normally.

Use a regular windowed launch for physical controller checks. `--automation-dir` installs scripted input overrides, including when it is added only to capture timing. During a manual test the launcher detected the XInput pad and assigned it to port 1 after resuming the saved session without those overrides. The tester confirmed that the controller responded, reported around 30 FPS in the replayed cutscene, and saw around 50 FPS in the first 15 seconds of gameplay. The game clock was unavailable in the window title on that build.

The tester subsequently reported gameplay drops. Thirteen nearby live samples ranged from 35.0 to 47.0 rendered FPS while the busiest runtime thread averaged 99.6% of one logical CPU. Six concurrent samples put 3D GPU engine usage between 7.8% and 8.2%. A local save state from that part of gameplay is available for comparing the CPU paths with the same starting state.

A private x64 trial linked fallback JIT blocks directly when the destination could not belong to the fixed native module. The dispatcher still checks destinations inside native code ranges. In the first matched headless replay of the new checkpoint, the reference measured `0.837` median speed and `0.780` minimum speed. The trial measured `1.000` median and `0.999` minimum. Both runs completed 21 samples, recorded native dispatches, and shut down normally. Repeat runs and windowed gameplay are pending.

During a subsequent windowed test of the x64 trial, the tester reported a recurring slowdown in another area and saved a checkpoint there. In 24 nearby samples, the title displayed 53.3–62.4 FPS and game speed as low as 86%. The busiest runtime thread averaged 98.9% of one logical CPU. Nine samples put 3D GPU engine usage between 9.1% and 18.9%. Replaying this checkpoint with output disabled and with offscreen Vulkan can test whether the remaining slowdown requires the renderer.

Replaying the new checkpoint with output disabled measured `0.837` median speed for the reference and `0.998` with fallback linking enabled. The linked build's minimum was `0.956`. With offscreen Vulkan and the same linked build, the median was `0.921` and the minimum was `0.813`. These runs collected 28–29 samples each and shut down normally. The renderer adds enough work in this checkpoint to reproduce part of the live slowdown.

The same Vulkan replay reached `1.000` median speed with separate CPU and video threads. The first 29 samples had a minimum of `0.955`. The full 49-sample run dipped to `0.909` and exited normally. The thread names confirmed that the setting took effect. The separate threads are available in an isolated test profile for live validation.

The tester reported that the separate-thread profile played smoothly in a later live session. A subsequent renderer comparison replayed the same F1 checkpoint with the linked runtime and separate threads, on one machine with a single game process. Two offscreen runs per backend, alternating the order, reached median game speeds of `1.000–1.002`. The lowest sampled speeds were `0.941` for Vulkan and `0.923` for Direct3D 11 across 66 samples per backend.

Both backends ran with sound enabled in the six-second windowed comparison at 640 × 528. Each completed 25 game-speed samples and logged 361 render intervals.

| Backend | Median game speed | Lowest sampled speed | Median render interval | 95th-percentile interval | Longest interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vulkan | 100.0% | 99.6% | 16.683 ms | 17.133 ms | 23.108 ms |
| Direct3D 11 | 100.0% | 98.4% | 16.689 ms | 17.274 ms | 23.072 ms |

Keep Vulkan for the current test profile. This replay covers one gameplay checkpoint at baseline resolution. Longer sessions across cutscenes, room transitions, fresh shader caches, and monitor-native output are still needed. The runtime already enables hybrid ubershaders and shader caching. Compare cold and warm playback before prioritizing shader changes. [Dolphin performance guide](https://dolphin-emu.org/docs/guides/performance-guide/)

The display-patch test runner replayed the same checkpoint with sound enabled for nine seconds per setting on a 2560 × 1440 desktop at 165 Hz. Each run collected 37 game-speed samples and shut down normally.

| Output | Internal scale | Median game speed | 95th-percentile render interval | Longest render interval |
| --- | ---: | ---: | ---: | ---: |
| Fullscreen Vulkan | 1× | 96.2% | 18.932 ms | 24.692 ms |
| Fullscreen Vulkan | 4× | 96.1% | 18.924 ms | 29.495 ms |
| Windowed Vulkan | 1× | 97.2% | 19.950 ms | 29.901 ms |
| Fullscreen Direct3D 11 | 1× | 97.5% | 18.595 ms | 23.961 ms |

The 1× and 4× runs had similar median speed and 95th-percentile render intervals. Both window modes and both backends still showed slowdown in these short runs. Keep the original scale as the default while checking repeatability, remaining CPU and renderer costs, and visual correctness at higher scales.

A pre-patch windowed Vulkan reference reached 99.7% median speed with an 18.37 ms 95th-percentile render interval. Rebuilding the display patch without the JIT timing probe gave 99.0% and 22.15 ms in the same windowed replay. The rebuilt runner reached 97.2% and 19.13 ms in fullscreen at 4×. These short runs still show pacing dips and warrant repeated comparisons before qualifying the display change for wider testing.

In a later interactive test at 4× fullscreen, the tester reported slow motion. Live samples showed 85–94% game speed with the busiest thread using roughly one logical CPU. The tester's replay was restarted at the same checkpoint at 1× fullscreen. A later interactive sample ranged from 91% to 100%, with 18 of 19 samples at 97% or better. These captures include live input and cover different intervals after loading. Longer matched captures are needed to measure how much of the slowdown comes from rendering at higher scale.

After the tester reported minimizing and restoring, Windows reported a maximized window with a menu and a 2556 × 1345 client area on the 2560 × 1440 desktop. The profile still requested 1×. The renderer recalculates the internal scale on resize only in its automatic scale mode. This observation verifies the smaller presentation area. A controlled minimize and restore is needed to identify how fullscreen was left. A new local save state from this session is available for matched replays.

Three controlled minimize and restore cycles on the same display retained the exact 2560 × 1440 fullscreen client area at 4× internal scale. This test used the Windows minimize command and restore API. The earlier transition to a maximized window remains unexplained.

At the new F1 checkpoint, the display runner reached 79.7% median speed with graphics and audio disabled. The JIT reference reached 100.0% under the same conditions. The display runner was missing the earlier fallback block-linking change. Rebuilding with that change produced the following results over the same eight-second span, using separate CPU and video threads and 33 game-speed samples per run.

| Test | Before linking | With linking | Render interval at the 95th percentile |
| --- | ---: | ---: | ---: |
| Graphics and audio disabled | 79.7% | 98.6% | — |
| Vulkan fullscreen at 1× | 82.1% | 95.0% | 23.54 → 20.32 ms |
| Vulkan fullscreen at 4× | 82.6% | 98.6% | 23.00 → 19.36 ms |

The rebuilt runner exited normally in each replay and in a cold Disc 1 boot at 100% median speed. The 1× run still had a 137 ms render interval. These brief runs identify a CPU improvement. Repeat across longer replays before drawing conclusions about scale or worst-case pacing.

A 25-second replay of the same checkpoint with graphics and audio disabled measured 99.9% median game speed and a 90.3% minimum for the linked hybrid runtime. The JIT reference measured 100.0% median speed with a 99.9% minimum. Each mode completed 101 samples.

The linked runtime also replayed the checkpoint in fullscreen Vulkan with audio enabled for 30 seconds per configuration. Each run completed 120 or 121 game-speed samples and shut down normally.

| CPU and video threads | Internal scale | Median game speed | Lowest sampled speed | 95th-percentile render interval | Longest render interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Separate | 1× | 99.9% | 94.5% | 18.09 ms | 491.75 ms |
| Separate | 4× | 99.9% | 95.7% | 18.29 ms | 489.18 ms |
| Shared | 4× | 99.9% | 70.3% | 20.30 ms | 425.75 ms |

Each separate-thread run logged one render interval exceeding 40 ms at about the same time. Vertical blank intervals continued and peaked at about 30 ms. The gap appears at both tested scales. The separate-thread profile improves the sampled speed floor in this scene. Compatibility in later scenes and audio under load still need testing before changing the default.

The matched JIT reference also logged a 502 ms render interval while maintaining 99.3% or better game speed. An isolated hybrid replay with duplicate framebuffer presentation enabled recorded 1,801 presents for 1,801 vertical blanks, and its longest render interval was 26.59 ms. The default separate-thread run recorded 1,773 presents for 1,802 vertical blanks. The half-second gap came from the renderer skipping identical framebuffers. Leave that optimization enabled so the runtime sends new frames as the game produces them.

On a saved dialogue scene, headless hybrid and JIT replays produced exactly the same 907,088 overlapping DSP stereo sample frames, spanning 28.322 seconds. The replays used the original guest clock and captured audio before it reached the Windows output backend. The hybrid sampled speed reached a low of 92.4% while the PC was in use during testing.

A matched Windows process loopback test replayed the saved dialogue scene in windowed Vulkan at 4× internal resolution. Each run captured about 18 seconds of Cubeb output and shut down normally. Windows reported no packet discontinuities or timestamp gaps larger than 2 ms. At least 21.26 seconds of the captured guest DSP output matched the JIT reference sample for sample in each hybrid run. [Windows application loopback capture](https://learn.microsoft.com/en-us/samples/microsoft/windows-classic-samples/applicationloopbackaudio-sample/)

| CPU mode | Threads | Median game speed | Lowest sampled game speed |
| --- | --- | ---: | ---: |
| JIT | Shared | 100.0% | 99.7% |
| Hybrid | Shared | 100.2% | 90.6% |
| Hybrid | Separate | 100.3% | 98.6% |

The shared-thread hybrid run still dipped below full speed. Listening for repeated or distorted audio under sustained load remains open.

The in-game Digital Camera wrote a valid photo after enabling external framebuffer copies to guest memory. A separate dock replay tested this option at 4× internal resolution with offscreen Vulkan and separate CPU and video threads. The four runs compared both settings in both orders. Median game speeds were 92.4–94.1% with the default and 96.7–96.8% with photo capture enabled. This single checkpoint showed no slowdown from the option. Its cost in other scenes and graphics backends is unmeasured.

## Late-game replays

Dev.14 replayed the Tower A alarm and ensuing guard activity, the Hind fight, and the Underground Passage flashback. Each run used an isolated Windows profile, Vulkan at 4× internal resolution, and Cubeb output. Tower A used 12-second windows and the other scenes used 22-second windows. All eight runs exited normally. Windows reported zero packet discontinuities and zero gaps over 2 ms between packets with valid timestamps. The capture measures packet delivery and cannot establish audible quality while the game clock slows.

| Scene | CPU mode and threading | Median game speed | Lowest sampled speed | 95th-percentile render interval | 95th-percentile vertical blank interval |
| --- | --- | ---: | ---: | ---: | ---: |
| Tower A alarm | Hybrid, shared | 76.2% | 72.5% | 24.26 ms | 24.22 ms |
| Tower A alarm | Hybrid, separate | 77.2% | 72.6% | 25.39 ms | 25.18 ms |
| Hind fight | Hybrid, shared | 100.0% | 98.7% | 17.74 ms | 16.69 ms |
| Hind fight | Hybrid, separate | 100.0% | 92.3% | 17.55 ms | 16.70 ms |
| Hind fight | JIT, shared | 100.0% | 100.0% | 16.74 ms | 16.69 ms |
| Underground Passage flashback | Hybrid, shared | 100.0% | 95.9% | 66.74 ms | 20.36 ms |
| Underground Passage flashback | Hybrid, separate | 100.0% | 93.0% | 66.77 ms | 20.41 ms |
| Underground Passage flashback | JIT, shared | 100.0% | 99.9% | 66.74 ms | 16.69 ms |

The flashback had nearly identical render intervals at the 95th percentile in every run, including the JIT reference at full speed. The Tower A slowdown persisted in the latter part of the replay with either threading setting.

Separate-thread headless runs of the same Tower A checkpoint reached median speeds of 81.8% with output disabled, 80.4% with offscreen Vulkan at 1×, and 78.9% with offscreen Vulkan at 4×. JIT reached 100% with output disabled and with offscreen Vulkan at 4×. Each run completed 49 samples. The hybrid CPU path accounts for most of the observed slowdown in this replay.

A separate symbolized run with output disabled collected 579 instruction-pointer samples from the busiest thread. The runner accounted for 373 samples and the compiled boot module for 135. Among named runner functions, the static recomp run loop had 85 samples, its instruction-cache invalidation handler had 44, and native address resolution and its lookup helper had 51. The JIT block-cache invalidation function had 22. These are starting points for profiling repeated invalidations and address lookup before changing frame timing.

### Cache invalidation and dispatch

The runtime now forwards the physical and effective addresses from each translated cache invalidation to the fallback JIT. Fixed-address modules use one native chunk lookup. Invalidations outside the span of the compiled chunks skip the native range search. Invalidations that touch compiled code still trigger revalidation before its next native dispatch.

The Tower A comparison used the same Disc 2 checkpoint and compiled boot module with fresh profiles, separate CPU and video threads, and 49 samples per run. Each row contains two runs per build, with the order reversed for the second pair.

| Output | Dev.14 median game speed | Patched median game speed | Dev.14 lowest sample | Patched lowest sample |
| --- | ---: | ---: | ---: | ---: |
| Graphics and audio disabled | 70.5%, 80.1% | 100.1%, 99.8% | 61.5%, 67.1% | 79.0%, 92.6% |
| Offscreen Vulkan at 4×, audio disabled | 75.2%, 77.2% | 99.9%, 98.2% | 67.0%, 70.9% | 93.0%, 75.3% |

All eight replays shut down normally. Each recorded 20 chunk verifications, six invalidations that marked chunks for revalidation, and the same single chunk rejected for a guest-code hash mismatch.

Both discs completed fresh headless boots at 100% median game speed and shut down normally. In a separate Disc 1 test, the one-chunk module for the game's virtual-memory region executed 6,702 native dispatches. The same module with a deliberately wrong expected hash was rejected and executed zero native dispatches. Both runs advanced at 100% median speed with JIT fallback available.

A later Windows trace compared each rejected 4 KiB chunk with its bytes from the locally prepared executable. Each disc rejected the same chunk five times on boot. One pair of checks saw identical bytes, and the other checks saw the game replace four instruction words in stages. The failed hash calculations took 15 µs in total on Disc 1 and 16 µs on Disc 2. Both Vulkan boots advanced more than 180 presents at the original guest clock and shut down with native dispatch and zero counted interpreter fallback steps. The validation remains in place, since it detects actual code changes and accounts for little measured boot time.

The windowed Tower A comparison used Vulkan at 4×, Cubeb, an 80 ms audio buffer and DSP dumping. Windows process loopback recorded 18 seconds of audio per run with zero packet discontinuities in all four runs. The patched runner still slowed below real time.

| CPU and video execution | Dev.14 median speed | Patched median speed | Dev.14 render interval p95 | Patched render interval p95 |
| --- | ---: | ---: | ---: | ---: |
| Shared thread | 74.7% | 89.9% | 26.00 ms | 22.19 ms |
| Separate threads | 75.9% | 95.9% | 25.26 ms | 21.05 ms |

A separate windowed 4× Vulkan run with the default shared-thread configuration, Cubeb and DSP dumping disabled reached 91.7% median game speed and 84.5% at its lowest sample. Its 95th-percentile render interval was 21.44 ms across 989 intervals. The next performance target is the remaining windowed slowdown with normal audio and graphics enabled.

### Windowed Tower A follow-up

In a windowed 4× Vulkan profile, 150 of 574 instruction-pointer samples landed in the compiled boot module. The busiest named runtime functions included the native run loop (36 samples), instruction fallback (33) and cache invalidation (20). The sampler suspended the CPU thread to read its instruction pointer, so speed readings from this run are excluded from the comparison.

The first trial sent native data-cache flushes directly through the static recomp cache. Each replay used the same Disc 2 state, shared CPU and video execution, Cubeb output, and 18 seconds of samples. The second pair reversed the run order.

| Runner | Median game speed | Lowest speed sample | Render interval p95 | Longest render interval |
| --- | ---: | ---: | ---: | ---: |
| Dev.15 | 88.7%, 92.7% | 70.9%, 83.2% | 22.29, 20.60 ms | 49.88, 45.55 ms |
| Direct cache hook trial | 94.6%, 92.4% | 80.2%, 78.9% | 20.71, 20.84 ms | 39.27, 108.57 ms |

JIT-only reached 100.0% median speed and a 99.8% minimum with the original shared-thread 4× Vulkan and audio settings. The hybrid trial reached 95.3% median at 1× Vulkan, 89.8% at 4× Direct3D 11, and 99.3% with separate CPU and video threads at 4× Vulkan. The separate-thread run still dipped to 92.2%. These controls point to the hybrid CPU path as the remaining bottleneck in this replay.

The next build checks native chunk coverage and the fallback JIT's physical cache-line bitset for data-cache operations when accurate data-cache emulation is disabled. The runtime translates the address first and forwards lines that can affect either code cache to the invalidation path.

Two alternating comparisons used the normal shared-thread window at 4× Vulkan with Cubeb and DSP dumping disabled. Each run completed 72 or 73 samples and shut down normally.

| Runner | Median game speed | Lowest speed sample | Render interval p95 | Longest render interval |
| --- | ---: | ---: | ---: | ---: |
| Dev.15 | 94.2%, 91.3% | 88.1%, 86.9% | 19.38, 20.95 ms | 40.62, 43.35 ms |
| Filtered cache hook | 99.9%, 99.2% | 89.6%, 95.2% | 18.66, 18.91 ms | 36.02, 36.46 ms |

Both patched runs reached near-normal median speed. Their speed floors still varied across runs. All four runs recorded 20 native chunk verifications, six invalidations that marked chunks for revalidation, and the same single guest-code hash mismatch.

The patched Hind fight replay reached 100.0% median game speed and a 99.5% minimum in the same windowed configuration. A separate Tower A capture with DSP dumping and an 80 ms audio buffer recorded 17.99 seconds of Cubeb output with zero packet discontinuities. That instrumented run reached 96.3% median game speed and dipped to 83.1%.

### Sustained dev.16 replays

The packaged runtime replayed the Heliport checkpoint on Disc 1 for 75 seconds and the Tower A alarm checkpoint on Disc 2 for 90 seconds per configuration. Each run used a 4× Vulkan window and Cubeb with the default 80 ms audio buffer. DSP dumping was off. The checkpoints ran with neutral scripted input. All four runs exited normally and Windows loopback recorded zero packet discontinuities.

| Scene and CPU setting | Median game speed | Speed p05 | Lowest speed sample | Render interval p95 | Longest render interval | Longest vertical blank interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Heliport, hybrid shared | 100.0% | 100.0% | 98.0% | 17.37 ms | 25.37 ms | 25.01 ms |
| Tower A, hybrid shared | 96.3% | 89.2% | 71.9% | 20.38 ms | 476.26 ms | 48.85 ms |
| Tower A, hybrid separate | 100.0% | 97.8% | 92.1% | 18.08 ms | 483.82 ms | 42.07 ms |
| Tower A, JIT shared | 100.0% | 100.0% | 99.5% | 17.23 ms | 492.66 ms | 28.04 ms |

The Tower A JIT replay reached the Continue screen. The first 3,600 reported frame advances, before the late transition, took 63.21 seconds with shared-thread hybrid execution, 60.21 seconds with separate threads, and 60.19 seconds with JIT. The shared-thread hybrid recorded 84 of 251 samples below 95% game speed during that prefix. The separate-thread hybrid recorded six of 240, and JIT recorded zero of 239. The game-speed drops occur during gameplay with both the scene and output settings matched.

The half-second render gap occurred in all three Tower A configurations. A matched JIT repeat with duplicate framebuffer presentation enabled recorded 5,412 render intervals and 5,412 vertical blank intervals. The longest render interval fell from 492.66 ms to 32.74 ms, with game speed at 100.0% median in both runs. Windows loopback again recorded zero packet discontinuities. The large gap measures duplicate framebuffer suppression during the transition.

A separate host capture started 32.5 seconds into the Tower A replay at 92.6% sampled game speed. Of 768 instruction-pointer samples on the busiest thread, 237 landed in the compiled boot module. Named runtime functions included the native run loop (67), instruction fallback (38), and two register-state synchronization functions (40 combined). Use these counts to target generated code and transitions between CPU paths. The sampler paused the CPU thread to collect each instruction pointer.

### Register synchronization

A dev.16 process logged about 75 million native bursts across startup and the 90-second shared-thread Tower A replay. Each burst copies the guest register state into and out of the compiled module. The x64 trial packs or unpacks two paired floating-point registers at a time with SSE2 and gets the timebase and its cycle remainder from one tick sample. Disassembly confirmed vector shuffles in both directions. The two synchronization routines measured about half the combined reference size through their next symbol boundaries.

The packaged dev.16 runner and the candidate each completed two 90-second Tower A replays in alternating order. Both used shared threads, fresh profiles, 4× Vulkan and normal Cubeb audio. Each run collected 360 speed samples and exited normally.

| Runner | Median game speed | Speed p05 | Lowest sample | Samples below 95% | Vertical blank interval p95 | Longest vertical blank interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dev.16 | 96.8%, 94.5% | 82.0%, 87.1% | 69.9%, 76.8% | 125, 204 | 21.82, 21.68 ms | 47.60, 47.70 ms |
| Register sync trial | 98.8%, 98.6% | 86.4%, 85.7% | 62.1%, 60.3% | 65, 68 | 20.62, 20.96 ms | 47.60, 103.24 ms |

The candidate registered fewer samples below 95% in both comparisons. Its lowest speed samples and one vertical blank interval were worse. Sustained game speed improved in this replay, and the isolated pacing dips still need investigation.

A round-trip test preserved all 65,536 test lane values, including NaN payloads and signed zeros. Headless Tower A trace and DSP captures varied between trials. The first candidate dump differed after 4.371 seconds of DSP audio, and two runs of the dev.16 reference also had different native traces. A repeated candidate run matched all 273 comparable dispatch records from the first dev.16 run, including the guest timebase and downcount. Its 22.333 seconds of overlapping DSP audio also matched sample for sample.

### Shader cache and isolated hitches

Standalone startup set the user path and enabled shader caching. A fresh profile lacked the parent cache directory. The Vulkan renderer tried to create the shader subdirectory with a single-directory operation, and the pipeline UID cache could not open its file in the missing parent. Startup now creates the full shader cache path before initializing the renderer.

The regular runner created six Vulkan cache files and a pipeline UID cache on a fresh profile. A second launch using the same directory read 34 saved pipeline UIDs. Both launches shut down normally.

Three 90-second, shared-thread Tower A diagnostic runs used the same instrumented dev.17 build, 4× Vulkan and normal audio. The first used an untouched profile. The second started with an empty cache directory and wrote about 11.6 MB of cache files. The third seeded a fresh profile with those files.

| Shader cache | Median game speed | Speed p05 | VBlank interval p95 | Longest VBlank interval | VBlank intervals over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Missing directory | 100.0% | 92.0% | 18.76 ms | 55.63 ms | 1 |
| Empty writable cache | 95.9% | 83.5% | 21.85 ms | 90.10 ms | 5 |
| Populated cache | 100.0% | 90.4% | 19.39 ms | 73.66 ms | 1 |

The populated cache had fewer long intervals than the empty cache in this pair. The missing-directory run also had one long interval. These runs establish the persistence bug and show run-to-run variation in the remaining hitches.

During the warm run's 73.66 ms VBlank gap, presentation ran for 55.6 ms and the same thread spent 55.4 ms inside a Vulkan fence wait. The traced shader compile and native cache-reset events occurred outside that gap. A separate diagnostic run sampled the emulation thread in Windows' Ready state inside two gaps of about 40 ms. The snapshots identify periods when the thread was runnable and cannot measure the full time it spent waiting to run. Identify the work behind the Vulkan fence and keep checking scheduling gaps under normal playback.

Two further 90-second warm-cache Tower A runs used 4× Vulkan and normal audio. The probe distinguished fence waits for descriptor and command buffer reuse, synchronous submissions, upload buffers, and readbacks. Both runs reached 100.0% median game speed and shut down normally. The longest VBlank intervals were 34.43 and 78.91 ms. The second run's 78.91 ms gap had no overlapping probe event and Windows reported no additional emulation-thread CPU time during the gap. The only Vulkan fence waits of at least 5 ms in either run were synchronous staging-texture flushes during startup, before the measured segment. The origin of the earlier presentation fence wait remains open.

Four matched 70-second Tower A runs used the same dev.18 diagnostic runner, Disc 2 checkpoint, warm cache, windowed 4× Vulkan and Cubeb audio. Each run collected 281 speed samples and shut down normally.

| Run order | Median game speed | Speed p05 | Samples below 95% | VBlank interval p95 | Longest VBlank interval | VBlank intervals over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Shared | 100.1% | 91.2% | 33 | 19.84 ms | 51.23 ms | 1 |
| Separate | 100.0% | 89.9% | 22 | 19.32 ms | 99.93 ms | 7 |
| Separate | 100.0% | 95.8% | 11 | 19.08 ms | 41.23 ms | 0 |
| Shared | 100.0% | 93.9% | 24 | 19.65 ms | 39.11 ms | 0 |

Separate threads yielded fewer samples below 95% in both run orders. One separate-thread run had seven VBlank intervals over 50 ms in a single burst about 55 seconds after loading the checkpoint. No traced Vulkan wait overlapped the burst. The launcher still defaults to shared threads. A Windows scheduling trace that covers a reproduced burst would help distinguish host scheduling from untraced blocking in the runtime.

### Windows scheduling

Windows Performance Recorder could not start the system CPU trace from the test account. A local sampler queried the game threads about every 2.57 ms. The median query took 10–20 µs. The sampler recorded whether a thread was running, ready for a processor, or waiting. These snapshots cannot establish the duration of an individual wait. [Microsoft thread state definitions](https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.threadstate)

Four 85-second shared-thread Tower A replays used the same dev.18 diagnostic runner, warm cache, 4× Vulkan and Cubeb audio. For the middle two runs, the test raised just the combined CPU and video thread from normal to above-normal priority. All four exited normally.

| Thread priority | Median game speed | Speed p05 | Samples below 95% | VBlank interval p95 | Longest VBlank interval | VBlank gaps of at least 30 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal | 99.6% | 83.3% | 120 of 340 | 22.20 ms | 48.45 ms | 13 |
| Above normal | 100.0% | 85.6% | 56 of 340 | 20.63 ms | 35.59 ms | 6 |
| Above normal | 89.8% | 80.6% | 209 of 340 | 23.57 ms | 32.80 ms | 6 |
| Normal | 94.3% | 79.8% | 183 of 340 | 23.02 ms | 60.07 ms | 22 |

The thread was ready in 89 of 408 snapshots during gaps of at least 30 ms at normal priority, compared with 5 of 129 at above-normal priority. In both priority trials the longest gaps were shorter. Sustained speed varied, including an 89.8% median on the second above-normal replay. This limits the priority result to isolated stalls on this machine. [Microsoft scheduling priorities](https://learn.microsoft.com/en-us/windows/win32/procthread/scheduling-priorities)

A separate normal-priority replay triggered an instruction-pointer sample after sustained slowdown, at 85.1% game speed. Of 766 samples from the busiest host thread, 228 landed in the native game module and 391 in the runtime. The busiest named runtime functions were the instruction fallback hook (67), the native execution loop (54) and the two register synchronization routines (33 combined). Disassembly placed 27 of the hook samples in the code for translating data-cache flush addresses and checking the JIT block cache. The sampler briefly paused the thread for each snapshot, so these counts locate the hot path without measuring the cost of individual instructions.

### Cache-flush address translation

Upstream Dolphin's x64 JIT checks the translated block cache before invoking invalidation. It can also combine a known cache-flush loop when the instruction sequence and cycle budget permit it. The native runtime invokes a hook per flush, so the first trial reduces the cost of that hook using the runtime's existing instruction address table. Changing the loop itself would require validating its cycle and interruption behavior. [Dolphin x64 cache instruction implementation](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/Core/PowerPC/Jit64/Jit_LoadStore.cpp)

The candidate uses the current instruction BAT table to translate cache-flush addresses with a mapped entry. Translation-disabled addresses are already physical. Addresses that miss the table still use the general MMU. The same block-validity checks and invalidation calls receive the translated address. The guest cycle charge is identical.

Four 70-second runs replayed Tower A with warm shader caches, shared CPU and video threads, windowed 4× Vulkan and Cubeb audio. All four exited normally.

| Run order | Median game speed | Speed p05 | Samples below 95% | VBlank interval p95 | Longest VBlank interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dev.18 | 97.3% | 82.9% | 115 of 280 | 22.21 ms | 48.73 ms |
| Candidate | 100.0% | 100.0% | 0 of 281 | 17.09 ms | 34.68 ms |
| Candidate | 100.0% | 99.1% | 3 of 281 | 17.62 ms | 31.84 ms |
| Dev.18 | 100.0% | 99.1% | 1 of 281 | 17.78 ms | 26.51 ms |

The first dev.18 run reproduced sustained slowdown. The second dev.18 run reached full median speed and had the shortest maximum VBlank interval in the group. The two candidate runs reached full median speed, with some variation in the lowest speed samples and longest gaps.

A diagnostic build compared every 64th cache-flush lookup against the original MMU path. The Heliport and Tower A replays matched on 3,295,835 sampled lookups, of which 3,293,252 used an instruction BAT mapping and 2,583 reported an invalid address. Both replays exited normally. Page-table misses still call the original translator.

Four 36-second, headless Tower A replays measured Windows CPU time on the emulation thread per recorded video update. In the first run order the cost fell from 16.906 to 16.178 ms per update. In the reverse order it fell from 16.647 to 16.012 ms. That frees about 4% of the thread's CPU budget in this checkpoint. The original 59.94 Hz video timing gives a wall-time budget of about 16.68 ms per update. The headless runs isolate CPU cost from window presentation.

A follow-up cached the fallback JIT block-cache pointer to avoid a virtual call in the data-cache flush hook. Four matched 36-second headless Tower A runs measured 15.517 and 15.410 ms per recorded video update for dev.19 and 15.503 and 15.359 ms for the candidate. All four reached 100% median game speed. The difference was at most 0.051 ms per update and did not justify adding lifecycle state to the hot path.

### x64 condition-register synchronization

The runtime converts Dolphin's eight internal condition-register fields to the packed PowerPC value during native register synchronization. The x64 patch packs four fields at a time using SSE2. The packed value matched the scalar rules on one million test inputs covering full-width values and zero, sign and low-word edge cases.

In four matched 36-second headless Tower A replays, CPU cost per video update fell from 15.675 to 15.197 ms in the first run order and from 15.474 to 15.259 ms in the reverse order. All runs reached 100% median game speed. The Disc 1 Underground Passage dialogue replay produced 23.448 seconds of sample-identical overlapping DSP audio on the reference and candidate, and both shut down normally. These tests establish the x64 CPU saving on this machine. Display pacing still needs separate measurement.

#### Eight-field SSE2 packing trial

A fresh 4× OpenGL Tower A profile used the dev.135 executable code with a matching symbol map. Of 641 instruction-pointer snapshots, 63 landed in the native dispatch loop, 38 in the instruction fallback hook, 20 in register synchronization and nine in the packed condition-register read. The sampler briefly suspended the emulation thread and also captured time waiting in Windows.

A private SSE2 trial packed all eight fields together and simplified the positive-value test. It matched the scalar conversion for 2,065,536 packed inputs covering all guest field encodings, full-width random values and sign and low-word edge cases. In a short single-core microbenchmark, it took 3.87–3.97 ns per conversion and the current code took 3.99 ns.

Two opposite-order pairs per scene ran offscreen with separate CPU and video threads on two logical processors from distinct i5-11400 cores and the local RTX 3060 Ti. Every replay restored its checkpoint, executed native code with zero interpreter fallback steps, and shut down normally.

| Checkpoint and backend | Aligned guest time | Change in process CPU time | Change in emulation-thread CPU time | Longest VBlank interval, current / trial |
| --- | ---: | ---: | ---: | ---: |
| Tower A, 4× Direct3D 11 | 20.70 s | −4.2%, −0.2% | −4.9%, +1.6% | 106–200 ms / 122–326 ms |
| Ocelot, 1× Vulkan | 26.14 s | −4.7%, −5.4% | +0.3%, −1.8% | 25–37 ms / 28–29 ms |

The trial held 98.69–100.04% of normal game speed in Tower A and 100.31–100.43% in Ocelot. Both Tower A pairs matched at least 24.58 seconds of aligned DSP output. One Ocelot pair matched all 29.67 aligned seconds. The other differed on 289 sample frames over 14.92 ms and matched an earlier control for all 28.90 aligned seconds. Most of the Ocelot CPU saving was outside the emulation thread. The runtime keeps the current conversion pending a repeatable CPU-thread gain and better Tower A pacing.

#### Unrolling x64 paired-register transfers

An x64 trial transferred eight floating-point registers per synchronization loop iteration. Each register pair used the same SSE2 unpack operations as before. A compiled check compared both directions and a round trip across 100,000 complete register files. Every lane bit matched, including signed zero and NaN payloads. Two versions of the unrolled loop produced identical compiled instructions.

Two opposite-order pairs per scene used one logical processor on each of two i5-11400 cores, 1× offscreen rendering on the RTX 3060 Ti, and the same cache, cache batching and reduced-polling settings. The readings cover 17.95 aligned guest seconds at Tower A and 17.63 in Ocelot.

| Scene and backend | Process CPU ms per guest second, control → updated | Emulation-thread cycles saved by pair |
| --- | --- | --- |
| Tower A, Direct3D 11 | 907 → 896 and 910 → 898 | 1.6% and 0.5% |
| Ocelot, Vulkan | 749 → 746 and 851 → 753 | 2.2% and 9.2% |

The slower Ocelot control held 97.63% game speed and had three VBlank gaps above 50 ms, including a 252.52 ms gap. Its paired saving includes that run-to-run variation. The updated runs held 99.38–99.47% game speed with no samples below 95% and no VBlank gaps above 50 ms. All eight replays dispatched native code with zero interpreter fallback steps and shut down normally. Every pair matched its full aligned DSP overlap, at least 21.38 seconds. These runs measure renderer and guest timing on the local machine.

The regular Windows build compiled the trial, and the source audit matched 40 pinned checkouts and their patches. A second comparison disabled both optional CPU settings. With 11.91 aligned guest seconds in Tower A, process CPU cost rose from 1,415 to 1,445 ms per guest second in one pair and from 1,288 to 1,375 in reverse order. The longest VBlank intervals rose from 42.94 to 89.53 ms and from 23.42 to 80.39 ms. The trial held 99.85–100.40% game speed. The regular source keeps the original loop because both stock-settings Tower A comparisons took more CPU and had longer stalls.

The stock-settings Ocelot trial used 816 ms of CPU per guest second, compared with 832 in its control. Both recordings matched earlier controls across the full available overlap, at least 15.76 seconds, with the two previously observed audio variants. Both Tower A pairs matched at least 15.60 aligned DSP seconds exactly. All stock-settings runs restored the checkpoint, dispatched native code with zero interpreter fallback steps and shut down normally. [Earlier Ocelot audio comparison](PERFORMANCE.md#gpu-texture-decoding-in-the-ocelot-encounter)

#### Skipping redundant x64 floating-point control writes

A private build compared the full host MXCSR register with the value requested by the guest before writing it. The comparison includes the exception flags, which the current code clears when applying a mode. A native check covered every writable 16-bit MXCSR value on the i5-11400, all four guest rounding modes and both non-IEEE mode settings. All 524,288 results matched the existing setter. A short microbenchmark of repeated identical modes varied by run order. Alternating modes took about 3.4 ns per call in the trial and 3.0 ns in the control.

Two opposite-order 1× offscreen Direct3D 11 Tower A pairs used the same cache, optional cache batching and reduced polling in both profiles, and one logical processor on each of two physical cores. Over 17.78 aligned guest seconds, process CPU cost rose from 942 to 964 ms per guest second and from 916 to 948 in reverse order. Emulation-thread cycles rose 2.8% and 5.0%. All four replays stayed at 99.66–99.93% guest speed and matched at least 21.42 seconds of aligned DSP audio in each pair.

Two opposite-order 1× offscreen Vulkan Ocelot pairs used the same CPU limit. Over 17.92 aligned guest seconds, process CPU cost fell from 746 to 714 ms per guest second and from 745 to 730 in reverse order. Emulation-thread cycles changed by less than 1.0% in both pairs. All four Ocelot runs held 99.28–100.58% guest speed and each pair matched at least 21.65 seconds of aligned DSP audio. All eight replays recorded native dispatch with zero interpreter fallback steps and shut down normally. The runtime keeps the existing setter because the trial consistently increased emulation-thread cost in Tower A.

### Dev.19 packaged gameplay and audio

The initial dev.19 package reused an object file that still contained the cache verifier. After forcing a rebuild, the staged runner and its startup logs no longer contained the verifier. The following runs use the rebuilt package.

Four 22-second saved-scene replays used shared CPU and video threads, 4× Vulkan, Cubeb, and Windows per-process loopback capture. Each run had zero reported audio packet discontinuities and zero timestamp gaps over 2 ms among packets with valid timestamps. All four exited normally.

| Scene | Median game speed | Speed p05 | Minimum sampled speed | Longest VBlank interval | Audio packets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Tower A alarm | 100.0% | 92.89% | 85.55% | 37.47 ms | 2,199 |
| Underground Passage flashback | 100.0% | 99.77% | 96.48% | 32.59 ms | 2,200 |
| Hind fight | 100.0% | 100.0% | 99.99% | 23.49 ms | 2,199 |
| Hind fight repeat | 100.0% | 100.0% | 100.0% | 20.27 ms | 2,199 |

The 69.05 ms VBlank gap seen in the initial Hind fight capture did not recur in these two replays. The flashback had a 66.75 ms 95th-percentile render interval while its video updates continued at a median interval of 16.68 ms. The earlier JIT reference had a similar render interval in this scene. Tower A still had short drops in sampled game speed. The loopback checks measure audio delivery, and listening tests under sustained load remain open.

Three 75-second Tower A replays used the rebuilt package, warm shader caches, a Vulkan window and normal audio. The first run overlapped the end of a package-digest check, so the 1× replay was repeated after the check finished. All runs used shared CPU and video threads and exited normally.

| Internal scale in run order | Median game speed | Speed p05 | Samples below 95% | Longest VBlank interval | VBlank intervals over 50 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1× | 100.0% | 96.8% | 8 of 301 | 56.04 ms | 2 |
| 4× | 100.0% | 97.6% | 7 of 301 | 40.19 ms | 0 |
| 1× repeat | 100.0% | 98.1% | 5 of 300 | 43.92 ms | 0 |

The short speed drops persisted at both scales. This run order shows that a long gap can occur at 1× and leaves the effect of resolution on worst-case pacing open.

### Dev.19 scheduling at default internal resolution

Five 75-second Tower A diagnostic replays used the current runtime, a warm Vulkan shader cache, 1× internal resolution and normal audio. The Windows sampler queried the combined CPU and video thread every 2.57–2.58 ms. Runs 3 and 4 raised only that thread to `THREAD_PRIORITY_ABOVE_NORMAL`. All five reached 100% median game speed and shut down normally. [Windows scheduling priorities](https://learn.microsoft.com/en-us/windows/win32/procthread/scheduling-priorities)

| Run | Thread priority | Speed p05 | Samples below 95% | Longest VBlank interval | Traced VBlank gaps of at least 30 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Normal | 96.2% | 11 of 300 | 42.37 ms | 14 |
| 2 | Normal | 99.5% | 3 of 300 | 38.63 ms | 6 |
| 3 | Above normal | 99.4% | 4 of 301 | 31.68 ms | 2 |
| 4 | Above normal | 100.0% | 1 of 301 | 25.39 ms | 0 |
| 5 | Normal | 100.0% | 0 of 301 | 26.72 ms | 0 |

In the first two runs, 47 of 202 snapshots during the traced gaps showed the thread ready to run. Outside those gaps, 155 of 58,983 snapshots showed the thread ready. None of the long gaps overlapped a traced Vulkan wait, shader compile, cache reset or throttle oversleep. This supports a scheduling contribution to some hitches. The snapshots cannot establish how long each scheduling delay lasted, and the 56 ms gap from the earlier packaged run did not recur in this diagnostic series.

Both above-normal trials had shorter maximum VBlank intervals than the first two normal runs. The final normal control was within 1.33 ms of the shortest maximum and had the fewest speed drops. The release profile uses normal priority. A priority change needs validation under sustained mixed workloads and on another Windows system.

### Dev.20 Tower A graphics backends

Three 75-second replays used dev.20, the same Disc 2 Tower A alarm state, shared CPU and video threads, a 4× window and Cubeb audio. The Intel i5-11400 and GeForce RTX 3060 Ti ran each backend with a populated shader cache. All three runs completed at 100% median game speed and shut down normally.

| Backend | Speed p05 | Lowest speed sample | Samples below 95% | Render interval p95 | Longest VBlank interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vulkan | 98.1% | 81.4% | 7 of 301 | 22.11 ms | 43.74 ms |
| Direct3D 11 | 99.6% | 97.3% | 0 of 301 | 17.58 ms | 34.19 ms |
| Direct3D 12 | 99.7% | 96.6% | 0 of 301 | 17.37 ms | 25.88 ms |

The 25-second cache-building replays also reached 100% median game speed with zero samples below 95% on both Direct3D backends. Those sampling windows began after startup. Warm Direct3D 12 reached the first observed running frame in 25.81 seconds. These results cover one checkpoint on one graphics card.

The dev.21 Direct3D 11 setting also passed two 22-second windowed replays at 4× with Cubeb and a warm shader cache. The Disc 1 Underground Passage flashback reached 100.0% median and 96.9% minimum game speed. The Disc 2 Hind fight reached 100.1% median and 99.7% minimum. Windows loopback reported zero packet discontinuities and zero gaps over 2 ms among packets with valid timestamps in both captures. Both runs shut down normally.

### Profile-guided C module compilation

Clang 23.1.1 instrumented the boot module using `-fprofile-generate`. Three 24-second training replays covered the Dock, Tower A and the Underground Passage flashback. I merged the profiles with the bundled `llvm-profdata` and compiled the same generated C with `-fprofile-use`. The profile, generated sources and modules stayed local. [Clang profile-guided optimization](https://clang.llvm.org/docs/UsersManual.html#profile-guided-optimization)

Eight headless replays used the dev.22 runtime and shared CPU and video threads. The Windows sampler measured emulation-thread CPU time per video update. Each pair reversed the run order. All eight runs reached 100% median game speed and shut down normally.

| Checkpoint | Measured window | Reference → PGO, reference first | Reference → PGO, PGO first |
| --- | ---: | ---: | ---: |
| Tower A | 36 s | 14.977 → 14.346 ms (4.2% lower) | 14.829 → 14.429 ms (2.7% lower) |
| Heliport, excluded from training | 30 s | 11.611 → 11.281 ms (2.8% lower) | 11.487 → 11.148 ms (3.0% lower) |

Separate headless replays matched the standard module sample for sample across 26.493 seconds of dialogue DSP output and 26.508 seconds of Hind fight DSP output. The disc streaming tracks also matched over their overlapping durations. The optimized DLL grew from 9,711,616 to 10,122,752 bytes.

The measurements isolate CPU cost on this machine. Easy Setup builds the standard module. The profile-guided build requires separate training and a second compilation.

### Native chunk lookup allocation

The runtime sizes the chunk lookup to the last mapped chunk. Existing bounds checks send addresses beyond the lookup to the usual fallback. The supported boot module uses 401,984 bytes for the lookup, down from 25,165,824 bytes. The experimental boot-plus-REL module uses about 11.64 MiB less for that lookup.

Four 32-second headless Tower A replays reached 100% median game speed with clean shutdown. Emulation-thread CPU cost ranged from 15.74 to 15.83 ms per video update across both builds. A separate Heliport replay with each runner recorded native dispatch inside the extended virtual memory region of the experimental module. Both full-module runs were below full game speed.

### Runtime launch inspection

The prepared launcher supplies an explicit native module. The runner now leaves full game and asset inspection to runtime creation on that path. Module discovery, netplay and builds with compile-time pinned checks still inspect before selecting or checking a module. Isolating this change reduced Disc 1 headless startup from 23.56 seconds to 12.54–12.57 seconds and Disc 2 from 24.31–24.56 seconds to 13.03–13.04 seconds.

Caching each asset's relative path before sorting avoids repeated filesystem resolution in the comparator. On Windows the scan also uses the operating system's SHA-256 provider when available, with the portable implementation retained as a fallback. Both retail asset manifests matched the original scan exactly. Tests also compared 13 synthetic file sizes, empty files, filenames containing non-ASCII characters and nested trees created in different orders. A standalone scan went from 11.79–11.88 seconds to 2.35–2.51 seconds in the order-reversed comparison. [Windows SHA-256 API](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcrypthash)

Paired runs on the same prepared data used dev.22 and the combined candidate. Startup measures process creation through the first poll that observes an advancing frame. Each pair reversed the run order. All headless runs reached 100% median game speed over the five-second sample and shut down normally.

| Disc and renderer | Dev.22 | Combined candidate |
| --- | ---: | ---: |
| Disc 1, Null | 24.06–24.56 s | 4.02–4.31 s |
| Disc 2, Null | 26.59–26.82 s | 4.27 s |
| Disc 1, offscreen Vulkan, warm shader cache | 24.31–27.32 s | 5.02–5.77 s |

The candidate also booted through normal module discovery and through the `STATICRECOMP_MODULE` override. Unreadable assets, malformed boot metadata and a missing game root still failed with the invalid-game exit code. An unavailable explicit module failed with the module initialization exit code.

### Dev.23 checkpoint replays

The updated benchmark waited for restoration to finish on the CPU thread. A truncated state and a tagged Disc 2 state on Disc 1 each produced zero replay samples. The tagged state loaded successfully on Disc 2. The sustained replays below used dev.23, the matching Disc 2 checkpoints, a warm cache for each backend and shared CPU and video threads. Both restored their checkpoint before sampling, used 4× offscreen rendering and exited normally.

| Checkpoint | Backend | Window | Drawn frames per second | Game speed median / minimum | Samples below 95% speed |
| --- | --- | ---: | ---: | ---: | ---: |
| Tower A alarm | Direct3D 11 | 65 s | 59.61 | 100% / 76.8% | 14 / 261 |
| Vulcan Raven fight | Vulkan | 35 s | 59.05 | 100% / 55.8% | 5 / 141 |

These runs cover different scenes, so a matched replay is needed to compare the backends. The short dips at both checkpoints remain open.

An instrumented runtime measured eight vertical blank gaps of at least 30 ms in a repeat of Tower A at 4× offscreen Direct3D 11. The longest was 38.44 ms. Windows sampled the shared CPU and video thread as running or ready throughout these gaps. The disc read, shader and Direct3D wait probes reported no events during those gaps.

The 4× offscreen Vulkan Raven replay measured 118 vertical blank gaps of at least 30 ms. All 118 overlapped waits to reuse an upload buffer. The longest gap was 52.87 ms and included 37.74 ms in the buffer wait, almost all inside the Vulkan fence call. The renderer's offscreen path skips the regular windowed backbuffer submission. This makes GPU submission cadence a variable in offscreen comparisons. The user's visible window pauses require separate validation.

### Offscreen Vulkan submission

In four warm 28-second Raven replays at 4×, the vertex upload buffer accounted for all instrumented reuse waits. Two runs used the original submission cadence and two submitted GPU work once per new frame, with the order reversed for the second pair. Every run restored the checkpoint, held 100% median game speed and shut down normally.

| Replay | Vertex upload waits of at least 5 ms | Vertical blank gaps of at least 30 ms | Longest gap |
| --- | ---: | ---: | ---: |
| Reference first | 95 | 96 | 73.07 ms |
| Candidate second | 0 | 2 | 34.25 ms |
| Candidate first | 0 | 1 | 32.57 ms |
| Reference second | 95 | 95 | 50.23 ms |

The automation status also formerly reported the internal presenter sequence number, which could advance twice within one present. The updated runner counts completed guest present callbacks directly. Estimates from the older counter measure changes in that sequence number. Rendered frame rate uses the separate unique-frame counter.

The regular build, with the submission change and no diagnostic probes, held 100% median game speed in a 35-second Raven replay at 4× and a 12-second dialogue replay at 1×. It counted 59.64 drawn frames and present callbacks per second in the fight and 30.05 per second in dialogue. Both restored their checkpoints before sampling and shut down normally.

At 4× offscreen Vulkan, the updated runner produced 23.07 seconds of sample-identical DSP audio against the reference in dialogue and 24.14 seconds in the Raven fight. A second unchanged reference ran under overlapping host compilation load and produced a shorter matching interval. The updated build matched that entire interval in each scene, 18.26 and 18.50 seconds respectively. These are guest PCM comparisons. Windows audio output is measured separately.

The dev.25 package also ran both checkpoints in normal windows with warm caches, 4× internal resolution and sound output disabled. Both confirmed the checkpoint load before sampling and shut down normally.

| Checkpoint | Backend | Window | Median game speed | Samples below 95% speed | Maximum render / vertical blank interval |
| --- | --- | ---: | ---: | ---: | ---: |
| Vulcan Raven fight | Vulkan | 38 s | 100% | 0 / 153 | 28.85 / 25.79 ms |
| Tower A alarm | Direct3D 11 | 45 s | 100% | 4 / 181 | 39.15 / 33.35 ms |

### Cold Direct3D 11 shader startup

Four clean-cache Disc 1 starts at 4× reached the first advancing frame in 29.20–29.59 seconds with automatic shader worker selection. Limiting shader precompilation to six workers took 30.64–30.88 seconds in the same order-reversed comparison. A warm Direct3D 11 run reached the first advancing frame in 4.77 seconds. The automatic worker count stays selected.

### Dev.25 Tower A with Windows audio

Both windowed runs restored the same Disc 2 Tower A alarm checkpoint before sampling. They used 4× internal resolution, warm shader caches, shared CPU and video threads, and Cubeb with an 80 ms audio buffer. Windows process loopback captured 54.99 seconds of game audio per run. Both captures contained 5,496 audible packets and reported zero packet discontinuities or timestamp gaps above 2 ms. Both runs shut down normally.

| Backend | Median / minimum game speed | Samples below 95% speed | Maximum render / vertical blank interval |
| --- | ---: | ---: | ---: |
| Vulkan | 100% / 86.09% | 12 / 220 | 41.01 / 49.75 ms |
| Direct3D 11 | 100% / 97.40% | 0 / 220 | 38.75 / 30.53 ms |

The comparison covers one matched run per backend on a GeForce RTX 3060 Ti. Listening quality and the cause of the short Vulkan dips still need separate checks.

### Dev.28 Tower A after a clean source build

All four windowed replays restored the same Disc 2 Tower A checkpoint and ran for 35 seconds at 4× with Cubeb and shared CPU and video threads. The comparison reversed the order of the two backends. Each leg used its own profile and started with the same dev.25 shader cache seed. All four runs reached 100% median game speed and exited normally.

| Backend and order | Minimum game speed | Samples below 95% | Maximum render / vertical blank interval |
| --- | ---: | ---: | ---: |
| Vulkan first | 99.7% | 0 / 141 | 35.27 / 21.60 ms |
| Direct3D 11 second | 99.7% | 0 / 140 | 38.70 / 22.13 ms |
| Direct3D 11 first | 99.8% | 0 / 141 | 39.16 / 22.71 ms |
| Vulkan second | 99.7% | 0 / 140 | 36.32 / 22.13 ms |

Vulkan reached the first advancing frame in 4.26–4.52 seconds. Direct3D 11 took 24.29–24.72 seconds and regenerated its shader files. The old Direct3D 11 cache header contained a fallback version string. The new runtime records the RecompCore Git revision, and its disk cache requires the revision to match. Frame sampling started after startup and checkpoint restore. These results cover the same checkpoint and graphics card as the dev.25 comparison.

Two further 20-second Direct3D 11 runs seeded from the regenerated dev.28 cache reached the first advancing frame in 5.02 and 5.27 seconds. Both held 100% median speed with zero samples below 95% and normal shutdown. The longer startup was confined to rebuilding the imported Direct3D 11 cache in this test.

### Dev.28 headless CPU samples

An MSVC map build replayed the same Tower A checkpoint headlessly for 25 seconds in both JIT and hybrid modes. Both held 100% median game speed. A 12-second instruction-pointer capture began seven seconds after the checkpoint loaded. Of 765 snapshots in the hybrid run, 184 landed in the native game module. The runner's instruction fallback hook accounted for 64, the native run loop for 53, and register synchronization for 28. The same sampler captured 375 snapshots in `ntdll.dll` out of 764 in the JIT run. The counts include waits and pauses from sampling and locate CPU paths for follow-up.

### Fixed cache-loop routing

Two heavily used boot-code routines handle GameCube cache maintenance. The regular hybrid path previously entered the native dispatcher and instruction fallback hook repeatedly during these loops. A private runtime trial let x64 JIT blocks link within two fixed fallback routines. Linked exits still return to the runtime dispatcher for destinations that can execute native code.

| Checkpoint | Matched frames | Reference → candidate, reference first | Reference → candidate, candidate first |
| --- | ---: | ---: | ---: |
| Disc 2 Tower A | 1,668 | 15.751 → 12.937 ms/frame | 15.506 → 12.829 ms/frame |
| Disc 1 Heliport | 1,501 | 11.805 → 12.176 ms/frame | 11.837 → 12.201 ms/frame |

All eight headless replays held 100% median game speed and shut down normally. Tower A's CPU cost per frame fell by 17.3–17.9%. Its reference sessions logged about 357 million instruction fallback hook calls each. The candidate logged about 0.52 million each and continued to dispatch native code. Heliport cost rose by about 3.1%, with every speed sample at 100%.

The integrated runtime produced 28.744 seconds of DSP audio identical to dev.28 in Tower A and 28.729 seconds in the Hind fight. Both disc-audio tracks were silent throughout the captures. A packaged test reused a prepared dev.28 install and restored the Tower A checkpoint. It logged 475,945 instruction fallback hook calls with the range profile and 103,101,473 with the diagnostic override disabling the ranges. Both runs advanced at least 600 post-load present callbacks with native dispatch and shut down normally.

The dev.29 candidate also completed two 81-second windowed 4× replays with Cubeb. Windows process loopback captured 75.000 seconds of audio per run. All 7,500 packets per capture contained signal and reported zero discontinuities or timestamp gaps over 2 ms.

| Checkpoint | Backend | Median / lowest game speed | Samples below 95% | Longest vertical blank interval |
| --- | --- | ---: | ---: | ---: |
| Disc 2 Vulcan Raven | Vulkan | 100% / 99.4% | 0 / 324 | 20.93 ms |
| Disc 1 Underground Passage flashback | Direct3D 11 | 100% / 88.3% | 31 / 324 | 44.07 ms |

Thirty of the 31 flashback speed dips fell in the same ten-second portion of the replay. The flashback includes a sequence at roughly 30 rendered frames per second and later gameplay. Game-speed and vertical-blank measurements show the host pacing separately from how often the scene produces a different frame.

Four further 81-second Direct3D 11 replays at 4× compared dev.28 with the dev.29 range profile in both run orders. Dev.28 had 3 and 7 samples below 95% speed. The range profile had 18 and 30. All four held 100% median game speed, and all speed dips occurred in the same portion of the restored scene. The range profile is opt-in through `--experimental-cache-loops` while the flashback regression is investigated.

### Flashback CPU load

Five 56-second diagnostic replays restored the same flashback checkpoint. Windows thread CPU time was measured within the matched guest-frame interval containing the dips. All runs used shared CPU and video threads on the i5-11400 and reached 100% median game speed.

| Build and settings | Shared thread CPU time as a share of wall time | Samples below 95% in the affected interval |
| --- | ---: | ---: |
| Dev.28, Direct3D 11 at 4× | 97.9% of wall time | 2 / 44 |
| Dev.29 range profile, Direct3D 11 at 4× | 98.3% | 22 / 44 |
| Private dispatch trial with the range profile, Direct3D 11 at 4× | 99.0% | 9 / 43 |
| Dev.29 range profile, Direct3D 11 at 1× | 98.4% | 8 / 43 |
| Dev.29 range profile, Vulkan at 4× | 97.8% | 9 / 43 |

A separate dev.28 MSVC map run sampled the host instruction pointer for 11 seconds starting 40 seconds after the checkpoint loaded. Of 698 snapshots, 280 landed in the native game module and 278 in the runner. The runner samples included 44 in register synchronization and 42 in the native run loop, chunk lookup and dispatch checks. These are snapshots of the busiest thread, including waits.

Two early flashback restores with separate threads acknowledged the state and then produced zero new present callbacks over 56 seconds. The same early stall reproduced in a short Direct3D 11 JIT-only run and in a Vulkan hybrid run. Separate-thread Direct3D 11 booted and advanced normally without a restore. A short Direct3D 11 run that waited for 240 present callbacks before requesting the restore advanced for its full 14-second sample. The two shared-thread comparisons both advanced and completed the full replay.

With the same delayed restore in both modes, all four 56-second Direct3D 11 replays at 4× completed at 100% median game speed. The shared runs had 6 of 450 samples below 95% and a maximum vertical blank interval of 50.20 ms. The separate runs had 5 of 449 below 95% and a maximum interval of 33.77 ms. A stack snapshot from an early JIT-only stall placed the CPU thread in the vertical-blank throttle's Windows precision timer. The video thread was waiting for FIFO work.

The emulated clock continued advancing at the expected rate in the stalled run. Disabling the precision timer reproduced the stall. The graphics FIFO read position stayed fixed with an interrupt pending, and exposing duplicate presentations showed zero newly drawn frames. The trace captured the video thread queueing a new command processor interrupt after the graphics state was loaded and before the timing queue was replaced. The restore discarded the event, leaving its pending flag set. The fix holds FIFO command processing during the complete state transfer, with graphics-thread state callbacks still enabled. It preserves both the CPU's running or paused state and the interrupts stored in the checkpoint.

Dev.30 restored the flashback at the first observed present with separate CPU and video threads on Direct3D 11 (hybrid and JIT-only) and Vulkan (hybrid). A shared-thread Direct3D 11 hybrid control also completed. All four 11-second replays rendered about 36 new frames per second, reached 100% median game speed, had zero of 178 samples below 95%, and shut down normally. Offscreen Vulkan also passed 20 resume and reload cycles at the Dock in each thread mode. The regular launcher still uses shared threads.

An order-reversed comparison then ran the same early restore for 60 seconds per leg at 4× on Direct3D 11 with the normal hybrid module. All four legs reached 100% median game speed and approximately 36.6–36.8 newly drawn frames per second. Windows process loopback collected approximately 54 seconds of audible Cubeb output per leg, with zero packet discontinuities and zero valid timestamp gaps above 2 ms. The shared runs had seven of 482 samples below 95% speed and the separate runs had zero of 482. Separate threads reduced the longest vertical blank gap from 43.46 to 35.09 ms and the total number of rendered-frame intervals above 50 ms from 371 to 245. Both modes still had a longest rendered-frame interval around 84 ms. Other gameplay and renderer checkpoints still need comparison before a default change.

Three gameplay checkpoints also restored early and ran for 33 seconds at 4× in each thread mode. Tower A and the Heliport used Direct3D 11. The Raven fight used Vulkan. All six replays reached 100% median game speed with zero of 798 samples below 95%. Windows loopback captured 27 seconds per replay with zero packet discontinuities or valid timestamp gaps above 2 ms. The longest rendered-frame interval in Tower A fell from 39.94 to 33.58 ms with separate threads. The Raven and Heliport maxima stayed below 24 and 19 ms respectively. Shared threads remain the default pending playthrough validation.

Four 54-second flashback replays compared dev.31's normal hybrid path with the same runner in JIT-only mode, using shared threads and 4× Direct3D 11. The comparison reversed the run order. All four held 100% median game speed. The hybrid runs had eight of 432 samples below 95% and a longest vertical blank interval of 41.81 ms. JIT-only had zero of 434 and a longest interval of 34.02 ms. The residual dips tracked the hybrid path in this replay. The comparison did not isolate a specific native function or transition.

A private dev.32 runtime trial moved the cycle-budget check ahead of the fast native dispatch lookup, so the final dispatch of a timing slice could skip that lookup. Both runners reached 100% median game speed in four order-reversed 54-second flashback replays. The reference had seven of 433 samples below 95% speed and the trial had seven of 434. Both had longest vertical blank gaps around 40–42 ms. The package uses the original dispatch ordering.

Two instrumented 54-second replays counted native execution bursts, fallback JIT entries, instruction fallback calls and code verification events against the emulated clock. In the flashback, native bursts rose from about 907,000 per guest second in seconds 5–15 to 1.56 million per guest second in seconds 43–53. JIT entries rose from about 899,000 to 1.55 million per second. There was no new code verification or invalidation during either measured interval. A separate entry sample recorded 1,628 of 3,803 late flashback samples at three paired-single vector routines for subtraction, scaling and dot products. Tower A stayed near 884,000–916,000 bursts per second while running about 12.1 million instruction fallback calls per second. The two scenes stress different parts of the hybrid path.

An order-reversed trial kept those three vector routines in the JIT, with the rest of the native module active. Four 51-second Direct3D 11 flashback replays at 4× held 100% median speed. The reference recorded three of 410 samples below 95% speed and a 41.21 ms maximum vertical blank gap. The trial recorded zero of 410 and a 37.11 ms maximum. All four 25-second Tower A controls at the same settings held 100% median speed, with zero of 404 samples below 95%. The trial still rendered the flashback's longest new-frame intervals at about 84 ms.

The headless flashback repeats produced about 34–60 new frames per second with the Null renderer while both builds held 100% median game speed. The runs reached different portions of the rendered workload at the same frame count, so the comparison used the windowed results for pacing. The regular module retains native execution for the vector routines.

An instrumented Direct3D 11 replay at 4× logged guest framebuffer timestamps and host receipt times for each video field. In JIT-only mode, all 13 host intervals of at least 80 ms between new framebuffers corresponded to five guest fields, or 83.42 ms. In hybrid mode, 10 of 11 corresponded to five fields, and one corresponded to four fields (66.73 ms) with additional host delay. Original framebuffer cadence accounts for most of the long gaps. The separate vertical blank and game-speed metrics continue to measure host pacing.

### Fallback JIT dispatch

The fixed-module x64 dispatcher can skip the C++ native-code callback for guest addresses outside the validated code bounds. Addresses within the bounds still check module coverage and verification. Modules with relocated code or host-call hooks use the existing dispatcher path. The range is derived from the loaded module and does not depend on game addresses embedded in the runtime.

Four order-reversed 49-second Direct3D 11 flashback replays at 4× held 100% median game speed. The reference recorded 13 of 393 samples below 95% with a 90.7% speed floor. The candidate recorded zero of 391 with a 97.1% floor. Both runners still recorded maximum gaps between newly rendered frames of about 84 ms.

The four 23-second Tower A comparisons used the same settings and held 100% median speed with zero of 372 samples below 95%. The longest vertical blank was 23.93 ms across the reference runs and 25.81 ms across the candidate runs.

Four 20-second Heliport comparisons on Direct3D 11 and four 20-second Raven comparisons on Vulkan also held 100% median speed. The eight runs had zero of 648 samples below 95%, with all vertical blank intervals shorter than 20 ms.

In a longer 54-second flashback replay, the candidate held 100% median speed and recorded four of 217 samples below 95%, with a 94.1% floor. Windows process loopback captured 48 seconds of audible Cubeb output, with zero reported packet discontinuities or valid timestamp gaps above 2 ms.

### Dev.33 late Disc 2 replays

Three isolated dev.33 launches each loaded a USA Very Easy practice save through the in-game card menu. The REX and Liquid fights and the Escape Route all responded to analog input and advanced 441–442 rendered frames after the input sequence began. The Escape Route replay crossed a doorway. All three retained Disc 2, preserved their card save byte for byte and shut down normally. [Practice-save source](https://www.speedrun.com/mgstts/resources)

The packaged runner restored a checkpoint from each launch and sampled 33 seconds at 4× with shared threads and Cubeb. All three held 100% median game speed, with zero of 399 samples below 95%. Windows process loopback recorded 27 seconds of audible audio per scene with zero packet discontinuities or valid timestamp gaps above 2 ms.

| Starting checkpoint | Renderer | Newly drawn frames per second | Longest vertical blank |
| --- | --- | ---: | ---: |
| REX | Direct3D 11 | 58.68 | 18.79 ms |
| Liquid | Vulkan | 59.85 | 17.18 ms |
| Escape Route | Direct3D 11 | 59.83 | 17.28 ms |

### Dev.44 final-pursuit replays

These windowed Disc 2 replays started from the same checkpoint after the second tunnel gate. They used 4× internal resolution, shared CPU and video threads, accurate framebuffer copies and a seeded shader cache.

| Runner and renderer | Replay length | Median game speed | Samples below 95% | Longest vertical blank | Exit |
| --- | ---: | ---: | ---: | ---: | --- |
| Dev.42 Direct3D 11 | 55 s | 100% | 17/220 | 61.52 ms | Normal |
| Dev.42 Vulkan initial run | 55 s | 127.1% | 3/221 | 55.15 ms | Forced after stop timeout |
| Dev.42 Vulkan order-reversed controls | 42 s each | 100% each | 9/338 | 61.61 ms | Both normal |
| Dev.44 Vulkan title-queue candidate | 42 s each | 100% each | 2/338 | 65.54 ms | Both normal |
| Dev.45 Vulkan with throttle diagnostics | 55 s | 100% | 14/221 | 55.87 ms | Normal |

The four order-reversed replays each included a gap of about 3.56 seconds between newly rendered frames while guest timing kept advancing. Windows process loopback captured 36 seconds of audible output in each replay with zero reported packet discontinuities or timestamp gaps above 2 ms. The longer Direct3D 11 and Vulkan replays recorded about 49 audible seconds each with the same loopback result.

The initial Vulkan trace confirmed faster-than-normal guest progression for tens of seconds. The stop command was processed, but the runner did not exit. A separate Win32 fixture reproduced a title update blocking its caller when the window thread had stopped dispatching messages. Posting the update to the window thread resolved the fixture. The paired game replays did not reproduce either symptom, and the cause of the speed excursion remains open.

Dev.45 reported a 486 MHz throttle limit throughout the 55-second replay. Its 49-second audio capture reported zero packet discontinuities or timestamp gaps above 2 ms. In two separate 31-second replays, both JIT-only and hybrid execution recorded a 3.56–3.58 second gap between new draws while guest time advanced, with 100% median game speed across each replay. The JIT-only run had zero of 125 samples below 95%, with a 99.8% floor. The hybrid run had three of 125 below 95%, with a 93.5% floor. Both 25-second audio captures reported zero packet discontinuities or timestamp gaps above 2 ms.

An offscreen JIT-only replay placed the gap between the cutscene's close-up and the return to the wide pursuit camera. The draw counter was unchanged at guest times 305.446, 306.063 and 307.098 seconds. It advanced again by 309.567 seconds, and the gameplay HUD reappeared. The guest clock continued during the transition.

In a longer dev.45 pair, the shared CPU and graphics thread used 555.9 ms of CPU time per guest second in JIT-only mode and 767.5 ms in hybrid mode over 53.670 matched guest seconds. Both reported the normal throttle rate throughout and logged a roughly 3.58-second draw interval. The JIT-only replay recorded four of 217 samples below 95% game speed and the hybrid replay recorded 14 of 217. Both captured about 48 seconds of audio with zero reported packet discontinuities or timestamp gaps above 2 ms. This comparison measures the CPU budget for the whole shared thread, including graphics work and timing waits.

An independent sampling run recorded 179 of 640 hybrid instruction pointers inside the native module. Floating-point helpers accounted for 18 of those module samples in the two software paths that call the host fused multiply-add function. The runtime's dispatch loop and register synchronization also appeared among sampled costs.

Two 38-second replays per vector profile reversed the run order at 4× Vulkan and compared 37.538 seconds of matched guest time. The regular profile used 726–746 ms of CPU time per guest second. The existing opt-in vector JIT profile used 720–750 ms. The vector profile had fewer samples below 95% game speed, with 30 of 306 versus 38 of 306, and reached a lower minimum of 74.2% versus 87.8%. All four reached 100% median speed and all four audio captures reported zero packet discontinuities or timestamp gaps above 2 ms. The vector profile remains opt-in.

A private module build used hardware fused multiply-add only in the two sampled floating-point helpers. Both helpers matched the regular module in 1,280,000 generated and edge cases across four rounding modes and with denormal handling enabled and disabled. In order-reversed 38-second Vulkan replays, the candidate used 724–755 ms of CPU time per guest second versus 702–748 ms for the regular module over 37.471 matched guest seconds. It recorded 37 of 306 samples below 95% speed versus 17 of 306 for the regular module and reached a 65.6% minimum versus 87.4%. Both modules held 100% median speed, with zero audio packet discontinuities or timestamp gaps above 2 ms across the four runs. The regular module remains the release candidate.

Another private runtime trial reused the native module's game-ID decision until the running ID changed. Four order-reversed 31-second replays at 4× Vulkan used a seeded shader cache and the same Visual C++ DLLs. Over 29.780 seconds of matched guest time, the trial used 787–788 ms of CPU time per guest second and dev.46 used 763–779 ms. The trial recorded 54 of 250 samples below 95% versus 56 of 250 for dev.46, with a lower minimum of 72.5% versus 77.2%. All four had a median of 100%, with a measured guest-clock progression of 96.5–97.3% over the full sampling intervals. Each audio capture reported zero packet discontinuities or timestamp gaps above 2 ms. The existing game-ID lookup remains in the runtime.

#### Dev.46 threading and internal scale

Four order-reversed 39-second replays used dev.46, 4× Vulkan, a seeded shader cache and accurate framebuffer copies. The game kept its original speed limit. The guest-clock rate measures the total progression over each sampling window.

| Threading | Guest-clock rate | Samples below 95% | Lowest speed sample | Longest vertical blank |
| --- | ---: | ---: | ---: | ---: |
| Shared, first | 99.1% | 18/157 | 84.2% | 62.85 ms |
| Separate, second | 98.9% | 10/157 | 82.1% | 60.43 ms |
| Separate, first | 98.8% | 10/157 | 77.6% | 70.82 ms |
| Shared, second | 93.9% | 57/157 | 50.4% | 112.80 ms |

All runs exited normally. Each loopback capture recorded about 33 seconds with no packet discontinuities or timestamp gaps above 2 ms. Separate threads reduced the number of slow samples in both orders, while their sustained speed was between the two shared runs. The launcher still uses shared threads by default pending broader validation.

Four additional order-reversed 33-second runs used shared threads and kept the same Vulkan settings while switching internal scale. The 1× runs recorded 68 of 266 samples below 95%, a minimum of 57.5%, and a full-interval guest-clock rate of 95.1–97.9%. The 4× runs recorded 32 of 266 below 95%, a minimum of 83.8%, and a full-interval rate of 99.0–99.4%. The maximum vertical blank intervals were 61.04 ms at 1× and 73.59 ms at 4×. All four captured about 27 seconds of audio with no packet discontinuities or timestamp gaps above 2 ms. The slowdown persisted at the original resolution, and these runs leave its precise cause open.

#### Dev.47 offscreen final-pursuit comparison

Four order-reversed 20-second replays compared the packaged dev.46 and dev.47 runners at the same Disc 2 checkpoint. They used 4× offscreen Vulkan, accurate framebuffer copies, the same shader cache and the same native boot module. Dev.46 advanced at 89.9–93.6% of real time with 75 of 162 samples below 95%. Dev.47 advanced at 87.6–90.6% with 80 of 162 samples below 95%. The range overlaps across builds.

Two runs per CPU mode reversed the run order with the Null backend and audio disabled. JIT-only advanced at 99.7–99.9% of real time with zero of 161 samples below 95%. Hybrid advanced at 91.5–94.9% with 55 of 162 samples below 95%. Its median speed still rounded to 100% in both runs. The 486 MHz throttle limit stayed constant in all eight replays, and all exited normally. The Null replays isolate a repeatable slowdown in the hybrid execution path at this checkpoint. A matched guest-tick CPU profile can locate the cost before the next optimization.

#### CPU work during the final pursuit

A dev.47 symbol build replayed the same checkpoint with the Null backend and audio output disabled. The table measures CPU time on the shared CPU and video thread per second of emulated time.

| Guest clock interval | JIT-only | Hybrid |
| --- | ---: | ---: |
| 284–290 s | 517 ms | 641 ms |
| 296–302 s | 656 ms | 951 ms |
| 284–305 s | 561 ms | 799 ms |

A six-second instruction-pointer capture near the later section placed 94 of 383 hybrid samples in the native module, 24 in the native execution loop, and 19 in register synchronization. The Null backend still ran graphics processing on the shared thread. Framebuffer decoding and hashing appeared in both profiles. Sample proportions include time waiting in the operating system.

Two private C module builds used the same boot executable and covered the same 97,360 guest instruction positions. Building with `DOLRECOMP_C_CHUNK_INSTRUCTIONS=1024` increased the number of chunks from 25 to 96 and reduced the native code section from 7.66 to 6.37 MiB. One clean build of each symbol-enabled module took about 94 seconds with smaller chunks and 222 seconds with the original chunks. Those times cover compilation and linking on five workers.

Four order-reversed 23-second Null replays used the same dev.47 runner. Across the common 19.836 emulated seconds, the smaller chunks used 957–961 ms of thread CPU time per emulated second. The reference used 994–1,020 ms. Whole-replay guest-clock rates rose from 86.7–88.6% to 90.9–91.5% of real time. All four runs used the original throttle limit and exited normally.

A separate pair of replays generated 19.951 seconds of sample-identical guest DSP output. The disc-audio streams contained only silence in both runs.

Four 30-second runs repeated the comparison with 4× Vulkan, accurate framebuffer copies, and normal Cubeb output at 5% test volume. The window opened on the secondary display. Across 24.391 matched guest seconds, the 1,024-instruction build used 774–822 ms of thread CPU time per emulated second and the reference used 828–970 ms. Full-interval guest-clock progression was 93.2–97.3% with smaller chunks and 81.4–93.6% with the reference. The smaller chunks produced 70 of 242 samples below 95% game speed. The reference produced 136 of 240. The smaller-chunk runs still had a vertical blank gap of 105.66 ms at worst. All four runs exited normally and each 24-second audio capture reported zero packet discontinuities or timestamp gaps above 2 ms.

The same two modules ran two 17-second Null replays each in Heliport and Tower A. Each pair reversed the build order and shut down normally.

| Checkpoint | Original chunk CPU time per guest second | Smaller chunk CPU time per guest second | Original / smaller chunk guest-clock rate |
| --- | ---: | ---: | ---: |
| Heliport | 871–895 ms | 858–867 ms | 99.5–100.7% / 99.8–100.9% |
| Tower A | 1,069–1,128 ms | 1,040–1,052 ms | 85.7–89.8% / 93.2–94.9% |

#### Dev.48 pursuit hitch attribution

Four private 35-second 4× Vulkan replays used the dev.48 module, accurate framebuffer copies and the same warm shader cache. Shared CPU and video threads advanced at 96.9–98.7% of real time. Separate threads advanced at 94.5–97.9%. A gap of 69–82 ms appeared about 27 seconds after load in every run. The thread that counts video updates reported 62.5–78.1 ms of CPU time in those gaps, and the Vulkan probes recorded no overlapping waits longer than 5 ms. Each Windows audio capture reported zero discontinuities and all runs exited normally.

A second private build accumulated time spent emitting JIT blocks, processing FIFO commands, finding XFB textures, and verifying native ranges between video updates. One JIT-only gap lasted 55.38 ms, including 38.60 ms emitting 1,412 blocks. A similar hybrid gap lasted 83.84 ms, including 40.91 ms emitting 1,367 blocks. The hybrid trace also captured a 95.43 ms gap with just 0.14 ms in block emission. There is a repeatable compilation spike, and other gaps still need attribution. The second probe takes a clock reading around every FIFO call, so use these timings to locate work in the gaps and use the first trace for pacing comparisons.

The PowerPC analyzer now inserts contiguous physical instruction spans together when building the JIT cache's invalidation map. The resulting range unions matched the original insert-per-instruction path across 100,002 sequences with 6,347,258 addresses, including address wrap, gaps, and reverse branches. In four order-reversed 34-second windowed Vulkan replays, the candidate used 894–901 ms of thread CPU time per emulated second over the same 28.946 guest seconds. The reference used 907–918 ms. Worst video-update gaps were 69.90–89.55 ms with the change and 75.19–77.83 ms in the reference. All replays kept the original throttle limit, exited normally, and recorded no Windows audio packet discontinuities.

Four Null replays with per-field compilation timing recorded the same 8,950 analyzed blocks in compilation-heavy fields on each run. Mean analysis time was 2.79–3.72 µs per block with the coalesced spans and 2.72–3.88 µs with individual inserts. The largest pursuit compilation burst still emitted 1,367 blocks in both versions. The trial removes repeated range-map operations while the large compilation burst remains.

A separate pair of Null replays matched 21.355 seconds of guest DSP audio sample for sample.

#### First-use compilation in the pursuit

A private dev.49 trace recorded each compiled block's effective address, physical address and CPU feature flags, together with cache clears, block removal and video updates. The 39-second Null replays used the same checkpoint in JIT-only and hybrid modes. At the recurring hitch, one video-update interval contained 1,412 compilations in JIT-only mode and 1,367 in hybrid mode. Every entry address was first seen in that process. The hybrid burst was entirely in the gameplay REL. Neither interval included a cache clear or block removal. Both replays exited normally.

A private module combined the dev.49 boot code with 71 verified native chunks from the gameplay REL, selected from the burst trace. In two order-reversed pairs of 39-second Null replays, the selected chunks reduced the number of JIT compilations around the hitch from 1,501 to three. The runner dispatched native REL code 67–70 million times across each candidate replay. Guest-clock progression over the complete interval fell from 96.3–98.9% on the reference to 80.5–83.0% on the candidate. All four replays exited normally. The selected native REL chunks stay experimental because their execution cost outweighed the compilation savings.

Two order-reversed pairs of 37-second Null replays tested the JIT's existing branch-following switch. With it disabled, the recurring video-update interval fell from 44.45–46.10 ms to 29.97–29.98 ms. The code generator emitted 1,707 shorter blocks there, covering 15,681 instructions, versus 1,367 blocks covering 34,044 instructions with branch following enabled. Whole-replay progression fell from 98.8–99.4% to 95.3–95.4%, and samples below 95% rose from 16 of 298 to 100 of 297. All four runs exited normally. Branch following remains enabled in the regular runner.

A private trial kept branch following for the first 256 compiled blocks per video-update interval and skipped it for subsequent compilations in that interval. In two order-reversed pairs of 37-second Null replays, the compilation-heavy interval shortened from 39.57–46.88 ms to 27.64–27.89 ms. The trial recorded 29 of 298 samples below 95% game speed and sustained 98.5–99.0% of real time. Its control recorded three of 297 below 95% and sustained 99.5–100.1%. All four runs exited normally.

Four 38-second replays repeated this trial at 4× Vulkan with accurate framebuffer copies and Cubeb audio at 5% test volume on the secondary display. The compilation-heavy interval fell from 38.12–44.43 ms to 27.89–27.93 ms. Over 37.371 matched guest seconds, the limit increased CPU time from 671–687 to 804–807 ms per emulated second. Samples below 95% rose from nine to 47 out of 306 per path. The longest video-update intervals were 54.10–54.24 ms in the control and 55.68–62.67 ms with the limit. Each Windows audio capture reported zero packet discontinuities and all runs exited normally. The compilation limit stays private because it worsened pacing across the scene.

#### Moving JIT instruction ranges into the cache

The analyzer builds the physical instruction ranges that each compiled block needs for invalidation. The cache now takes ownership of those ranges when it finalizes the block. A Windows MSVC test measured zero allocations for the move and one allocation per range for the copy. It checked that the range set remains intact when the analyzer clears and reuses its scratch storage.

In four order-reversed 37-second Null replays, moving the ranges used 0.035 ms in the roughly 1,370-block pursuit burst. Copying used 0.235–0.244 ms. Over 36.904 matched guest seconds, the candidate used 672–673 ms of thread CPU time per emulated second and the reference used 673–677 ms. All four replays held about 100% game speed throughout the sampling window with zero samples below 95%, and exited normally. The transfer saves about 0.2 ms in that burst. Most of the hitch is in other work, including code generation.

### Dev.35 Disc 1 boss replays

Three isolated dev.34 launches loaded the Tank, Ninja and first Sniper Wolf fights from USA Very Easy practice saves. Each encounter responded to scripted analog input and preserved its memory-card save. [Practice-save source](https://www.speedrun.com/mgstts/resources)

The dev.35 packaged runner restored those checkpoints for 33 seconds each in windowed Direct3D 11 at 4× internal resolution, with shared threads, a seeded shader cache and Cubeb audio. Each replay shut down normally at 100% median game speed. None of the 397 samples fell below 95%. Windows process loopback captured 27 seconds of audible output from each replay with zero reported packet discontinuities or valid timestamp gaps above 2 ms.

| Starting checkpoint | Longest render interval | Longest vertical blank |
| --- | ---: | ---: |
| Tank | 19.55 ms | 19.68 ms |
| Ninja | 20.73 ms | 20.14 ms |
| Sniper Wolf | 20.20 ms | 19.46 ms |

### Dev.35 sustained Tower A and flashback

Three isolated dev.35 replays sampled 90 seconds at 4× with a seeded shader cache, shared threads and Cubeb. Windows process loopback captured about 84 seconds of audible output from each run with zero reported packet discontinuities or valid timestamp gaps above 2 ms.

| Checkpoint and renderer | Median / minimum game speed | Samples below 95% | Longest render interval | Longest vertical blank |
| --- | ---: | ---: | ---: | ---: |
| Tower A, Direct3D 11 | 100% / 88.9% | 4 / 359 | 494.38 ms | 25.92 ms |
| Tower A, Vulkan | 100% / 83.8% | 7 / 360 | 492.00 ms | 103.14 ms |
| Underground Passage flashback, Direct3D 11 | 100% / 96.0% | 0 / 359 | 333.77 ms | 53.70 ms |

The long Direct3D 11 Tower A render interval occurred about 80 seconds after boot while the sampled game speed stayed at 100%. Its four speed dips came earlier. A traced Direct3D 11 repeat recorded 29 successive video fields that reused the previous framebuffer. The next newly drawn frame arrived 500.5 ms later in guest time and 492.2 ms later in host time. The trace recorded no focus change or resize during that gap.

### Windows focus changes

A separate trace recorded a 168.6 ms render gap near a focus change while only one guest video field elapsed. Windowed and 2560 × 1440 borderless Alt-Tab checks retained their respective client-area sizes. A 62-second windowed capture included focus changes and recorded 56 seconds of audible Cubeb output with zero Windows loopback discontinuities.

The Windows focus-loss handler used to set the speed to 100% even when that speed was already active. The first write can create a current-run setting and invoke configuration callbacks. The candidate skips the write at normal speed and still restores normal speed if the fast-forward key is released in another window.

Two traced 52-second Tower A replays at 4× Direct3D 11 used the same warm-cache seed. Each switched focus between the game and Calculator. The control recorded a 154.3 ms render gap shortly after losing focus. The candidate's maximum render interval across its replay was 38.9 ms. The control recorded 13 of 209 samples below 95% game speed, and the candidate recorded zero of 209. Both reached 100% median speed and recorded zero packet discontinuities over 46 seconds of Windows loopback each. These measurements cover one machine and one checkpoint.

The packaged dev.36 runner repeated the check over 46 seconds. After switching away and back, including with Alt-Tab, the longest render interval was 38.3 ms. The replay held 100% median game speed with zero of 185 samples below 95% and zero packet discontinuities in 40 seconds of audible Windows loopback.

### Codec framebuffer copies

Four 24-second dev.36 Tower A replays compared texture-only XFB copies with copies to guest memory at 4×, using shared threads and a warm shader cache on each backend. All four runs held 100% median game speed, with zero of 388 samples below 95%. Each Windows audio capture reported zero packet discontinuities.

| Backend | Longest render interval, texture only / guest memory | Longest vertical blank, texture only / guest memory |
| --- | ---: | ---: |
| Direct3D 11 | 38.75 / 36.82 ms | 25.82 / 24.22 ms |
| Vulkan | 35.12 / 36.99 ms | 24.97 / 24.74 ms |

The comparison covers one checkpoint and one GPU. Dev.37 defaults to copying XFB data to guest memory for the Codec backdrop and Photo Album.

### Dev.37 sustained profiling

The packaged runner replayed Tower A and the Underground Passage flashback for 75 seconds each at 4×. The runs used the dev.37 framebuffer default, shared threads and a warm shader cache. Each Windows loopback capture recorded 69 seconds of audible output with zero packet discontinuities.

| Checkpoint and renderer | Median / minimum game speed | Samples below 95% | Longest render interval | Longest vertical blank |
| --- | ---: | ---: | ---: | ---: |
| Tower A, Vulkan | 100.0% / 66.1% | 20 / 300 | 37.04 ms | 28.43 ms |
| Tower A, Direct3D 11 | 100.0% / 87.1% | 15 / 300 | 51.71 ms | 48.36 ms |
| Underground Passage flashback, Direct3D 11 | 99.9% / 79.2% | 46 / 300 | 333.31 ms | 47.63 ms |

The Vulkan slowdown appeared in three clusters. A 75-second repeat with texture-only copies reached 100% median and 99.0% minimum speed, with zero of 301 samples below 95%. An accurate hybrid repeat reached a 97.3% minimum with zero of 300 samples below 95%, and an accurate JIT-only repeat held 100% over 301 samples. The initial Tower A slowdown remains intermittent.

A matched 62-second Direct3D 11 flashback comparison reproduced the cost of guest-memory copies. The accurate run had 36 of 249 samples below 95%, with a minimum of 80.8%. The texture-only run had six of 249 samples below 95%, with a minimum of 92.9%. Most of the dips in both profiles fell about 40–50 seconds into the sampled replay. A separate accurate trace overlapped its longest VBlank gap with a 2.2 ms framebuffer download and measured about 47 ms of CPU time on the shared thread during the gap. The download adds work to an interval that is already CPU-heavy.

Three 60-second Direct3D 11 flashback replays on the tracing build kept accurate copies enabled. The shared-thread 4× run had 33 of 241 samples below 95%, with a minimum of 84.2%. Separate threads at 4× had 22 of 241, with a 91.1% minimum and a longest VBlank of 34.12 ms. Shared threads at 1× still had 30 of 241 samples below 95%. Each capture recorded about 54 seconds of audio with zero packet discontinuities. These results favor reducing CPU work during the heavy section.

Four further 60-second replays used the dev.37 runner at 4× Direct3D 11 with shared threads and accurate copies. The comparison reversed the order of the original route and a candidate that keeps three frequently called vector routines on the PowerPC JIT. Both routes still dispatched native boot code and reached 100% median speed.

| Route and order | Minimum game speed | Samples below 95% | Maximum vertical blank |
| --- | ---: | ---: | ---: |
| Original first | 85.6% | 36 / 240 | 44.10 ms |
| Vector JIT second | 92.2% | 5 / 241 | 44.11 ms |
| Vector JIT first | 94.2% | 1 / 241 | 49.16 ms |
| Original second | 83.5% | 35 / 241 | 46.73 ms |

All four runs logged zero Windows audio packet discontinuities. The vector route reduced the number of slow samples from 71 to six, while isolated VBlank gaps still varied. A separate headless comparison matched 55.994 seconds of guest DSP audio sample for sample.

The private dev.38 candidate enabled the vector route by default. Its normal launcher repeated the 4× Direct3D 11 flashback with accurate framebuffer copies. The 60-second measurement reached 100% median and 91.3% minimum speed, with five of 240 samples below 95%. Windows loopback recorded 54 seconds of audible output with zero packet discontinuities.

The same packaged executable replayed Tower A at 4× Vulkan for 75 seconds in three isolated profiles. With the vector route active, the two runs dipped below 95% in 124 and 116 of 300 samples and held 95.6% and 95.9% median speed. The diagnostic override disabling the route reduced dips to 12 of 300 samples and restored 100% median speed. All three captures reported zero Windows audio packet discontinuities. The regular launcher keeps the original route. Use the experimental switch for further vector tests.

Four headless Tower A runs compared CPU time over the same 1,308 drawn frames per run. Routing all three routines increased the shared emulation thread's CPU time from 16.031 to 16.195 ms per frame in one order and from 15.780 to 16.058 ms in the other. This comparison removes display output and shows a smaller cost than the windowed slowdown.

Two narrower routes also reproduced the Tower A slowdown. Routing subtraction and scaling recorded 71 of 257 slow samples in the 64-second Tower A replay and 48 of 241 in the 60-second flashback. Routing the dot product alone recorded 75 of 257 in Tower A and 36 of 241 in the flashback. Each capture reported zero Windows audio packet discontinuities. Neither narrower route retained the flashback gain in these tests.

The packaged dev.39 launcher repeated the 75-second, 4× Vulkan Tower A replay with the original route and the accurate framebuffer default. It reached 100% median and 94.1% minimum speed, with two of 300 samples below 95%. Windows loopback captured 69 seconds of audible output with zero packet discontinuities.

### Hybrid CPU handoff in dev.39

A 57-second Underground Passage flashback comparison used the same dev.39 executable, warm shaders, shared threads, 4× Direct3D 11 and accurate framebuffer copies. Both CPU modes held 100% median game speed. The hybrid mode recorded 46 of 229 samples below 95%, with a 67.1% floor and a maximum vertical blank interval of 44.23 ms. JIT-only recorded zero of 229 below 95%, a 99.6% floor and a 34.29 ms maximum. Each replay captured about 51 seconds of audible Cubeb output with zero reported packet discontinuities.

A private runner checked the CPU-thread configuration notification flag before clearing it with an atomic exchange. This removes a locked write from the usual case where no configuration update is pending. Two more 57-second flashback runs per runner, with the order reversed, recorded 79 of 457 samples below 95% for the trial and 86 of 458 for dev.39. In Tower A the trial reached 83.1–83.3% median game speed and recorded 457 of 458 samples below 95%. Dev.39 held 100% median speed with 13 of 458 below 95%. All eight runs used 4× Direct3D 11 and reported zero Windows audio packet discontinuities. The candidate build was rejected. The comparison measures the regression in the trial binary and does not isolate its mechanism.

### Guest-clock replay alignment

The dev.40 diagnostic runner samples the emulated clock at video-field boundaries. The benchmark keeps those ticks alongside host time, newly drawn frames and presentation callbacks. Older runners still work with the benchmark.

The packaged runner restored the same checkpoint in both CPU modes for 14-second offscreen Vulkan replays. The flashback shared 14.064 seconds of guest time across the two runs and rendered about 39 new frames per second. The Dock shared 14.047 seconds and rendered about 60. All four held 100% median game speed. The Dock hybrid run had two of 57 samples below 95%, while the other three runs had zero. The clock lets us compare the same part of a scene even when the two runners draw different numbers of frames.

### Precomputed fallback dispatch

Fixed-address modules precompute their aligned fallback ranges in the native dispatch table. A dispatch to one of those addresses takes the existing fallback path. Relocated modules and unaligned ranges keep the dynamic check. Code invalidation still uses the original chunk ranges.

Two 57-second flashback replays per runner used shared threads, accurate framebuffer copies and 4× Direct3D 11. The candidate enabled the vector route. Each runner went first once. Samples below 95% speed fell from 87 of 457 to 35 of 458. Over the same late ten seconds of guest time, the shared game and graphics thread used 1,004 ms of CPU time per guest second in both controls and 861–938 ms in the candidate runs. These measurements include the CPU side of rendering.

Two more 64-second replays per runner used Tower A at 4× Vulkan. All four held 100% median game speed. Dev.40 had six of 514 samples below 95% and the candidate had zero of 513. Over 63.964 seconds of matched guest time, the candidate used about 3% less CPU time per guest second in both comparisons. The eight captures reported zero Windows audio packet discontinuities. The vector route remains opt-in while broader gameplay validation continues.

The candidate and dev.40 generated sample-identical DSP audio over 55.836 seconds in the flashback and 55.830 seconds in Tower A. The regular source build reproduced the candidate's machine code and data sections apart from the Windows debug timestamp.

Eight more 24-second replays covered Heliport at 4× Direct3D 11 and the Raven fight at 4× Vulkan, with each runner going first once per scene. All held 100% median game speed. None of the 776 samples fell below 95%. Each Windows loopback capture collected 18 seconds of audible output with zero reported packet discontinuities.

A separate trace sampled native execution bursts on entry and grouped the vector routines by guest return address. In the late flashback window, 1,540 of 1,623 sampled vector bursts came from three call sites in the gameplay module. The same sites accounted for 184 of 385 sampled vector bursts in Tower A. This identifies where to measure a narrower route if other gameplay replays expose regressions.

A follow-up used the same packaged dev.41 executable for both vector settings. In the 57-second 4× Direct3D 11 flashback, the regular profile recorded 78 of 229 samples below 95%, with 96.9% median game speed. Enabling the vector profile reduced that to 22 of 229 and restored 100% median speed. Windows loopback reported zero packet discontinuities in both runs.

The same executable ran two 64-second Tower A replays at 4× Vulkan. The regular profile recorded two of 257 samples below 95% with a 94.9% floor. The vector profile recorded three of 257 with an 89.6% floor. Both reached 100% median speed and reported zero Windows audio packet discontinuities. The deeper dip in this repeat supports leaving the vector route opt-in.

### Caller-specific vector routing

A private runner kept the PowerPC JIT active through the three sampled vector calls when the guest program counter and return address both matched. The same executable ran one replay per profile with 4× internal resolution, warm shaders, shared threads and accurate framebuffer copies. The flashback ran for 56 seconds on Direct3D 11 and Tower A ran for 58 seconds on Vulkan. CPU time was aligned by the guest clock.

| Profile | Flashback samples below 95% speed | Late flashback CPU ms per guest second | Tower A samples below 95% speed | Tower A CPU ms per guest second |
| --- | ---: | ---: | ---: | ---: |
| Regular | 93 / 224 | 1,049.0 | 0 / 233 | 921.1 |
| Full vector route | 20 / 225 | 925.2 | 0 / 233 | 901.8 |
| Three call sites | 24 / 225 | 942.7 | 0 / 233 | 920.3 |

Both vector profiles brought the flashback to 100% median speed. All three Tower A runs held 100% median speed. Windows loopback reported zero audio packet discontinuities in all six runs. Restricting the JIT route to the three call sites added dispatch logic and used more CPU than the full vector route in both scenes. The existing experimental profile remains the option for broader gameplay validation.

### Modern x64 compiler target

Clang rebuilt the same native boot module for `x86-64-v3`. In order-reversed, matched-frame comparisons, Tower A's CPU cost fell from 14.913 to 14.838 ms/frame and from 15.554 to 14.727 ms/frame. Heliport fell from 12.132 to 11.714 ms/frame and from 11.903 to 11.711 ms/frame. All eight runs held 100% median game speed. The generic x64 target stays in the regular package. The measured savings vary by scene and this target raises the module's host CPU requirements.

Two 56-second flashback replays per target at 4× Direct3D 11 held 100% median game speed. The generic build had two of 450 samples below 95% speed and the x86-64-v3 build had seven. The windowed flashback evidence favors keeping the generic build.

### Native module build time

A clean build of the same generated boot module on the bundled x64 toolchain took 114.17 seconds with ThinLTO and 83.64 seconds without IPO. Linking took 44.93 and 0.13 seconds respectively. The two DLLs measured 9.26 and 9.23 MiB. The comparison covers the native module build after disc extraction and translation.

Four order-reversed 54-second flashback replays at 4× Direct3D 11 reached 100% median game speed. ThinLTO recorded 27 of 434 samples below 95% speed and the no-IPO build recorded 40 of 434. Individual repeats varied. Four 25-second Tower A replays under the same settings also reached 100% median game speed, with zero of 404 samples below 95%. The setup build retains ThinLTO while gameplay pacing takes priority over the measured one-time build savings.

### Dev.54 windowed audio and native load trial

The dev.54 packaged runtime replayed Tower A at 4× Vulkan and the Underground Passage flashback at 4× Direct3D 11 with shared CPU and video threads and Cubeb. The windows used Display 2 and a private 5% test volume. Tower A held 100% median game speed over 34 seconds, with zero of 136 samples below 95%. The 55-second cold flashback had 23 of 220 samples below 95% and a maximum vertical blank interval of 259.86 ms. Warm controls at 4× and 1× had 30 and 21 slow samples respectively. The opt-in 4× vector route had 10 slow samples and a 143.37 ms maximum vertical blank interval. The captures reported zero audio packet discontinuities or valid timestamp gaps above 2 ms. These tests used one Windows machine. The longer flashback intervals remain open.

A private SDK trial loaded both unquantized paired-single lanes in one read when the entire eight-byte range was in guest RAM. The existing per-lane path handled external memory, boundary crossings, single-lane loads and quantized or disabled instructions. A synthetic comparison matched both result lanes and callback counts in 800,035 cases.

Four order-reversed 55-second replays compared native modules from the same generated input and pinned compiler at 4× Direct3D 11. Across 50.470 seconds of matched guest time, the trial used 998.20 and 996.34 ms of process CPU time per guest second. The controls used 998.48 and 985.34 ms. The candidate had 41 of 439 samples below 95%, compared with 66 of 440 for the controls. All four Windows captures reported zero audio discontinuities. The two matched guest DSP comparisons were sample-identical for 57.401 and 58.157 seconds. The CPU savings did not repeat across run orders, so the load change stayed private.

### Dev.55 flashback CPU cost by renderer

The dev.55 package replayed the same Underground Passage state in hybrid and JIT-only modes with shared CPU and video threads. Each backend used isolated profiles. The Direct3D 11 and Vulkan runs used 4× internal resolution offscreen. CPU time includes all runner threads and is normalized over matching guest clock intervals. The slow sample counts use a 95% speed threshold.

| Backend | Matched guest seconds | Hybrid / JIT CPU ms per guest second | Hybrid / JIT CPU ms per guest second, final 12 seconds | Slow samples, hybrid / JIT | Matching guest DSP |
| --- | ---: | ---: | ---: | --- | ---: |
| Null | 51.718 | 831.7 / 453.8 | 926.6 / 498.3 | 1/208 / 0/208 | 55.830 s |
| Direct3D 11 | 51.735 | 919.0 / 552.3 | 1054.3 / 621.4 | 5/207 / 0/208 | 55.727 s |
| Vulkan | 51.618 | 845.4 / 479.3 | 925.0 / 519.2 | 1/208 / 0/208 | 55.599 s |

The hybrid path used 66–83% more CPU time across the matched spans, including when rendering was disabled. The paired DSP samples were identical. These runs used headless audio and did not measure Windows audio output. The next profiling target is CPU work within the hybrid path during the final stretch.

The order-reversed benchmark command also completed four short offscreen Direct3D 11 replays. Across their common 10.310-second guest interval, hybrid used 810–872 CPU ms per guest second and JIT-only used 552–586. One hybrid run showed a 0.51-second gap between sampled presentation changes. All four stopped normally.

A private SDK trial converted normal single-precision values with the host instruction and kept the existing software path for zero, subnormal, infinity and NaN. Its results matched all 4,294,967,296 input bit patterns on x64 with flush-to-zero and denormals-are-zero enabled. [BlueWake's related implementation](https://github.com/chrissotraidis/bluewake/pull/228)

In four order-reversed 55-second windowed Direct3D 11 replays at 4×, the reference and trial used 1036.78 and 1035.01 CPU ms per guest second in the first pair and 989.94 and 1048.47 in the second. The trial had 75 of 440 samples below 95% speed, compared with 39 of 440 for the reference. Both pairs produced identical guest DSP samples over at least 57 seconds. All four Windows loopback captures reported zero audio discontinuities. The change stayed private because the benchmark showed no repeatable speedup.

### Flashback host instruction sampling

In the original Null-backend traces, hybrid CPU cost rose from 605.2 to 937.2 ms per guest second between guest seconds 95–103 and 131–139. JIT-only cost rose from 399.0 to 500.9 ms over the same intervals. A separate replay per mode sampled the busiest thread for about eight seconds near each interval. The symbol-enabled runner matched the dev.55 packaged executable's code section byte for byte.

| Samples | Hybrid opening | Hybrid late | JIT-only opening | JIT-only late |
| --- | ---: | ---: | ---: | ---: |
| All instruction pointers | 514 | 510 | 515 | 513 |
| Generated native module | 144 | 199 | 0 | 0 |
| Busiest generated chunk | 29 | 45 | 0 | 0 |
| Register synchronization in and out of native code | 19 | 31 | 0 | 0 |
| Framebuffer decoding and shared CRC32 hash routine | 19 | 31 | 25 | 32 |

The sampler briefly suspends the target thread to read its instruction pointer. These counts include snapshots taken during waits and cannot measure exclusive CPU time. The busiest generated chunk and the native register handoff are candidates for targeted experiments. Framebuffer decoding and the shared hash routine showed nearly the same late counts in both modes.

A separate build added source-line tables to the native module and reproduced its code section byte for byte. Of 199 late native-module samples, 16 resolved inside the toolchain's NaN classifier and seven inside its floating-point classifier. In the busiest generated chunk, the 45 samples covered multiple instructions, including paired-single math and guest memory access. The single most sampled source line accounted for three of those samples.

The private classification trial replaced NaN and infinity predicates in four double-precision math helpers with equivalent tests on the input bits. An x64 synthetic test matched the toolchain predicates and host floating-point status in 2,490,368 cases. It covered both signs, signaling and quiet NaNs, infinities, subnormals, all four rounding modes and all combinations of flush-to-zero and denormals-are-zero.

The first unchanged control diverged after 36.855 seconds of aligned guest DSP output and recorded 168 million instruction fallback hook calls before shutdown. Both candidate runs matched earlier reference audio and recorded about 23 million hook calls. The differing control followed a different workload, so its pacing and CPU cost cannot establish a speedup. A later Start input reproduced its draw cadence and fallback signature. See the [replay check](#flashback-replay-input-check).

Repeating the comparison in the missing order produced two matched pairs. CPU cost is in milliseconds per guest second over a common 48.568-second span and over the late eight-second window. Both pairs used the Null backend and shared CPU and video threads.

| Order | Whole span, reference / candidate | Late window, reference / candidate | Matching guest DSP |
| --- | ---: | ---: | ---: |
| Candidate then reference | 943.72 / 927.96 | 1058.91 / 996.40 | 56.206 s |
| Reference then candidate | 967.96 / 955.55 | 1129.91 / 1060.56 | 55.644 s |

The candidate used 1.3–1.7% less process CPU time across the matched span and 5.9–6.1% less in the late window. All four runs stopped normally.

Four 55-second windowed flashback runs used 4× Direct3D 11, shared CPU and video threads, the same shader cache seed and Cubeb. Over 44.447 matched guest seconds, the candidate used 1116.73 and 1132.15 CPU ms per guest second, compared with 1150.72 and 1185.81 in the corresponding controls. The candidate recorded 266 of 440 samples below 95% game speed, compared with 323 of 440 in the controls. Its longest vertical blank interval was 81.21 ms versus 60.69 ms in the first pair and 59.67 ms versus 104.40 ms in the second. The runs still slowed down at 4×. Both pairs matched at least 51 seconds of guest DSP output. All four Windows loopback captures logged zero packet discontinuities or valid timestamp gaps above 2 ms.

Four 35-second Disc 2 Tower A runs used 4× Vulkan with shared threads and Cubeb. Over 17.654 matched guest seconds, the candidate used 1383.60 and 1278.90 CPU ms per guest second versus 1442.72 and 1300.60 in the corresponding controls. Both pairs matched at least 23.779 seconds of guest DSP output and all four Windows captures reported zero packet discontinuities or valid timestamp gaps above 2 ms. Median game speed ranged from 60.9% to 72.6% while other desktop processes competed for CPU time. The candidate reduced process CPU cost in both orders. These runs leave Tower A pacing open.

### Flashback replay input check

Three dev.55 replays used a checkpoint captured just before the audio divergence, the Null backend, shared threads and unbound physical pads. Each ran through guest second 141. One received neutral input and the other two received six fields of Start or A around guest second 124. Both scripted commands completed.

| Replay | New draws per guest second over 10.527 matched seconds | Instruction fallback hook calls through shutdown |
| --- | ---: | ---: |
| Earlier divergent run | 59.655 | 167.79 million |
| Earlier matching control | 35.739 | 22.93 million |
| Neutral replay | 35.622 | 10.18 million |
| A press | 35.741 | 10.18 million |
| Start press | 59.663 | 164.41 million |

Neutral and A each matched about 25.09 seconds of guest DSP audio against the earlier matching control. Start and the divergent run each recorded 131 code verifications and one failed chunk at shutdown. Their draw rates agreed within 0.01 frames per guest second. The totals include different replay lengths. The scripted Start press reproduced the skip workload. The source of the input in the earlier run remains unverified. Automated benchmark profiles now leave gamepad bindings unbound and report aligned draw and present rates with CPU time.

Four headless dev.56 CLI smoke runs verified the updated report. The 20-second captures shared 6.223 guest seconds and recorded 29.89–30.07 new draws and presents per guest second. All four stopped normally. In the initial eight-second test, the slower capture ended before the first guest tick measured by the faster one.

### Dev.56 threading at default resolution

Order-reversed windowed replays used dev.56 with accurate framebuffer copies, normal process priority, unbound host input, Cubeb, and the same shader cache seed within each scene. Tower A used Vulkan for 40 seconds per run. The flashback used Direct3D 11 for 55 seconds per run. Both played on Display 2 at 5% private test volume. The CPU figures cover all runner threads within a common guest interval per scene.

| Scene and order | Guest-clock progression, shared / separate | CPU ms per guest second, shared / separate | Samples below 95%, shared / separate | Matching guest DSP |
| --- | ---: | ---: | --- | ---: |
| Tower A, shared then separate | 91.50% / 98.79% | 1135.15 / 1816.14 | 120/160 / 19/160 | 39.937 s |
| Tower A, separate then shared | 96.49% / 92.28% | 1054.14 / 1699.41 | 45/160 / 96/160 | 40.537 s |
| Flashback, shared then separate | 98.49% / 93.31% | 1035.68 / 1423.47 | 35/220 / 97/219 | 55.072 s |
| Flashback, separate then shared | 88.07% / 95.58% | 1172.45 / 1395.28 | 145/220 / 78/220 | 52.151 s |

Over 36.320 matched guest seconds, Tower A drew about 59.9 frames per guest second in every run. The flashback drew about 34.2 over 48.165 matched guest seconds. All eight Windows captures reported zero packet discontinuities or valid timestamp gaps above 2 ms, and all runs exited normally. Separate threads used 60–61% more process CPU time in Tower A and 19–37% more in the flashback. The pacing advantage reversed with run order in both scenes. These results support retaining shared threads as the default.

### Empty FIFO sleep trial

A private runner let the nondeterministic video thread sleep after draining the FIFO. New FIFO data and asynchronous requests already wake that thread. The comparison used the same instrumented executable with the trial off and on. All four runs used separate threads, 1× Vulkan, Tower A, a seeded shader cache and Windows audio capture.

| Order | CPU ms per guest second, control / trial | Empty polls, control / trial | Maximum vertical blank interval, control / trial | Matching guest DSP |
| --- | ---: | ---: | ---: | ---: |
| Control then trial | 1949.65 / 1846.63 | 61.17 million / 17,520 | 62.87 / 68.17 ms | 37.435 s |
| Trial then control | 1806.94 / 1880.09 | 53.54 million / 17,615 | 63.93 / 85.38 ms | 37.174 s |

The CPU figures cover a common 33.166 guest seconds. In the reverse-order pair, short snapshots around guest second 255 measured 754 ms of video-thread CPU time per guest second with the trial and 710 ms in the control. All four Windows captures reported zero packet discontinuities and all four runs exited normally. The trial stayed private because CPU savings reversed and the longest vertical blank interval increased in both pairs.

A separate stock dev.56 Tower A run used the same 1× Vulkan settings and separate threads. Five-second instruction-pointer captures on the two busiest threads covered guest seconds 253.86–259.38 and 259.38–264.91. The symbol map matched the executable's code section byte for byte. The CPU thread had 90 of 321 samples in the native module, 49 in the native dispatch loop and 17 in the instruction fallback hook. The video thread had 139 of 322 samples across the blocking loop, FIFO payload and command-processor status updates, and 25 in vertex flush and framebuffer cache refresh. Two samples landed in the graphics driver. The sampler briefly suspended each thread, and snapshots include waits. These results point to repeated command-processor work as a target for a controlled trial.

### FIFO watermark store trial

A private runner kept the existing FIFO wake-ups and interrupt checks, and skipped video-side writes when the high or low watermark flag already held the requested value. Four Tower A replays used 1× Vulkan, separate threads, unbound host input, and Cubeb on Display 2 at 5% test volume. The same executable ran with the change on and off in both orders.

| Order | Guest-clock progression, control / trial | CPU ms per guest second, control / trial | Maximum vertical blank interval, control / trial | Matching guest DSP |
| --- | ---: | ---: | ---: | ---: |
| Control then trial | 80.60% / 99.51% | 2127.90 / 1570.91 | 93.15 / 25.78 ms | 28.079 s |
| Trial then control | 100.01% / 97.35% | 1831.10 / 1596.60 | 40.58 / 54.60 ms | 32.857 s |

The CPU comparison covers 24.041 guest seconds common to all four runs. All drew about 59.8 frames per guest second and shut down normally. Windows loopback captured 29.99 seconds of output in each run and recorded zero packet discontinuities or valid timestamp gaps above 2 ms. The trial lowered process CPU time by 12.8–26.2% in both pairs. The pacing improvement reversed in the second pair.

Four 52-second flashback replays used 1× Direct3D 11, with one pair per thread mode. The shared pair used 1080.04 and 1007.43 CPU ms per guest second for control and trial over 46.013 matched guest seconds. Slow samples fell from 82 to 40 out of 208 and the maximum vertical blank gap fell from 425.55 to 50.82 ms. The separate pair used 1311.01 and 1271.51 CPU ms per guest second over 51.285 matched guest seconds. Slow samples fell from 40 to 28 out of 208, while the maximum gap rose from 37.42 to 42.11 ms. The shared and separate pairs matched 49.580 and 55.100 seconds of guest DSP output, respectively. The Windows audio captures each reported zero packet discontinuities or valid timestamp gaps above 2 ms.

The default shared-thread Tower A comparison used the same runner and 1× Vulkan for four 25-second captures. In the first order, CPU cost rose from 1019.79 to 1144.37 ms per guest second over 22.372 matched guest seconds. In reverse order it fell from 1698.18 to 1069.02 over 13.330 matched guest seconds. The unchanged control advanced between 55.43% and 100.44% of normal guest speed across its two runs. The trial advanced between 90.98% and 95.31%. Both pairs matched guest DSP, and all four Windows captures reported zero packet discontinuities or valid timestamp gaps above 2 ms. The CPU savings did not repeat in the default mode.

With the trial enabled, two offscreen Vulkan runs repeated the Dock resume and reload sequence 12 times each with shared and separate threads. Each run verified 24 state loads and at least six further presents after every running reload. Both exited normally, with no recurrence of the unknown-instruction fault. The change stayed private pending a repeatable benefit for the default launch.

### FIFO watermark writes with the current threading default

Separate CPU and video threads are now the default for standard Windows launches. The reduced-write trial skipped GPU-side writes when the high or low FIFO watermark already held the calculated value. The CPU-side updates and interrupt checks continued to run. Two opposite-order pairs per scene used 1× internal resolution on the i5-11400 and RTX 3060 Ti.

| Scene | Backend | Aligned guest interval | Process CPU ms per guest second, standard | Process CPU ms per guest second, reduced writes |
| --- | --- | ---: | ---: | ---: |
| Tower A | Vulkan | 17.95 s | 1,521–1,523 | 1,293–1,305 |
| Underground Passage flashback | Direct3D 11 | 17.90 s | 978–1,004 | 966–982 |

All eight offscreen runs recorded native dispatch and exited normally. Each scene had zero of 292 speed samples below 95%. Each Tower A pair matched at least 16.67 aligned seconds of DSP audio, and each flashback pair matched at least 16.76 seconds. The measured CPU reduction was 14–15% in Tower A and 1–2% in the flashback. Direct measurements on the reported older hardware remain open.

The Windows runner built with the RecompLauncher setting was tested through `Dolphin.ini` in three more 1× Vulkan Tower A pairs. Process CPU time per guest second fell by 2.4%, 13.2%, and 15.9%. All six runs exited normally and had a 100% median game speed. One enabled run had eight of 41 speed samples below 95%. In the repeat, the enabled run had one of 61 below 95% and matched 13.72 seconds of DSP audio against its control. The setting remains experimental and defaults to Standard.

Two order-reversed 1× Vulkan Cargo Dock pairs tested the original reduced-write implementation with GPU synchronization enabled and both independent pose renderers active. Over frames 480–959, standard writes held 82.75–83.12% guest speed and reduced writes held 70.14–70.43%. The minimum modeled startup buffer for 165 Hz grew from 1.64–1.69 seconds to 3.38–3.42 seconds. The reduced-write runs spent 4.94–4.95 seconds in FIFO flush waits in that segment. The standard runs spent about 2.90 seconds waiting at the CPU lead limit. All four runs matched 555 sampled player states and both pairs matched at least 27.52 aligned seconds of DSP audio. The source now applies reduced writes only with ordinary GPU scheduling.

A rebuilt synchronized runner with the setting enabled returned to the original wait pattern. It spent 2.94 seconds at the CPU lead limit and recorded zero flush waits in the late segment. It held 81.70% game speed and matched all 555 sampled player states and all 2,880 sampled framebuffer checksums against the first standard control. This checks the scheduling guard in the Dock prototype.

### Ocelot introduction slowdown

The packaged dev.57 build reached Ocelot's introduction after loading a pre-fight memory card in a fresh process, with 1× headless Vulkan and shared CPU and video threads. Across 194.47 host seconds the guest clock advanced 169.92 seconds (87.4% overall) and the runner logged 8,205 present callbacks. The first eight windows of about five seconds averaged at least 99.6% speed. Later windows fell as low as 67.1%, and 26 of the 38 complete windows fell below 95%. One eight-second CPU sample falls inside the capture. The reported minimum precedes it.

The sampler briefly suspended the busiest thread to read its instruction pointer. The matching runner symbol map was verified against the package's executable code section. Of 513 samples in the later intro, 168 landed in the generated boot module, 84 in private memory, and 203 in the runner. The runner samples included 27 in native register synchronization and 22 in the SSE4.2 texture hash. Separately, 26 samples landed in the Nvidia driver.

A second run loaded the same memory card and repeated the route into the introduction. It captured a private checkpoint in the slow section and shut down normally. Four 29-second replays restored that checkpoint with shared CPU and video threads. The Vulkan pair used the same shader cache seed at 1×. The Null pair ran in the opposite CPU-mode order. CPU time includes all runner threads over the guest interval common to both runs on each backend.

| Backend | Matched guest seconds | Overall speed, hybrid / JIT-only | CPU ms per guest second, hybrid / JIT-only | Samples below 95%, hybrid / JIT-only | Matching guest DSP |
| --- | ---: | ---: | ---: | ---: | ---: |
| Vulkan | 25.125 | 89.1% / 100.1% | 1,106 / 688 | 80/116 / 0/116 | 29.877 s |
| Null | 26.827 | 94.3% / 100.5% | 1,053 / 627 | 65/115 / 0/116 | 31.669 s |

All four replays shut down normally. Draw counts per guest second agreed within 0.01 for each backend. Hybrid used 61% more process CPU time with Vulkan and 68% more with Null. The minimum speeds were 66.5% and 80.1% in hybrid, with JIT-only at or above 99.5% in both replays. The slowdown persists with rendering disabled and the same guest DSP output. These comparisons implicate the hybrid execution path and leave the relative costs of generated code and CPU handoffs open.

Two further offscreen Vulkan runs used the same checkpoint and cache seed. With the regular hybrid module and separate CPU and video threads, overall speed reached 99.1% across the matched 25.125 guest seconds, compared with 89.1% with shared threads. The separate run fell below 95% in 11 of 116 samples and reached a 76.2% minimum. It used 1,586 ms of process CPU time per guest second, up from 1,106 ms with shared threads. In the shared-thread run with the experimental vector route, overall speed rose from 89.2% to 92.1% over 25.709 matched guest seconds and CPU time fell from 1,106 to 1,056 ms per guest second. That run had 71 of 116 samples below 95% and a 71.3% minimum. Both trials matched 30.069 seconds of guest DSP and shut down normally. Each trial ran once, and both still had speed dips.

The windowed comparison ran the separate-thread profile first, reversing the order of the two offscreen hybrid runs. Both windowed runs used 1× Vulkan and Cubeb on Display 2 at a private 5% test volume. Over the 24.208 matched guest seconds, overall speed was 89.5% with shared threads and 98.8% with separate threads. Process CPU cost was 1,199 and 1,738 ms per guest second respectively. Samples below 95% fell from 79 to seven out of 112, and the minimum was 70.7% versus 77.4%. The longest vertical blank interval increased from 33.50 to 55.55 ms. Windows loopback captured 28 seconds of output in each run and reported zero packet discontinuities or valid timestamp gaps above 2 ms. The replays matched 29.169 seconds of guest DSP and exited normally. These measurements support testing separate threads further while the remaining pacing dips and earlier guest fault are investigated.

### Native multiply-add inlining

The private module inlined the native multiply-add and subtract helper so the compiler could specialize single-precision calls and eliminate unused scalar exception results in paired-single instructions. The original arithmetic and exception handling ran in both builds. Disassembly confirmed that the paired-single callers no longer called the shared helper. The compiled module grew by 3,072 bytes. Both builds matched all 2,097,152 synthetic instruction results bit for bit, including both destination lanes, guest FPSCR and host SIMD status. The cases included normal values, subnormals, infinities, signaling and quiet NaNs, four rounding modes and all combinations of flush-to-zero and denormals-are-zero. [Clang inlining attributes](https://clang.llvm.org/docs/AttributeReference.html#always-inline-force-inline)

Two order-reversed replay pairs per scene used the same dev.57 runner, 1× offscreen Vulkan, the same shader cache seed for each scene, unbound host input and shared CPU and video threads. CPU time covers all runner threads and the guest-clock interval common to all four runs per scene.

| Scene | Common guest seconds | Process CPU ms per guest second, reference → trial (reference first) | Process CPU ms per guest second, reference → trial (trial first) | Matching guest DSP per pair |
| --- | ---: | ---: | ---: | ---: |
| Ocelot introduction | 22.656 | 1,212 → 1,099 | 1,118 → 1,156 | 27.031 s and 28.384 s |
| Tower A | 26.560 | 1,005 → 949 | 962 → 954 | 31.687 s and 32.802 s |

The Ocelot speed minimum rose from 49.4% to 71.9% in the first pair and from 68.7% to 70.0% in the reverse pair. Total CPU cost in Ocelot reversed direction, while Tower A's pacing improvement also reversed. Draw rates were within 0.05 per guest second within each scene. All eight runs exited normally.

### Native finite-result fast path

A second private SDK trial returned the result immediately when a native add, subtract or fused multiply-add produced a finite value. Infinite and NaN results followed the existing guest exception and status updates. A synthetic test matched all 5,242,880 instruction results across both builds, including destination lane bits, guest FPSCR and host SIMD status. The linked module was the same size as the reference.

The comparison repeated the two order-reversed pairs in each scene with the same 1× offscreen Vulkan settings. All recorded runs exited normally. CPU cost is normalized by the common guest-clock range in each scene.

| Scene | Common guest seconds | Process CPU ms per guest second, reference → trial (reference first) | Process CPU ms per guest second, reference → trial (trial first) | Matching guest DSP per pair |
| --- | ---: | ---: | ---: | ---: |
| Ocelot introduction | 24.424 | 1,112 → 1,091 | 1,098 → 1,105 | 29.107 s and 28.851 s |
| Tower A | 27.678 | 959 → 960 | 976 → 968 | 32.666 s and 32.496 s |

Ocelot's minimum rose from 66.8% to 75.1% in the first pair and from 66.0% to 73.7% in the second. The trial still averaged about 90% game speed for the sampled scene. Tower A's samples below 95% rose from zero to six out of 112 in the first pair and fell from ten to zero in the second. CPU cost varied within roughly 2% on both scenes.

### Smaller native code chunks

Reducing the code generator's chunk size from 1,024 to 512 instructions split the boot executable's 97,360 covered positions into 191 chunks, up from 96. Both modules had identical code and self-modifying-code ranges. The trial's Windows code section grew by 17,344 bytes.

Four 28-second Ocelot introduction replays used the rebuilt runner, 1× offscreen Vulkan, shared CPU and video threads, unbound host input and the same shader cache seed. Across 22.472 guest seconds common to all runs, the first pair used 1,205 ms of process CPU time per guest second for each module. In reverse order, the control used 1,134 ms and the trial used 1,166 ms. Minimum sampled speed fell from 65.6% to 61.9% in the first pair and from 68.8% to 55.0% in the reverse pair. Guest DSP matched for 26.563 and 27.017 seconds. Each run exited normally.

### Indexed native dispatch

The pinned generator's indexed dispatch option emitted 96 chunks in two runs at the regular chunk size. A private module-table parser accepted those ranges and produced byte-identical ABI coverage, self-modifying-code and chunk hash tables. A lookup test matched the two dispatchers at 1,393,216 addresses spanning each byte around the covered region and random addresses elsewhere.

Four order-reversed 28-second Ocelot replays used the same 1× offscreen Vulkan settings as the smaller-chunk trial. Across the 21.188 guest seconds common to all runs, process CPU cost was 1,276.8 versus 1,269.6 ms per guest second with the control first, and 1,261.5 versus 1,257.3 ms with the indexed module first. The candidate's overall game speed was 77.8–78.7%, and the controls measured 76.2–79.1%. Guest DSP matched for 24.851 and 25.607 seconds in the two pairs. All four runs shut down normally. Easy Setup continues to use linear dispatch.

### Cache-loop routing in Ocelot and Tower A

A private profile redirected just the three-instruction bodies of four data-cache loops in the verified boot module. Whole-routine routing had previously saved CPU time in Tower A and worsened pacing in the Underground Passage flashback. This narrower approach kept the entry and exit code eligible for native execution. Both checkpoints used 28-second offscreen Vulkan captures at 1×, with warm shaders, unbound host input, shared threads and the same runner in both test orders.

Across 21.505 guest seconds common to all four Ocelot replays, CPU cost went from 1,253 to 1,279 ms per guest second in the first pair and from 1,222 to 1,205 ms in reverse order. The full sessions, including boot, recorded 11.0 million native instruction fallback calls in each control and 3.6–3.7 million in each trial. Overall speed remained about 78–80%. Guest DSP matched for 25.627 and 25.898 seconds in the paired captures.

Across 26.159 matched guest seconds in Tower A, CPU cost increased from 1,026 to 1,043 ms per guest second in the first pair and from 997 to 1,038 ms in reverse order. The number of samples below 95% speed rose from 31 to 45 and from 26 to 66, out of 112 per run. The trial executed about 22 million interpreter steps per session, including boot. Entering these ranges directly from native code still uses the interpreter. Paired guest DSP matched for 31.095 and 30.613 seconds. All eight replays exited normally. The narrow routing stayed private.

### Native cache-loop batching

A private x64 runner batched verified iterations of the same four cache loops within the current CPU timing slice. It skipped only lines with an instruction BAT mapping and no overlap with native code or cached JIT blocks. It preserved the separate cycle charges already used by generated instructions and the cache hook. A local check confirmed the emitted instruction shape for all four routines and matched 114,861 modeled timing and counter cases. The runtime comparison used the same executable with batching enabled or disabled, with the order reversed for the second pair.

Over 24.558 matched guest seconds in Tower A, CPU cost fell from 1,078 to 1,024 ms per guest second in the first pair and rose from 1,052 to 1,091 ms in the reverse pair. Samples below 95% fell from 84 to 34 in the first pair and rose from 84 to 86 in reverse order, out of 112 per run. Paired guest DSP matched for 29.318 and 29.750 seconds. Both candidate runs exercised the batching code, and all four runs exited normally.

Over 20.304 matched guest seconds in Ocelot, CPU cost rose from 1,326 to 1,352 ms per guest second in the first pair and fell from 1,330 to 1,318 ms in the reverse pair. Both candidates sustained 74–75% of normal game speed, and both controls sustained about 76%. Paired guest DSP matched for 24.136 and 24.711 seconds, and all four runs exited normally. Other desktop applications used CPU time during the test session. The batching trial stayed private because the CPU gain failed to repeat in either scene. Generated code and the native-to-JIT transitions remain the next targets for the Ocelot slowdown.

### Timing updates at native-to-JIT transitions

The x64 fallback JIT advances the scheduler on entry from the native module. A trial preserved the timer rebase and interrupt check, and used an integer update when the CPU clock was at its standard rate, the old cycle budget was positive, and the next event was still in the future. The scheduler still processes configuration changes and queued events before choosing the path. A local model matched 180,018 timing and boundary cases, including expired events and clock settings that take the existing path.

Four Ocelot replays compared the same executable with this path enabled and disabled in both orders. Across 21.672 matched guest seconds, CPU time fell from 1,252 to 1,183 ms per guest second in the first pair and from 1,237 to 1,202 ms in reverse order. Overall guest speed rose from about 78% to 82–83%. Paired guest DSP matched for 25.553 and 25.665 seconds. These 28-second measurements used offscreen Vulkan at 1× with shared CPU and video threads, unbound host input and a seeded shader cache.

Across 26.326 matched guest seconds in Tower A with the same settings, CPU time fell from 994 to 976 ms per guest second in the first pair and rose from 1,006 to 1,023 ms in reverse order. Paired guest DSP matched for 32.049 and 31.130 seconds. All eight replays exited normally.

The source-built runtime advanced startup on both discs in headless hybrid mode at 99.9–100.0% median guest speed. Both runs recorded native dispatch and exited normally. A Disc 1 JIT-only startup control reached 100.0% median speed and also exited normally. All three observed a 486 MHz guest throttle limit.

The source-built runtime and the previous runner also completed one 28-second windowed pair per scene at 1× Vulkan on Display 2 with Cubeb and a private 5% test volume. In Ocelot, CPU cost fell from 1,290 to 1,266 ms per guest second over 22.239 matched guest seconds. The longest vertical blank gap fell from 106.53 to 88.42 ms, and overall speed rose from 80.0% to 80.6%. In Tower A, CPU cost moved from 1,101 to 1,096 ms per guest second over 26.443 matched guest seconds. The longest vertical blank gap rose from 63.06 to 76.32 ms, and overall speed rose from 95.0% to 96.3%. Paired guest DSP matched for 25.948 and 31.051 seconds, respectively. Each Windows capture recorded zero audio packet discontinuities or valid timestamp gaps above 2 ms. The timing path is part of the source build. Sustained slowdown in Ocelot and long pacing gaps remain open.

### Paired-single SIMD

A private x64 module uses SSE2 for finite paired-single addition, subtraction and multiplication. The original helpers handle nonfinite operands. The candidate preserves the guest's rounding and non-IEEE flush behavior. It matched both result lanes, guest FPSCR and host MXCSR on 2,621,440 synthetic cases that exercised the five changed operations, including all rounding modes and the host denormal controls. The ABI coverage and chunk hash tables were byte-identical, and disassembly showed packed arithmetic and conversion in the modified helpers.

The first four module comparisons used the source-built scheduler update above, the same generated code, and 28-second headless Ocelot replays at 1× Vulkan. Over 21.855 matched guest seconds, CPU cost rose from 1,225 to 1,229 ms per guest second in the first pair and fell from 1,199 to 1,192 ms in the reverse pair. Paired guest DSP matched for 25.992 and 26.995 seconds. All four runs exited normally.

Four Tower A replays used the same settings. Over 26.059 matched guest seconds, CPU cost fell from 1,035 to 1,003 ms per guest second in the first pair and from 998 to 991 ms in the reverse pair. Samples below 95% speed fell from 49 to 13 and from 24 to 14. Paired guest DSP matched for 30.945 and 32.115 seconds, and all four runs exited normally.

Two 32-second pairs ran at 4× internal resolution on Display 2 with Cubeb at a private 5% volume. In Vulkan Tower A, CPU cost fell from 1,144 to 1,067 ms per guest second over 28.045 matched guest seconds, and overall game speed rose from 88.0% to 92.1%. In the Direct3D 11 flashback, CPU cost fell from 1,059 to 956 ms per guest second over 29.663 matched guest seconds, and overall game speed rose from 93.6% to 97.9%. The longest VBlank gap fell from 108.37 to 68.77 ms in Tower A and rose from 60.91 to 76.60 ms in the flashback. The four captures had zero Windows audio packet discontinuities or valid timestamp gaps above 2 ms and exited normally. Paired guest DSP matched for 32.879 and 34.325 seconds, respectively. Each scene had one windowed pair.

The source SDK now compiles these operations with SSE2 on x64. A local Easy Setup run with the desktop launch protocol and a system-only `PATH` reused both verified disc extractions and rebuilt the shared native module in 58.36 seconds. The compiled code section matched the module used in the timed replays byte for byte.

The staged launcher advanced at least 80 headless presentations on each disc with native dispatch and normal shutdown. Card saves and settings remained byte-identical, and all 11,573 indexed package files matched their hashes.

### Comparison with Twin Snakes Recomp v1.0.0

The November 29 release at `1df97e16141511d99018f85d77c11718cabcc50d` compiles both `main.dol` and `mgso.rel` into native C++ functions. It keeps guest registers in local variables between call boundaries and uses host fibers for guest OS context switching. Its Aurora rendering bridge and hardware runtime differ from ModernGekko's Dolphin interfaces. This gives us a reference for improving the cost of compiled gameplay code. A runtime comparison should use builds generated locally from the same disc revision. [Release source](https://github.com/gminustwo/mgs-snakes/tree/v1.0.0) · [Register caching](https://github.com/gminustwo/mgs-snakes/blob/v1.0.0/src/recompiler/emit.cpp)

The pinned Windows source built locally from the USA disc images after staging them under an ASCII path. With graphics and audio disabled, the local build reported the native gameplay module link during startup with each disc selected. The harness ended each test after checking the link. This provides a local native-module reference for a later comparison through shared memory-card saves.

One of its renderer patches removes unused TEV color and alpha constant selectors from shader cache keys. Dolphin already removes both selectors if neither channel uses a constant. An independently implemented trial extends that to remove either unused selector when the other channel uses a constant. A compiled cache reader applied the trial's normalization to the existing pipeline UIDs. Four Ocelot captures each went from 71 unique keys to 65. The two flashback captures retained 46 keys each, and the two Tower A captures retained 35 each. The private runtime loaded the existing Ocelot cache, restored the checkpoint, advanced 200 guest frames in a six-second headless test and shut down normally. The upstream compiler was also running during this smoke test. Frame pacing and throughput still need matched replays. [Aurora patch](https://github.com/gminustwo/mgs-snakes/blob/v1.0.0/patches/aurora/0019-pipeline-key-unused-konst.patch)

After the upstream build finished, four order-reversed 25-second Ocelot replays used seeded caches and 1× offscreen Vulkan. Over 21.388 matched guest seconds, CPU cost fell from 1,162 to 1,154 ms per guest second and from 1,158 to 1,139 ms in the reverse pair. All four ran at about 86–87% of normal guest speed and shut down normally. Guest DSP matched for 25.712 and 25.746 seconds in the two pairs. The shader change remains experimental. Its measured throughput benefit is small beside the remaining slowdown.

The release disables its higher-rate option because game logic follows the original cadence. Its Windows runtime also opts out of process power throttling. The local Windows host accepted and reported the two opt-outs on an isolated process. Their effect on the game's timing still needs a focus and background replay. [Frame-rate guard](https://github.com/gminustwo/mgs-snakes/blob/v1.0.0/src/runtime/settings.h) · [Windows startup](https://github.com/gminustwo/mgs-snakes/blob/v1.0.0/src/runtime/main.cpp) · [Windows QoS behavior](https://learn.microsoft.com/en-us/windows/win32/procthread/quality-of-service)

### Portable Windows compilation trial

The pinned native recompiler regenerated all 97 C++ translation units from the local USA disc in 6.02 seconds. Generated C++ and headers matched the earlier build byte for byte. The bundled LLVM-MinGW compiler targeted the Windows x64 Microsoft ABI and compiled all 97 units in 227.6 seconds with six workers. The compile used Clang's resource headers and small freestanding C++ wrappers, with Visual Studio and Windows SDK paths removed.

The first executable linked those portable objects to the reference host using the developer machine's SDK libraries. With graphics and audio disabled, both discs reached native gameplay module initialization. The harness stopped both processes after observing the link.

The next build separated the host executable from the locally compiled game DLL. The host retained 55 runtime exports and imported six generated data tables. Bundled Clang and LLD compiled and linked all 97 game units without Visual Studio or Windows SDK headers or link libraries. The DLL imports the host executable and Windows' Universal CRT. On a system-only `PATH`, the Windows loader resolved the paired binaries and both discs again reached native gameplay module initialization with graphics and audio disabled.

The split build also loaded the shared Armory South memory-card save in offscreen Direct3D 12 with Windows audio enabled. The last eight seconds reported 57.9–60.0 FPS, a longest frame interval of 37.99 ms and zero audio underruns or dropped blocks. Compiler work overlapped the run. This was a gameplay smoke test. Measure the split build at the Ocelot introduction and Tower A under matched conditions before deciding whether to integrate it with Easy Setup.

An x86-64-v3 variant used the upstream instruction target and disabled floating-point contraction. Its 97 game units compiled in 223.9 seconds with six workers. Both discs reached native module initialization. The same Armory South route reached 59.9–60.0 FPS in its final eight seconds, with a 22.68 ms longest frame interval and zero audio underruns or dropped blocks. The two runs used different CPU targets and background loads, so they establish smoke-test coverage.

A private save-state guard checked the loaded DLL's executable bytes and mapped address along with the host. A title-screen state restored in the same process. One cross-restart attempt succeeded and another was rejected with different recorded build fingerprints. The guard also rejected a state with the alternate DLL under the byte-identical host. Reliable save-state restore across restarts remains open. The memory-card save loaded in both gameplay tests.

### Shared Armory South memory-card replay

Both runtimes loaded the same Armory South save from the game's title menu. The native reference imported the original 24,576-byte payload into a disposable raw card. The dev.71 hybrid build read an isolated copy of the same GCI. Both confirmed the `area06b` gameplay stage and ran with the character idle. The private reference executable included an input diagnostic for issuing menu presses and used the upstream D3D12 renderer. Dev.71 used Vulkan and shared threads. Both used Display 2 and a private 5% test volume.

The native reference reported 59.9–60.0 FPS across its last 12 seconds of frame summaries. Its process used 8.359 CPU seconds across a separate 15.600-second interval in the room, about 536 ms per host second. The hybrid run drew 60.0 FPS over 21.836 seconds, advanced the guest clock at 100.1%, used 780 ms of process CPU time per host second and exited normally. These single runs compare complete runtimes with different rendering paths. The measurements establish a common gameplay checkpoint. The cost of native REL execution during the Ocelot introduction remains open.

### Dev.71 Ocelot thread split

Four 25-second replays repeated the Ocelot comparison on the packaged dev.71 runner and shared native module. They used 1× offscreen Vulkan, a common shader cache seed and unbound host input. Separate CPU and video threads sustained 98.5–98.7% of normal guest speed, compared with 85.3–89.0% on the shared thread. Samples below 95% fell from 76 to 13 and from 83 to eight, out of 100 in each run. Over 20.437 matched guest seconds, process CPU time rose from 1,086 to 1,601 ms per guest second and from 1,136 to 1,585 ms in reverse order. The guest DSP matched for 26.178 and 25.177 seconds in the paired captures. All four exited normally.

One 30-second windowed pair ran on Display 2 at a private 5% volume. Separate threads first sustained 98.8% of normal speed. The shared run sustained 81.8% and included a 471.49 ms vertical blank gap. The separate run's longest gap was 48.15 ms. Over 20.387 matched guest seconds, process CPU cost rose from 1,170 to 1,685 ms per guest second. The two replays matched 26.146 seconds of guest DSP and reported zero Windows audio packet discontinuities or valid timestamp gaps above 2 ms. Both exited normally. The manifest exposes the separate profile as an advanced setting and defaults to shared threading.

### Dev.71 flashback thread split

Two 38-second windowed replays loaded the Disc 1 Underground Passage flashback at 4× Direct3D 11 with the same shader cache and Cubeb settings. Both ran on Display 2 at a private 5% volume. The separate profile ran first in the measured pair. An earlier shared run overlapped a separate game process and was excluded.

| CPU and video threads | Overall guest speed | Samples below 95% | Worst sampled speed | Longest VBlank | Longest new-draw interval |
| --- | ---: | ---: | ---: | ---: | ---: |
| Shared | 97.8% | 35/152 | 69.0% | 43.69 ms | 90.67 ms |
| Separate | 99.6% | 6/152 | 89.5% | 87.94 ms | 133.87 ms |

Over 36.970 matched guest seconds, both runs drew about 32.38 frames per guest second. Process CPU cost rose from 1,010 to 1,210 ms per guest second, and the replays matched 42.674 seconds of guest DSP. Each Windows loopback capture reported zero packet discontinuities and no valid timestamp gaps above 2 ms. Both runs exited normally. This pair shows fewer slow samples alongside longer worst-case gaps. Shared threading remains the default.

### Dev.71 Tower A thread split and Windows power policy

Two order-reversed 33-second pairs replayed the Disc 2 Tower A checkpoint at 4× Vulkan. All four runs used the same preseeded shader cache, below-normal process priority, Cubeb and Display 2 at a private 5% volume.

| Run order | Overall guest speed | Samples below 95% | Longest VBlank | Process CPU ms per guest second |
| --- | ---: | ---: | ---: | ---: |
| Shared, first | 93.5% | 14/132 | 246.69 ms | 1,000 |
| Separate, second | 100.2% | 0/132 | 33.99 ms | 1,562 |
| Separate, first | 100.2% | 0/132 | 23.77 ms | 1,576 |
| Shared, second | 100.2% | 0/132 | 30.93 ms | 995 |

The CPU comparison covers 30.714 guest seconds common to the four runs. The earliest shared run spent about 0.69 process CPU seconds over 2.28 host seconds late in its slowdown, advancing roughly 0.30 guest seconds. Both pairs matched portions of guest DSP output (25.868 and 38.526 seconds respectively). The four Windows loopback captures reported zero packet discontinuities and all runners exited normally. The large slowdown occurred in one replay.

The pinned RecompCore timer initialization already opts out of Windows execution-speed throttling and timer-resolution suppression. A startup experiment initially used an incomplete control mask. The running control and trial processes both reported version 1, control mask 5 and state mask 0 after guest startup, confirming both opt-outs during playback. The project retains the existing timer initialization. [Microsoft process power policy](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation)

A private 65-second shared-thread trace measured a 117.52 ms VBlank gap with 15.62 ms of combined CPU and video thread time. It recorded no overlapping Vulkan waits, shader compile delays, timing-log writes above 2 ms, or throttle oversleeps above 5 ms. The scheduling sampler joined after that gap. During a later 42.49 ms gap, the Vulkan texture readback waited 15.01 ms in the driver. The CPU and video thread was also ready to run in six of ten snapshots within the gap. The trace identifies two contributors to the shorter gap and leaves the longer gap unresolved. The replay reported zero Windows audio packet discontinuities and exited normally.

A 42-second repeat sampled thread scheduling from startup. Its longest measured VBlank was 37.87 ms, with 31.25 ms charged to the combined CPU and video thread in the corresponding trace interval. Four of 13 scheduler snapshots showed the thread ready to run. The repeat had 17 of 168 speed samples below 95%, zero reported audio packet discontinuities and normal shutdown. The 117 ms gap did not recur.

### Dev.71 Tower A graphics backend comparison

Two order-reversed pairs used the same Disc 2 checkpoint, 4× internal scale, accurate framebuffer copies, shared CPU and video threads, normal process priority, and six seconds of warmup after restore. Each 35-second windowed replay used a shader-cache seed for its backend and Cubeb at a private 5% volume on Display 2.

| Backend and order | Overall guest speed | Samples below 95% | Longest VBlank | Process CPU ms per guest second |
| --- | ---: | ---: | ---: | ---: |
| Vulkan, first | 99.4% | 11/140 | 42.60 ms | 1,013 |
| Direct3D 11, second | 100.4% | 1/140 | 27.85 ms | 1,061 |
| Direct3D 11, first | 99.6% | 17/140 | 48.43 ms | 1,068 |
| Vulkan, second | 100.2% | 12/140 | 24.82 ms | 998 |

All four runs recorded about 59.9 new draws per guest second across the same 34.585 guest seconds. The pairs matched 41.246 and 41.424 seconds of guest DSP. All four Windows audio captures reported zero packet discontinuities and the runners exited normally. The pacing advantage reversed with run order. Vulkan used less process CPU in both pairs and remains the default. The intermittent long hitch was absent during these captures, so they leave its backend dependence open.

### Contiguous texture hash trial

A private x64 runtime specialized the four SSE4.2 CRC lanes for contiguous input while retaining the original sample selection and output. It matched the existing function across 294,912 cases spanning sizes, alignment offsets and sample counts. A synthetic 1,280-byte hash took 12–14% less time in two run orders. Full-frame buffers of 573,440 and 675,840 bytes were within about 1% of the reference.

Two order-reversed 25-second Ocelot pairs used the same shader cache and 1× offscreen Vulkan with shared threads and normal process priority. Across 22.139 matched guest seconds, the candidate used 1,095 versus 1,069 process CPU ms per guest second in the first pair and 1,070 versus 1,070 in reverse order. All four replays ran at 90.4–91.2% of original guest speed, paired guest DSP matched for 26.869 and 26.710 seconds, and all four exited normally. The texture hash trial remains private.

### Texture hash sampling stride

A separate trial computes the sampling stride without division when the requested sample count is zero or the stride would clamp to one. Both versions read the same blocks and combine their hashes in the same order. With both MSVC and Clang, the x64 software and SSE4.2 implementations matched across 494,912 comparisons spanning texture sizes, offsets and sample counts. In a synthetic loop over 16–256 byte buffers, the software hash took 6–15% less time and the SSE4.2 hash took 26–31% less time across both compilers.

Two opposite-order 1× windowed Ocelot pairs forced the software hash on Vulkan and limited the runner to one logical processor on each of two i5-11400 cores. Over 14.00 matched guest seconds, CPU use fell by 0.4% and 1.1%. The longest render interval fell from 43.53 to 32.05 ms across the two runs per build. The reverse pair matched 17.52 seconds of aligned DSP audio. The test exercised the fallback independently of the CPU's physical instruction set.

Two further pairs used the normal SSE4.2 path with Direct3D 11 and the same CPU limit. CPU cost fell by 9.0% in one order and 0.1% in the other over 13.71 matched guest seconds. One candidate recorded a 395.73 ms render gap and one reference recorded a 247.84 ms gap. The first pair on each backend differed on the same 289 aligned DSP frames. Matching the sample values across runs found that the same alternate audio also occurred in an earlier CPU texture-decoding control on Vulkan and in a Direct3D 11 reference in this comparison. All eight runs advanced the replay and exited normally with native dispatch and zero interpreter fallback steps. The trial remains private while the hardware-path pacing varies.

## Tool comparisons

I compared public GitHub release asset downloads on November 23, 2026. These totals count binary and installer downloads across available versions and platforms. They exclude source archives, resource packs, and projects whose releases use another platform's game executable. Repeated downloads are possible. The figures describe the sampled projects and exclude distribution outside GitHub.

| GameCube recomp | Downloads in the sample | Performance changes |
| --- | ---: | --- |
| [Luigi's Mansion Recompiled](https://github.com/rob646464/luigis-mansion-recompiled/releases) | 26,308 | Fixed redundant rendering work in the original 30 FPS mode, which had slowed cutscenes and desynchronized sound. Later releases reduced shader preparation work and freed unused textures, render targets, and shader memory. |
| [Skies of Arcadia Legends Recompiled](https://github.com/ogdanimal/SkiesOfArcadiaLegends-Recomp/releases/tag/v0.91.0-beta) | 12,092 | Replaced the earlier Dolphin-derived runtime with a standalone GameCube hardware layer. Its developers measured 1.46× original speed versus 0.88× on one low-power PC core. The project also prepares shaders ahead of play and documents LLVM profile-guided builds in its [build guide](https://github.com/ogdanimal/SkiesOfArcadiaLegends-Recomp/blob/main/BUILDING.md). |
| [Eternal Darkness Recomp](https://github.com/griches/EternalDarknessRecomp) | 8,817 | Runs native code through GXRuntime with host SDK services and native graphics backends. Its high-refresh presentation adds intermediate frames independently of the original game cadence. |

Our save-state slowdown reproduces with graphics and audio output disabled. The Skies runtime comparison is the closest match for current CPU and hardware-layer work. Once gameplay holds its original clock, the Luigi's Mansion work gives us specific tests for redundant per-frame work and shader preparation.

| Project | What to test or reuse |
| --- | --- |
| [Medal of Honor Frontline GameCube Recomp](https://github.com/ant0-blase/MOHFrontline-GC-RECOMP) | The runtime verifies loaded guest bytes before choosing native code for multiple executable images. Twin Snakes needs a related check for its relocatable module, whose addresses may differ by session. |
| [GekkoAOT](https://github.com/ant0-blase/GekkoAOT) | An alternate runtime with direct RVZ input and REL discovery. Its v0.0.9 Windows tool found `main.dol` and `mgso.rel` on the USA Disc 1 RVZ and entered REL compilation. Gameplay compatibility is still unverified. |
| [Twin Snakes Native Port](https://github.com/alphanu1/msg-twinsnakes-recomp) and its [Switch prototype](https://github.com/ramonDias07/MGSTTS-nx) | Public PAL analysis and runtime behavior are starting points for comparisons. Validate every code layout and timing assumption independently on the USA revision. |

BlueWake measured CPU improvements from simplifying translated memory accesses and deadline checks. Its macOS tests compared the same blocks, memory and guest cycles as well as host runtime. Use those checks when assessing similar changes here. Wind Waker Recomp's higher simulation-rate prototype found timing differences in running and ladder movement even after adapting common actor updates. The Dock prototype will keep those updates on their original schedule while testing additional draws. [BlueWake CPU measurements](https://github.com/chrissotraidis/bluewake/blob/cced6493bd6fb0f0470f889f008bd0c064071dfc/docs/PERFORMANCE.md) [Wind Waker simulation tests](https://github.com/elliotttate/Wind-Waker-Recomp/blob/944a1f3c2b130a8086295428a0847938a777a2d7/docs/SIMULATION_60HZ.md)

### Main game module

On the supported revision, `mgso.rel` has 111,582 relocation records that affect executable instructions. Most materialize addresses within the same REL. There are also 8,238 branch relocations into the main DOL. Native dispatch needs to translate both guest addresses and control flow at the game's actual section placement. An address-range check alone cannot validate this, and fixed-address chunk hashes need to account for relocations before they can match loaded code.

The complete REL has the same SHA-256 on both supported discs. Its executable section starts at `0x7F0080EC` in the runtime's GameCube virtual memory region. Its zero-initialized data is allocated separately in main RAM. Applying the relocation records from the disc with that section placement reproduced all 4,540,760 executable bytes in seven saved checkpoints and a fresh headless boot of each disc. The fresh boots used separate profiles and stopped normally.

The experimental builder joins the boot executable and the relocated on-disc sections as compiler input. It reproduced the same input byte for byte from either disc, with the section placement recorded in the supported-build profile. The runtime extends its existing per-chunk verification to code in the virtual memory region. A one-chunk smoke test executed 6,746 native dispatches from the REL and shut down normally. Repeating the cold boot with a deliberately wrong expected hash rejected the chunk, executed zero native dispatches, and also shut down normally. Both tests used the JIT for code outside this chunk and measured a median `1.000` game speed in the opening sequence.

The full module linked successfully and executed REL code at multiple addresses during gameplay. The first matched headless gameplay replay measured median speed of `0.561` with the boot-only module and `0.397` with the full module over 41 samples each. Both exited normally. The full module's runtime reported about 15 million instruction fallback calls in that replay. A second gameplay comparison was stopped early when work paused. The later cutscene replay measured median speed of `1.004` with the boot-only module and `0.990` with the full module over 41 samples each. The full module dipped to `0.837` during that replay. The main module remains experimental.

Repeating the early gameplay comparison with the currently staged Windows runner and alternating the module order measured `0.745` and `0.739` for the boot-only build and `0.417` and `0.422` for the full module. Each run completed the requested sampling window, collected 29 samples, and exited normally. The boot-only module stays selected for regular launches.

In a later profile of the same checkpoint, 9,568 of 9,570 sampled instruction fallback calls were PowerPC data-cache flush or invalidate operations. Two call sites accounted for nearly all of those samples. The runtime continues to process those operations through its cache-coherency path.

A private cache-line trial reused the fallback JIT's single-line invalidation path and skipped searching native chunks for lines outside the small set of compiled ranges. The full module's gameplay replay improved from `0.395` to `0.437` over 41 samples per build. Reversing test order measured `0.429` with the trial and `0.418` with the comparison build over 33 samples each. Gameplay remains below real time. The trial stayed local while the larger native dispatch cost remains unresolved.

A Windows instruction-pointer sample of the busiest thread during the same headless gameplay replay landed inside the full native module 408 times out of 574. Paired-single load, store, and multiply-add helpers were among the busiest named symbols. The stock JIT reached `1.000` median speed on that replay. The full C module reached `0.420` in an uninstrumented repeat and `0.413` with the sampler attached. Runtime profiles, binaries, and instruction addresses stayed local.

A private trial replaced the module's CRT fused multiply-add call with a hardware FMA instruction on the i5-11400. Two runs per build in alternating order measured `0.423` and `0.421` for the reference and `0.419` and `0.406` for the trial, with 33 samples per run and clean exits. Keep the existing floating-point path. The profile points to several hot helpers and large generated chunks. Evaluate code layout and register-state traffic before tuning individual floating-point calls further.

A separate paired-single trial replaced the power-of-two calls in quantized loads and stores with exact single-precision scale constants. The comparison matched all 6,291,456 tested load conversions and 3,075,072 tested store conversions, including signed and unsigned types, edge inputs and the full scale range. A synthetic loop ran about three times faster on the CPU.

Four headless runs per checkpoint alternated the reference and candidate modules on the dev.26 runner. CPU time uses the same range of advancing guest video frames in each run. Dispatch samples confirmed native REL execution and all eight runs exited normally.

| Checkpoint | Matched frames | Reference → candidate, reference first | Reference → candidate, candidate first | Candidate median game speed |
| --- | ---: | ---: | ---: | ---: |
| Disc 1 Heliport | 1,463 | 20.213 → 19.481 ms/frame | 19.466 → 19.558 ms/frame | 85.6–85.7% |
| Disc 2 Tower A | 1,078 | 22.910 → 22.808 ms/frame | 23.133 → 22.627 ms/frame | 72.8–73.1% |

The improvement was small in Tower A and varied with run order at the Heliport. The trial remains private. The regular build continues to use the native boot module with JIT gameplay fallback.

GekkoAOT already compiles secondary modules and translates between compile-time and live addresses. Its standalone ABI is different from the current runtime's. The local DOL passed its ABI probe. REL linking and gameplay are still unverified in that tool.

### Experimental LLVM backend on Windows

Replaying the early gameplay checkpoint with the earlier LLVM boot module reproduced `0xC0000409` on shutdown. The debugger traced the abort to the CPU manager joining its play-time tracking thread. The LLVM build changed `XMM7` across the CPU run loop, and the caller had kept the thread handle in that register. The C reference preserved the register and shut down normally. The ABI requires functions to restore `XMM7` before returning. [Windows x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention#callercallee-saved-registers)

The Windows RecompCore LLVM path now returns through generated function frames so they restore the caller's registers. The rebuilt module preserved `XMM7` and shut down normally in the same debugger replay. The build also supplies the SDK's native-region check, which permits native chaining when no host-call hook is installed.

The module linked against the SDK from a fresh runtime staging run. On the same runner without the debugger, the early gameplay checkpoint measured `0.718` median speed with C and `0.486` with the experimental LLVM boot module. The later cutscene reached `0.727` median speed with LLVM. Each headless replay completed 29 samples and shut down normally. The LLVM gameplay run logged more than nine million native dispatches. The regular launcher selects the C build.

## November 30 stability replays

The Windows dev.71 package replayed Ocelot at 1× offscreen Vulkan, Tower A at 4× offscreen Vulkan and the Underground Passage flashback at 4× offscreen Direct3D 11. Each scene had two runs per threading mode in reversed order. Host controller input was unbound. Sustained speed uses the actual guest tick rate divided by the 486 MHz throttle rate. CPU cost uses the guest-clock interval common to all four runs in each scene.

| Scene | Sustained speed, shared | Sustained speed, separate | Samples below 95%, shared → separate | Process CPU cost, shared → separate |
| --- | ---: | ---: | ---: | ---: |
| Ocelot, 15 s per run | 86.5–90.7% | 99.9–100.0% | 109/122 → 6/122 | 1,100–1,154 → 1,624–1,699 ms per guest second |
| Tower A, 25 s per run | 99.7–99.8% | 99.5% | 4/202 → 0/202 | 917–926 → 1,476–1,509 ms per guest second |
| Flashback, 25 s per run | 96.9–98.9% | 99.6% | 29/202 → 0/202 | 1,009–1,052 → 1,303–1,314 ms per guest second |

All 12 runs advanced guest draws and presents and shut down normally. The Tower A and flashback runs passed the 95% sustained speed and two-second sampled video pause checks. Separate threads used more process CPU in all three scenes. The runs used offscreen rendering with host audio disabled.

A separate 1× Vulkan comparison replayed the later Escape Route state from progress 345 for 15 seconds per run. Both hybrid runs reported a 100% median. One sustained 93.6% of normal speed, dipped to 59.2%, and had 20 of 61 samples below 95%. Both JIT-only runs stayed within 1% of normal sustained speed, with zero of 122 samples below 95%. The ending and continuous playthrough remain open.

The freshly built dev.72 candidate replayed Ocelot for 75 seconds with the new threading default, 1× windowed Vulkan and Cubeb audio. It sustained 99.7% of normal guest speed and recorded six of 300 samples below 95%. Its longest VBlank interval was 31.23 ms. New draws averaged 53.82 per host second across the mixed-cadence scene. The same candidate replayed the final pursuit for 35 seconds at 4× offscreen Vulkan and sustained 99.9% of normal guest speed with zero of 141 samples below 95%. Both replays passed the sustained speed and video pause checks, recorded native dispatch and shut down normally.

A scripted pursuit test then reproduced a stall while issuing repeated input and screenshot commands with separate threads. The eleventh capture missed a four-second deadline. During the wait, the guest clock advanced about 0.30 seconds and the runner reported eight more presents. The shared-thread control completed all 30 captures. Moving screenshot submission to the video presentation callback removes the CPU and FIFO pause from that command. The rebuilt runner completed two 30-capture runs in each thread mode, including a queued screenshot after resume in each run. All four runs stopped normally.

With the corrected capture path and separate threads, a longer input-driven attempt from pursuit progress 345 completed 450 successive screenshots and reached the Game Over menu. Story progress stayed at 345. The runner shut down normally. The pursuit clear and ending remain open.

## November 30 upstream graphics fix review

These graphics fixes target the Aurora renderer used by `gminustwo/mgs-snakes`. Two Snakes, One Box uses the Dolphin-derived renderer in RecompCore. The review used the exact RecompCore revision in `dependencies.lock.json`.

| Upstream change | Result for Two Snakes, One Box |
| --- | --- |
| [Codec backdrop #15](https://github.com/gminustwo/mgs-snakes/pull/15) | The guest-memory copy restores the backdrop in dev.73 even with a legacy texture-only preference. Vulkan passed at 1×, 4× and 6×, and Direct3D 11 passed at 4×. An addressed GPU capture that retains higher-resolution detail remains experimental. [Candidate results](STATUS.md#december-1-codec-graphics-compatibility) |
| [Bump mapping #17](https://github.com/gminustwo/mgs-snakes/pull/17) | The pinned renderer computes TEV indirect S/T offsets from the selected texture coordinates before testing whether the stage samples a texture. It also handles the accumulated coordinate for later stages. This addresses Aurora's dropped-offset case in source. A dedicated gameplay visual comparison remains open. [RecompCore shader generator](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/VideoCommon/PixelShaderGen.cpp#L1136-L1399) |
| [Environment maps #19](https://github.com/gminustwo/mgs-snakes/pull/19) | The pinned renderer applies the GX scissor-box offset to both scissor bounds and viewport coordinates. The merged report uses Dolphin as its visual reference. Matching the Tank Hangar and character lighting in gameplay remains open. [RecompCore scissor and viewport](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/VideoCommon/BPFunctions.cpp#L100-L225) |
| [CRT gamma #18](https://github.com/gminustwo/mgs-snakes/pull/18) | Optional color treatment. RecompCore already has separate gamma controls. Leave the current profile as the comparison baseline. |

The first-person snow slowdown fix eliminates repeated sweeps in Aurora's widescreen HUD placement table. Our renderer has no equivalent table. [Aurora HUD patch](https://github.com/gminustwo/mgs-snakes/commit/781d61329d472c3d373b698b0cc8000fb6264baf)

The native register-local optimization is a lead for generator work. That emitter can retain registers across its own instruction sequences. Our native/JIT transitions must still synchronize guest state when handing execution back to RecompCore. [Upstream emitter change](https://github.com/gminustwo/mgs-snakes/commit/73372c40c2c60e14905337855c8865bce8a7fa31)

### December 1 v1.0.1 follow-up

The upstream post-credits crash was reproduced with its accelerated DVD reads enabled. RecompCore's `FastDiscSpeed` defaults to false, and the dev.73 manifest and bundled Twin Snakes game settings do not enable it. With this default, reads use the emulated drive's seek, buffer and transfer timing. A full ending-to-score-screen run remains an open check for our build. Any future fast-loading mode should keep streaming reads at the emulated drive's original timing. [Upstream issue #23](https://github.com/gminustwo/mgs-snakes/issues/23) [RecompCore DVD read timing](https://github.com/ExpansionPak/RecompCore/blob/cf8ceb81b47d6172164cd0572f57aa7624719f33/Source/Core/Core/HW/DVD/DVDInterface.cpp#L1043-L1130)

Three packaged dev.73 Vulkan replays advanced the Tank Hangar, Ocelot introduction and Heliport checkpoints and produced four screenshots each. These confirm scene rendering and progression. A matched comparison against a reference for jacket and face bump detail and the Tank Hangar environment-map alignment remains open.

## Frame-rate investigation

Use `scripts/benchmark_boot.py --min-new-frame-rate FPS` with `--min-guest-speed` and `--max-guest-speed` when testing an unlocked candidate. The frame-rate threshold counts new framebuffers per host second and excludes repeat presentations. The guest speed bounds catch both slowdown and acceleration. Follow these checks with comparisons of guest state, audio and newly rendered scene output. The original-speed dev.73 Dock replay measured 60.805 new framebuffers per second and passed the 95% guest-speed check, so the 100 FPS threshold correctly rejected it.

The packaged dev.73 runner passed two 18-second original-clock replays with separate CPU and video threads at 1×. The Cargo Dock on offscreen Vulkan advanced at 98.4% of the 486 MHz guest clock and averaged 59.02 new framebuffer presentations per host second. The Disc 1 Underground Passage flashback on offscreen Direct3D 11 advanced at 98.6% and averaged 37.59. The present callbacks and new framebuffer counts advanced equally in these runs. The measurements describe the normal presentation path with duplicate frames skipped. Both runs recorded native dispatch and shut down normally. An initial replay with the flashback checkpoint and Disc 2 mounted stalled and was excluded.

A separate offscreen Direct3D 11 comparison used the same Disc 1 flashback checkpoint. The default profile recorded 675 new framebuffers across 675 present callbacks and sustained 96.5% of the guest clock. Enabling duplicate presentations recorded 660 new framebuffers across 967 callbacks, including 307 repeats, and sustained 89.8%. Both runs shut down normally. The replay windows covered different amounts of guest time, so this pair does not isolate the cost of repeats. Successful unlocked-frame-rate tests must measure new scene renders separately from presentation callbacks and check the original guest clock.

The pinned runtime derives game speed from emulated CPU ticks and wall time. `VideoInterface` counts vertical blanks, and `Core::Callback_FramePresented` counts host presentations, including repeated frames when enabled. The audio interface schedules samples using the emulated CPU clock. To measure game work directly, a private JIT probe recorded function entries and indirect calls against emulated CPU ticks. The task scheduler ran at a median 29.95 Hz over 346 passes in a dialogue replay and 59.96 Hz over 677 passes in gameplay. These passes dispatched 53 and 115 distinct callbacks, respectively. Both replays maintained the original guest clock. Map camera, animation, and draw callbacks before changing their rates. [PAL task scheduler analysis](https://github.com/alphanu1/msg-twinsnakes-recomp/blob/d1fbfec2281042d2eaef43dbb20afedb0ae1d364/config/symbols/mgso_pal.rel.symbols.txt)

PowerPC instruction fingerprints identified the matching SDK routines in the USA executable. A JIT probe measured their median call intervals in an in-engine dialogue scene and in dock gameplay, using emulated ticks with offscreen Vulkan. Both runs completed at 100% median game speed.

| Guest operation | Dialogue | Dock gameplay |
| --- | ---: | ---: |
| `GXCopyDisp` copies the rendered framebuffer | 29.95 Hz | 59.95 Hz |
| `VISetNextFrameBuffer` submits the buffer to the video interface | 29.97 Hz | 59.94 Hz |
| `PADRead` reads controller state | 59.94 Hz | 59.94 Hz |
| The traced engine viewport call sets up the draw | 29.97 Hz | 59.93 Hz |

The same engine viewport call site tracked the display-copy cadence in both scenes. Four perspective upload sites also followed roughly 30 Hz in dialogue and 60 Hz at the Dock. In a follow-up trace, one overlay call site built a view matrix into the same destination in both scenes. For that destination, the median interval was 33.369 ms across 372 calls in dialogue and 16.679 ms across 740 calls at the Dock. In dialogue the same call site also built matrices into a second destination twice per update. The USA matrix routine matches the PAL `C_MTXLookAt` symbol position relative to neighboring SDK functions and calls the expected vector normalization and cross-product helpers. Animation and camera-input update rates still need separate traces. [PAL SDK symbol reference](https://github.com/alphanu1/msg-twinsnakes-recomp/blob/d1fbfec2281042d2eaef43dbb20afedb0ae1d364/config/symbols/main.dol.symbols.txt) [libogc view-matrix API](https://github.com/devkitPro/libogc/blob/master/gc/ogc/gu.h)

A separate trace grouped SDK calls between guest framebuffer copies. Across 512 Dock intervals near 60 Hz, the median interval contained 77 position-matrix uploads, 11 normal-matrix uploads, 38 projections and four look-at calls. The Dock trace found ten position-matrix call sites. In the Underground Passage flashback, the typical draw uploaded 19 position and three normal matrices in both the 30 and 60 Hz parts. This measures what each draw consumes. Identifying which camera and model inputs can be evaluated for an extra draw is the next step.

Two native Windows replays with the private JIT tracing runner recorded the guest scheduler, `RenderView` and `GXCopyDisp` together. All 732 complete Dock intervals and all 615 complete flashback intervals contained the same five ordered `RenderView` call sites followed by one display copy. The Dock's median interval was 16.68 ms, with 5.85 ms between the first and fifth view calls. In the sampled Dock window the host received 118.69 presentation callbacks per second and only 59.35 new framebuffers per second. The five view calls describe one frame's render sequence. For the 120 Hz prototype, trace the caller that owns the sequence and check its state writes before attempting to run the sequence between scheduler ticks. [View symbol reference](https://github.com/gminustwo/mgs-snakes/blob/v1.0.0/config/GGSEA4/symbols.txt)

The Dock follow-up found four view callbacks behind a single indirect call at `0x7f3aea5c`. Local instruction analysis linked its dispatcher at `0x7f3ae924` to scheduler callback `0x7f3b7a44`. The existing scheduler traces reached that callback 676 times at the Dock and 346 times in dialogue. This identifies a render entry point below the scheduler. One view callback has two direct stores outside its stack frame, and the outer callback invokes several other routines before and after the view dispatcher. Those destinations and callees need tracing before an extra invocation can be treated as render-only.

A follow-up Windows JIT trace at the Dock recorded 554 complete invocations of the scheduler callback. Every invocation made two writes selecting the current view and cleared the same field in 98 object entries across those view iterations before rendering. A separate pair of stores set and cleared a global flag around one of the five draws. The trace measured 60.52 new framebuffers per second at 100% median guest speed. The flag's lifetime was one draw in this replay.

The next Dock replay probed all 28 direct load instructions in the linked image with the cleared field's displacement. Across 552 recorded render cycles, the only active site read a float from a field initialized by the same routine's matrix copy immediately beforehand. The view routine also has a separate site that sets the cleared halfword to one during a draw. This narrows the Dock prototype to the view callbacks and their render-state setup. The scan covers direct loads at one displacement. Indexed uses, consumers with a different base pointer, and other scenes still need validation.

An isolated Windows Vulkan JIT experiment called the view dispatcher twice in the original render callback. A control routed the same callback through the same trampoline with one dispatcher call. The control logged five view draws in each of 612 complete callback intervals and presented 60.86 new framebuffers per second. With two calls it alternated between ten view draws and no view draws in the 616 complete intervals, producing 29.65 new framebuffers per second. The first dispatcher call took a median 7.51 ms of guest time in the double-call run. Both runs held 100% median guest clock speed and stopped normally.

A follow-up trace identified the game's frame-skip timing branch. With two dispatcher calls, the timing branch set the skip bit and disabled rendering in 246 of 492 complete intervals. The draw target was available throughout. The single-dispatch control left rendering enabled in all 496 complete intervals.

A separate private build forced rendering through that branch and added a GX display copy between the two draws. It recorded ten view draws and two display copies in each of 450 complete intervals. With the same graphics profile and an immediate-XFB override requested in both runs, the two-copy experiment measured 93.85 new framebuffers per second at 89.2% median guest clock. The single-dispatch control measured 61.02 at 100%. These are headless framebuffer counts. The test did not verify visually distinct motion, windowed pacing or audio timing. It shows the cost of forcing both full draws through the original callback. An unlocked mode needs cheaper intermediate draws or a separate render path that meets the original guest clock.

Using separate CPU and video threads with the packaged dev.73 runner, the patched Dock checkpoint reached 107.71 new framebuffers per second at 99.09% sustained guest clock in Vulkan JIT. A 15-second repeat reached 107.40 at 100.23% and passed both the 100 FPS threshold and the 95–105% guest-clock bounds. Hybrid AOT reached 104.47 on Vulkan and 103.47 on Direct3D 11, with sustained clocks of 91.47% and 90.78%. The Vulkan hybrid AOT single-draw control measured 61.01 at 101.61%. These results establish headroom for an extra framebuffer in the Vulkan JIT Dock replay. They leave the private frame-skip bypass, interpolated camera and object motion, audio, and windowed pacing unvalidated.

A separate visual check captured the presented Dock images from both paths with the same dev.73 Vulkan JIT runner. Among the final 65 images, 32 adjacent pairs were exact RGB matches in the single-draw control and 17 in the two-copy trial. The two-copy trial alternated between larger and near-zero pixel deltas. The latter had a median below 0.001 on the 0–255 mean absolute RGB difference scale. The current extra draws repeat the existing scene state, and this capture does not demonstrate intermediate camera or object motion. PNG readback and encoding reduced both capture runs to about 25 counted new framebuffers per second, so the visual sample does not establish presentation cadence.

A Dock trace connected the camera matrix output to the view used by all five draws. In all 497 complete dispatcher intervals, the camera update ran once after the five draws and wrote its prepared matrix to the view consumed in the following interval. The median time between those camera updates was 16.686 ms. This identifies where to capture consecutive camera samples for a render-time midpoint without running the camera update twice.

A private moving-Dock test applied the midpoint of 13 translation components from the previous and current camera matrices to the extra draw. It restored the current translations before the ordinary draw. A sampled interval showed all 13 applied values between their endpoints and within single-precision rounding of the expected midpoint. The last completed restore also matched all 13 values from the previous interval. With PNG dumping disabled, an eight-second Vulkan JIT replay at 1× measured 107.29 new framebuffers per second at 98.86% of the original guest clock. PNG captures still showed near-zero pixel differences in many adjacent images. The test verifies the matrix change in guest memory and leaves visible intermediate motion, rotation, animation, camera cuts, and timing outside the Dock open.

An isolated follow-up wrote the extra draw and ordinary draw into separate XFB buffers so each image could be checked after its GPU copy. The 512 × 448 YUYV pair was byte-identical in the two-copy control. With camera translation interpolation, 7,593 of 458,752 bytes differed, including 1,002 luminance samples in the central quarter of the image. The headless Vulkan JIT trial recorded 105.11 new framebuffers per second at 98.23% of the original guest clock. This verifies that the camera midpoint changed the rendered image in one sampled pair. The diagnostic reused the game's alternate buffer for capture. Windowed pacing and motion across multiple scenes still require validation.

A private Dock trial began checking the camera history for translation jumps. If any world-position component changed by more than the experimental 128-unit threshold, the trial discarded the previous sample and issued only the ordinary draw for that interval. A synthetic 1,024-unit discontinuity triggered exactly one fallback in an idle replay. The idle control triggered none, and the trial resumed midpoint draws after reseeding. During moving replays the check rejected 14–16 intervals, and the two runs measured 104.80–108.44 new framebuffers per second at 99.29–101.16% of the original guest clock. This threshold is specific to the diagnostic. Camera rotations and real scene transitions still need separate checks.

A follow-up checked the orientation basis as part of the history reset. A seeded 90-degree change with the same camera position triggered exactly one fallback, followed by resumed midpoint draws. The unmodified Dock history triggered none. In the Disc 1 Underground Passage flashback checkpoint, the prototype recorded one translation fallback before the state sample and continued rendering. That seven-second headless Vulkan JIT run produced 99.34 new framebuffers per second at 98.68% sustained guest clock. The original checkpoint recorded 52.91 at 101.56% in the same test. This measures output and clock behavior in a second scene. It leaves visual continuity across cuts and audio synchronization open.

The flashback audio comparison used the packaged dev.73 runner, Vulkan JIT, separate CPU and video threads, and the same checkpoint with and without render interpolation. After accounting for different startup lengths, the two headless DSP captures had 12.66 seconds of exactly matching PCM. The windowed comparison also matched 12.56 seconds of DSP output. Process-specific Windows loopback recorded 9.99 seconds per run with no packet discontinuities or gaps over 2 ms. The DTK tracks were silent in this checkpoint.

The windowed control measured 48.87 new framebuffers per second at 99.95% sustained guest clock, and the prototype measured 93.09 at 99.90%. Render intervals fell from 16.79 to 10.53 ms at the median, while the 95th percentile fell from 34.37 to 30.97 ms. These runs establish that this flashback checkpoint preserves generated audio and continuous Windows audio output. The long render intervals remain, and dialogue lip sync, optical-disc music, and other scenes need separate validation.

Two windowed Vulkan pairs tested a six-millisecond minimum interval between immediate presentation submissions. Both used the same two-draw flashback checkpoint and private runtime, with the interval disabled in the control and the order reversed in the second pair. The short end of the render interval distribution improved from about 1.4 ms to 6.0 ms at the 5th percentile. The 95th percentile fell from 30.65–30.74 ms to 27.81–27.91 ms. New framebuffer rate fell from 91.7–93.8 to 84.4–85.9 per second. All runs held 100% median guest speed and recorded zero Windows audio discontinuities. The six-millisecond wait removed the tight bursts at the cost of useful frames. The public runtime retains its original presentation behavior. Benchmark summaries now report the 5th and 95th percentiles together.

Moving the same minimum interval to the Vulkan submission worker produced a different result. Two reversed pairs logged actual calls to `vkQueuePresentKHR` over the same measurement window as the guest clock and Windows process audio. The 5th-percentile queue interval rose from 1.30–1.40 ms to 6.43–6.45 ms and the 95th fell from 30.53–30.60 ms to 26.78–26.91 ms. The queue retained 91.88–93.23 calls per second versus 93.87–94.05 in the controls, with no errors or audio discontinuities. These timestamps measure queue submission. They do not measure screen scanout.

The Windows device exposed `VK_EXT_present_timing`. A Win32 surface query confirmed support for relative presentation targets and first-pixel-out timing feedback. Absolute targets were unavailable on that surface. This provides a route to pacing through the driver and measuring display timing without sleeping on the submission worker. The current pinned Vulkan headers do not define the extension. [Khronos presentation timing specification](https://docs.vulkan.org/features/latest/features/proposals/VK_EXT_present_timing.html)

A private Windows Vulkan build enabled the extension on a FIFO swapchain and requested first-pixel-out feedback. In two nine-second flashback replays, the driver accepted 843 presents without a target and 844 with an 8.333 ms relative target over the sampled portion. It returned 526 and 521 nonzero first-pixel-out timestamps, respectively. Both runs had the same 6.06, 18.18, and 36.36 ms intervals at the 5th, 50th, and 95th percentiles of those timestamps. Both held 100% median guest speed and recorded no Windows audio discontinuities. This experiment found no spacing improvement from the relative target on this display. The prototype did not attach unique present IDs or count feedback with missing timestamps, so the gap between submissions and reported timestamps cannot yet be attributed to dropped frames.

Repeating the relative-target comparison with unique present IDs produced complete feedback for all 910 measured submissions in each run. The control reported 555 nonzero first-pixel-out timestamps and 355 zero timestamps. The relative-target run reported 559 nonzero and 351 zero. Both had a median first-pixel-out interval of 18.18 ms.

With the six-millisecond wait on the Vulkan worker, a paired windowed flashback replay reported nonzero first-pixel-out timestamps for 913 of 916 measured submissions. The unpaced control reported 576 of 921. First-pixel-out rate rose from 58.90 to 93.29 per second, and the 95th-percentile interval fell from 36.37 to 24.24 ms. The paced run held 99.90% of the original guest clock, with no Windows audio discontinuities in either run. This was one pair on the 165 Hz display. It verifies the extra frames reached the scanout stage in this replay and leaves pacing on other displays, full gameplay, and render cost in hybrid AOT open.

The source build now includes the optional submission-worker wait. The public benchmark can enable it with `--windowed Vulkan --vulkan-present-gap-ms 6`. The rebuilt runner completed a stock Dock replay at 59.51 new framebuffers per second and 99.29% sustained guest clock. With the private interpolated Dock checkpoint, the rebuilt runner measured 106.34 new framebuffers per second with its default settings and 108.78 with the wait enabled. Both passed the guest-clock bounds and shut down normally. These Dock checks count rendered output. The earlier flashback trace supplies the scanout measurement.

In two order-reversed headless Vulkan pairs, hybrid AOT took 2,032–2,060 process CPU milliseconds per guest second during the two-draw Dock replay, versus 1,175–1,177 in JIT-only over a common 6.97 guest seconds. The two hybrid runs advanced at 91.43–94.10% of the guest clock. A separate dispatch sample put paired-single vector routines, data-cache loops, and byte-copy routines among the busiest native sites.

Keeping cache routing alone at `8001da20-8001da7c` left hybrid speed below 95%. Routing just `80025ffc-800260fc,800050b4-800051ec` to JIT reduced hybrid process cost to 1,818 ms per guest second and held 99.31% of the guest clock at 108.61 new framebuffers per second. Shutdown telemetry recorded 27.3 million native dispatches. Adding the cache range lowered cost further in one run. This experiment uses `STATICRECOMP_FALLBACK_RANGES` in the isolated runner environment.

A fifteen-second audio-dump repeat with only the math and copy ranges routed sustained 100.86% of the guest clock at 109.82 new framebuffers per second. Its DSP audio matched the unrouted control's entire 10.594-second overlapping stream. An earlier routed audio run briefly dropped to 51.8% reported speed. These short Dock trials establish a hybrid route worth testing across more scenes, with stutter and windowed scanout still open for hybrid mode.

The private runtime activated Dock interpolation on the CPU thread after loading an original, unmodified Dock checkpoint. It checked the USA revision, Dock stage, camera state, original render instructions, and free scratch space before installing the experiment. The JIT run measured 108.84 new framebuffers per second at 99.62% sustained guest clock. The hybrid run with the math and copy routing measured 109.24 at 99.99%, logged 37.0 million native dispatches, and stopped normally. A separate unmodified Underground Passage flashback loaded with the same test option and kept the original render path. These checks remove the modified-checkpoint dependency for the Dock test. Fresh gameplay into and out of the Dock and persistence across state operations remain open.

One runtime reloaded unmodified Dock, flashback, and Dock checkpoints in order. The replay measured 98.00, 58.33, and 102.33 framebuffers per second over short windows and stopped normally. The hook activated only on the two Dock loads. A savestate created with the prototype active contained both changed render instructions and the injected scratch code. The prototype therefore needs a save path that keeps the experimental instructions and in-progress extra draws out of ordinary savestates before it can ship. The separate fresh title input replay timed out before Dock activation. The elevator input replay reached the door and stayed in the Dock.

A private save preparation hook restored the original instructions and cleared the diagnostic memory before the state serializer ran. Three of seven requests reached a safe CPU point and produced files with both original instructions and zeroed scratch memory. The other four requests arrived during extra renders and produced no file. Starting ordinary dev.73 and loading a resulting state succeeded at 59.64 new framebuffers per second and 99.50% sustained guest speed. The diagnostic runner resumed extra draws after the saves. Saving during an extra draw still needs a deferred request that completes automatically at the next safe point.

The first deferred implementation captured a state inside a timing event, and one of its saves stalled the stock runtime. The revised trial lets the current extra draw finish, holds new extra draws while a save is pending, and captures on the regular CPU save path. It completed seven of seven requests, including a burst of three deferred requests. All seven contained the original render instructions and empty diagnostic memory. Stock dev.73 loaded and advanced from each save at its original clock. The prototype resumed at 110 new framebuffers per second. An immediate load during a pending save still needs an ordered handoff. Pause and shutdown races remain untested.

A private follow-up queued loads behind a pending save and waited for the existing save worker to complete its write before loading. All 12 same-file save/load pairs completed in the diagnostic runner, including one confirmed overlapping pair. All 12 files passed the instruction and scratch-memory checks. The stock dev.73 hybrid runner stalled on the second file in a serial load test, although that file loaded and ran at the original clock in fresh stock JIT and hybrid processes. A stock control restored the original Dock checkpoint 12 times in one process. A variant that let the original renderer run for about 67 ms before capture completed five pairs before a pending save and load failed. Repeated stock loading remains a release blocker for the prototype.

The same 12 states completed serial loads in the shipped dev.73 runner with Vulkan JIT and separate CPU/video threads, and with hybrid AOT and shared threads. In hybrid AOT with separate threads, both Vulkan and Direct3D 11 stalled after loading the second state with default graphics settings. With immediate XFB presentation it stalled on the eleventh, and with the experimental math and copy routing it stalled on the ninth. A source-built runner with the opt-in pacing patch inactive passed all 12 in one run, and a diagnostic rebuild from the same source passed two more. These results narrow the reproduced stall to the shipped hybrid/separate-thread path and leave the reason for the build difference unverified.

### Pause and save during experimental draws

The first pause test stopped the guest during an extra Dock draw. The following save did not produce a file while the guest stayed paused. The same private runner with extra draws disabled completed six paused save/load cycles. A revised private runner holds new extra draws on a pause request and checks from the video-field callback that the current draw has returned and any deferred save has left the queue before pausing the core.

Headless Vulkan JIT with separate CPU and video threads completed six pause, save, load, and resume cycles on the revised runner. The guest clock stayed fixed while paused. After resuming, the framebuffer counter advanced by 131–155 over each 1.5-second sample. A save followed immediately by stop also finished and the process exited normally. All seven saves contained both original render instructions and empty diagnostic scratch memory.

A second Vulkan JIT run queued a save before each pause and requested another after the pause took effect. All six cycles completed. The first 1.5 seconds after a resume advanced 1.235–1.501 guest seconds and 118–149 framebuffers. All 13 output saves passed the instruction and scratch-memory checks. The short post-resume windows include slowdown and do not establish sustained pacing.

The publicly packaged dev.73 runtime loaded all seven files from the first run serially and advanced at the original clock after each load. The replay passed in both Vulkan JIT and hybrid mode with separate threads. This covers these pause and shutdown saves. The earlier repeat-load stall involved a different set of saves captured while running.

The same runner in routed hybrid mode completed the first cycle when a new save was queued immediately before pause. The second pause exceeded its readiness timeout with separate CPU and video threads. With shared threads, the first resume advanced less than one guest second in the 1.5-second sample. The stock-timing hybrid control with separate threads completed all six cycles. The readiness and guest-speed failures keep the hybrid prototype experimental.

Later traces showed that the CPU lock used by savestate operations briefly reports the core as paused while it is still running. The diagnostic pause wait now uses the core lifecycle state. A separate change limits instruction cache invalidation to the lines touched by the extra draw. In the first runs, the median cache refresh took 17.7 μs with targeted invalidation and 621.7 μs with the full reset. With targeted invalidation, routed hybrid completed two six-cycle Vulkan runs with separate CPU and video threads. Each cycle queued a save before pausing, repeated the pause request, and saved and loaded while paused. Resuming produced 153–170 framebuffers and advanced 1.418–1.535 guest seconds in each 1.5-second sample. The full-reset control still timed out on its third pause.

All 25 files produced across the two targeted runs passed the original-instruction and empty-scratch checks. The second run did not write its final save when shutdown immediately followed the request. In the released dev.74 runner, twelve of the first run's saves resumed in serial Vulkan JIT loads. The shutdown save failed to resume both in that sequence and in a fresh JIT process. With separate-thread hybrid, a paused save failed in the serial load sequence and succeeded alone in a fresh process. These tests leave two separate blockers around saving at shutdown and serial hybrid reloads.

The next private build continued dispatching deferred save jobs and waited for the save writer before stopping the core. Five of six headless Vulkan hybrid trials wrote three queued saves and exited normally. The remaining trial wrote three files but faulted after the extra-draw hook reinstalled during the shutdown window. Keeping the original renderer in place for one third of a guest second after removing the hook eliminated the fault in six repeat trials. All 18 files were written and contained the original instructions and empty scratch memory. Stock dev.74 loaded the three saves from one trial serially in both Vulkan JIT and hybrid, with separate CPU and video threads and original-clock progression after every load. Earlier serial-load failures with another set of states remain unresolved.

The same build passed another six pause, save, load and resume cycles with routed hybrid and separate threads. It produced 151–157 framebuffers and advanced 1.518–1.535 guest seconds during each 1.5-second sample after resuming. The final save followed by stop wrote a file and exited normally.

### Serial hybrid reloads with synchronized GPU execution

On released dev.74, the older 12 paired saves from running gameplay reproduced the stall on the second load in two default Vulkan hybrid runs with separate CPU and video threads. In one six-second observation, the guest clock advanced 5.97 seconds and the present count advanced by one. Explicitly pausing before loading passed once and hit the stall once. A source-built runner with a CPU and FIFO probe passed the older sequence. Its system files and runtime DLLs matched the packaged runner byte for byte, but the executables differed, and the probe did not capture a failing load. A newer set of 12 pause saves passed two runs in each executable.

Adding `SyncGPU = True` under `[Core]` to the released runner's isolated profile passed all 12 of the older saves in two separate-thread hybrid runs. The shared-thread control passed all 12 as well. Synchronization is a tested mitigation for that sequence, and the exact cause of the stall remains unverified.

A nine-second headless Dock comparison used the same private hybrid renderer, native boot module, and checkpoint at 1× Vulkan with separate threads. The default profile sustained 99.58% of the guest clock at 108.77 new framebuffers per second. Continuous synchronization measured 94.03% and 102.87 new framebuffers per second. Both exited normally. The synchronized trial missed the 95% guest-speed threshold, so this setting remains a diagnostic for the unlocked renderer.

A private build activated GPU synchronization just after savestate transfer and released it after about 83 ms of guest time. With synchronization disabled, the same executable reproduced the older sequence's second-load stall. With the 83 ms window, one run passed all 12 loads and a repeat stalled on the eighth. The guest clock advanced by 0.83 seconds during that stall while the present counter advanced by 366 and the new framebuffer counter advanced by 52. A separate nine-second replay combined the short window with the private unlocked Dock renderer. It sustained 99.76% of the original guest clock and 109.07 new framebuffers per second. The short window preserved normal-speed rendering in that replay. Its reload reliability remains incomplete.

Extending the window to 333 ms passed two 12-load Vulkan runs and one 12-load Direct3D 11 run of the older states in a private hybrid build with separate threads. The Vulkan trace confirmed that synchronization was enabled and released for each load. A nine-second Vulkan replay with the unlocked Dock renderer and the same window sustained 99.94% of the original guest clock at 109.18 new framebuffers per second. The combined prototype timed out on the first and third pauses in two pause-and-save runs. The control with temporary synchronization disabled also timed out on the third pause. In each case the runtime was waiting for an extra draw to finish. The pause-and-save path remains a release blocker for unlocked rendering.

The draw wrapper originally kept its busy flag set through the game's ordinary draw, including calls made with experimental draws disabled. Sending disabled calls straight to the game renderer passed one six-cycle replay and timed out on the fifth pause of another. A second revision releases the flag and restores the caller's context before passing control to the ordinary draw in every path. Two headless Vulkan hybrid runs completed all 12 pause, save, load and resume cycles with the 333 ms load window. After resuming, each 1.5-second sample advanced 132–158 framebuffers and 1.385–1.535 guest seconds. All 25 written saves passed the instruction and scratch-memory checks. One run saved and stopped normally. The other faulted in guest code during the final save-and-stop request and wrote no final save. This narrows the remaining failure to the shutdown test in these runs. The source build keeps the prototype private.

An additional private variant stored the extra-draw wrapper's return address inside its own stack frame. Four Vulkan hybrid shutdown trials wrote all three queued saves and exited normally. Another six-cycle pause, save, load and resume run completed and wrote its final save before stopping. All 25 files passed the original-instruction and empty-scratch checks. These trials did not reproduce the earlier shutdown fault. The return-address change remains a candidate pending more runs and additional scenes.

The same private variant also passed six Dock pause, save, load and resume cycles on headless Direct3D 11 with separate CPU and video threads and hybrid dispatch. The initial three-second sample produced 103.67 newly drawn framebuffers per second. After each resume, 1.5-second samples advanced 138–156 framebuffers and 1.401–1.535 guest seconds. Four more shutdown trials, triggered at different delays after loading the Dock, each wrote three queued saves and exited normally. All 25 files from the five runs contained the original instructions and empty scratch memory. These offscreen trials cover the Dock's save and shutdown paths. Scanout pacing and other scenes still need validation.

### Further rendering validation

#### Live Dock performance on Windows 11

The private return-address build replayed the same Dock checkpoint at 1× with hybrid dispatch and separate CPU and video threads. The window occupied the 2560 × 1440 primary display configured at 165 Hz. Vulkan's driver timing probe matched completed first-pixel-out reports to submission IDs over the same 11.8-second sample as the guest clock. A completed report can contain a zero timestamp. The rates below count distinct nonzero timestamps, which are driver-reported display events on this setup.

| Vulkan run | New framebuffers/s | Guest clock | Driver display events/s | 95th-percentile display gap |
| --- | ---: | ---: | ---: | ---: |
| Original cadence, two runs | 59.2–60.4 | 98.9–100.8% | 29.8–32.0 | 66.77 ms |
| Extra draws, two runs | 75.3 | 69.3–69.5% | 36.0–36.8 | 40.06 ms |
| Extra draws with 6 ms worker wait, two runs | 73.9–75.4 | 68.0–69.3% | 36.1–36.2 | 40.06 ms |

Without timing queries, Vulkan still ran at 68.2% guest speed and 74.1 new framebuffers/s. Direct3D 11 ran at 69.1% and 75.1 new framebuffers/s with extra draws, versus 100.6% and 60.3 in its original-cadence control. Windows process audio captured no packet discontinuities in these runs. The unlocked runs produced fewer seconds of guest DSP audio over the same measurement interval. The slowdown reproduced at an 800 × 600 outer window size. Enabling Vulkan VSync in that window reduced guest speed to 45.8% and produced 28 render intervals over 50 ms. All runs shut down normally.

A private variant admitted an extra draw every four, six or eight guest video fields. Without the worker wait, the four-field trial drew 74.2 framebuffers/s at 99.0% guest speed with nine of 48 samples below 95%. The eight-field trial drew 67.7 at 100.4% with zero of 48 below 95%. Two six-field trials drew 70.5–70.7 at 100.9–101.2% with one and three of 48 samples below 95%. Driver-reported display rates in those two trials were 30.8 and 34.3 events/s, with gaps as long as 106.8 ms. Adding the worker wait to the six-field variant reduced the 95th-percentile `vkQueuePresentKHR` call duration from about 5.4 ms to under 0.5 ms in the first pair. The two paced runs sustained 94.7% and 100.9% guest speed, with 34.5 and 32.2 display events/s. A fixed extra-draw limit restored sustained guest speed in several runs. Consistent display pacing and handling backpressure without slowing normal frames remain open.

An instrumented repeat timed Vulkan image acquisition, submission-worker waits, GPU fences and the CPU's FIFO synchronization wait. In three matched 11.8-second windows, original cadence drew 60.4 framebuffers/s at 100.8% guest speed. Unrestricted extra draws reached 74.1 at 68.2%. A six-field limit reached 70.3 at 100.6%. GPU fence waits of at least 0.1 ms totaled 0.75, 4.69 and 1.00 seconds respectively. The 95th-percentile sampled fence wait was 1.79, 11.65 and 2.36 ms. Image acquisition and the CPU FIFO wait stayed below the probe threshold in all three samples. The driver reported nonzero display timestamps for only 19–22 submissions per run, so this repeat measures renderer waits and guest timing only.

Two unrestricted Dock runs with the local texture-only XFB override sustained 68.2% and 67.6% of the guest clock. The compatible run between them sustained 65.6%. The second texture-only trial logged only one fence wait above the 0.1 ms probe threshold, yet the clock still slowed. The sampled Vulkan fence waits therefore explain only part of the observed behavior across the runs. This experiment leaves the shipped Codec-compatible XFB policy in place.

A follow-up labeled each Vulkan fence caller. In the compatible unlocked run, resource-fence waits accounted for all 887 Vulkan fence waits above 0.1 ms and nearly all their combined 4.27 seconds. The original-cadence control spent 0.72 seconds in comparable fence waits. The steady-state waits came through `WaitForFenceCounter`, which serves staging textures and stream buffers. Descriptor-pool recycling, command-ring reuse and synchronous submission registered no waits above the threshold in either sample. The present function itself accounted for 0.14 seconds of measured calls above the threshold in the unrestricted run. The next trace needs to distinguish readback from stream-buffer pressure and attribute the slowdown that persisted in the texture-only trial.

The next 11.8-second trace assigned the waits to their callers. With the compatible XFB policy, the original-cadence and unrestricted Dock runs spent 0.92 and 1.48 seconds flushing framebuffer copies to RAM. Every sampled fence wait occurred inside a staging-texture flush, with none above 0.1 ms attributed to stream buffers. The original-cadence run reached 60.3 new framebuffers/s at 100.7% guest speed. The unrestricted run reached 97.8 at 89.8%, with 78.6 driver-reported display events/s. Core throttle sleep fell from 2.72 seconds to under 1 ms, and video-thread CPU time per guest second rose from 0.60 to 0.87 seconds.

The texture-only control removed sampled staging flushes, but descriptor-pool reuse waited for 2.60 seconds on Vulkan frame fences. It reached 77.5 new framebuffers/s at 71.3% guest speed. These are individual windowed runs with variable display timing. They identify two places to protect the original schedule, copy completion and frame-resource reuse. All three runners shut down normally and the shipped Codec-compatible policy remains in use.

#### Adaptive extra draws

A private Dock variant sampled guest-clock progression against wall time every half second. It reduced the extra-draw quota when speed dropped below 97.5%, and raised it after two consecutive windows at or above 99.5%. All replays used the same Windows Vulkan build, checkpoint, 1× scale and compatible framebuffer copies. Results cover the matched sampling intervals of about 19.8 seconds each.

| Draw schedule | New framebuffers/s | Sustained guest speed | Speed samples below 95% |
| --- | ---: | ---: | ---: |
| Original cadence | 59.9 | 99.9% | 0 of 80 |
| Unrestricted extra draws | 75.0 | 68.9% | 80 of 80 |
| Fixed one-in-six limit | 59.9 | 85.6% | 61 of 80 |
| Adaptive, two runs | 60.2–61.1 | 97.0–99.7% | 14 and 2 of 80 |

The adaptive quota was zero in 24 and 28 of the 45 decision windows across the entire Dock portion of each run. Windows process audio reported zero packet discontinuities and all runs shut down normally. Driver display feedback varied significantly between windows, including sparse feedback in the original control, so this comparison establishes guest timing and rendering throughput only. The guest-clock rule can back off under load. Achieving a sustained gain requires a more direct measure of renderer headroom and a check that the extra draws preserve camera motion when the quota changes.

The original-cadence replay spent 5.69 seconds in measured core throttle sleeps. The adaptive runs spent 1.95 and 2.45 seconds there. The fixed-limit and unrestricted runs had no sampled throttle sleeps above 0.1 ms. The fixed limit accumulated 1.18 seconds of sampled Vulkan fence waits, comparable to the adaptive runs, even as the guest clock fell to 85.6%. These measurements support testing a quota based on actual throttle headroom alongside renderer pressure.

The adaptive variant failed the headless Vulkan pause/save/load cycle on two attempts. The first five cycles in one attempt resumed within the expected window. Its sixth advanced 0.17 guest seconds in 1.5 host seconds. The repeat advanced 0.03 guest seconds on the first resume and logged an invalid guest instruction. The fixed one-in-six variant passed all six cycles in a separate run with the same executable and wrote its shutdown save. All 27 states across these runs contained the original instructions and empty diagnostic scratch memory. The live guest resume path needs a safe point for quota changes before further pacing work can be validated.

A private variant made the render gate follow the current draw's busy flag, so a change in the next field's quota could not change the gate during an extra draw. One run passed six pause/save/load cycles and wrote a shutdown save. The other failed on its fourth resume, advancing 0.53 guest seconds in a 1.5-second sample. All 21 saves across the two runs passed the original-instruction and empty-scratch checks.

The fourth paused state from the failing run also stalled in the published dev.76 Vulkan runner. In fresh JIT-only launches, the clock reached full speed while the framebuffer counter stopped with both Immediate XFB enabled and standard presentation. The original Dock checkpoint advanced in a separate JIT-only control. One standard-presentation hybrid launch of the affected state also advanced normally. The stall depends on how the state is restored, and the state integrity checks alone do not establish gameplay portability.

The same state also stalled with dev.76 on Direct3D 11 in JIT-only mode with Immediate XFB enabled. The private Vulkan runner reproduced the stall with the extra-draw hook disabled in both the control and the 333 ms GPU synchronization trial. The trace confirmed the synchronization window armed and released. This state provides a repeatable test for tracing guest render commands across the restore boundary independently of quota changes or a specific graphics backend.

#### Guest graphics activity after restore

A source-built Vulkan JIT diagnostic compared the affected state and the original Dock checkpoint with standard presentation and separate CPU and video threads. During six seconds after the affected restore, the video interface advanced 360 fields. The command FIFO stayed empty with reads enabled and no command-processor interrupt pending. Vertex flushes, draw completions and both kinds of framebuffer copy stopped advancing. In a one-second sample after the control restore, the same counters recorded 60 draw completions, 399 EFB texture copies and 60 XFB display copies. The affected session timed out waiting for new draws. These measurements place the observed rendering stall before GX command submission.

The first failed instruction fetch followed a guest function return that used zero as its return address. The saved current instruction was in a math helper, while the saved next-instruction register pointed into a different stack frame. The first timing advance could service an interrupt using the stale next-instruction value as its return address. Changing that register alone in a private copy restored draw progress in JIT-only and hybrid tests. Changing the current instruction alone reproduced the fault.

The runtime now initializes the next-instruction register from the current instruction on CPU run-loop entry, before the core can service interrupts. With the original files, the candidate restored the affected checkpoint and three companion checkpoints in JIT-only and hybrid runs on offscreen Vulkan and Direct3D 11. The affected checkpoint also resumed in shared-thread Vulkan JIT and with Immediate XFB enabled in separate-thread Vulkan hybrid. The original Dock checkpoint passed as a control. Each restore advanced 60 new frames at at least 95% of the original clock. The experimental renderer was disabled for this matrix.

Separate original-cadence Vulkan runs loaded Disc 1 Heliport in JIT-only mode and Disc 2 Tower A with hybrid dispatch. Each confirmed the expected room and advanced 60 new frames at the original clock within the same tolerance. A direct headless Disc 2 startup on Direct3D 11 failed to reach the five-frame boot threshold within 24 seconds in both the patched runner and the published dev.76 control. A shared-thread run with the patch reached the same timeout. Tower A restore on Direct3D 11 remains open.

With adaptive extra draws enabled, one post-fix Vulkan run completed six pause, save, load and resume cycles and wrote its shutdown save. Two other runs fell short of the resume timing threshold, advancing 0.48 and 0.82 guest seconds in their first 1.5-second samples after the affected loads. The first run overlapped the end of the restore matrix. Both saved checkpoints resumed in fresh Vulkan JIT-only and hybrid runs at original cadence. The post-fix experiment still has a pacing problem after some restores.

#### Throttle headroom trial

A private 1× windowed Vulkan replay measured how much time the guest CPU spent sleeping to stay at the original cadence. Each half-second it used the previous window's measured sleep and guest speed to admit at most one extra draw per four, six or eight fields. Original cadence, the sleep-based rule and the previous speed-only rule drew 59.5, 59.5 and 59.7 new framebuffers per second respectively over matched windows of about 15.8 seconds. Their sustained guest speeds were 99.2%, 95.6% and 97.8%. The sleep-based rule disabled extra draws in 27 of 37 decision windows across the Dock portion. Driver reports showed 29–31 display events per second, with a 66.8 ms 95th-percentile gap in all three runs. Windows audio recorded zero packet discontinuities and the runners exited normally. This comparison found no useful live gain from the throttle headroom rule.

#### GPU-only presentation for added frames

A private Dock build presented the added camera frames from host GPU textures. Ordinary game copies still followed the compatible framebuffer path. Three windowed Vulkan runs used separate CPU and video threads, hybrid dispatch and 1× internal rendering. Each row covers a matched sampling interval of about 13.8 seconds.

| Added-frame path | New framebuffers/s | Sustained guest speed | Staging readback waits | Frame-pool waits |
| --- | ---: | ---: | ---: | ---: |
| Compatible copies, unrestricted | 73.9 | 82.2% | 5.03 s | 0.00 s |
| GPU-only copies, unrestricted | 75.2 | 83.6% | 3.28 s | 1.88 s |
| GPU-only copies, once per six fields | 62.7 | 89.6% | 0.89 s | 0.00 s |

The unrestricted GPU-only path lowered staging readback waits by 35%. Total Vulkan fence wait time remained about five seconds across the two unrestricted samples as frame-resource reuse began to block. All 56 speed samples in each unrestricted run fell below 95%, as did 43 of 56 samples in the six-field run. Windows audio recorded zero packet discontinuities. All three runs exited normally.

The private six-field build completed six offscreen pause, save, load and resume cycles on Vulkan with Immediate XFB. It also completed six cycles per backend on Vulkan and Direct3D 11 with standard presentation. Each run wrote a shutdown save and exited normally. All 39 saved files passed the instruction and scratch-memory checks. These runs cover Dock save behavior under both presentation modes. The windowed pacing and additional scenes still need validation.

#### Third Vulkan frame-resource slot

The GPU-only build with three Vulkan frame-resource slots reached 86.5 new framebuffers/s at 96.1% guest speed in its first unrestricted Dock run. Its repeat reached 74.2 at 82.6%. The corresponding two-slot runs reached 68.7–75.2 at 76.5–83.6%. The first three-slot run recorded no frame-pool waits above the 0.1 ms sampling threshold, compared with 1.88 seconds in its two-slot control. The unrestricted pacing gain varied between runs.

With one extra draw per six fields, the three-slot build drew 70.5 new framebuffers/s at about 100.8% sustained guest speed in both windowed runs, with zero and two of 56 speed samples below 95%. Both runs reported zero audio packet discontinuities and exited normally. The driver returned nonzero display timestamps for 20 of 965 and 24 of 968 completed presents. That coverage leaves the displayed cadence unverified.

Windows Graphics Capture sampled the isolated game window over matched wall-clock intervals in a separate control and six-field run. It recorded 36.1 and 42.7 window updates per second, but the sampled center region changed only two and three times respectively. The six-field game clock ran at 77.9% during capture, compared with about 100.8% in the runs without capture. System tracing access for a PresentMon comparison was unavailable. These captures establish compositor updates on this setup. Distinct added frames at the display and their spacing still need validation. [Window capture API](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createforwindow)

#### Dock movement and per-field timing

A 546-field controller route moved through the Dock from the same checkpoint in each 1× windowed Vulkan hybrid run. In the first comparison, the original cadence drew 59.4 new framebuffers/s at 99.0% guest speed. Drawing once per six fields reached 58.1 at 84.9%. Timed GPU fence waits fell from 0.90 to 0.67 seconds, while sampled core throttle sleep of at least 0.1 ms fell from 2.00 seconds to zero. A repeat of the fixed schedule reached 68.2 new framebuffers/s at 99.2%, with five of 56 speed samples below 95%. The fixed schedule's cost varied across runs of the same route.

An asynchronous capture compared two small regions of the game window during a separate matched route pair. The original and fixed schedules drew 59.8 and 67.1 framebuffers/s at 99.6% and 97.9% guest speed. Capture recorded 37.3 and 36.7 compositor updates/s. The sampled regions changed 27.4 and 25.3 times per second respectively, with a 106.8 ms 95th-percentile gap in each run. Changes outside the sampled regions are outside this measurement. The higher renderer rate did not produce a gain in the measured window updates.

A private alternative reserved the preceding fields' measured throttle sleep for added work and discarded that reserve when the guest clock fell over 2.5 ms behind its target. It waited at least a tenth of a guest second between extra draws. Two runs of the same route reached 63.0–63.3 new framebuffers/s at 99.7–99.9% guest speed. One and zero of 56 speed samples fell below 95%. Each reported zero Windows audio discontinuities and shut down normally. This trial traded drawing throughput for more consistent guest timing. Display delivery and other scenes remain open.

The per-field build also completed six offscreen Vulkan pause, save, load and resume cycles with standard presentation and wrote a shutdown save. Each 1.5-second resume sample advanced 1.485–1.518 guest seconds. All 13 files passed the instruction and scratch-memory checks. Separately, the new `--pad-sequence` option verified completion of the full Dock route on the published dev.76 Vulkan hybrid runner. The offscreen control drew 59.7 framebuffers/s at 99.5% sustained guest speed and exited normally.

The driver timestamp probe selected synchronized FIFO presentation when its extension was active. A follow-up disabled the probe to isolate the VSync setting. On the 165 Hz primary display, the original cadence with VSync off produced 59.5 framebuffers/s. The per-field trials reached 61.8 with VSync off and 64.7 with VSync on, at 99.1% and 101.1% guest speed. Window capture delivered about 37 updates/s in all three runs. The 5th-percentile renderer interval fell from 14.1 ms to 6.0 ms and 4.7 ms with extra draws. The shorter renderer intervals did not produce more measured window updates in this comparison. All three runs finished the controller route, recorded zero audio discontinuities and shut down normally.

#### Vulkan submission spacing by frame type

A private trace marked regular and added frames at the Vulkan submission worker. In two unspaced Dock movement runs, the median regular-to-added submission gap was 23.1–24.8 ms. The next regular frame followed only 4.2–4.3 ms later. All 90 of those added-to-regular pairs were less than 8 ms apart. Two runs with an 8 ms minimum gap around added frames moved that second gap to 9.0–9.1 ms, with none of the 74 pairs under 8 ms. The worker applied its measured waits to the regular frame that followed the added frame.

The driver reported a nonzero first-pixel-out timestamp for 38 of 90 added frames without the minimum gap and 41 of 74 with it. Total distinct reported display events remained in the same range at 30.5–35.2 per second without the gap and 30.1–31.5 with it. The spaced runs sustained 96.1–99.2% guest speed versus 99.9–100.5% in the controls. All four completed the movement route, reported zero Windows audio discontinuities and exited normally.

A separate synchronized window-capture pair with the driver probe off measured 38.2 versus 37.2 captured updates/s without and with the gap. The two sampled image regions changed 25.9 and 25.5 times per second, with a 106.8 ms 95th-percentile gap in both. There was no measured gain from waiting after the added frame. Spacing placed at submission time can delay the incoming regular frame, while the observed added frame is already late relative to the previous regular submission.

#### Direct3D 11 and CPU-mode comparisons

The same 546-field route on 1× windowed Direct3D 11 with VSync and a common warmed shader cache reached 57.5 drawn frames/s at 96.1% guest speed with original cadence, and 60.6 at 96.0% with per-field extra draws. Capture started after the checkpoint warmup. The compositor provided 34.5 and 34.7 captured updates/s, and the two sampled image regions changed 26.6 and 26.2 times/s. The 95th-percentile gap between those changes remained 106.8 ms. Both runs completed the route and shut down normally. This keeps the delivery limitation in scope on both backends.

Four order-reversed Vulkan runs used the per-field rule and the same renderer with driver timing disabled. The JIT-only runs drew 68.2–69.2 new framebuffers/s at 99.5–101.1% guest speed. The hybrid runs drew 63.3–63.7 at 100.2–101.7%. The Windows CPU thread used 6.73–7.03 seconds in the JIT runs and 9.56–10.08 seconds in the hybrid runs over comparable host windows. JIT-only had zero of 56 samples below 95% in each run, and hybrid had one in each. All four finished the route, recorded zero audio discontinuities and exited normally. This establishes an optimization target for native dispatch during added draws. Window delivery was outside this comparison.

#### References for separating render and simulation timing

Zelda64Recomp gives actors and limbs stable transform IDs, and applies camera cut and actor-specific resets before RT64 uses corresponding transforms for intermediate renders. The applicable pattern for GX is to identify an object instance and its draw or joint, track consecutive transforms, and reset on cuts and object replacement. Our current marker tuple identifies upload locations and can repeat within a single draw. [Zelda64Recomp transform IDs](https://github.com/Zelda64Recomp/Zelda64Recomp/blob/b65c482ed672258eb684ab94a4e8c8aa662615ee/patches/transform_ids.h) [Camera handling](https://github.com/Zelda64Recomp/Zelda64Recomp/blob/b65c482ed672258eb684ab94a4e8c8aa662615ee/patches/camera_transform_tagging.c)

An offscreen original-cadence Dock replay with controller movement confirmed the ambiguity. Across 720 display-copy intervals near 60 Hz, the median interval uploaded 77 position matrices under only 12 distinct combinations of caller, matrix address and GX slot. A single combination repeated as many as 28 times within an interval. Upload order matched in 715 of 719 adjacent intervals. The trace establishes that order can help compare matching frames, while a usable transform history needs a key upstream of the reused GX upload slots.

Luigi's Mansion Recompiled is a GameCube example of this approach. It keeps 30 game updates per second and tags objects at the source for intermediate renders. Its release notes also describe a race between loading and interpolation. For Twin Snakes, verify that the same model owner has a fresh ordinary pose before drawing an intermediate one after a load or camera cut. Measure delivery against the display refresh separately from the number of guest draws. [Luigi's Mansion renderer description](https://github.com/rob646464/luigis-mansion-recompiled/blob/main/README.md#features) [Loading-race fix](https://github.com/rob646464/luigis-mansion-recompiled/releases/tag/v1.1.2)

UnleashedRecomp adjusts camera easing and keeps a boss update at 30 Hz where its timers count calls. Use fixed presentation targets to compare Twin Snakes movement, scripted encounter transitions and camera tracking against an original-cadence replay. Keep guest ticks and the input sequence fixed across those runs. Supermedo's Bloodborne launcher also uses a fixed scene to compare different frame-rate targets. [UnleashedRecomp timing patches](https://github.com/hedge-dev/UnleashedRecomp/blob/main/UnleashedRecomp/patches/fps_patches.cpp) [Bloodborne benchmark design](https://github.com/Supermedo/bloodborne_pc/blob/windows/README.md)

F-Zero GX Recomp used recorded input to trace a missed boost to PowerPC rounding and a black movie to GX near-plane clipping. Its Quest playthroughs also collected shader keys. For Twin Snakes, compare cold and warm shader runs around room transitions before attributing a stall to CPU dispatch or adding more shader workers. Eternal Darkness is a useful DolRecomp and GXRuntime reference for comparing generated-code cost and GX behavior. Lantern Engine's Vulkan shader and draw work is a reference for a measured host graphics bottleneck and later upscaling. [F-Zero GX verification](https://raw.githubusercontent.com/ethannicholas/fzerogx-recomp/main/docs/dev/status.md) [Eternal Darkness runtime](https://github.com/griches/EternalDarknessRecomp#how-it-works) [Lantern Engine](https://github.com/Awakenchan/LanternEngine)

#### Transform ownership before the GX upload

A current-source Vulkan JIT trace completed the 546-field Dock input route and separately replayed the Underground Passage flashback. The Dock sampled 840 display-copy intervals at original cadence. Adding saved caller addresses to the GX upload key raised the median key count from 12 to 19 out of 77 uploads, with the biggest collision still at 28. The busiest call copies each list entry's matrix to a stack temporary and multiplies it by the current view before uploading it. The draw-list owner and entry index distinguished all 28 uploads at that site in every sampled Dock interval. A second site after the loop used a distinct draw-list owner for each of its 19 uploads. Across those two sites, 39,433 matches crossed adjacent intervals and 13,936 changed their uploaded matrix bytes.

An independent trace paired each of the 28 input matrices before multiplication by the view with its GX upload in all 841 sampled intervals. Of 23,520 matches across adjacent intervals, 10,002 model matrices changed before the view was applied, and 5,298 changed in their basis. Another 3,928 changed only after applying the view. These counts use a per-component tolerance of 0.00001. The comparison identifies independently moving transforms at this draw site, including changes beyond translation. Both Dock replays completed the full input sequence, held 100.8% sustained guest speed and shut down normally.

The 23,548 input matrices included 13,456 unit-scale rotations, 6,492 rotations with scale and 3,600 reflected bases. All three basis axes were orthogonal within a normalized dot-product tolerance of 0.001. Four adjacent matches changed handedness. Among the same-handed pairs, component-wise matrix averaging changed at least one axis scale by more than 0.1% in 1,026 cases, with a worst error of 18.7% relative to averaging the endpoint scales. These samples support interpolating rotation and signed scale separately and treating a handedness change as a discontinuity at this site.

The flashback produced 586 complete display-copy intervals. The GX tuple had a median of seven keys for 19 uploads. Adding saved caller addresses and one aligned live pointer distinguished every upload, with 99.9% of single-use keys retained between adjacent intervals. Of 11,251 matched keys, 681 changed their uploaded matrix bytes. The pointer's lifetime through cut boundaries or object replacement remains open. The two scenes need different call-site semantics for a reusable transform history.

#### Model motion in the added Dock renders

A private Windows JIT prototype recorded the ordinary model poses at the identified Dock draw site. During an added draw it used the previous matching draw-list owner and entry index, applied quaternion interpolation and interpolated signed scale and translation to the temporary model matrix before the camera multiplication. The regular draw still used the original matrix. The prototype discarded history on state loads and guarded against missing history, changes in handedness and large rotation jumps. A separate math check passed known midpoint rotation, scale and translation values and reconstructed a reflected matrix.

The offscreen Vulkan moving replay confirmed 1,737 modified matrices reached the corresponding GX upload and recorded two discontinuity rejections. The camera-only control and model prototype held 99.4% and 99.3% sustained guest speed, respectively, with zero speed samples below 95%. Both completed the input and exited normally. They drew 57.2 and 56.9 framebuffers/s with standard presentation, below the 60-frame/s test threshold.

In a windowed repeat using Immediate XFB and VSync, the camera-only and model-motion runs drew 68.3 and 64.7 framebuffers/s at 100.0% and 96.3% sustained guest speed. The model run confirmed 1,449 modified uploads. Capture measured 48.5 and 46.7 compositor updates/s, with the two sampled regions changing 31.9 and 30.1 times/s respectively. This confirms model changes reached the added GX draws and leaves the visible motion benefit unverified. Both runs completed the route, recorded zero audio packet discontinuities and shut down normally.

Running the pair in reverse order with GX tracing disabled produced 69.4 and 66.8 drawn framebuffers/s at 101.1% and 99.4% guest speed for camera-only and model motion. Capture measured 37.2 and 43.4 compositor updates/s, and the sampled regions changed 23.6 and 27.0 times/s. The higher capture rate in this pair reversed the result of the first pair. The model run had three of 56 speed samples below 95%. Both runs completed the route, recorded no audio discontinuities and exited normally.

The offscreen Vulkan pause and reload check with GX tracing enabled missed its fourth cycle threshold. It advanced 54 new framebuffers and 1.218 guest seconds during the first 1.5 host seconds after resume. The camera-only and model-motion repeats with tracing disabled each passed all six cycles and wrote a shutdown save. The 34 files across the three runs passed the instruction and scratch-memory checks. A fresh dev.76 JIT session restored the affected fourth checkpoint, reached the original clock and advanced 60 more frames. This covers one private Dock route. Correct model ownership through replacement and new scenes still needs verification.

#### Added framebuffer comparison

An isolated Vulkan JIT build with a shared CPU and video thread captured the GPU-only XFB before presentation on eight fixed added-draw intervals. It also captured the preceding regular XFB on each interval. Two camera-only runs and two model-motion runs loaded the same Dock checkpoint and used neutral input. All eight 512 × 448 regular images matched in RGB pixels at the same guest ticks across all four runs. The added images reproduced exactly within each mode. Enabling model motion changed one to four RGB pixels in six of eight added images, and the other two were identical. This measures an image change attributable to the model path in the idle Dock sample. The GPU downloads were synchronous, so this capture was used for image comparison only.

A paired moving capture queued the same 270-field controller sequence immediately after the checkpoint. All four runs completed the sequence and matched the preceding regular XFBs at the same guest ticks. The eight added images differed from the preceding regular images by 5,505–93,605 pixels. Each added image matched across the two camera-only and two model-motion runs. A fifth capture with upload logging reproduced all eight image pairs and confirmed 256 modified uploads by the last sample, with 871 confirmed across the run. The tested model path contributed no observable image difference in these moving samples even when it changed the uploaded matrices. Visible character and effect motion, delivery to the display, and handling of camera cuts remain open.

#### Deferred model-pose math

A private variant stored the raw preceding model matrix and decomposed it when the added draw needed a changed pose. This reproduced the same eight regular and eight added idle Dock images as eager decomposition at identical guest ticks. Four order-reversed Vulkan JIT moving replays with pixel capture disabled recorded roughly 28,100–28,400 decompositions per eager run and 3,620–3,648 per deferred run, an 87% reduction. Over 13.81 matched guest seconds, the eager runs used 990–1,030 process CPU ms per guest second and the deferred runs used 1,038–1,050. All four completed the input sequence, held 99.1–100.7% sustained guest speed and exited normally. The operation-count reduction produced no process CPU improvement in these replays.

Red Two exposes higher retrace rates and replaces Rogue Leader's central per-frame delta calculation at those rates with a bounded elapsed-time value. Twin Snakes has yet to demonstrate an equivalent delta shared across camera, physics, AI and animation. The other Twin Snakes recomp keeps its retrace at 60 Hz because raising it accelerated gameplay and produced incomplete Dock frames. Unleashed Recompiled provides a wider audit reference for a delta-time approach, with individual fixes for physics, camera smoothing, particles and a boss timer kept at its original fixed step. [Red Two frame delta](https://github.com/gminustwo/red_two/blob/7fb9d5407ba2a38ff5b3b811a13cc96892cab21a/src/runtime/hle_game.cpp) [Twin Snakes retrace guard](https://github.com/gminustwo/mgs-snakes/blob/eff7b6d1c13856f72dbe600171d4316fc5aef1a1/src/runtime/settings.h) [Unleashed FPS patches](https://github.com/hedge-dev/UnleashedRecomp/blob/5e8695a157ce9d2a783944d63439cc8c76a38fc2/UnleashedRecomp/patches/fps_patches.cpp)

Repeated model-matrix uploads also need more than the upload address for identity. In the existing Dock trace the tuple of caller, matrix address and GPU slot had a median of 12 distinct values for 78 position-matrix uploads. The flashback had seven for 20. Upload order matched between 624 of 625 consecutive Dock copies and 594 of 601 flashback copies. This supports collecting an ordered diagnostic sample, but a reusable rendering path needs model and instance identity when the draw order changes.

The source-built diagnostic runner can hold scripted input by emulated video fields. In the opening movie, a 120-field hold completed in 2.10 seconds and the draw counter advanced by 62. The Dock control completed in 2.18 seconds and advanced by 120 draws. The elapsed time includes polling for the completion result. Both commands were also tested against a paused core and returned an error. This lets future comparisons vary the render cadence while keeping the input hold length on the original video clock.

#### Indexed GX position matrices

A native Windows Vulkan JIT trace tagged each GX primitive command by the last writer of its position-matrix slots. The 70 complete Dock copy intervals had a median of 1,186 indexed position-matrix loads and 112 immediate loads. Indexed matrices were referenced by 393,704 of 486,746 primitive commands (80.9%). The 536 complete Underground Passage flashback intervals had medians of 766 indexed loads and 22 immediate loads. Indexed matrices were referenced by 923,190 of 986,935 primitive commands (93.5%). Every indexed position load in these intervals came from inside a GX display list. Both traces reached the logging cap, so these counts represent the captured portions. The Dock run finished the input route at 100.7% guest speed and the flashback run sustained 98.9%. Both exited normally.

The indexed path was outside the earlier immediate-matrix pose experiment. A separate Dock replay counted indexed loads between consecutive GPU framebuffer copies. Each of 70 added copies followed 988–1,189 indexed loads, with a median of 1,001. The GPU decoder observed the CPU's added-draw flag cleared for all 74,527 of those loads, even with CPU and FIFO processing on the shared thread. Reading that flag in the decoder failed to scope a position offset to the added draws. Phase information needs to travel with the queued commands.

Applying the offset to eligible indexed matrices in both phases visibly shifted Snake and the surrounding Dock geometry. In eight matched 512 × 448 added captures it changed 221,306–221,422 pixels. Both runs completed the input sequence and exited normally at 98.2–101.8% guest speed. This establishes that the indexed path affects visible character geometry in the extra renders and that a bulk transform would also modify the scene. The specific actor palette and joint identity still need to be isolated. Dusklight's GameCube fixes give two additional checks for that work. Models and effects must use the same sampled camera, and attachments need to stay aligned with their animated joints. [Dusklight interpolation fixes](https://github.com/TwilitRealm/dusklight/pull/2394)

A follow-up offset targeted two source tables inferred from the original-cadence trace. The renderer changed 53,760 loads in intervals ending with ordinary copies and zero in the 70 intervals ending with added copies. All eight matched capture pairs were byte-identical for both the ordinary and added images. The run completed the input sequence at 101.5% guest speed and exited normally. Identify palette sources inside the added command stream before narrowing the offset to a character.

#### Visible character position matrices in added Dock renders

The GPU decoder traced the exact table address and stride, then classified the loads by the destination of the following framebuffer copy. The added copies near the captures used a 95-entry position table across 31 display lists, with 222 loads per copy. An offset limited to this table visibly moved Snake’s body in eight matched 512 × 448 added images. Each changed 43,466–43,891 pixels within the region containing his old and shifted silhouettes. All eight preceding ordinary images matched the control bytes. The same probe on the 74-entry and 99-entry table groups changed zero pixels in those captures. The 95-entry replay completed the route and exited normally at 97.6% sustained guest speed.

Some equipment remained at the original position when the body shifted. This experiment identifies a visible actor draw path in this checkpoint and supplies a visual check for matching the equipment transforms. Table allocation differed between copy intervals. A stable association still needs to come from the actor and its draw data.

#### Carrying the added-draw phase through the FIFO

A private Windows Vulkan JIT build bracketed the added render with markers written in order into the GX command FIFO. The decoder consumed both markers without writing GX register state. Across the shared-thread control and actor-offset replays, the markers covered all 149,054 indexed position loads preceding 140 added copies and zero of the indexed loads preceding ordinary copies. The marker-only run reproduced all eight ordinary and eight added capture images at the same guest ticks. Using the marker to limit the offset to added draws reproduced the visible character shift and preserved all eight ordinary images. Both runs completed the route and exited normally at 98.5–100.1% sustained guest speed. This establishes ordered phase tracking for the sampled FIFO path. It is still a diagnostic and the actor motion needs evaluation between game updates.

The same build also completed the route with separate CPU and video threads configured for Vulkan and warmed Direct3D 11. Markers covered all 74,459 indexed loads preceding 70 added Vulkan copies and all 75,293 loads preceding 71 added Direct3D 11 copies. Neither run recorded a tagged load preceding an ordinary copy. Sustained guest speed was 98.7% and 102.1%, respectively, and both exited normally. A cold Direct3D 11 attempt reached the checkpoint in 20.84 seconds and exceeded the short sampling deadline. Its sampled copies also had zero phase mismatches. The separate-thread checks measured command ordering during one replay per backend.

#### Intermediate character poses in the Dock

The private Windows Vulkan JIT prototype paired the previous ordinary pose with the next indexed position table encountered during an added draw. The two known table allocations shared the same ordered 222-load signature across 160 observed copies. Each load selected one of 95 entries. The prototype cached the midpoint per entry and reused 127 results per copy. It used the original matrices during ordinary draws and restricted the experiment to the known checkpoint window.

In the translation trial all 1,995 matched entries changed across 21 added draws. A quaternion and signed-scale trial rejected 1,006 pairs because at least one basis could not be decomposed under the orthogonality and axis-length checks. No pair was rejected for history age, nonfinite values, handedness or large translation and rotation changes in that run. Keeping the current basis and blending translation in those cases restored all 222 uploads per added draw.

Each trial reproduced all 12 preceding ordinary images byte for byte at matched guest ticks. In 11 added captures inside the active window, translation changed 2,655–10,919 pixels, rotation and signed scale with the strict rejection changed 1,910–8,697, and the translation fallback changed 2,302–10,762. The capture after the window matched the control. The differences were confined to Snake’s region of the image in both idle and running samples. All replays finished the route and exited normally. The sample verifies that the renderer can show a different character pose between game updates. Normal matrices, independently drawn equipment, animation discontinuities and the exact pose timestamp still need to be checked.

For the 1,006 pairs that failed orthogonal decomposition, a follow-up averaged the affine basis only when the midpoint preserved handedness, stayed within the endpoint determinant range plus a 2% tolerance and preserved at least 98% of the smaller squared length of each endpoint axis. All 1,006 pairs passed those guards in the replay. Compared with the translation fallback, the affine basis changed 674–1,296 pixels in the character region of the 11 added images. The 12 ordinary images still matched. The run sustained 98.7% guest speed, completed the route and exited normally. The guard measurements describe this checkpoint. They do not establish how the matrices behave during abrupt pose changes or whether the resulting motion and lighting are correct.

#### Matching character position and normal matrices

A read-only trace of one added Dock draw found an indexed normal load after each of the 222 character position loads. Every normal used the same table entry and corresponding XF slot. Its nine components matched the inverse transpose of the position basis with a maximum component difference of 0.00000021. The source table followed the position table in memory in this capture. This measured relationship gives the added renderer a way to derive normals from the same pose it uses for geometry.

The prototype verified the normal table, slot, index and original value before replacing a normal matrix with the inverse transpose of the intermediate basis. It matched all 4,662 normal uploads across 21 added draws. Correcting the normal basis changed 23–1,399 pixels in the character region of the 11 active captures relative to using intermediate positions alone. The 12 ordinary images remained identical. The run finished the route at 101.2% sustained guest speed and exited normally. The same association still needs validation with other models and equipment.

Caching the two inverse transposes per joint for each added draw reduced the computation count from 9,324 to 3,990 across the same 21 draws, a 57% reduction. Both modes matched all 4,662 normal uploads and reproduced all 24 sampled ordinary and added framebuffers byte for byte. The two offscreen runs completed the route and shut down at 101.2% and 102.1% sustained guest speed. This comparison measured calculation count and output equivalence. A CPU-time or display-pacing gain has yet to be measured.

#### Separately drawn Dock equipment

Two diagnostic offsets targeted groups of smaller indexed tables identified in the added command stream. The group with multiple entries per table moved Snake’s breathing hose. The group with one entry per table moved visible waist equipment. Applying the same offset to both groups and the body table moved the pieces together in the sampled idle pose. Each run preserved all eight preceding ordinary images byte for byte, finished the route and exited normally at 101.5–102.3% sustained guest speed. These probes identify draw groups for the visible attachments. The attachment-to-joint relationship during a moving pose still needs validation.

The complete 222-load body signature also occurred in a second table in eight ordinary intervals of the same trace. Both tables appeared in each of those intervals, with the same display-list order, indices and destinations. A cache keyed only by this signature could mix the two histories. An actor or render-pass owner is needed to disambiguate the repeated draws.

#### Live model identity at display-list submission

A native Dock trace logged four representative character display-list submissions and the framebuffer copies. All 672 submissions shared a direct caller. The model routine retained the owning instance pointer in a preserved register while iterating its mesh records. The primary instance accounted for 556 ordinary and 84 added submissions. A second instance accounted for 32 ordinary submissions in the eight intervals where both draws used the same lists. The primary instance retained its pointer as the matrix table alternated between two allocations. This identifies an instance key at the producer for the sampled scene. Reuse of that pointer after model destruction or a state restore still needs a lifetime guard.

A private GX queue marker carried the model identity into each display-list call. Across Windows Vulkan JIT replays with shared and separate CPU and video threads, the decoder recovered the expected instance for all 68,646 indexed position loads from the four observed table allocations. The marker-only shared-thread replay reproduced eight ordinary and eight added images from the control at the same guest ticks. The two runs completed the route at 101.5% and 98.5% sustained guest speed, respectively, and exited normally. This verifies identity delivery in the sampled scene. Pose history is still keyed to diagnostic table addresses.

A second prototype emitted the instance marker when the game bound the position table, then retained that owner until the next position-table binding or framebuffer copy. Compared with tagging each display-list call, it reduced markers from 50,473 to 16,232 across 180 matched copy intervals, a 68% reduction. Both shared-thread runs attributed all 37,320 loads from the four tested allocations correctly, reproduced all 16 matched ordinary and added images and sustained 101.5% guest speed. The separate-thread binding run attributed all 32,214 loads from those allocations correctly across 168 intervals and sustained 97.9% guest speed. All three completed the route and exited normally. This comparison measures marker traffic and associations. The CPU-time and display-pacing effects remain open.

#### Pose history keyed by model instance

A private Windows Vulkan JIT build selected the 95-entry position and normal layout from the tagged bindings and stored the history by model instance. The shared-thread Dock replay collected 140 complete ordinary poses for the primary model and eight for the second model. The two histories remained distinct in every copy interval where both models appeared, even though each model alternated its table allocation. An absent or incomplete ordinary pose invalidates that instance’s prior sample. The trial still uses this checkpoint’s layout and time window.

The primary model evaluated 1,995 intermediate joint matrices and paired all 4,662 normal uploads across 21 added draws. The owner-keyed trial reproduced the fixed-address prototype’s 12 ordinary and 12 added images, byte for byte at matched guest ticks. The 12 ordinary images also matched the control with pose evaluation disabled. All three replays completed the route and exited normally at 101.2–101.8% sustained guest speed. These measurements verify table rotation and simultaneous ownership in this scene. An instance-generation check is still needed when the game reuses a pointer for a replacement model.

#### Clearing pose history across state restores

The private build starts a new pose-history generation when the runtime reads a state. The decoder discards its cached owners, joint samples and queued normal association before processing resumed commands. Two paused save-and-restore cycles with shared Vulkan threads and two with separate threads each cleared both live model histories. Added pose changes for each model resumed only after that model supplied a complete ordinary pose in the new generation. Both runs exited normally.

All four saved states contained the original guest instructions and empty diagnostic scratch memory. The unmodified packaged dev.76 runner loaded one save from each thread mode and completed the 546-field controller route in Vulkan JIT mode. It drew 60.46 framebuffers/s with shared threads and 58.38 with separate threads at 100.9% and 98.8% sustained guest speed. Both replays exited normally without a framebuffer stall over one second. This checks the tested states and route on Disc 1.

#### Joint counts from the model asset

The Dock fixture snapshot supplied readable paired position and normal table pointers for 35 models seen in the binding trace. For all 70 eligible pairs, the distance between the table bases equaled the model asset’s joint count times the 48-byte position stride. The 18 represented assets included models with 1–99 joints. The two instances of the 95-entry character model shared the asset pointer and carried their own tables. This provides a candidate for qualifying palette layout and detecting asset replacement. The live prototype still uses the fixed 95-entry layout.

The Underground Passage flashback snapshot matched the same model fields for 26 of 54 table bases inferred from the 48-byte stride. The matches covered 13 model instances, with 1–59 joints, and 30,092 of 603,208 candidate loads. This comparison joins a single checkpoint snapshot to a runtime trace. Live metadata is needed to determine how much of the remaining stream has the same layout.

#### Live palette metadata in gameplay and the flashback

A private Windows Vulkan JIT prototype sent the model owner, asset and joint count with the position-table binding. The decoder checked both table strides, the position-to-normal table distance and the joint index. In the two Dock replays the check covered all 180,881 sampled indexed position loads per run, across 53 model owners and 33 assets. Counts ranged from 1 to 99 joints. Limiting pose evaluation to the 95-joint character reproduced the earlier 12 ordinary and 12 added images byte for byte.

Evaluating all eligible models changed 9,849 joint matrices across 47 owners and 21 added draws. The 12 ordinary images still matched. Compared with the character-only run, 11 added images differed by 262–1,056 pixels. The idle and running comparisons showed changes in the breathing hose and waist equipment, and one sample also changed pixels away from the character. The broad test matched 21,253 normal uploads and rejected 18. Both Dock replays finished the route and exited normally at 98.2–101.8% sustained guest speed. Attachment alignment across a continuous sequence still needs validation.

With pose evaluation disabled in the Underground Passage flashback, the first binding probe verified 4,744 of 130,598 sampled indexed position loads across 215 complete copy intervals. A CPU and FIFO trace showed that the other loads used the same binding routine. One model had 290 joints and alternated two table allocations. Every index from 0 through 289 appeared and the asset metadata agreed with the table spacing. The first marker encoded only eight bits of joint count and omitted that model.

Encoding nine count bits in the same marker payload verified all 130,598 loads in the matched flashback window, including 125,854 for the 290-joint model. The offscreen replay ran at the original simulation cadence, sustained 101.6% guest speed, and shut down normally. This verifies the metadata path. Added flashback pose rendering and camera cuts still need a separate test.

The widened prototype sized each history buffer to the model’s joint count and swapped the completed and previous pose buffers after ordinary draws. Across the 53 observed Dock owners, this uses 681 joint slots per history buffer instead of 6,784 slots with the fixed 128-entry buffers. It also preserved the original normal for 35 uploads whose position changed and basis stayed identical. The earlier 18 normal rejections did not recur. The new replay reproduced all 24 captures from the preceding all-model trial byte for byte, completed the route at 101.5% guest speed and exited normally. These checks measured storage, matching and pixels. CPU-time and display-pacing effects remain open.

#### Intermediate flashback poses and ordinary-frame differences

A private Windows Vulkan JIT build enabled the added draw on the unmodified Underground Passage checkpoint. It refreshed camera history every ordinary draw, and the renderer cleared pose history when a camera discontinuity marker arrived in the FIFO. Across 392 ordinary and 78 added copy intervals at matched guest ticks, the decoder classified every sampled indexed load consistently with its draw phase. The pose trial changed 7,870 joint evaluations across the larger replay, including a 290-joint model. The camera-only and pose runs both stayed within 1% of the original guest clock during the sampled window and exited normally.

The first four matched added captures with active pose evaluation changed 25,291–25,672 pixels around the character compared with camera-only. Their preceding ordinary captures also changed 2,561–2,636 pixels. A follow-up saved the original words overwritten by position and normal substitutions, then restored them after the added copy. It reproduced the same differences at the overlapping capture ticks. The restoration addresses lingering matrix state. The remaining changes show that additional render state needs to be isolated before the flashback path can be enabled.

Taking and restoring GPU copies of the color and depth surfaces also reproduced the differences. In the 15 captures around camera cuts, 10 ordinary companions changed by up to 2,773 pixels compared with the camera-only run. Both runs used the same surface snapshot procedure. Neither reference image changed when the procedure was enabled in the camera-only run. The pose trace recorded four camera cuts and 105 modified model draws. Each modified draw used an ordinary sample established after the latest cut marker. The texture trace recorded four or five intermediate EFB-to-texture copies in every added draw, which also update resources that the next ordinary draw can read.

Suppressing only the intermediate texture writes in the added draw eliminated the ordinary-image difference between the pose and camera-only runs in all 15 matched captures. Eight added images still changed with pose evaluation. The two runs each suppressed 506 writes, ran at 99.6–101.8% sustained guest speed, and exited normally. The camera-only run with suppression also differed from the camera-only run with texture writes enabled by up to 17,686 pixels in ordinary images and 163,840 pixels in added images. The test establishes that the intermediate writes carry the pose change forward, and that skipping them changes how the scene renders. An isolated effect-texture path is needed to preserve those effects while protecting the following ordinary render.

#### Isolated effect textures during added flashback draws

A private Windows Vulkan JIT build kept added-draw EFB texture copies in a temporary GPU cache. Draws in that scope could read the copies at their original texture addresses. The scope restored the previous texture bindings and TMEM tracking at the end of the draw. In each of two replays it intercepted 506 writes and resolved 11,362 scoped texture loads across 123 added draws. No sampled request hit the prototype’s unsupported layout checks. Both replays sustained 99.7% guest speed and exited normally.

The camera-only and pose variants reproduced all 15 ordinary companion images byte for byte. Eight added images showed changes in the character region, ranging from 21,937 to 25,592 pixels. The scoped camera-only variant changed 14 of 15 added images compared with shared effect textures, by up to 2,989 pixels. Its ordinary companions differed from the shared-texture run and matched the write-suppression run.

A separate comparison captured the ordinary framebuffer copies directly, once with added draws disabled and once with the scoped pose and texture path active. All 20 matched video fields produced identical RGB images. Both offscreen runs exited normally and sustained 99.2% and 102.0% guest speed, respectively. This verifies ordinary-image isolation for the sampled flashback fields on shared-thread Vulkan. The added images and their visual continuity still need broader checks.

With image capture disabled, two shared-thread Vulkan runs with an added draw eligible every video field rendered 92.27–94.26 new framebuffers per second at 99.3–101.6% sustained guest speed. The two original-cadence controls rendered 43.00–44.67 at 98.9–101.8%. Over 7.87 matched guest seconds, the per-field runs used 455–473 process CPU ms per guest second and the controls used 397–407. A separate-thread pair measured 92.83 versus 43.16 new framebuffers per second at 101.8% and 99.3% guest speed. Process CPU time rose from 481 to 616 ms per guest second over 7.96 matched guest seconds in that pair. All runs exited normally and recorded zero sampled speed values below 95%. These are offscreen renderer measurements. Display pacing still needs testing with the scoped texture path active.

With the same per-field schedule on shared-thread Direct3D 11, all 19 ordinary captures paired by video field matched the original-cadence run pixel for pixel. Each run captured one additional field without a corresponding sample in the other run. Both exited normally at 99.4–102.0% sustained guest speed. Frame readback was active for this pair.

The separate-thread Vulkan capture did not reproduce ordinary pixels consistently. Pairing by ordinary-copy ordinal after restoring the same checkpoint matched the first six sampled copies. Later pairs diverged by as much as 107 million guest ticks, about 221 ms, and differed visibly. Samples paired by video field also differed.

A no-readback trace on shared-thread Vulkan counted 392 ordinary copies in both modes over 7.94 matched guest seconds, plus 389 added copies in the experimental run. On separate-thread Vulkan, the first comparison counted 392 ordinary copies at original cadence and 384 with added draws over 7.96 matched guest seconds. Two more controls both counted 389 ordinary copies over a common 7.89-second window. The corresponding added-draw runs counted 380 and 385. All four replays sustained 98.9–99.3% guest speed and exited normally. These traces counted copies at video consumption.

#### Guest submission and video consumption

A private Windows Vulkan JIT build traced the guest render callback and `GXCopyDisp` on the CPU, then timestamped the video decoder at each display copy. It recorded the two ordinary framebuffer addresses and the added framebuffer address in both streams. With captures disabled, all 5,788 CPU submissions matched video copies in order across eight replays after accounting for commands already queued before logging began. Every replay exited normally.

On separate threads over a common 7.91 guest seconds, the two original-cadence runs each entered the guest render callback and submitted 388 ordinary copies. The two per-field trials made 382 and 383 entries and ordinary submissions, plus 379 and 380 added copies. The gap already existed at guest render entry. The median wall time from an ordinary submission to video consumption rose from 14.7 ms to 29.8–29.9 ms. The median guest time from render entry to an ordinary submission rose from 1.99 ms to 3.85 ms.

Making an added draw eligible every second video field produced 384 ordinary and 238 added copies. The median ordinary submission-to-consumption interval was 14.7 ms. Eligibility every fourth field produced 388 ordinary and 76 added copies, with a 30.3 ms median interval. Those settings yielded 74.59 and 52.66 offscreen framebuffers/s, respectively. On shared threads, the original-cadence and per-field runs each submitted 389 ordinary copies over 7.89 matched guest seconds. The per-field run submitted 386 extra copies and its median ordinary submission-to-consumption interval was 13.9 ms, compared with 14.2 ms for the control. These intervals cover work from the guest call to decoding the video command. Display latency and separate-thread image parity still need measurement.

With separate threads and `SyncGPU=True`, both modes submitted 388 ordinary copies over 7.94 matched guest seconds and the trial submitted 385 added copies. The ordinary submission-to-consumption median was 13.8 ms at original cadence and 13.0 ms with extra draws. Reversing the order produced 391 ordinary submissions in both runs and 388 added copies. The per-field trials drew 91.15 and 91.71 offscreen framebuffers/s at 98.9–99.1% guest speed. A capture pair matched all 16 ordinary images produced from the same guest render field. The one pair that differed when grouped by decoder field came from two different guest render fields.

A separate pair configured Dolphin's deterministic FIFO mode (`GPUDeterminismMode=fake-completion`). Both modes submitted 392 ordinary copies and the trial submitted 389 extra copies. The ordinary submission-to-consumption median was 14.7 ms for the control and 14.0 ms for the trial. Offscreen throughput was 43.83 and 92.26 framebuffers/s at 99.1% and 98.9% guest speed. The trial used 531 process CPU ms per guest second over the aligned window, compared with 659 for the first `SyncGPU=True` trial in its window.

In a reverse-order deterministic FIFO pair with capture active, both runs submitted 393 ordinary copies and the trial submitted 390 added copies. All 19 ordinary captures matched pixel for pixel when paired by the originating guest render field. Each run had one unmatched sample. The trial rendered 92.38 new offscreen framebuffers/s at 99.1% guest speed.

The deterministic FIFO pair also completed with hybrid AOT dispatch. Both runs entered the guest render callback 393 times and decoded 394 ordinary copies over 7.96 matched guest seconds. The trial decoded 391 added copies and applied an interpolated pose in 142 of them. The control and trial both confirmed native dispatch and exited normally. Offscreen framebuffer throughput rose from 43.83 to 92.39/s at 99.1–99.3% guest speed. Process CPU time rose from 642 to 797 ms per guest second over the aligned window. The ordinary display-copy calls in this pair ran through the native path, beyond the coverage of the JIT submission trace.

The reverse-order hybrid pair decoded 393 ordinary copies in each run and 390 added copies in the trial. All 19 ordinary captures matched pixel for pixel when paired by video field. Each run produced one unmatched capture. The trial sustained 99.3% guest speed and 92.26 new offscreen framebuffers/s. These results cover one scene and a private runtime. Windowed pacing and general gameplay remain open.

#### Windowed delivery with deterministic FIFO

The flashback ran on native Windows with separate CPU and video threads, hybrid AOT, deterministic FIFO and Vulkan at 1× on the 165 Hz display. The renderer kept the scoped effect-texture cache active for added draws. All three runs presented in FIFO mode. The paced variant used the existing six-millisecond minimum interval between submissions on the Vulkan worker. The trace paired each submission ID with the driver's first-pixel-out feedback. This stage records the image leaving the presentation engine for the display hardware. [Vulkan present stages](https://docs.vulkan.org/refpages/latest/refpages/source/VkPresentStageFlagBitsEXT.html)

| Trial | Newly rendered images/s | Submissions with a first-pixel-out timestamp | First-pixel-out events/s | 95th-percentile first-pixel interval | Guest speed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original cadence | 50.52 | 388 / 388 | 49.88 | 36.36 ms | 99.73% |
| Added draws | 99.19 | 454 / 769 | 58.41 | 36.36 ms | 99.80% |
| Added draws with worker spacing | 98.90 | 764 / 771 | 98.26 | 24.24 ms | 99.77% |

Over 7.56 matched guest seconds, all three trials entered the guest render callback 380 times and decoded 381 ordinary copies. Both added-draw trials decoded 378 extra copies, including 131 with modified poses. The DSP output matched the original-cadence run sample for sample over 7.90 aligned seconds in each comparison. No sampled game speed fell below 95%, Windows audio capture reported no discontinuities or timestamp gaps above 2 ms, and all runs exited normally.

A separate pair on the 75 Hz display sampled an unobscured crop of the game window using DXGI Desktop Duplication. The crop changed 49.65 times per second at original cadence and 96.97 times per second with added draws. These are Windows desktop image updates. The Vulkan driver reported too few first-pixel-out timestamps on that display to verify scanout. [DXGI desktop frame information](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/ns-dxgi1_2-dxgi_outdupl_frame_info)

These results verify the paced flashback path on one high-refresh display. A monitor-aware quota and broader gameplay, transition and graphics-backend tests are still needed for the unlocked-framerate setting.

#### Moving Dock replay and framebuffer delivery

A 546-field Dock route ran on native Windows with the same private effect scope and deterministic FIFO in separate-thread Vulkan hybrid AOT. With the default video-interface presentation path, the original-cadence controls rendered 59.28–59.35 frames/s and maintained 98.9–99.0% guest speed. The per-field trial rendered 65.83 frames/s at 95.3% guest speed and had 10 of 49 samples below 95%. On a common 11.44 guest seconds, it decoded the same 686 ordinary copies as the controls plus 380 extra copies. All routes finished.

The extra copies used the expected color layout and reached the host presenter. The ordinary copies were being lost after decoding in the default video-interface presentation path. With Immediate XFB enabled in the private profile, the probe's per-field replay presented 88.79 frames/s versus 65.99 without Immediate XFB. Both configurations ran at about 95.2% guest speed and recorded speed dips. The result identifies a presentation dependency for this prototype.

The trial allowing an extra draw every second field reached 86.58 frames/s with Immediate XFB, completed the input route and then exited with a Windows access violation. The benchmark report now marks a crash or forced stop as incomplete even when the input sequence and sampling finish.

The private cleanup now releases scoped texture entries and saved bindings while the global texture cache is live. Two 546-field replays with the cleanup exited normally. The every-fourth-field trial rendered 72.21 offscreen frames/s and the every-second-field trial rendered 86.74, both at 98.9% guest speed with no samples below 95%. Over the matched window, the every-second-field trial kept 687 ordinary copies and decoded 317 extras. Its previous-pose validity check rejected all 20,891 sampled joint requests. The every-fourth-field run recorded 20 added copies with changed poses.

Four shorter replays with the cleanup also exited normally. A separate shutdown test deliberately left one texture in the scope and in its saved bindings. The cleanup released both references and the runtime exited normally. Two short every-second-field runs reached 86.89 and 87.09 offscreen frames/s at 98.2–98.4% guest speed, with two of 29 samples below 95% in each. The two per-field trials reached 88.61–89.03 frames/s at 93.7–94.4% guest speed. The extra rate still has to respond to workload.

In the every-second-field trace, the render callback alternated between a full ordinary draw and a display copy without indexed draws. Each empty copy invalidated the previous pose immediately before the next added draw. This identifies a case where the pose history can discard the last rendered state even though the game submitted another display copy.

Keeping history across empty copies restored changed poses in 38 and 40 added copies in a four-run comparison. Both controls recorded zero. Each run decoded 410 ordinary copies over 6.84 matched guest seconds and exited normally after completing the same 216-field input route. The change kept the existing history age limit and the invalidation rules for incomplete populated palettes. The candidate rendered 85.91–87.24 offscreen frames/s at 97.3–98.9% guest speed. Two and five of 29 clock samples fell below 95% in the two candidate replays.

With direct framebuffer capture active, all five paired ordinary images matched pixel for pixel with the history rule on or off. The corresponding added images differed by 696–5,104 pixels. Each run decoded 349 ordinary and 165 added copies over 5.82 matched guest seconds, completed the input route and exited normally. The capture run with the history rule sustained 96.8% guest speed and recorded four of 25 samples below 95%. This verifies visible changes in the added Dock images. Present pacing and the cost of the added draws still need work.

With image capture off, the adaptive draw budget and the history rule completed two 546-field Dock replays at 78.44 and 79.36 offscreen frames/s. Both sustained 99.0–99.2% guest speed, had zero samples below 95%, and exited normally. Each decoded 714 ordinary copies over 11.93 matched guest seconds, plus 228 and 242 added copies. The pose path changed 13 and 12 of the added copies. The adaptive variant is the current candidate for windowed Dock testing.

#### Windowed Dock gameplay

Three 15-second replays on the 165 Hz display used hybrid AOT, deterministic FIFO, Vulkan at 1× and Immediate XFB. Each completed the same 546-field route. The paced version used the six-millisecond minimum submission interval on the Vulkan worker. The comparison matched present IDs to first-pixel-out reports.

| Trial | Newly rendered images/s | Submissions with a first-pixel-out timestamp | First-pixel-out events/s | 95th-percentile first-pixel interval | Guest speed |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original cadence | 59.91 | 888 / 888 | 59.98 | 18.18 ms | 99.95% |
| Adaptive extra draws | 82.82 | 1,028 / 1,228 | 69.50 | 30.30 ms | 100.05% |
| Adaptive extra draws with worker spacing | 82.27 | 1,207 / 1,218 | 81.59 | 24.24 ms | 99.81% |

Over 14.61 matched guest seconds, each run entered the ordinary render callback 876 times. The trace counted 876 ordinary copies in the control and 875 in each extra-draw run, plus 324–336 extra copies. All three exited normally, with zero speed samples below 95% and no discontinuities or timestamp gaps above 2 ms in the Windows audio output. The raw DSP samples differed across runs. The controller sequence was queued after a wall-clock warmup, so these captures do not establish exact audio parity at identical input times. An earlier shorter pass missed the route deadline in the unpaced extra-draw run and showed speed dips in the control.

A repeat queued the input early and started both 546-field sequences on the same guest video field. The original-cadence and paced runs then decoded the same 881 ordinary copies over 14.70 matched guest seconds. The paced run also decoded 282 extra copies and reached 78.41 first-pixel-out events/s at 99.58% guest speed. The control reached 59.97 events/s at 99.71%. The DSP streams matched sample for sample over 14.80 aligned seconds. Both DTK tracks were silent. Windows audio reported no discontinuities, and both replays completed the input route and exited normally.

#### Dock and Heliport checkpoint changes

One hybrid AOT process restored the Dock, then a Heliport gameplay checkpoint, then the Dock again with the adaptive renderer enabled. The first switch cleared 32 tracked model histories. Heliport advanced 184 frames over three guest seconds without any interpolated poses recorded. The returned Dock advanced 206 frames and recorded modified poses only after the current history epoch had captured an ordinary pose from the same model owner. The run exited normally. This verifies a checkpoint round trip. The separate scripted elevator approach remained in the Dock in both the control and the candidate.

Starting from the elevator cutscene checkpoint, both the deterministic-FIFO candidate and its original-cadence control stopped drawing in `demo02a` at the same frame count. Neither run activated the added-draw hook. The control remained stalled for 22 seconds until the test stopped it. A shared-thread original-cadence run from the same checkpoint drew 1,514 frames over 28.11 guest seconds. Separate-thread runs drew 1,261 frames over 23.89 guest seconds with ordinary FIFO and 1,275 over 24.12 with `SyncGPU=True`. Those three runs continued drawing through the end of their samples and remained in the cutscene. Deterministic FIFO has a repeatable compatibility problem at this restore point. The natural elevator handoff still needs a verified route.

A B-only input replay reproduced the hang with the extra-draw hook inactive. The game waited for the guest-visible FIFO read pointer to match the write pointer. The internal read pointer had caught up and the FIFO distance was zero. The deterministic CPU path had never advanced the separate read pointer exposed to the guest. Publishing it when preprocessing reaches a complete command boundary kept the cutscene drawing in two order-reversed hybrid pairs. The controls drew 176 frames apiece and stalled for 10.12–10.14 seconds. The candidate drew 785–786 frames over 16.07–16.08 guest seconds and drew within the last quarter-second of each sample. Each pair started the button sequence on the same guest field. All four runs exited normally and stayed in the restored cutscene.

The integrated Windows x64 runner built from the pinned runtime with the source patch also restored the elevator checkpoint in a profile with the staged `Sys` directory. It drew 1,268 frames over 24.12 guest seconds with deterministic FIFO and 436 over 10.16 guest seconds with ordinary FIFO. Both headless Vulkan runs loaded the AOT module, completed the B-only input and exited normally. They remained in the cutscene during sampling.

With the pointer fix enabled in both runs, a separate Vulkan hybrid pair completed the 546-field Dock route at original cadence and with the adaptive renderer. In 11.91 matched guest seconds both entered the ordinary render callback 714 times. The control produced 714 ordinary copies. The adaptive run produced 713 ordinary copies and 257 added copies, including 12 with changed poses. Host measurements reached 80.63 offscreen frames/s with adaptive draws and 59.19 at original cadence, at 99.01% and 98.75% guest speed respectively. Both exited normally. These runs measured offscreen output.

A live Vulkan hybrid replay restored the pre-elevator Dock gameplay checkpoint and let the room run for about 76 guest seconds before the final movement. The original-cadence and adaptive runs both entered `demo02a` about 83 guest seconds after restore. The inputs used drawn-frame holds in the control and video-field holds in the adaptive trial, so these runs establish that both routes reached the cutscene. In a common Dock interval of about 72 guest seconds they counted 4,317 ordinary copies apiece. The adaptive run decoded 1,911 added copies and reached 86.08 offscreen copies/s against 59.95 at original cadence. Nine of its 164 half-second budget estimates were below 95% guest speed. This checkpoint begins after the prototype's fixed guest-clock window for model pose tracking, so the added copies recorded no changed model poses.

Once the adaptive hook disabled extra draws at the elevator cutscene, the video decoder recorded only ordinary copies. The cutscene kept drawing for the remaining 96 guest seconds, and the run exited normally. Heliport gameplay remains unverified on this live route.

A private variant then replaced the fixed timer window with ordered graphics commands to begin and end model history for the eligible scene. The late Dock checkpoint produced changed poses beyond the old timer window, and a Dock–Heliport–Dock restore sequence recorded fresh ordinary poses before using each owner again. The live route also reached the elevator cutscene. It matched the earlier 4,317 ordinary Dock copies in the sampled approach and decoded 1,835 added copies with changed model poses, for 85.19 offscreen copies/s. Sixteen of 164 half-second budget estimates fell below 95% guest speed with pose tracking and its diagnostics active.

The live boundary command cleared 69 model histories. Every sampled changed owner had an ordinary pose recorded after the latest reset. One extra copy followed the boundary command before the next video field disabled added draws. The added copy recorded no pose changes. The cutscene drew through the end of the sample and the process exited normally.

Checking eligibility again at added-draw entry closed that gap in a pair that started from the same pre-elevator gameplay checkpoint and input field. Both variants requested an added draw at every opportunity and decoded 617 added copies before the live scene boundary. Each cleared 51 model histories there. The old gate allowed one more added copy after the boundary. The revised gate blocked it at entry and the decoder recorded only ordinary copies afterward. A separate full approach with the revised gate cleared 69 histories and also entered the cutscene without an added copy after the boundary.

Two order-reversed Vulkan hybrid pairs measured the cost of logging each model. All four started input on the same guest field. With one added draw eligible every fourth field, all decoded 475 ordinary and 107 added copies over 7.91 matched guest seconds. Each added copy reported a changed pose. Suppressing about 21,000 model log lines per replay reduced process CPU cost from 909–911 to 890–905 ms per guest second. All four ran at 98.47–99.08% guest speed, completed the route and exited normally.

A continuous hybrid Vulkan replay from the pre-elevator gameplay checkpoint used the entrance movement and the recorded cutscene button sequence. The decoder counted 200 added copies before the renderer cleared 51 Dock model histories and switched to ordinary copies. The first room read after the input sequence reported Heliport gameplay at 76.69 guest seconds after the replay began. The runner processed a further 90 controller fields in `area02a` and exited normally. The only state load was the initial Dock checkpoint. This verifies the handoff with added Dock draws and original cadence in the cutscene and Heliport.

#### Live elevator and Heliport render eligibility

A longer matched hybrid Vulkan pair began the entrance and cinematic inputs on the same guest field. Each loaded only the initial Dock checkpoint. Both drew 619 ordinary Dock copies and another 1,204 ordinary copies from the point where the Dock pose history was cleared until the Heliport stage loaded. The adaptive run added 230 changed-pose copies in the Dock and zero extra copies in that intervening section. Both reached the Heliport stage, processed another 90 controller fields there and exited normally.

The room change alone admitted extra draws before the Heliport had world poses. The adaptive run submitted 2,243 extras after the Heliport marker. Only 108 recorded changed poses. Its DSP track matched 77.99 of 79.84 aligned seconds of the control. The differences were concentrated in a three-second interval.

A private follow-up admitted extra Heliport draws only after observing indexed pose data in two consecutive ordinary copies. An empty ordinary copy or a history reset cleared eligibility. The gated replay again matched all 1,204 intervening ordinary copies and submitted zero extras there. After the Heliport marker, it submitted 17 extras, including 16 with changed poses. Its DSP audio matched the original-cadence replay across all 79.84 aligned seconds. It completed the same controller route and exited normally. The Heliport stage identifier also covers sections with no world poses.

A separate windowed pair at the confirmed Heliport gameplay checkpoint tested the same gate on the 165 Hz display. Vulkan reported 78.92 first-pixel-out events/s from 1,010 of 1,018 adaptive submissions, compared with 59.96 events/s from 767 of 767 at original cadence. Both runs matched 763 ordinary copies over 12.73 guest seconds, and the candidate added 249 copies with changed poses. They matched 12.76 aligned seconds of DSP audio and recorded no Windows audio discontinuity or gap above 2 ms. Both completed the input route and exited normally. The adaptive run sustained 99.86% guest speed.

A continuous Vulkan follow-up captured the active Codec call after the Heliport stage loaded. A 90-field stick input left Snake's position unchanged while the call was on screen. The replay advanced the dialogue with B and returned to the Heliport view with Snake and the radar visible. A later 90-field stick input moved the same player actor by 2,842.5 guest world units. During that movement interval the renderer decoded 97 ordinary and 13 added copies, all 13 with changed poses. No checkpoint was loaded after the initial Dock restore, and the runner exited normally.

A longer pair replayed the same Codec inputs on fixed guest fields and reached the same final three-dimensional player position in both modes. The final walk began eight video fields apart. A follow-up combined the adaptive inputs into one sequence. The test script overwrote 60 neutral fields before the walk, so it started 60 fields earlier than the split-sequence control. The adaptive walk decoded 90 ordinary and 16 added copies with changed poses. The source DSP tracks differed for 67,300 sample frames in a 2.24-second interval around the movement probe.

A second original-cadence run used the same byte-identical continuous controller sequence as that adaptive follow-up, including the idle intervals. Its DSP output matched the adaptive run for all 3,053,852 aligned sample frames over 95.35 seconds. Comparing the two original-cadence controls reproduced the same 67,300 differing sample frames in the same interval. Both continuous runs completed the route and matched the final horizontal position. A small elevation difference remained in the automation reads. Those reads were asynchronous, and their reported timestamps came from the automation status after capture.

A repeat sampled the player directly at guest video-field boundaries. Across all 360 samples with identical guest ticks, both modes matched the actor identity, both sampled three-dimensional positions, life and the sampled render-state word bit for bit. This included every field of the 90-field walk. Four samples per run had different tick values and were excluded from the comparison. The adaptive run decoded 90 ordinary and 22 changed-pose extra copies during the walk. The runs also matched 3,054,940 aligned DSP sample frames over 95.38 seconds, completed the route and shut down normally.

#### Heliport gameplay renderer

Two order-reversed hybrid Vulkan pairs started the same 372-field route at the same guest field in the Heliport. Every run decoded 593 ordinary copies over 9.89 matched guest seconds. The adaptive trials added 411 and 443 copies, all with changed model poses. Their offscreen rates reached 100.28–103.38 frames/s versus 59.02–60.22 at original cadence, at 98.78–98.79% guest speed. Each run finished the route and exited normally. A separate live elevator replay with Heliport enabled cleared the Dock histories and rebuilt history after entering `area02a`. Every sampled changed owner had an ordinary pose recorded after the latest reset.

The image audit reproduced a rendering regression. The two original-cadence runs matched pixel for pixel for all 38 ordinary captures tagged at the same guest render field. Both adaptive runs changed all 38 ordinary captures, with differences of 395–14,907 pixels, largely near characters and shadows. Their captured added frames differed from the corresponding ordinary frames. The render-count and pose checks therefore establish throughput and intermediate motion, while the pixel comparisons identify a blocker for Heliport's extra-draw path.

With one added draw eligible every fourth field, the pose-enabled and pose-disabled trials each decoded 593 ordinary and 144 added copies. All 38 ordinary captures matched between the two trials. Both produced the same 468–15,914 pixel differences against the original-cadence control. This isolates the regression to work shared by the extra draws, independent of the model-pose adjustment.

Two more trials saved and restored the EFB color and depth surfaces around each added draw. In both, all 38 ordinary captures matched the affected extra-draw run without the snapshots, and the same differences against the original-cadence control persisted. The snapshots were active on Vulkan at 1× with a single sample. The remaining investigation is the state changed by the repeated guest render callback and the graphics commands it emits.

A private guest-memory trace bracketed three added Heliport draws. It recorded changes on 201–244 pages per draw across the sampled RAM regions, including the graphics command buffer, stack, and system bookkeeping. One word in Snake's actor record consistently went from one to zero during the added callback. Restoring that word after each added draw produced 38 ordinary captures identical to the affected run, with a total of 109,923 differing pixels against the original-cadence control across the captures. The actor word is a real side effect of the callback, and the image regression persists when it is preserved.

A four-way repeat used the same starting input field and disabled model interpolation in each added-draw variant. The normal extra draw changed all 38 matched ordinary frames. Reusing the ordinary camera transform for the extra draw also changed all 38, with 109,918 differing pixels across the captures versus 109,923 with camera interpolation. A diagnostic variant kept the extra display copy and scope markers while omitting the second guest render callback. All 38 ordinary captures from that variant matched the original-cadence run pixel for pixel. This isolates the regression to the callback or the draw commands it emits.

An ordinary-command trace matched the decoded FIFO command counts and hashes for 32 of the 38 sampled fields. The indexed transform inputs matched for all 38. In one affected early field, all 23,266 ordinary command records and 1,003 indexed transform loads also matched individually. The ordinary framebuffer still differed in that field, so command bytes and those transform inputs alone cannot account for the rendering difference.

A separate trace for that field matched the BP and XF register contents at all 4,868 primitive commands and matched all seven sampled ordinary framebuffer-to-texture copies pixel for pixel.

The next trace matched the decoded vertex data at all 4,868 primitive commands. Of 1,473 bound texture records, 150 differed in content hash, all for the same 32 × 32 texture in guest RAM. The address, dimensions and sampler state matched. The private memory trace showed the extra callback writing to that texture. Local disassembly identified a generator that writes and flushes the 2,048-byte tiled image and a caller that advances floating-point state before regenerating it.

Restoring the texture bytes alone left all 38 ordinary captures different by the same 109,923 total pixels. Two variants restored both the texture and the generator's floating-point state after each added callback. Both matched all 38 ordinary captures pixel for pixel and matched all 1,473 texture bindings in the traced field. One variant also waited for the video decoder before restoring the texture. The four runs completed the same input replay and exited normally. Per-command tracing and framebuffer readback reduced guest speed even in the control, so this comparison establishes image parity under instrumentation.

A private follow-up skipped the procedural texture update during the extra draw, leaving the ordinary draw to advance the effect at its original cadence. This avoids taking a texture snapshot or waiting for the video decoder to restore it. All 38 ordinary captures matched the original-cadence control at the same render fields. All six sampled added frames differed from the corresponding ordinary frames by 306–30,362 pixels. Both hybrid Vulkan runs completed the route and exited normally.

With image and per-command capture disabled, two order-reversed Vulkan hybrid pairs each decoded 594 ordinary copies over 9.91 matched guest seconds. The adaptive runs decoded 385 and 428 added copies, all with changed poses, and rendered 97.54–102.08 offscreen frames/s versus 59.03–59.21 in the controls. The adaptive guest clock ran at 98.64–98.96% of original speed. All four runs completed the input route without any speed sample below 95% and exited normally.

A windowed pair with Vulkan worker spacing decoded 766 ordinary copies in each run over 12.78 matched guest seconds, plus 582 changed-pose copies in the adaptive run. The render rate was 105.39/s versus 59.91/s at approximately 99.9% guest speed in both runs. Both started the input sequence on the same guest field and matched 12.89 aligned seconds of DSP samples exactly. Windows audio capture recorded no discontinuities or timestamp gaps above 2 ms. The driver returned usable first-pixel-out timestamps for only 280 of 1,349 adaptive submissions and 181 of 766 control submissions. These captures verify rendering and audio and leave the display delivery rate unresolved.

The fixed-period image audit also passed on offscreen Direct3D 11. All 38 ordinary captures matched their control fields, and all six sampled added frames differed from their ordinary companions by 305–30,364 pixels. Both hybrid runs completed the same route at about 98.8% guest speed and exited normally. The added-draw run reached 73.47 offscreen frames/s with readbacks active.

#### Heliport gameplay-state comparison

Two original-cadence and two adaptive hybrid Vulkan runs started the same 372-field input sequence on exactly the same guest tick. All four completed the route and exited normally. At 19 matching video fields over 9.01 guest seconds, the sampled 8 KiB of Snake's actor record matched byte for byte in all four runs. The adaptive runs decoded 365 and 251 extra copies with changed poses within the state-audit interval.

Both adaptive runs changed the same two floating-point coordinates in eight of the 19 samples outside the largest contiguous changed block. A diagnostic that kept the host copy but skipped the extra guest draw eliminated those two differences. Tracing around the extra guest callback showed that it updated the coordinates directly. Restoring their values after that callback matched all 19 actor samples and the remaining 724 KiB of the sampled global region outside that block. The restore trial still decoded 136 changed-pose extra copies in the audit interval.

With the restoration enabled, offscreen image comparisons matched all 38 ordinary frames on Vulkan and all 38 on Direct3D 11. All six sampled extra frames on each backend differed from their corresponding ordinary frames. All four replays completed the route and exited normally.

A windowed Vulkan repeat on the primary 165 Hz display reached 93.38 first-pixel-out events/s from 1,194 of 1,201 submissions with restoration active. The original-cadence run reached 59.91 events/s from 766 of 766 submissions. The runs matched 764 ordinary copies and 12.74 aligned seconds of DSP samples. The adaptive run submitted 428 additional changed-pose copies. Both sustained 99.69% or better guest speed, completed the route and recorded no Windows audio discontinuity or timestamp gap above 2 ms.

Three full guest RAM samples still differed across a contiguous 251-page block and eight to ten other pages per sample. The saved graphics command processor and CPU interface agreed on the FIFO bounds, which covered the contiguous block apart from two changing pointer fields in its header. All 70 sampled FIFO writes from a repeat fell inside those bounds. The block also changed when the extra guest draw was disabled and the host copy was retained. Some other changed pages contained guest thread records. The remaining changes and the role of the two coordinates in gameplay still need to be classified.

#### Heliport display delivery

Repeating the windowed pair with a visible 680 × 548 test window on the 165 Hz display restored driver timing coverage. The isolated benchmark window stayed above other windows without taking keyboard focus. At 1× internal resolution on Vulkan, driver first-pixel-out timestamps covered 1,364 of 1,380 submissions with extra draws and 767 of 767 at original cadence.

| Heliport run | Rendered frames/s | First-pixel-out events/s | Display interval median / p95 / maximum | Guest speed |
| --- | ---: | ---: | --- | ---: |
| Original cadence | 59.81 | 59.96 | 18.18 / 18.18 / 24.24 ms | 99.78% |
| Adaptive extra draws with Vulkan worker spacing | 107.76 | 106.66 | 6.06 / 18.18 / 30.30 ms | 99.93% |

Both runs completed the same input route, decoded 765 ordinary copies over the common 12.76 guest seconds and shut down normally. The candidate added 612 copies with changed model poses. The streams matched 12.91 seconds of aligned DSP audio sample for sample. Neither run had a speed sample below 95% or a Windows audio discontinuity or timestamp gap above 2 ms. The adaptive run used 1,059 ms of process CPU time per guest second compared with 804 ms for the control.

The visible Direct3D 11 pair on the same display reached 75.24 observed display IDs/s from 962 of 978 adaptive submissions, compared with 59.90 from 766 of 767 control submissions. The median display interval fell from 18.18 to 12.12 ms, the p95 stayed at 18.18 ms and the maximum rose from 24.24 to 30.30 ms. The guest clock averaged 98.25% with adaptive draws and 99.94% at original cadence. The runs matched all 753 ordinary copies in the common interval and 12.88 seconds of aligned DSP samples. The adaptive run added 206 changed-pose copies. Both completed the route and exited normally without a Windows audio discontinuity or gap above 2 ms. The independent desktop crop rejected most samples because an overlay intersected the capture region, so the delivery figures come from driver or DXGI timestamps.

#### Heliport render budget

A private Vulkan trial used a configurable output target to limit extra draws before they reached the GPU. It reserved the original video cadence and allowed at most one extra draw to accumulate while the rendering thread lacked headroom. Four matched replays on the 75 Hz secondary display used the same guest input field. The desktop crop was unobscured throughout the sampled intervals. Its changed-image count measures desktop updates for the game region. Vulkan supplied usable first-pixel-out timestamps for fewer than a third of submissions on that display, so actual scanout coverage remains unresolved there.

| Render target | Rendered frames/s | Changed desktop images/s | Process CPU ms per guest second | Longest interval between desktop changes |
| --- | ---: | ---: | ---: | ---: |
| Original cadence | 59.76 | 59.98 | 769 | 25.03 ms |
| 60 FPS | 59.84 | 59.94 | 791 | 25.96 ms |
| 75 FPS | 74.14 | 74.44 | 878 | 90.62 ms |
| Adaptive with no output target | 87.17 | 87.36 | 970 | 127.04 ms |

All four runs decoded 762 ordinary copies over the common 12.71 guest seconds. The 60 FPS target emitted zero extras. The 75 FPS target emitted 183 changed-pose copies, compared with 352 in the adaptive run with no output target. All three trials matched at least 12.75 aligned seconds of DSP samples against the original-cadence run. All completed the route at 99.52–99.83% guest speed with no audio discontinuity or gap above 2 ms. The 75 FPS target reduced CPU use by about 9.5% compared with the uncapped trial and recorded one sample below 95% guest speed versus three. The remaining frame gaps and automatic monitor refresh detection still need work.

#### Render FPS counter

The window title and performance overlay label the counter **Render FPS**. The counter samples new presenter frames and excludes repeated video-interface presentations. Game speed and video updates retain their original counters. During a nine-second boot sample with repeated presentation allowed, the presenter averaged 59.77 presentations/s and 30.51 new frames/s.

On the primary 165 Hz display, the original-cadence Heliport title read 59.9–60.0 Render FPS and the private adaptive run reached 111.2 Render FPS in a title sample. Its guest video updates averaged 59.88/s and its average driver-reported delivery rate was 85.73/s in the matched wall-clock sample. Both title samples and the render instrumentation use a rate over a window. Driver timing remains the separate display-delivery measurement.

The Windows x64 runner built from the public patch stack also completed a nine-second Vulkan Heliport route and exited normally. All 36 title samples read 59.9 or 60.0 Render FPS at 100% displayed game speed.

#### Tank Hangar balcony

The standard Windows runner loaded the first-visit Tank Hangar card save, left the duct and reached the balcony. Both offscreen Vulkan trials restored the resulting checkpoint and started the same 372-field controller sequence on the same guest tick. They completed the route and exited normally. Snake moved about 2,986 world units. Both trials matched player identity, both sampled position records, life and the sampled render-state word bit for bit at all 555 guest ticks.

All 29 paired ordinary frames matched pixel for pixel at 1×. The three sampled extra frames differed from their corresponding ordinary frames by 217–314 pixels. Both runs decoded 581 ordinary copies over 9.69 matched guest seconds. The adaptive run added 82 copies with changed poses. Their DSP output matched across 9.81 aligned seconds.

On the primary 165 Hz display, windowed Vulkan reported **77.86 first-pixel-out events/s** from 996 of 1,002 adaptive submissions versus 59.90 from 766 of 766 at original cadence. The runs matched 765 ordinary copies in the shared interval and 12.71 aligned seconds of DSP audio. The adaptive run added 235 changed-pose copies. Both sustained approximately 100% guest speed and recorded no Windows audio discontinuity or timestamp gap above 2 ms. The longest reported display interval was 36.36 ms with extra draws and 24.24 ms at original cadence.

An offscreen Direct3D 11 pair ran in reverse order and also matched all 555 player samples and all 29 ordinary images. Both sampled extra images differed from their corresponding ordinary images. The runs matched 582 ordinary copies and 9.92 aligned seconds of DSP samples. The adaptive run added 75 changed-pose copies. Both runs logged native dispatch and exited normally.

A windowed Vulkan pair at 4× on the same display reached 85.60 first-pixel-out events/s from 1,095 of 1,103 adaptive submissions, compared with 59.96 events/s from 767 of 767 control submissions. Both sustained approximately 100% guest speed and matched 766 ordinary copies and 12.78 aligned seconds of DSP audio. The adaptive run added 336 changed-pose copies. The longest reported display interval was 36.36 ms versus 30.30 ms. Neither run recorded a Windows audio discontinuity or gap above 2 ms. The 1× and 4× pairs ran in opposite orders, so the difference between adaptive rates does not establish a throughput improvement from raising resolution. Other Hangar viewpoints and a live room transition remain open.

Two offscreen 1× Vulkan passes ran the same Hangar input at original cadence and with adaptive render targets of 60, 75 and 90 Hz. The passes used opposite orders. Original cadence measured 59.72–59.78 new frames/s, the 60 Hz target measured 59.67–59.91, the 75 Hz target measured 71.08–72.18 and the 90 Hz target measured 77.06–78.16. All runs held 100% median guest speed. Guest-clock progress over the sampled windows ranged from 98.63% to 101.28%. One 75 Hz run had four of 40 samples below 95% speed, and one 90 Hz run had one of 48.

The reverse-order pass matched all 555 player state samples, 576 ordinary render calls over 9.61 guest seconds and at least 9.03 aligned seconds of DSP audio at every target. The 60 Hz target added zero renders over that span. The 75 Hz and 90 Hz targets added 116 and 158 draws with changed poses, respectively. All runs finished the route and shut down normally. These are offscreen frame counts. Display delivery and pacing at those targets remain open.

#### Pose history across room loads

The private renderer now assigns a new identifier when the CPU observes a change in scene eligibility and puts it in the graphics command stream. The video thread clears the old model poses when it receives the identifier. A scene that requires fresh poses becomes eligible for extra draws when two consecutive ordinary copies contain poses under that same identifier. A room boundary also cancels any extra draw the CPU previously admitted.

At the Tank Hangar checkpoint, the updated build matched all 555 player state samples and all 29 ordinary images against original cadence. All three sampled extra images changed by 217–314 pixels. The two runs matched 8.77 aligned seconds of DSP samples, completed the controller sequence and exited normally. The Hangar elevator route remains open. The live boundary check uses the established Dock-to-Heliport replay.

The offscreen hybrid Vulkan pair replayed 5,746 controller fields through the live Dock elevator change and the Heliport Codec. Both decoded 1,204 ordinary copies between the Dock and Heliport scene markers and another 239 during the later ineligible section. The adaptive run decoded zero extra copies in both sections. Every added draw after either Heliport marker followed two consecutive ordinary copies containing poses under the new identifier. Across the two Heliport intervals, 53 of 54 added copies contained changed poses.

The runs matched all 357 player samples with identical guest ticks, including all 90 fields of the final walk, and matched 95.39 seconds of aligned DSP audio sample for sample. Four player samples per run had different ticks and were excluded. Both used the same executable and controller sequence, and both exited normally.

#### Cargo Dock checkpoint restores

In the private Vulkan runner the Cargo Dock now requires two consecutive ordinary copies containing model poses from the current scene and state load before it admits an extra render. A restore also clears the save cooldown from the previous guest timeline. The runner still removes the extra-render code before writing a portable state.

Three configurations replayed the same controller fields from the same checkpoint three times each on the 165 Hz primary display. The original trial produced 127 extra renders after the first load, including 126 without two consecutive qualifying copies, and zero extra renders during the two later replays. Applying the pose check eliminated the early extras. Clearing the old cooldown restored extra rendering after each load. The combined trial produced 63 changed-pose extra renders on each replay, all after the two qualifying copies. Each replay started input at the same guest field. Player identity and horizontal endpoint coordinates matched across all runs. Vertical endpoint samples differed by up to 0.055 world units across the configurations. Both fixes remain in the private unlocked-framerate runner.

Direct3D 11 repeated the three loads using the combined trial. It produced 63 changed-pose extra renders after each load, all after two qualifying copies. Input began on the same guest field and horizontal endpoints matched Vulkan.

The combined Vulkan trial also replayed 5,746 controller fields from the live Dock elevator approach through Heliport and its Codec sequence. It produced 72 changed-pose extra renders in the Dock and 67 across the two eligible Heliport intervals. None occurred before two qualifying copies or during either ineligible interval. Compared with the earlier original-cadence replay, all 354 samples with matching guest ticks had identical player state and 95.35 aligned seconds of DSP audio matched sample for sample. The candidate and control had 358 and 361 samples respectively. The candidate recorded native dispatch and shut down normally.

For both Vulkan and Direct3D 11, every extra render in the forced-cadence checkpoint replay was followed by one ordinary copy with pose uploads and then a copy without uploads. The initial readiness check restarted on those empty copies.

#### Spacing extra renders after missed slots

The private live renderer now has a test mode that limits the credit carried through a missed slot. Once the budget has filled during a gap, the first extra draw starts a fresh interval. At a 75 FPS target the next extra draw is four guest fields later in the model, up from three. At a 90 FPS target, the gap grows from one field to two. Continuous-ready sequences match the earlier schedule at tested targets from 60 to 120 FPS.

A rebuilt offscreen Vulkan runner with this test mode and the 75 FPS target completed all 5,746 controller fields through the Dock elevator and Heliport at the original guest clock setting. It produced 83 changed extra renders in the Dock and 49 in the two eligible Heliport intervals. It emitted zero extra renders during the transition or the later ineligible interval. Each extra render followed at least two fresh ordinary pose copies. The route started on the same guest field as the original-cadence control and matched 95.38 aligned audio seconds. The final horizontal coordinates matched and the vertical coordinate differed by 0.0425 world units. The run completed natively, took input in Heliport and exited normally. This was a scripted offscreen route on the local i5-11400 and RTX 3060 Ti.

Two opposite-order pairs used the same rebuilt runner and compared the spacing option during a 372-field Heliport replay at 1×. In the first pair, the spacing trial reached 54.81 rendered FPS versus 62.51 in its control and recorded a 244.94 ms maximum VBlank interval. In the reverse pair, they reached 71.22 and 70.15 FPS, with maximum VBlank intervals of 30.73 and 29.31 ms. All four started input on the same guest field and completed the route natively with zero interpreter fallback steps. Both pairs matched every player-state sample with the same guest tick and their full compared DSP intervals of 8.31 and 10.91 seconds. The spacing change stays experimental because pacing varied even inside one room.

#### Windows scheduling during capped Heliport play

Two opposite-order pairs used the same 1× Vulkan runner and a 75 FPS target. The runs shared a warmed shader cache, and Windows confirmed the requested process priority. The 12-second capture included the scripted movement and time in the room after the inputs ended. The harness used a different variable name from the renderer for the spacing option.

| Run order | Below normal rendered FPS / maximum VBlank interval | Normal rendered FPS / maximum VBlank interval |
| --- | ---: | ---: |
| Below normal first | 66.98 / 110.86 ms | 71.64 / 23.48 ms |
| Normal first | 71.65 / 25.04 ms | 71.73 / 24.57 ms |

The slow run's longest gap between guest draw markers lasted 137.30 ms after the scripted inputs ended. The video thread reached the first display copy 54.55 ms into that gap. Windows sampled the emulation thread ready to run in 21 of 25 snapshots and the video thread waiting in 22 of 25. The instrumented framebuffer copy waits overlapped 2.17 ms. The snapshots place some of the delay in the original draw stream on host scheduling. The cause of the earlier 245 ms hitch remains open.

All four restored and completed the route at the original game clock with 100% median game speed, native dispatch and zero interpreter fallback steps. The pairs matched all 218 and 230 common player-state samples and 10.66 and 10.94 aligned seconds of DSP audio. The tests ran offscreen on the local Core i5-11400 and RTX 3060 Ti.

Four more normal-priority runs reached 71.64–71.97 rendered FPS and drew 60–63 changed extra images during the input route. Their longest VBlank intervals ranged from 23.08 to 26.52 ms, with zero over 50 ms. The pairs matched all 233 and 230 shared player-state samples and 10.99 and 10.91 aligned seconds of DSP audio. The harness toggled the same mismatched variable, so these repeats measure pacing at normal priority. The effect of toggling spacing is covered by the earlier pairs.

#### Comparing higher Heliport render targets

The same normal-priority harness ran the warmed Heliport replay at 60, 90 and 120 FPS targets, then repeated 60. The rates below count framebuffer copies between the first and last timing samples. The extra-draw counts cover the common 372-field input route.

| FPS target | Framebuffer copies/s | Changed extra draws | Render interval p05 / p95 | Longest VBlank |
| --- | ---: | ---: | ---: | ---: |
| 60, first | 59.91 | 0 | 16.04 / 17.34 ms | 20.12 ms |
| 90 | 77.92 | 66 | 2.48 / 19.15 ms | 25.14 ms |
| 120 | 70.33 | 54 | 2.63 / 20.03 ms | 29.93 ms |
| 60, last | 59.90 | 0 | 15.14 / 18.23 ms | 23.84 ms |

All four replays completed with 100% median game speed and zero interpreter fallback steps. The 90 and 120 FPS runs matched their 60 FPS controls on all 230 and 227 shared player samples, respectively, and both matched 10.91 aligned seconds of DSP audio. During the 120 FPS capture, two governor speed checks fell below 97.5% and widened the interval between eligible extra draws.

The reverse-order pair reached 85.22 copies/s at 120 FPS and 78.01 copies/s at 90 FPS. The maximum VBlank intervals were 24.44 and 25.28 ms. Both completed at 100% median game speed with native dispatch and zero interpreter fallback steps. The pair matched all 227 shared player samples and 10.88 aligned seconds of DSP audio. The 90 FPS target was repeatable in this scene. The 120 FPS target varied by almost 15 copies/s, and the short render intervals in the initial runs show that the extra draws still arrive unevenly. Physical display timing remains open.

#### Keeping the Heliport speed estimate across pose gaps

The private governor trial keeps measuring guest speed when an ordinary copy lacks fresh pose data. Those copies still clear render credit and block extra draws. Scene changes and state loads reset the speed estimate. This brings the continuous speed measurement previously tested in the Dock to the current Heliport pose gate.

Two opposite-order pairs used the same Windows build with only the new option toggled. They used normal process priority, 1× offscreen Vulkan and the 120 FPS target. With the option enabled, framebuffer output rose from 83.42–83.44 to 103.57–103.68 copies/s. Changed extra draws in the 372-field route rose from 65 to 159 in both pairs. Each pair matched all 225 shared player samples and at least 10.78 aligned seconds of DSP audio. Each run reached 100% median game speed and shut down normally with zero interpreter fallback steps. Process CPU time increased from 784–795 to 885–896 ms per guest second. The p05 render interval stayed near 2.3 ms, so the additional renders still arrive unevenly.

Two 4× Vulkan pairs limited Windows to one logical processor on each of two physical i5-11400 cores. Framebuffer output rose from 82.06–83.32 to 103.05–105.51 copies/s, and changed extra draws rose from 65 to 154–182. The pairs matched all 226 and 228 shared player samples and at least 10.73 aligned seconds of DSP audio. All four shut down normally with 100% median game speed and zero interpreter fallback steps. The two controls had four and zero samples below 95% speed. Both trials had zero. The limited CPU test used the local RTX 3060 Ti, and validation on older systems remains open.

A separate offscreen replay at the 120 FPS target completed all 5,746 input fields from the Dock elevator approach through the opening Heliport Codec and returned to movement. The governor admitted 268 extra draws in the Dock and 298 across the two eligible Heliport intervals. Of the 566 extra draws, 563 had changed poses. It admitted zero extras during the elevator transition and later ineligible interval. Each extra followed at least two fresh ordinary pose copies. The replay matched the earlier original-cadence control at all 356 shared player samples and for 95.38 aligned seconds of DSP audio. The runner recorded native dispatch and exited normally.

#### Continuous speed measurement on Direct3D 11

The same private governor ran the Heliport route at 1× offscreen on Direct3D 11. Two opposite-order pairs used normal process priority, the same starting shader cache and a 120 FPS target. Keeping the speed estimate across pose gaps increased framebuffer output from 83.02–87.68 to 97.03–103.88 copies/s. Changed extra draws during the input route rose from 62–66 to 97–159. The four runs held 100% median game speed and recorded zero samples below 95%. Both pairs matched all 226 and 225 shared player samples and at least 10.79 aligned seconds of DSP audio. Two comparisons with the corresponding Vulkan runs matched all 228 and 225 shared samples and at least 10.82 aligned DSP seconds. The p05 Direct3D 11 render interval stayed near 2.46 ms, leaving display pacing open.

A diagnostic build requested feature level 10.0 and confirmed that the Direct3D device negotiated it on the RTX 3060 Ti. The original-cadence warmup produced five shader caches containing 112 verified Shader Model 4.0 bytecode entries. Two opposite-order 1× pairs then used that same warm cache and one logical processor on each of two physical i5-11400 cores. Keeping the speed estimate raised output from 82.93–87.59 to 100.68–102.43 copies/s, with matched player samples and at least 10.71 aligned seconds of DSP audio. All four runs held 100% median game speed, dispatched native code with zero interpreter fallback steps and shut down normally. The diagnostic covers the lower feature-level path on the local driver. Older physical adapters and drivers remain unverified.

The same feature-level 10.0 runner completed all 5,746 fields through the Dock elevator and Heliport Codec at the 120 FPS target. It drew 261 extras in the Dock and 299 across the two eligible Heliport intervals. Of those, 557 had changed poses. The replay recorded zero extras during ineligible intervals or before two fresh ordinary pose copies. It matched 357 shared player samples and 95.40 seconds of DSP audio against the earlier original-cadence replay and shut down normally with zero interpreter fallback steps. The post-run caches contained 135 verified Shader Model 4.0 entries.

#### Cargo Dock pacing before the elevator

The original-cadence control, Vulkan governor and Direct3D 11 feature-level 10.0 governor covered the same 6.414 guest seconds from the first scripted input field to the elevator marker. All three used 3× internal resolution. Each produced 384 original framebuffer copies. Vulkan added 233 copies with changed poses and Direct3D 11 added 221, yielding 96.20 and 94.32 copies per guest second. Across complete guest-second windows, Vulkan ranged from 73 to 120 copies and Direct3D 11 ranged from 75 to 118. Both reached 118 in the final complete second. The logs recorded the added copies at the same guest tick as an adjacent original, so these offscreen counts establish how often the prototype draws extra poses and leave their spacing on the monitor unverified.

#### Faster draw-budget ramp before the Dock elevator

The private trial raises the extra-draw allowance after one half-second window at or above 99.5% game speed. The reference waits for two consecutive windows. Both lower the allowance by two levels below 97.5% speed and suspend extra draws at the elevator marker.

Two opposite-order pairs used the same Windows build at 3× offscreen Vulkan with a 120 FPS target. Each preserved 384 original copies before the elevator. The trial produced 306–309 added copies with changed poses, compared with 141–233 in the reference. Total output rose from 81.85–96.20 to 107.58–108.04 copies per guest second over the same 6.414 guest seconds. All four entered the elevator cutscene, produced zero extras there and exited with native dispatch and no interpreter fallback steps. Each pair matched at least 8.08 aligned seconds of DSP audio.

The 95th-percentile interval at framebuffer consumption fell from 20.29–20.76 ms to 18.88–19.28 ms. The 5th percentile stayed near 1.5 ms. The trial sustained about 100.38% game speed over the approach, with two half-second windows below 97.5% in each run. The references sustained 99.47–99.99%, with one and zero slow windows. The faster ramp increases output sooner and leaves short frame bursts and occasional speed dips. Windows exposed a single 60 Hz display during testing, so these intervals cover framebuffer consumption.

An offline schedule placed each original one guest field apart and each available extra halfway before the following original. It anchored the schedule to the first consumed original. With one field of reserve, 1–2 of 384 originals and 6–12 of 306–309 extras were still late in the two faster runs. The latest extra needed 24.08 ms of reserve before accounting for compositor or display work.

Both governors completed the longer 5,746-field route at 3× through the elevator and Heliport Codec and returned to movement at the same final coordinates. They matched 361 player samples and 95.36 aligned seconds of DSP audio. The shorter ramp matched 357 samples and 95.39 seconds of audio against original cadence. It drew 382 extras across the Dock phase and 388 across the two eligible Heliport intervals. Its pose checks blocked extra draws during ineligible sections and until two fresh ordinary pose copies were available. Both runs exited normally with native dispatch and zero interpreter fallback steps.

Two more 3× pairs restricted Windows to one logical processor on each of two i5-11400 cores. The faster runs drew 108.04–111.47 copies per guest second, compared with 96.20 in both references. They held about 100.32% game speed over the approach and matched at least 8.10 seconds of aligned DSP audio in each pair. The lowest half-second speed samples were 88.2% and 94.4%, compared with 99.6% in both references. The trial's 95th-percentile framebuffer interval fell to 19.41–19.68 ms from 20.14–20.51 ms. These tests kept the local RTX 3060 Ti.

One additional two-core pair used 4×, verified in the runner's effective graphics settings. The faster ramp drew 108.20 copies per guest second compared with 96.04 in the reference. Both preserved 384 originals and matched 8.02 seconds of DSP audio. The lowest half-second game speeds were 92.1% and 99.2%, respectively. The faster ramp remains a private option while those speed dips and the short spacing between copies are open.

#### Backing off extra Dock draws when fields fall behind

The earlier two-core traces accumulated 28–59 ms of lag across successive ordinary fields during the slowest half-second windows. The private trial compares elapsed wall time to elapsed guest time after every video field. When accumulated lag reaches 6 ms, it pauses extra draws for about 100 ms of guest time. The half-second governor and the ordinary draw schedule stay in place. A scene change or state load clears the timing history.

Two opposite-order pairs used the same build at 4× offscreen Vulkan with the 120 FPS target and one logical processor on each of two physical i5-11400 cores. Both guarded runs kept all 384 original copies before the elevator and produced 261–287 extra copies with changed poses, for 100.56–104.61 copies per guest second. The controls produced 309–310 extras. The lowest half-second speed samples rose from 89.9–91.5% to 99.2–99.6%, with no guarded samples below 97.5% on the approach. The framebuffer consumption p95 fell from 19.55–19.57 ms to 16.94–17.10 ms. Both pairs entered the cutscene, matched at least 8.00 aligned seconds of DSP audio and exited normally without interpreter fallback.

The offline schedule tested one guest field of reserve, about 16.68 ms. Both guarded runs met every modeled deadline for the original and added copies they produced. The controls missed 0–8 originals and 9–14 extras at the same reserve. The timestamps cover framebuffer consumption, and the model stops before compositor and display work.

A 3× Vulkan replay completed all 5,746 input fields through the elevator and Heliport Codec with the guard enabled. It recorded 277 extra draws in the Dock and 351 in eligible Heliport sections. The first 6.414 guest seconds of input averaged 98.85 framebuffer copies per guest second. The lowest half-second speed there was 99.2%. The replay produced zero extras during ineligible sections and before two fresh ordinary pose copies. It returned to movement, matched 357 shared player-state samples and 95.40 aligned seconds of DSP audio against the original-cadence run, and exited with native dispatch and zero interpreter fallback steps.

Two further 4× two-core pairs used Direct3D 11 at negotiated feature level 10.0 on the RTX 3060 Ti. Both guarded runs bottomed out at 99.0% in the half-second samples on the approach. The controls reached 99.1% and 90.3%. The guard reduced output from 108.04–108.36 to 93.23–96.82 copies per guest second and lowered consumption p95 from 19.44–19.58 to 17.15–18.67 ms. All four kept 384 originals and drew zero extras in the cutscene. Each pair matched at least 8.03 aligned seconds of DSP audio and exited with zero interpreter fallback steps. Each profile cached 130 verified Shader Model 4.0 bytecode entries. The guard remains private while its draw cost, physical older hardware and live display timing are open.

#### Waiting for sustained lag before backing off extra draws

The comparison used the same private build and 120 FPS target at 4× with one logical processor on each of two i5-11400 cores. The trial let up to 4 ms of earlier progress offset later lag and waited for at least 8 ms of accumulated lag on two consecutive fields. The reference paused extra draws as soon as lag reached 6 ms. Both paused for about 100 ms of guest time.

Two opposite-order Vulkan pairs cut backoff events from 20–22 to 11 before the elevator and increased output from 633–647 to 697–698 framebuffer copies over 6.414 guest seconds. The trial's lowest half-second speed was 99.5–99.6%, and the reference reached 98.7–99.2%. The 95th-percentile interval at framebuffer consumption fell from 17.03–17.08 to 16.73–16.85 ms. Both pairs matched at least 8.15 aligned DSP seconds.

On Direct3D 11 at negotiated feature level 10.0, two opposite-order pairs cut backoff events from 21–23 to 4–11 and increased output from 581–627 to 682–696 copies. The trial reached 98.3–98.6% in the lowest half-second windows and the reference reached 98.6–99.0%. Both pairs matched at least 8.05 aligned DSP seconds. The 95th-percentile consumption interval rose from 17.31 to 19.64 ms in one pair and fell from 19.76 to 16.87 ms in the other. The trial's longest gap was 33.66 ms.

All eight runs kept the original count of 384 before the elevator, drew zero extras during the cutscene, and exited with native dispatch and zero interpreter fallback steps. With one guest field of modeled reserve, the references met all original and extra deadlines. The trial missed 0–1 originals and 5–10 extras per Vulkan run, and 1–3 originals and 5–6 extras per Direct3D run. The latest extra in the trial needed 29.77 ms of reserve before compositor or display work. The two-field rule stays experimental while display pacing is open.

The 3× Vulkan trial completed the longer 5,746-field route, returned to movement after the Heliport Codec call and matched 357 player-state samples and 95.40 aligned seconds of DSP audio against original cadence. It averaged 109.45 framebuffer copies per guest second over the first 6.414 guest seconds, with a minimum half-second speed of 98.2%. It recorded 384 extra draws in the eligible Dock interval and another 430 in the eligible Heliport intervals. It drew zero extras in ineligible sections or before two fresh ordinary pose copies, and it shut down normally without interpreter fallback.

The Tank Hangar balcony replay used 4× Vulkan, the same two-core limit and the same 372 fields of input on each run. Across two sets, the two-field rule reached 103.77 copies per guest second, compared with 99.74–102.32 with the immediate backoff and 59.94 at original cadence. Both added-draw profiles held about 99.98% sustained game speed and produced 372 ordinary copies. In the set with field-by-field auditing, each added-draw run matched all 372 player-state samples and 4.02 aligned seconds of DSP audio against original cadence. The trial's longest consumption interval was 19.60–19.79 ms versus 22.30–22.45 ms with immediate backoff. The original-cadence snapshots were taken one field later than the added-draw snapshots. The same-tick samples provide the position comparison for this replay.

#### Timing the Direct3D 11 framebuffer handoff

A private offscreen consumer receives the game's Direct3D 11 framebuffers on a second device on the same adapter. It uses a five-slot pool of shared textures, with keyed mutexes to transfer ownership. The producer checks for a free texture without waiting on the consumer. An untimed pixel audit transferred 384 originals and 297 extras. All eight sampled source and destination image digests matched. Regular timing runs used GPU copies throughout the handoff. [Direct3D shared texture synchronization](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgikeyedmutex-acquiresync)

The timed consumer reserved 20 ms at startup and placed extra frames halfway before the next original on the guest field schedule. It retained late originals and skipped optional frames that had missed their deadlines by more than 5 ms. Two opposite-order sets ran at 4× with Direct3D feature level 10.0 and one logical processor on each of two physical i5-11400 cores. The baseline disabled the handoff. Both consumer modes received all 384 originals before the elevator. Game speed over the approach ranged from 99.985% to 100.017% across all six runs, and each handoff run matched at least 8.06 aligned seconds of DSP audio against its corresponding baseline.

The immediate consumer delivered 108.36 copied images per guest second in both repeats. The timed consumer delivered 105.24–107.11 and skipped two and eight late extras. The 5th-percentile interval grew from 2.69–2.71 to 8.06–8.12 ms. The 95th percentile stayed near 16.7 ms. Median source age at output rose from about 0.34 ms to 12.82–20.30 ms. The two timed runs had maximum output gaps of 19.14 and 42.36 ms. The second gap coincided with a 69.65 ms gap in source framebuffer consumption. These times measure submission to a private GPU texture ahead of composition and monitor delivery.

Two further opposite-order pairs changed only the scheduling class of the timed consumer thread. Windows confirmed registration under the multimedia Games task in both trial runs. They delivered 108.04–108.20 copies per guest second, preserved all 384 originals and skipped zero extras. Their longest intervals were 16.90–16.92 ms, compared with 16.93–18.70 ms in the timed controls. In the trials all original submissions were within 0.72 ms of their deadlines. The controls recorded zero and three originals more than 1 ms late. All four runs held about 100% game speed and matched at least 8.05 aligned DSP seconds within each pair. The comparison covers one route with the local graphics driver. [Windows Multimedia Class Scheduler Service](https://learn.microsoft.com/en-us/windows/win32/procthread/multimedia-class-scheduler-service)

#### Preserving original frames at the Direct3D swap chain

The private consumer can copy the shared texture into a native flip-model Direct3D swap chain. The 60 Hz Windows desktop had no clear test area, so the probe used a hidden window and nonblocking presents. Eight sampled game and swap-chain backbuffers matched by digest. DXGI reported successful submission IDs and no display IDs during the hidden tests. [DXGI flip-model presentation statistics](https://learn.microsoft.com/windows/win32/direct3ddxgi/dxgi-flip-model)

Two opposite-order comparisons kept the 4× Direct3D feature-level 10.0 profile on two physical i5-11400 cores. The swap-chain runs each accepted 386 presents, including 374 and 369 of the 384 originals in the Dock approach. DXGI rejected other attempts when its queue was busy, and one run also lost three originals before submission when the shared texture pool filled. Both runs held 99.71–99.89% sustained game speed. The offscreen GPU controls accepted all 384 originals through the handoff. Each pair matched at least 8.06 aligned seconds of DSP audio.

The follow-up reserves handoff capacity for originals and admits optional presents only when the output refresh leaves a slot between originals. Two further pairs kept a 120 FPS render target and used the 60 Hz desktop mode reported for the test window. DXGI accepted all 384 originals in both protected runs, compared with 162 and 240 with both frame types competing for the queue. The protected runs omitted 299 and 305 optional submissions at 60 Hz. Each original was accepted on its first attempt, so the bounded retry path did not run. The protected 95th-percentile interval between original submissions was 16.85–16.88 ms, with a 17.18 ms maximum and median original age of 24.28–24.55 ms at submission. Both pairs matched 8.07 aligned seconds of audio after rounding.

A separate run set the render cap to the measured 60 Hz desktop mode. The renderer emitted zero extra draws, DXGI accepted all 384 originals, and the 95th-percentile submission interval was 18.96 ms. That run held original game speed and matched 8.07 aligned audio seconds against the protected high-render-target run. These tests cover the hidden swap chain and the current driver. Visible high-refresh delivery and retry behavior under load remain open.

#### Keeping DXGI presentation in step with the guest through transitions

The private Direct3D sink now schedules frames from NTSC guest field timestamps. It keeps a short reserve and reanchors after a large timing gap. A save load resets the timeline and invalidates frames waiting on the old one. The diagnostic records the epoch under the same lock as the nonblocking DXGI call to check whether an earlier frame was admitted after a reset.

A 4× Direct3D feature-level 10.0 replay used two physical i5-11400 cores and a hidden swap chain on the 60 Hz desktop. It completed all 5,746 controller fields through the Dock elevator and Heliport Codec and resumed movement. DXGI accepted all 5,149 originals offered during the scripted input and another 19 during the final checks. The renderer issued zero extra draws in ineligible sections, and the sink suppressed optional presents at 60 Hz. The run matched 357 shared player-state samples and 95.40 aligned seconds of DSP audio against original cadence. It exited with native dispatch and zero interpreter fallback steps.

On the captured timeline, assigning a new deadline for every emitted frame at a fixed 59.94 Hz would have put the last original's deadline 9.94 seconds before its actual arrival. The guest-time scheduler submitted that frame about 0.15 ms after its deadline. The longest gap during the scripted input was 1.284 seconds in the elevator sequence, during which 1.286 seconds of guest time passed between original copies. The longest gap in the tested Heliport gameplay was 125 ms across 93 ms of guest time. DXGI returned no display IDs for the hidden window.

Three ordinary Dock checkpoint loads produced three separate presentation epochs. DXGI accepted all 286 originals across the repeated movement checks, and each successful call committed inside its corresponding epoch. A stress run deliberately held a consumer frame across a load. The reset retired five queued frames from the earlier epoch, and no successful DXGI submission crossed an epoch boundary. The held consumer let the five-slot pool fill and two originals could not be queued before the reset. Subsequent restores resumed the Dock movement replay and matched its sampled coordinates. Both runs shut down normally without interpreter fallback.

#### Handing Vulkan framebuffers to the Direct3D 11 presenter

The private Windows bridge matches the Vulkan device and the Direct3D adapter by LUID. Vulkan copies its rendered framebuffer into a shared Direct3D texture and transfers ownership through its keyed-mutex submission. The bridge is opt-in and enables the Vulkan external-memory and keyed-mutex extensions only for the test. A standalone probe used a Direct3D feature-level 10.0 consumer. Both the 512 × 448 and 2048 × 1792 surfaces matched every pixel across 12 transfers each. [Direct3D shared NT handles](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgiresource1-createsharedhandle), [Vulkan keyed-mutex submission](https://docs.vulkan.org/refpages/latest/refpages/source/VkWin32KeyedMutexAcquireReleaseInfoKHR.html)

A separate in-game pixel audit transferred 384 originals and 233 extras during the Dock approach. Nine sampled Vulkan and Direct3D image digests matched, covering both original and extra frames. In two opposite-order timing sets, the 4× headless Vulkan runner and the Direct3D feature-level 10.0 consumer shared two physical i5-11400 cores. The timing runs disabled pixel readback. The timed consumer delivered 109.29–109.92 copies per guest second with all 384 originals in each run. Its 5th-percentile interval rose from 2.58–2.60 ms in immediate mode to 8.11–8.12 ms. Every original submission was within 1 ms of its deadline, and median frame age at the consumer was 14.27–14.35 ms. All six runs held about 100% sustained game speed, matched at least 7.98 aligned DSP seconds within each set and exited normally with native dispatch and zero interpreter fallback steps. These timings measure copies into an offscreen Direct3D texture.

A 4× Vulkan replay used the same two-core limit and the Direct3D consumer's hidden swap chain. It completed all 5,746 input fields, returned to movement after the opening Heliport Codec call and matched 357 player-state samples and 95.39 aligned DSP seconds against original cadence. The bridge used five imported textures throughout the run. DXGI accepted all 5,149 originals during the scripted input and another 19 during the final checks. The consumer suppressed optional submissions at the reported 60 Hz desktop mode. The renderer drew zero extras during ineligible sections or before two fresh ordinary pose copies. The runner shut down normally with zero interpreter fallback. DXGI returned no display IDs for the hidden window. Live high-refresh delivery and physical older adapters remain open.

#### Sharing independent Heliport poses across processes

Two private Vulkan pose workers copied their independently rendered 512 × 448 framebuffers to textures owned by a separate Direct3D 11 consumer. The consumer supplied six textures per worker and used feature level 10.0 on the local RTX 3060 Ti. Each worker checked the adapter LUID before importing the shared handles. The queue retained sequence order, and each texture returned to its worker only after the consumer submitted its GPU copy and released the keyed mutex. The existing CPU image route could still deliver a frame if the transport rejected it. [Vulkan keyed mutex submission](https://docs.vulkan.org/refpages/latest/refpages/source/VkWin32KeyedMutexAcquireReleaseInfoKHR.html)

The native Heliport audit transferred all 960 rendered images from each worker in order. All 24 sampled source and destination pixel digests matched, including the two seed images. A second replay transferred the same 1,920 images without pixel readback for the handoff and used timing markers in the existing CPU image channel. Both runs submitted all 960 original images to the existing offscreen compositor. They matched 555 player-state samples and 36.16 aligned seconds of DSP audio and shut down with native dispatch and zero interpreter fallback. Against the CPU image control, the second replay also matched all 555 player samples and 36.03 aligned DSP seconds. This test used a standalone offscreen GPU consumer.

The offscreen GPU consumer then used a high-resolution timer to check for completed transfers while any texture was pending. It still woke immediately on new work. Across the final 900 poses per worker, the 95th-percentile time from recorded copy to consumer acquisition fell from 15.66–15.78 ms to 2.25–2.27 ms in this pair. The 95th-percentile time from original packet publication to GPU acquisition went from 20.41–20.47 ms to 6.90–6.99 ms. Each run acquired all 1,920 images in order and submitted every original to the schedule observer. They matched 555 player-state samples and 36.03 aligned seconds of DSP audio. These timings exclude scheduled presentation and scanout. [Windows high-resolution waitable timers](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)

#### Drawing shared Heliport poses on the 165 Hz schedule

The private Direct3D 11 compositor now waits until a selected shared Vulkan pose is ready to sample. It draws the texture into its target, then returns the slot to the worker. It also returns the textures for poses that miss their slot or fall outside the refresh budget. Originals keep the same guest-clock schedule and use the existing CPU image channel. The compositor ran headlessly at feature level 10.0 on the local RTX 3060 Ti.

The native-size pixel audit exposed a viewport height fractionally below 448 pixels, which left the last row undrawn and shifted sampling across part of the image. The compositor now fits the viewport using whole pixels and samples native-size RGBA images by integer pixel coordinate. All 19 audited compositor draws then matched the Vulkan source digest exactly. In that replay, withholding the later pose in 16 selected slots led to 16 earlier-pose substitutions. The compositor drew all 960 originals and 1,666 independent poses. It returned every shared slot after 1,920 transfers, including 254 poses that never drew.

With the audit and forced delays disabled, the GPU path drew all 960 originals plus 1,667 poses at 164.42 offscreen draws/s. The CPU upload control drew 164.20 images/s. The 95th-percentile interval was 6.33 ms with shared textures and 6.32 ms with CPU uploads. Median draw submission time was 125 μs and 145 μs, respectively. Direct3D pipeline statistics counted three vertex shader invocations for every draw in both runs. They matched all 555 sampled player states and 36.03 contiguous seconds of DSP audio, with no sampled game speed below 95% during capture. This was one local comparison at native internal resolution. The active desktop reported 60 Hz, so no high-refresh scanout timing was measured.

#### Using the game's aspect ratio for 1440p GPU composition

The private producer now sends the native presenter's aspect ratio with each original frame. The compositor uses that ratio for the original and the poses that follow it. If the native ratio changes between two originals, it holds the preceding original across the change. The scaler maps each destination pixel center to a source pixel inside a whole-pixel viewport.

The Heliport replay reported a display aspect of 1.302264. At 2,560 × 1,440, that produced a 1,875 × 1,440 picture. Fitting only the 512 × 448 framebuffer dimensions produced a 1,646 × 1,440 picture. All 18 sampled aspect-corrected draws matched the expected source pixels and black bars. The game and the pose workers used 1× internal rendering. The viewport and draw timing were validated on an offscreen target.

Three Windows Vulkan replays used the same 1440p target and the GPU pose transfer path into a Direct3D 11 feature-level 10.0 compositor. The CPU limits use one logical processor per physical core on the local i5-11400. In the reserved layout the game and compositor could use all three cores, while both pose workers shared two.

| CPU layout | Offscreen draws/s | Draw interval p95 | Pose readiness misses | Sampled compositor GPU time p95, original / pose |
| --- | ---: | ---: | ---: | ---: |
| Three shared cores | 163.91 | 6.31 ms | 11 | 0.078 / 0.035 ms |
| Three cores with one clear of pose workers | 164.17 | 6.39 ms | 13 | 0.081 / 0.035 ms |
| Two shared cores | 162.09 | 10.43 ms | 42 | 0.078 / 0.035 ms |

All three drew every original, held about 100% guest speed and matched all 555 player-state samples and at least 36.06 aligned seconds of DSP audio against the shared three-core run. The two-core run recorded 33 of its 42 pose readiness misses in the first 60 originals. The sampled Direct3D time covers the compositor and excludes the Vulkan scene rendering. These are single offscreen replays on the local CPU and RTX 3060 Ti. Physical older hardware and on-screen delivery still need verification.

#### Starting Heliport pose workers from a shared snapshot

The private pose workers already initialize their graphics contexts before the game captures a frame. The new startup path sends the initial graphics registers and texture memory through a shared mapping. It sends the first FIFO packet through the same bounded ring as later packets, keeping its slot until both workers retire it. The existing file loader remains available for comparison.

Two opposite-order pairs used the 1440p offscreen compositor and one logical processor on each of two physical i5-11400 cores. The producer's initial transfer took 38.12–46.53 ms with the file and 2.68–2.89 ms with shared memory. From capture to each worker's first pose, the file path took 197–247 ms and the shared path took 83–92 ms. The first 60 originals saw 37 and 34 pose readiness misses with the file and 14 in each shared run. Early p95 draw intervals went from 16.07 to 11.53 ms with the pixel audit enabled and from 18.14 to 11.56 ms in the timing pair.

All four runs retained all 960 originals and exited with normal native dispatch and zero interpreter fallback. Each pair matched all 555 sampled player states and at least 36.06 aligned seconds of DSP audio. These are startup measurements for the pose workers in a Heliport replay. The active display reported 60 Hz, so no high-refresh screen timing was measured.

Startup image hashes varied between independent captures. A separate audit sent the same live snapshot and command stream to both workers, using the file loader in one and shared memory in the other. Both drew the same midpoint fraction, and all 17 sampled pose images had identical hashes, including the seed frame. The compositor retained all 960 originals and passed 20 scaled-pixel checks.

#### Heliport high-refresh rendering on Direct3D 11

The private pose workers can now open the compositor's shared Direct3D textures when they render on Direct3D 11. The worker checks the adapter identity, copies the pose into a free texture, and transfers ownership through its keyed mutex. The Heliport replay used Direct3D feature level 10.0 for the game, both workers, and the compositor on the local RTX 3060 Ti. [Direct3D shared resources](https://learn.microsoft.com/en-us/windows/win32/api/d3d11_1/nf-d3d11_1-id3d11device1-opensharedresource1)

Directly decoding the first shared packet could fail with Direct3D pose workers. The startup path now reconstructs and analyzes the first frame in memory, using the command boundaries used by the file loader. In the audited two-core replays, the file path delivered the first poses in 316–400 ms and the shared path delivered them in 232–261 ms. The shared audit passed all 19 sampled pixel checks, drew all 960 originals and returned all 1,920 shared transfers. The two replays matched 555 sampled player states and 36.00 aligned DSP seconds with normal native shutdown and zero interpreter fallback.

In the timing comparison, the GPU transfer run drew 159.59 frames/s and the CPU-upload control drew 160.35 on the 2,560 × 1,440 offscreen target. GPU sharing lowered the sampled median compositor draw time on the GPU from 69 to 35 μs in this pair. Both runs retained all 960 originals, held normal game speed and matched all 555 sampled player states and 36.06 aligned seconds of DSP audio. The GPU run missed 77 pose deadlines and the CPU-upload run missed 55. All misses were in the first 60 originals. These measurements used two physical i5-11400 cores and covered one Heliport gameplay replay per transport. Display delivery through a full Direct3D route and older physical graphics cards still need verification.

#### Preserving original frames after a pose worker exits

The private replay supervisor signals an unexpected departure after the worker's process exits. A clean shutdown signals as soon as the worker leaves the command-reading loop, ahead of graphics teardown. The graphics packet ring can then reuse slots without waiting for that worker. The compositor stops reading its queued poses and isolates keyed-mutex errors to the affected GPU lane. Original frames keep their existing guest-clock deadlines, and any surviving pose worker still contributes to the schedule.

A Heliport fault-injection run stopped the second Direct3D 11 worker while it held a shared texture lock at pose 280. The compositor kept all 960 originals and drew no further poses from that worker after observing the exit. Over the remaining 676 originals it drew 671 poses from the surviving worker, for 119.43 offscreen draws/s.

When both workers were stopped while holding their locks, the compositor drew the final 669 originals at 59.96 draws/s with no additional poses. Both injected runs completed the route with native dispatch and zero interpreter fallback. They matched all 555 player-state samples and at least 35.96 aligned seconds of DSP audio against a run with both workers active. The command publisher completed its 960-frame capture in all three runs. The trials used a 1440p offscreen target and two physical cores on the i5-11400.

An early clean shutdown initially filled the command queue while the supervisor waited for the process to finish tearing down. With the worker signalling as it relinquishes command slots, the publisher completed all 960 packets, and the first worker rendered all 960 frames. The compositor kept all originals and drew 643 additional poses after the second worker detached, for 117.64 draws/s over that interval. It matched all 555 player-state samples and 36.13 aligned DSP seconds against the control. The longest submission gap reached 92.81 ms shortly after detachment.

#### Deferring Direct3D teardown after a worker detaches

Two instrumented Heliport controls reproduced the detachment hitch. The longest Direct3D flush blocked the compositor for 34.19 and 63.03 ms in the first half-second after detachment. The candidate still retires the worker from the command ring immediately. It waits on an event before destroying its graphics device, then resumes teardown after the compositor finishes. A bounded wait also lets the worker exit if the supervisor disappears.

At 1440p offscreen with two physical cores and Direct3D feature level 10.0, both replay orders reduced the largest gap in the first half-second after detachment.

| Replay order | Longest submission gap, immediate / deferred | Longest original-frame gap, immediate / deferred | Longest flush, immediate / deferred |
| --- | ---: | ---: | ---: |
| Immediate first | 43.11 / 14.99 ms | 43.16 / 19.21 ms | 34.19 / 5.01 ms |
| Deferred first | 67.26 / 17.14 ms | 70.46 / 23.24 ms | 63.03 / 4.96 ms |

All four replays retained 960 original frames and kept the surviving worker near 119 draws/s after detachment. Each pair matched all 555 player-state samples and at least 32.38 aligned seconds of DSP audio. The deferred-first replay had two of 58 guest-speed samples below 95%. The parked worker used 63–78 ms of sampled thread CPU time over about 11 seconds. It retained its graphics allocations until teardown. Monitor pacing and the cost of retaining those allocations on older GPUs remain open.

#### Keeping GPU-composited poses out of elevator camera cuts

The private elevator pipeline now publishes camera cuts when the compositor's cut guard is enabled. The producer can do this with the diagnostic CSV disabled. The compositor admits intermediate poses only after a valid camera sample and keeps the preceding original across a mapped cut or long guest-time gap. The workers can use the same original timestamps to skip handing off poses the compositor will discard.

The first GPU replay exposed the dependency on the diagnostic CSV. It drew 30 extra poses across the 16 intervals where the guarded replay detected a camera cut. With the feed active and the CSV disabled, the GPU compositor held all 16 cuts and six long gaps. It drew all 960 originals in order, and their image hashes matched the first replay. Both reached the Heliport with native dispatch and zero interpreter fallback. The pair matched 68.16 contiguous seconds of aligned DSP audio.

With the camera feed absent, the compositor drew all 960 originals and zero poses. It still returned all 1,916 shared transfers, and the originals matched the guarded GPU run along with 68.13 aligned seconds of DSP audio. A separate guarded CPU-upload replay held 16 cuts and six gaps. After a one-frame capture alignment, all 959 overlapping original images matched the guarded GPU replay. It matched 30.66 contiguous DSP seconds against that replay and 99.992% of aligned DSP bytes against an older guarded elevator capture. The ordinary-scheduling audio variation remains open.

The producer now publishes original timestamps automatically when workers are configured to omit held poses. Each worker skipped 22 transfers, covering the same 16 cuts and six gaps as the compositor. The workers completed all 960 packets per lane, and the compositor returned all 1,876 transfers it received. It drew all 960 originals and 1,705 independent poses. Against the camera guard without early worker omission, all 960 original hashes and 68.16 aligned DSP seconds matched. Both runs reached the Heliport with zero interpreter fallback. This check used the offscreen 165 Hz schedule. Screen delivery through the transition remains unverified.

#### Elevator rendering and camera fallback on Direct3D 11

Two private offscreen elevator runs used Direct3D feature level 10.0 for the game, both pose workers and the 1440p compositor, limited to two physical i5-11400 cores. Both kept all 960 original frames and finished the route with native dispatch and zero interpreter fallback. The timed run drew 103.04 images/s across the capture, including 1,673 additional draws. The two runs withheld poses in 22 intervals each, covering 15–16 camera cuts and six to seven long guest gaps. The separate pixel audit passed all 19 checks. The longest offscreen submission gap was about 1.29 seconds and matched a 1.287-second gap in original guest frames. The original-cadence comparison reproduced the same gap.

When the camera feed was unavailable, the compositor drew all 960 originals and zero poses. Giving the workers the same availability check cut transfers from 1,903 to two across the no-feed replays. The workers still consumed every graphics command packet. The two original-cadence outputs matched all 960 original hashes and 99.988% of aligned DSP bytes, including 57.52 contiguous matching seconds. Other ordinary-scheduling pairs reproduced earlier audio variability and matched as few as 10.52 contiguous seconds. Full transition audio consistency remains a release check.

In a later capture, the room changed from the elevator cutscene to Heliport without a corresponding camera-cut marker. The private recorder now publishes the room with each original. Both workers and the compositor suppress poses across room changes and when the room marker is unavailable. The original frames stay on their existing timeline.

The eight-entry command queue filled at original frame 552 in the first two-core run with the room guard. A deterministic FIFO run filled it at frame 527. After both workers detached, both runs kept all 960 originals, reached Heliport and shut down with zero interpreter fallback. These runs establish original-frame recovery under queue pressure.

In an ordinary FIFO retry, the workers also skipped the pixel transfer for any pose that was already more than 120 ms old before replay began. They omitted 27 expired transfers and consumed all 960 command packets per worker. Both withheld the pose at the Heliport handoff, and the compositor resumed pose submissions eight originals later. It drew 145.87 images/s across the later capture and 152.46 images/s after the first 60 originals in Heliport. All 960 original hashes and the full 67.49 aligned seconds of DSP audio matched the earlier ordinary FIFO capture. The longest offscreen submission gap was 151.75 ms. Repeatability under queue pressure, deterministic FIFO with the expiry check, and monitor pacing remain open.

#### One Direct3D pose worker on two physical cores

Repeating the later elevator window with two workers reproduced the eight-entry queue overflow on ordinary and deterministic FIFO even with the 120 ms expiry check. The workers had already skipped 71 and 63 expired transfers, respectively. A separate deterministic run skipped 48 transfers using the compositor's retirement watermark and still filled the queue. Each run kept all 960 originals and reached Heliport.

At a 119.88 Hz target, one worker completed all 960 packets in two replays on two physical i5-11400 cores using deterministic FIFO and Direct3D feature level 10.0. The offscreen compositor drew all 960 originals and added 864–877 poses for 112.07–112.46 draws/s across the capture. It held the room handoff and resumed pose submissions five to seven originals later. After the first 60 Heliport originals, the compositor drew 113.55–113.72 images/s, compared with 58.88 images/s in a one-worker control using the same deterministic scheduling and original-cadence output. The longest submission gaps were 136.27–138.40 ms versus 136.73 ms in the control.

Both high-refresh runs matched all 960 original image hashes and their full aligned DSP overlap with the control, at least 67.94 seconds. All three reached Heliport with native dispatch and zero interpreter fallback. Sustained on-monitor pacing and repeatability on older physical processors remain open.

A separate adaptive trial started with two workers on the 165 Hz schedule. After the first 60 packets, the second worker could relinquish its command slots if three successive packets began replay at least 100 ms after enqueue. It held its graphics resources until the compositor finished. In the first deterministic run, it relinquished at packet 494. The surviving worker completed all 960 packets and the compositor drew 114.12 images/s after the first 60 Heliport originals. The repeat shed the second worker at packet 488 and still filled the queue at original frame 552. Both adaptive runs retained all 960 original image hashes and matched their full aligned DSP overlap with the original-cadence control, at least 67.97 seconds. Automatic recovery still needs to handle cases where the surviving worker is already behind.

#### Direct3D replay stalls under a two-core limit

Two instrumented deterministic replays reproduced the late elevator queue overflow with both pose workers. The first sampled command decoding, timing events and worker CPU cycles. After packet 480, median replay time rose to 17.95 and 28.00 ms across the two workers, with median timing-event work below 0.22 ms. One packet took 143.81 ms with 15.85 million thread cycles, close to the 15.16 million-cycle median in the same worker's busy interval. This separates elapsed replay time from CPU work in that sample.

The second run narrowed several long intervals to Direct3D calls. One 160.01 ms packet spent 115.37 ms inside staging texture maps, and one 113.04 ms packet spent 80.45 ms there. A different worker spent 78.43 ms inside the framebuffer copy path of a 117.60 ms packet. The immediate-present call took 0.02–0.03 ms in those examples. These measurements include time when Windows may have descheduled the worker. Both runs kept all 960 original frames, and the driver-instrumented run matched the full 67.97-second aligned DSP overlap of the original-cadence control.

Two scheduling trials used the same renderer binaries and deterministic FIFO. On two physical cores, giving the optional workers Normal CPU priority kept the queue running. The compositor drew 154.03 images/s after the first 60 Heliport originals. Its longest original-frame gap reached 192.21 ms, with 189.11 ms spent in a compositor flush and 28.33 ms between the corresponding source frames. On three cores at the previous Below normal worker priority, the compositor drew 153.31 images/s in the same post-arrival window. Its largest original-frame gap was 133.25 ms across a 136.44 ms source gap. Both runs completed all 960 packets on each worker and matched all 960 original hashes. They matched the original-cadence control on their full aligned DSP overlap, 67.46 seconds and 68.04 seconds, respectively. The two-core Normal priority run still had a compositor hitch during the transition.

Two opposite-order pairs kept both workers at Normal CPU priority on two physical cores and lowered only the optional workers' relative GPU priority from 0 to −1. The largest compositor flush fell from 189.11 to 79.61 ms in the first pair and from 81.19 to 41.68 ms in reverse order. Original-frame pacing varied across the whole capture. Its p95 spacing rose from 22.83 to 24.49 ms and from 24.05 to 24.27 ms. The largest original gap fell from 192.21 to 168.72 ms in the first pair and rose from 144.96 to 166.98 ms in the second. All four runs completed both workers, matched all 960 original hashes and matched at least 67.27 aligned DSP seconds. GPU priority remains a private trial pending more consistent pacing. [DXGI scheduling API](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgidevice-setgputhreadpriority)

#### Committing referenced pages in graphics snapshots

The private graphics recorder captures only the guest RAM pages needed by each packet. Its heap buffers each allocated the full 24 MiB guest address range. A Windows trial reserves the same address range, commits the pages as they are captured and decommits them after the publisher finishes using the snapshot. This preserves the recorder's address offsets.

In a same-binary comparison on three physical i5-11400 cores, peak snapshot backing fell from 72.00 MiB of heap allocations to 1.14 MiB of committed pages. The count includes in-flight and recycled buffers. Both runs copied 95.02 MiB across the capture, and the time spent taking snapshots rose from 20.62 to 42.58 ms. The offscreen Direct3D compositor drew 153.71 and 152.97 images/s, respectively. Both workers completed all 960 packets in each run, and the runs matched all 960 original hashes and 68.00 aligned seconds of DSP audio. Total process memory, more replay orders and on-screen delivery remain open.

#### Bounding graphics snapshot buffering through the elevator

The private Direct3D 11 trial moved page decommit outside the publisher lock and tested a wider pending snapshot queue. The limit covers snapshots waiting for the writer. A separate 16-slot command ring holds published packets. The snapshot memory budget counts committed guest RAM pages, including pages held by an in-flight writer. It excludes command data, immediate texture copies and GPU allocations.

On two physical i5-11400 cores with both pose workers at Below normal priority, the eight-entry control reached its queue limit at original frame 537. It used 11.45 MiB of committed snapshot pages. The 32-entry trial with a 16 MiB page budget reached that budget at frame 539. Its first attempt stopped abruptly because the failure path cleared the immediate texture buffer while leaving cache entries from that frame active. Invalidating those entries when capture fails let the game continue through Heliport.

The 32-entry trial with a 48 MiB budget reached the queue limit at frame 564, two originals after the room change. Snapshot backing peaked at 34.17 MiB. The latest pose in this run still came from before the room change. All three game runs reached Heliport with zero interpreter fallback steps, matched all 960 original image hashes and at least 67.78 aligned seconds of DSP audio, and drew about 59 original images/s offscreen after the first 60 Heliport originals. Extra output failed to recover with either wider-queue budget. The fixed single-worker profile remains the tested higher-refresh option for the two-core replay.

#### Selecting the pose worker count at startup

The private Direct3D runner can select its worker count before launching the game. It counts the physical cores that intersect its inherited Windows process affinity within one processor group. The policy uses one worker at a 119.88 Hz target when the count is two or fewer or topology is unavailable. Three or more available cores retain both workers and the 165 Hz target. A test on the i5-11400 counted four logical processors confined to two physical cores as two cores.

With one logical processor on each of two physical cores, the runner selected one worker. It completed all 960 command packets with the usual eight-entry queue and a peak occupancy of one. It held the room change and resumed extra draws seven originals later. The 1440p offscreen compositor drew 113.73 images/s after the first 60 Heliport originals. The earlier two-worker test at the same CPU limit lost extra output before Heliport and drew 58.84 images/s in that window.

With one logical processor on each of three physical cores, the runner selected both workers. Each completed all 960 packets, the queue again peaked at one, and extra draws resumed one original after the room change. The compositor drew 153.50 images/s in the same Heliport window. Both runs used deterministic FIFO and Direct3D 11 feature level 10.0 on the RTX 3060 Ti.

Both runs matched the original-cadence control on all 960 original image hashes and at least 67.04 aligned seconds of DSP audio. The largest guest framebuffer timestamp differences from the control were 6.93 ms on two cores and 4.64 ms on three. The longest intervals between original submissions were 138.93 ms and 134.35 ms, respectively, at the same original frame. These runs verify offscreen delivery through this transition. Physical older hardware and monitor pacing remain open.

Two windowed repeats used the same three-core Direct3D profile on the 165 Hz primary monitor. Over originals 60–467, before the first late elevator camera cut, the compositor submitted 163.82–163.96 images/s with 6.48–6.49 ms at p95. It suppressed extra poses at the room handoff at original 562 and resumed them two originals later. Original submissions across the handoff were 18.27–18.33 ms apart.

After the first 60 Heliport originals, the compositor submitted 153.14–153.31 images/s. The longest gap was 140.73–149.90 ms before original 876, the same later gap identified in the offscreen replay. Both windowed runs finished with zero interpreter fallback, matched all 960 original image hashes and at least 67.97 aligned seconds of DSP audio against the three-core offscreen run, and kept median guest speed at 100%. Neither Desktop Duplication nor swapchain statistics returned display samples. These figures measure compositor submissions. The earlier [monitor-sized Dock and Heliport checks](#monitor-sized-heliport-presentation) measured screen delivery on a different prototype.

#### JIT compilation during the remaining original-frame gap

The private Direct3D runner traced demand compilation during a late elevator replay with automatic selection of one worker on two physical i5-11400 cores. The trial made the x64 register preloader stop its free-register search as soon as it found the two registers it needs. Both replays kept the same preload decisions, deterministic FIFO, and Direct3D 11 feature level 10.0.

The largest source gap occurred before original frame 876 in both runs, after Heliport had loaded. It covered 93.01 ms of guest time. The control took 138.21 ms wall time, with 58.00 ms inside the JIT compiler. The trial took 145.17 ms, with 57.94 ms inside the compiler. Both compiled the same 3,049 blocks in order at matching guest ticks inside the gap. Across the full trace, 17,200 compile calls took 360.21 ms in the control and 369.93 ms in the trial.

Both completed all 960 original frames and matched all 960 image hashes and 68.00 aligned seconds of DSP audio. They each drew 113.72 images/s offscreen after the first 60 Heliport originals. The register search trial provided no measured improvement to the compile burst or the source hitch.

A repeat of the control enabled the producer's graphics spans. The source gap took 140.50 ms. The same compile sequence occupied 58.72 ms, and the recorded framebuffer copy and readback occupied a separate 1.52 ms. The trace leaves 80.25 ms outside those measured spans. The repeat matched all 960 original image hashes and 67.91 aligned seconds of DSP audio against the control. All three replays started from the saved checkpoint. The size of the compile burst during uninterrupted play remains unverified.

#### Original frame delivery from power-on to Heliport

An isolated Windows run started Disc 1 from New Game and replayed the recorded Cargo Dock inputs on Very Easy. It used the original game clock, shared CPU and video threads, and headless Vulkan at 3× internal resolution. The game went through Continue, took the elevator, and accepted movement in Heliport after the opening Codec conversation without loading a save state.

The presenter recorded 27,621 new framebuffers. The final Heliport window contained 494 new framebuffers over 8.22 seconds and averaged 59.94 new frames/s at the original game speed. The run shut down normally with native dispatch and zero interpreter fallback steps. The cache trace showed five cache clears before the first framebuffer. Its writer replaced the separate compile trace at shutdown.

A repeat with separate trace files logged 24,201 compile calls and the same five startup cache clears. Before the scheduled elevator attempt, it compiled 2,211 distinct addresses also present in the 3,049-address post-restore burst. The second replay was detected by a guard in the Dock and ended at the Continue screen without reaching Heliport. The comparison shows that many of the addresses from the restored run can already have compiled earlier in a fresh game. It leaves the size of the post-arrival burst in uninterrupted play unresolved.

#### Scheduling replay input on the guest clock

The private Windows runner can queue a recorded route before boot and release its commands when the emulated video clock reaches each target. The commands keep their original controller holds. The route reused the successful power-on run's screenshots and framebuffer timestamps to estimate the targets.

All 437 recorded commands ran and the process shut down normally with native dispatch and zero interpreter fallback steps. Of 399 commands with enforced timestamps, 390 started within one NTSC video field of their targets. The 95th-percentile delay was 16.13 ms. The title, opening Codec and early Dock checkpoints matched the successful run visually. Snake missed the elevator entrance and the replay ended at Continue. The timing check establishes when commands were issued. It leaves the recorded movement path unverified.

The newer timing reconstruction uses the moment each command moved to the processed directory and the original framebuffer sequence to estimate when a hold actually began. Among 319 recorded holds, this moved the median target 25.75 ms later and moved 37 targets by more than 50 ms. The runner can also require a room ID read from guest memory so that a scheduled screenshot alone cannot satisfy arrival.

A power-on smoke run with the reconstructed targets completed all 121 recorded commands through the first playable Dock checkpoint and verified the Dock room ID. All 113 commands with enforced targets, including the final stop, began within one video field. The run shut down normally with native dispatch and zero interpreter fallback steps.

A separate Direct3D 11 checkpoint replay verified both the Dock and Heliport room IDs with the same observer. On two physical cores, it completed all 960 original frames, matched their image hashes and 67.59 aligned seconds of DSP audio against the reference, and drew 113.38 offscreen images/s after the first 60 Heliport originals. This verifies the room check through the transition on the checkpoint route.

The full power-on replay using the reconstructed targets completed all 437 inputs without loading a save state. The observer verified Heliport and the final capture showed Snake moving there after the Codec. Of 399 commands with enforced targets, 398 began within one video field, with a 14.43 ms 95th-percentile delay. The final 3.94-second gameplay sample averaged 59.94 new framebuffers/s at original speed in headless 3× Vulkan with shared CPU and video threads. Shutdown recorded native dispatch and zero interpreter fallback steps.

Of the 3,049 addresses in the checkpointed Heliport compile burst, 2,215 compiled before the elevator and another 793 compiled during the elevator and arrival sequence before the Heliport room ID appeared. Only one of those addresses compiled after the room change through the end of the fresh replay. The fresh run logged only the five startup cache clears. This run did not reproduce the post-arrival compile burst. The checkpoint comparison used Direct3D 11 at 1× with separate CPU and video threads on two physical cores, so the pair does not isolate the effect of the restore from the runtime settings.

#### Comparing Direct3D FIFO modes on a fresh boot

Two power-on checks used the same guest-clock Dock inputs, 1× Direct3D 11 at feature level 10.0 on the RTX 3060 Ti, and separate CPU and video threads. With deterministic FIFO (`fake-completion`), the runtime reached the Dock, then stopped producing presents after count 2,654. The guest clock advanced another 41 seconds before the test ended. A frame-timed input was still waiting for a new render. The ordinary FIFO replay (`none`) passed that point, completed the full 121-command Dock sequence, and shut down normally with native dispatch and zero interpreter fallback. Its 95th-percentile start delay for scheduled input was 14.20 ms.

#### Starting the high-refresh recorder in a fresh Dock run

The longer ordinary FIFO attempt completed all scheduled inputs but stayed in the Dock. A comparison with the successful Vulkan replay found 437 of 438 command starts within 1 ms across the two runs. One earlier control hold began 216.88 ms sooner on Direct3D. In that attempt the recorder started about a minute after its target because the automation loop was still processing the preloaded command list. The private replay harness now sends short batches ahead of their guest-clock targets. Two Dock checks armed the recorder within 13–47 ms of its target while the game was still running.

The camera sampler also used guest ticks specific to the earlier elevator checkpoint. For power-on testing it now starts shortly before the requested capture tick. In the ordinary FIFO Dock replay with the sampler active, the 1440p offscreen compositor drew 1,620 changed poses, held seven camera-cut intervals, withheld poses across Dock entry, and resumed them on the following original. Both workers completed all 960 command packets. The compositor drew 148.52 images/s after the first 60 Dock originals with 6.36 ms at p95. The reference without camera samples kept original cadence and drew 55.49 images/s over the same range. Both preserved all 960 original submissions and reproduced a 1.24-second gap associated with about 1.13 seconds of guest time.

The source trace at the long Dock gap showed 1.129–1.131 seconds of guest time and 1.235–1.237 seconds between original publications. Both runs compiled the same 5,425 blocks in order during the gap. JIT compilation occupied 110.18–110.65 ms of that interval. None of those blocks had compiled earlier in the fresh session, and 2,014 also appeared in the 3,049-block burst after the restored Heliport checkpoint. The game kept advancing while the compositor had no newer source image to show.

The two runs matched 892 of 960 original image hashes by sequence and 81.31 contiguous seconds of DSP audio. Median guest speed was 100% in both runs, with the 5th percentile falling from 97.47% to 93.65% with extra rendering. Both shut down with native dispatch and zero interpreter fallback. These checks used 1× Direct3D 11 at feature level 10.0 on the local RTX 3060 Ti and two pose workers. Matching the full route and measuring monitor delivery remain open.

In a full-length Direct3D repeat, the earlier controller hold began on the same guest tick as the verified Vulkan replay. The recorder and camera sampler started on schedule more than seven minutes after power-on. Both workers finished all 960 packets, and the compositor kept all 960 originals and drew 1,623 changed poses. After the first 60 originals it averaged 158.58 draws/s offscreen with 6.34 ms spacing at p95 and 100.01% guest speed. The longest gap between original publications took 472.64 ms and covered 479.03 ms of guest time, with no JIT calls during that interval. The native runner completed all 437 scheduled commands and shut down without interpreter fallback. The guest room observer confirmed that Snake stayed in the Dock, so this run did not measure a Heliport handoff.

The power-on Dock check also passed with a 3× Vulkan producer on a shared CPU and video thread, using the same Direct3D 11 feature-level 10.0 pose workers and 1440p offscreen compositor. It kept all 960 originals and drew 1,621 changed poses. The guard held Dock entry and seven camera cuts, with the first extra draw after the room change on the following original. It drew 148.06 images/s with 6.37 ms spacing at p95 and measured 98.37% elapsed guest speed after the first 60 Dock originals. The long source gap recurred at 1,241.15 ms, spanning 1,131.50 ms of guest time with 123.60 ms inside 5,425 JIT calls. The runner completed all 121 scheduled commands and shut down with native dispatch and zero interpreter fallback.

A full-length Vulkan repeat with the recorder attached also stayed in the Dock, although the earlier original-cadence Vulkan replay reached Heliport. During the later capture it kept 960 originals and drew 1,729 changed poses. It averaged 157.14 draws/s offscreen after the first 60 originals, with 6.35 ms spacing at p95 and 96.27% elapsed guest speed. The runner processed all 437 scheduled commands and shut down with zero interpreter fallback. The room check still failed. Reviewing the producer revealed that it was already forcing XFB readbacks from power-on, ahead of the requested capture window.

The private producer now has a test mode that defers the forced XFB readbacks until recorder arming. On the short 3× Vulkan Dock route, it skipped 3,027 readbacks before capture, started capture on the same guest tick as the reference, and completed both pose streams and all 960 original submissions. After the first 60 Dock originals it drew 146.97 images/s with 6.33 ms spacing at p95. The earlier Vulkan run drew 148.06 images/s over the same range. All scheduled command starts agreed within 1 ms, while 801 original image hashes and 834 original guest timestamps matched by sequence. This verifies that the recorder can start on demand. The full Heliport route with deferred readbacks and the remaining differences in original frames still need validation.

The longer deferred-readback Vulkan replay matched the original-cadence pictures at Dock entry and the elevator timer. Its central-passage checkpoint diverged, and the guest room observer recorded a return to the title screen. The trial ended after 239 scheduled commands with native dispatch and zero interpreter fallback. Frame-counted controller holds can vary with rendering, so this route remains unsuitable for comparing Heliport behavior until the input replay can reproduce the same gameplay path.

#### Comparing high refresh with recorded controller polls

Two fresh 3× Vulkan runs replayed the same private input movie with 10,745 recorded controller polls. Both deferred pre-capture readbacks, which skipped 3,462 requests per run. Both used the Direct3D 11 feature-level 10.0 pose workers and 1440p offscreen compositor. The control kept original cadence by withholding optional poses. The candidate submitted 1,606 additional poses and held them across Dock entry and the guarded intervals.

All 960 original image hashes and guest timestamps matched. A 6 MiB memory sample taken at the same guest tick and the final Dock screenshot also matched byte for byte. Over the window starting 60 originals after Dock entry, the draw rate rose from 54.27 to 144.78 images/s and the 95th-percentile spacing fell from 18.51 to 6.34 ms. Both retained a gap of about 1.2 seconds and shut down with native dispatch and zero interpreter fallback. This establishes frame and sampled state parity for the recorded Dock sequence. Heliport playback, audio parity and physical monitor delivery remain open.

The updated private runner also recorded a fresh title-screen sequence with 4,256 controller polls across 2,130 video fields. A second process replayed the resulting file and reproduced the title screenshot byte for byte. Both processes shut down normally with native dispatch and zero interpreter fallback.

#### Replaying recorded polls across the Heliport handoff

The full power-on movie recording processed 437 scheduled commands and saved 61,920 controller polls. The room observer showed only the Dock, so the recording cannot serve as the Heliport reference. A separate test used the verified elevator checkpoint. The passive recorder sampled the actual controller polls without enabling the runtime's movie mode.

The original-cadence replay recorded 8,143 polls. The high-refresh replay consumed 8,133 before shutdown, with zero guest-tick difference or controller-port mismatches in the consumed polls. Both observed Heliport at the same guest tick. All 960 original image hashes matched, along with 949 original framebuffer timestamps and 68.00 aligned seconds of DSP audio. The high-refresh run withheld poses across the room change and resumed them on the next original.

On three physical i5-11400 cores with Direct3D 11 feature level 10.0, the 1440p offscreen compositor drew 153.49 images/s after the first 60 Heliport originals. The original-cadence control drew 58.84 images/s. Across the full capture, original submission spacing at p95 was 20.93 ms with the extra draws and 18.52 ms in the control. The largest original submission gap with extra draws was 133.24 ms. Both exited with native dispatch and zero interpreter fallback.

The late elevator window before the Heliport room change covered originals 60–561 after excluding capture startup. Across the recorded-input pair and the subsequent worker comparisons, the five three-core runs with extra poses drew 151.82–154.14 images/s, with a 7.71–10.37 ms 95th-percentile draw interval. The two single-worker runs on two cores each drew 111.59 images/s, with an 11.97–12.48 ms 95th-percentile interval. The original-cadence control drew 59.05 images/s with an 18.55 ms 95th-percentile interval. Every replay still had three draw gaps over 50 ms late in the elevator sequence. The largest was 67.17–109.48 ms in the three-core high-refresh runs and 97.51 ms in the original-cadence control. These logs cover offscreen submissions leading up to the room change, including camera cuts.

A seven-second synthetic DXGI probe confirmed 2560 × 1440 at 165 Hz and an unobscured test window that left focus unchanged. Desktop Duplication and swapchain statistics provided no display samples, including with a temporary display power request. This leaves screen delivery of the verified handoff unmeasured.

On a later check, the interactive Windows session exposed an unobscured corner on the same 165 Hz primary monitor. A six-second flip-sequential probe submitted 782 frames without taking focus or reporting occlusion. Desktop Duplication, DXGI frame statistics and DXGI media statistics returned zero displayed frame IDs. Flushing DWM at the end yielded no display IDs. The measured count covers application submissions. [DXGI frame statistics](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/nf-dxgi-idxgiswapchain-getframestatistics)

#### Skipping transfers for poses the compositor already retired

The private Direct3D 11 pose worker can now check the compositor's shared retirement cursor before copying a pose texture. It still decodes the entire packet and applies its graphics state. If the compositor has already moved past that slot, the worker skips the transfer and publication for that pose.

Two opposite-order pairs used the same recorded elevator input, a 1440p offscreen compositor, and two pose workers sharing three physical i5-11400 cores. The trials skipped 58 and 61 retired transfers and kept all 960 original submissions. Both pairs matched all 960 original image hashes and at least 68.00 aligned seconds of DSP audio. After the first 60 Heliport originals, the control and trial drew 152.79 and 152.98 images/s in the first pair, and 153.31 and 154.71 images/s in reverse order. Sampled combined pose-worker CPU time moved from 188 to 149 ms per wall second in the first pair and from 154 to 174 ms in the reverse pair. The runs verify fewer redundant copies. They leave a repeatable CPU saving unproven and retain a 133–140 ms maximum original-frame gap.

A two-core pair used the automatic single-worker policy at a 119.88 Hz target. The trial skipped 22 retired transfers and submitted all 960 originals and the same 886 additional draws as the control. Both reached Heliport, matched all 960 original image hashes and 68.13 aligned seconds of DSP audio, and shut down with zero interpreter fallback. In the post-arrival window, the control drew 113.55 images/s and the trial drew 113.72. The 95th-percentile draw interval was 11.07 and 11.05 ms, respectively. Sampled pose-worker CPU time rose from 73 to 85 ms per wall second. The optimization remains available in the private test runner, with no consistent CPU saving across these comparisons.

#### Matched Heliport gameplay before and after a restore

A private 3× Vulkan test loaded a copied in-game Heliport save with CPU and video work on a shared thread. It paused and wrote a checkpoint, ran a field-timed movement sequence, then restored that checkpoint and repeated the sequence twice in the same process. All three runs started input at the same guest tick, produced the same 647 framebuffer timestamps, and matched the sampled starting and ending player position and health. The memory-card copy remained byte-identical.

The warm run made 804 JIT compile calls in 25.20 ms. The restored runs each made 6,508 calls, taking 138.79–140.41 ms, and shared 6,481 compile addresses. The largest gap between new framebuffers rose from 18.05 ms to 58.36–59.42 ms. About 45 ms of each restored gap was inside the JIT compiler. The 95th-percentile interval remained near 16.9 ms. The trace recorded a code-cache clear at each restore and none between saving the checkpoint and beginning the warm run. Both restored runs compiled 297 addresses from the earlier 3,049-address Dock-to-Heliport burst.

A Direct3D 11 trial exposed a stale guest clock after loading while paused. Automation retained the end tick from the previous run until the first new video field, so scheduled inputs appeared due as soon as the game resumed. The source fix samples the clock on the CPU thread when a load succeeds and publishes it before acknowledging the command. The clock state is shared with the callback so shutdown can cancel the waiter safely.

The corrected trial used 1× Direct3D 11 at feature level 10.0, separate CPU and video threads, and deterministic FIFO. Both restores reported the checkpoint tick while still paused. The warm run and both restored runs started the inputs on the same guest tick and matched all 647 framebuffer timestamps, sampled positions and health. The warm run compiled 773 blocks in 23.89 ms, compared with 6,484 blocks in 137.45–137.79 ms per restore. On the restored runs, approximately 102 ms of that work happened before the first new framebuffer. From the resume command to that framebuffer, the warm run took 65.96 ms and the restored runs took 155.18–178.37 ms. Once the first framebuffer arrived, their largest frame intervals were 18.05 ms and 19.32–19.40 ms, respectively.

The production runtime source translation unit compiled from the pinned patch stack. The Vulkan and corrected Direct3D comparisons isolate the cost of a restore within their respective settings. The measured restarts still clear the compiler cache, and the Direct3D feature-level test used the local RTX 3060 Ti.

#### Rendering extra frames during the Ocelot fight

The private runner admits extra draws in the Ocelot encounter only while the gameplay camera is active, the player is alive and two recent original copies supplied fresh poses. The initial room-only check allowed 11–22 extra draws after the player's health reached zero because the room ID persisted during defeat. The new check evaluates the camera and player again immediately before the additional draw.

Two opposite-order pairs per backend compared the 60 and 120 FPS render targets at 4× offscreen on two i5-11400 cores. Direct3D negotiated feature level 10.0 on the local driver. In the 3.62 guest seconds before defeat, every run emitted 216 original copies. The 120 FPS runs added 60–62 changed poses, for 76.24–76.79 framebuffer copies per guest second versus 59.66 at the 60 FPS target. Sustained game speed there was 99.82–99.93% in the 120 FPS runs. All four pairs matched 344 shared player samples, reached defeat on the same guest tick and matched at least 2.28 aligned seconds of DSP audio. The final gate admitted zero extra draws after defeat or before the required pose copies. All runs exited normally without interpreter fallback.

A separate 600-field replay sampled the Ocelot introduction. The runner stayed at original cadence throughout that interval and shut down normally. Another replay used the archived late-fight controls and entered the ensuing cutscene. It drew 191 extras during combat and zero after the scene closed its pose history. Both replays recorded native dispatch and zero interpreter fallback steps.

A separate Direct3D pixel audit compared the same three original framebuffer sequences at the two targets. Each pair had the same guest timestamp and matching image digests. These checks cover the private USA Rev 0 checkpoints and local graphics driver. Visible high-refresh delivery in this encounter remains open.

#### Independent rendering in the Ocelot fight

The independent Direct3D prototype now records Ocelot combat eligibility alongside each original framebuffer. The extra slot requires the same room, gameplay camera and a live player in both adjacent originals. The pose workers keep decoding the graphics commands through defeat and omit the output images while the gate is closed. The compositor checks the same eligibility before using a pose.

The original-cadence run recorded 4,215 controller polls through the fight and defeat. Each high-refresh replay consumed all 4,215 at the same guest ticks with zero port mismatches. All three matched 960 original image hashes, 368 player samples and the exact guest tick of defeat. The high-refresh runs matched 958–959 original framebuffer timestamps and 35.39–35.49 aligned seconds of DSP audio against the control. All three measured 100% median guest speed and shut down with native dispatch and zero interpreter fallback.

On the local i5-11400 and RTX 3060 Ti at Direct3D 11 feature level 10.0, the 1440p offscreen compositor drew 163.28 images/s with two pose workers limited to three physical cores and 119.86 images/s with one worker limited to two cores. The original-cadence control drew 61.36 images/s across the same original-frame window, starting 30 originals into combat and ending before defeat. The 95th-percentile submission intervals were 6.32 and 9.73 ms, compared with 19.35 ms in the control. The high-refresh replays added 385 and 225 scene renders. Neither submitted extras across the defeat boundary or in the following 720 original frames. The test covers the recorded combat and defeat sequence offscreen.

#### Ocelot victory and the post-fight cutscene

The archived victory input reached the post-fight cutscene in matched original-cadence and high-refresh runs on Direct3D 11 and Vulkan at 1× internal resolution. The Vulkan pair used Direct3D 11 feature-level 10.0 pose workers and the same 1440p offscreen compositor as the Direct3D pair. Each pair reached the cutscene at the same guest tick and matched all 960 original image hashes and 498 sampled player states. The high-refresh runs replayed every recorded controller poll with zero guest-tick difference or port mismatches. The aligned DSP overlaps matched for at least 35.84 seconds. Original framebuffer timestamps matched at 908 positions on Direct3D 11 and 903 on Vulkan. The remaining timestamps differed by at most 1.46 ms, mostly inside the cutscene.

Both high-refresh runs added 820 independently rendered images before the cut and withheld extras at the boundary and throughout the remaining 471 original frames. On three physical i5-11400 cores, the compositor drew 163.41–163.68 images/s during combat after excluding startup, compared with 60.46–60.50 at original cadence. The 95th-percentile combat draw interval fell from 18.45–18.52 ms to 6.33–6.50 ms. During the cutscene both variants drew about 54 images/s with a 95th-percentile interval near 36 ms. The longest cutscene draw interval reached 103–109 ms in both modes. All four runs held 100% median game speed and shut down with native dispatch and zero interpreter fallback. These checks cover offscreen delivery and leave physical display pacing open.

#### Higher internal resolution during independent rendering

The private recorder and pose workers now use the same configured internal resolution for original and extra frames. The recorder copies the scaled XFB into a bounded shared buffer with 24 slots per lane. The compositor receives the extra draws through GPU textures at the corresponding extent. The first scaled replay stalled after filling the shared buffer because the producer linked its slot lookup to the earlier fixed-size implementation. Moving the scaled buffer types into their own namespace isolated the two layouts.

At 2× with a Vulkan game renderer, the Ocelot victory pair carried all originals and extra draws at 1024 × 896 into the 1440p offscreen compositor. The high-refresh replay added 818 GPU renders and matched 960 original image hashes, 498 player-state samples, the cutscene tick and 35.937 aligned seconds of DSP audio. It replayed all 4,275 controller polls at their recorded guest ticks without port mismatches. Combat averaged 163.72 draws/s with extra renders and 60.55 at original cadence. The 95th-percentile draw interval fell from 18.57 to 6.83 ms. Both runs kept the cutscene at original cadence.

The Direct3D 11 feature-level 10.0 pair at 3× carried 1536 × 1344 images. The audited high-refresh run added 812 GPU renders and drew 162.36 images/s during combat. Five sampled pose textures matched the compositor pixel checks with zero differences. It matched the original-cadence run's 960 original image hashes, 498 player-state samples, cutscene tick and 35.809 aligned seconds of audio. The two pairs each matched 903 original framebuffer timestamps and withheld extra renders at and after the victory cut.

All four scaled replays held 100% median game speed and exited with native dispatch and zero interpreter fallback on the local i5-11400 and RTX 3060 Ti. The shared CPU mapping has 371 MiB of capacity at 2× and 835 MiB at 3×. The original frames still cross that mapping after a GPU readback. These checks cover offscreen delivery over the recorded fight and cutscene.

With the scale setting omitted, the updated Vulkan path returned to 1× and drew 163.42 images/s during the same combat window. It matched all 960 original image hashes and 35.841 aligned seconds of DSP audio against the earlier 1× control, reached the victory cut on the same guest tick and withheld extra renders from that frame onward.

#### Sharing original high-resolution frames on Direct3D 11

The private recorder retains the selected original XFB until it publishes the frame number. It can then copy that texture into a separate six-slot GPU pool on the same adapter. The recorder uses the full-resolution CPU path when the pool cannot accept the copy. The compositor waits for the selected original to become ready and retires its texture after submission.

A matched Ocelot victory pair ran at 3× on three physical i5-11400 cores with the local RTX 3060 Ti and Direct3D 11 feature level 10.0. The trial delivered 959 of 960 originals through shared GPU textures. The one deliberately forced CPU fallback matched the control's frame hash. All 17 sampled original pixel digests matched the CPU control, and those same 17 shared textures passed the compositor pixel checks. The runs matched the victory tick, 498 player-state samples and 35.905 aligned seconds of DSP audio. They matched 907 original framebuffer timestamps, with the remaining timestamps differing by at most 4.261 ms. Both kept all 960 originals and held 100% median game speed.

Measured wall time inside the original-frame transfer calls fell from 437.05 to 249.00 ms in the audited pair. Offscreen combat output was 161.70 versus 161.83 draws/s. The 95th-percentile interval fell from 7.51 to 6.28 ms. The CPU buffer retains capacity for full-resolution fallback images.

With original-frame sharing requested on Vulkan at 2×, the runner used the CPU path for all 960 originals. It matched all original image hashes, 498 player-state samples, the cutscene tick and 35.873 aligned seconds of DSP audio against the earlier Vulkan control. The Direct3D pose workers continued rendering extra images during combat. The tests cover the local adapter and offscreen compositor.

#### Committing framebuffer memory on demand

The private compositor creates a paging-file-backed shared mapping with reserved payload space. It commits and publishes the frame headers before the writers attach. A writer commits the pages needed by a CPU image before copying and publishing it. The same bounded slots remain available for full-resolution fallback. Payload pages stay committed while the mapping exists. [Windows file mapping attributes](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createfilemappinga)

In a matched 3× Direct3D 11 victory replay, the 835.32 MiB mapping committed 0.29 MiB at startup and 8.16 MiB by the end, compared with 835.32 MiB throughout the control. Both transported 959 originals on the GPU and forced the same original through a full-resolution CPU copy. They matched that copy's hash, all 17 sampled original pixel digests, 498 player-state samples and 35.777 aligned seconds of DSP audio. Both entered the cutscene on the same guest tick. The 95th-percentile combat submission interval was about 6.3 ms in both runs. Aggregate time in source transfer calls was 251.11 ms in the control and 257.50 ms with on-demand commitment.

The 2× Vulkan fallback committed 84.29 MiB of its 371.26 MiB mapping after carrying all 960 originals through the CPU path. It matched all original image hashes, 498 player-state samples, the victory tick and 35.873 aligned seconds of DSP audio against the previous full-commit run. The figures measure shared mapping commitment on the local Windows system.

#### Sharing Vulkan originals with the Direct3D compositor

The private Vulkan producer can now import the original-frame pool's Direct3D 11 textures from the same adapter. It submits the copy with keyed-mutex synchronization when the required Windows extensions are available. The scaled CPU transfer remains available for frames the GPU path cannot accept. [Vulkan Win32 keyed mutex](https://docs.vulkan.org/refpages/latest/refpages/source/VK_KHR_win32_keyed_mutex.html)

In a matched 2× Ocelot victory pair, the Vulkan producer shared 958 of 960 originals directly. Both CPU fallback frames, including one forced fallback, matched their original image hashes in the control. The pair also matched 17 sampled GPU image digests, 498 player-state samples, the cutscene tick and 35.873 aligned seconds of DSP audio. The control and trial matched 902 original framebuffer timestamps. The remaining timestamps differed by at most 2.852 ms. Both preserved all original submissions and exited with native dispatch and zero interpreter fallback.

Wall time inside original transfer calls fell from 330.42 to 107.91 ms. Committed shared framebuffer memory fell from 84.29 to 7.29 MiB. Combat averaged 163.41 and 163.15 offscreen draws/s respectively, with 95th-percentile draw intervals of 6.75 and 6.58 ms. Both held 100% median game speed. The comparison used the local RTX 3060 Ti and three physical i5-11400 cores.

#### OpenGL fallback during independent rendering

The private Windows runner uses the standard hidden OpenGL context to render the game at 2×. The original 1024 × 896 images go through the shared CPU buffer, with 84.29 MiB committed out of 371.26 MiB reserved. The extra images come from the Direct3D 11 feature-level 10.0 pose workers and go directly to the 1440p offscreen compositor as GPU textures.

The high-refresh replay consumed all 4,269 recorded controller polls with no guest-tick difference or port mismatches. It added 815 scene renders during Ocelot combat, matched the original-cadence control's 960 frame hashes and 498 player-state samples, and reached the victory cutscene on the same guest tick. Both held 100% median game speed and exited with native dispatch and zero interpreter fallback. The full aligned overlap of 35.841 seconds of DSP audio matched byte for byte. The guard withheld extra draws at the cut and throughout the rest of the capture.

On the local RTX 3060 Ti and three physical i5-11400 cores, combat averaged 163.09 draws/s with the extra renders and 60.55 at original cadence. The 95th-percentile draw interval dropped from 20.94 to 8.10 ms. The longest combat interval was about 50 ms in each run. These runs measure offscreen drawing. Physical display pacing and the fullscreen behavior reported on other Windows systems still need verification.

#### Short gaps between original combat frames

Original frames 355 and 356 in the recorded Ocelot fight were about 53–54 ms apart in guest time on OpenGL, Direct3D 11 and Vulkan. The next original repeated the same image. In a traced OpenGL replay, the producer took 47.65 ms to publish the next original. The trace attributed 4.99 ms to 183 demand JIT compilations and about 2.36 ms to framebuffer copy, resolve and enqueue work. The compositor reached the 50 ms guest-gap guard and withheld both intermediate draws there.

The private trial permits gaps up to 60 ms when the Ocelot combat and camera guards are active. The worker and compositor use the same limit. The room, combat state, camera cut and compositor aspect checks still govern eligibility. In the matched 2× OpenGL pair on three physical i5-11400 cores, both extra scene renders fit into the 48.76 ms interval between the original submissions. The longest draw gap in that interval fell from 48.61 to 18.81 ms, and the longest combat gap overall fell from 48.61 to 19.95 ms. The 95th-percentile interval stayed near 8.3 ms.

A separate pixel audit used GPU readback. With the ordinary timing reserve the first extra render missed its deadline. Adding one 165 Hz refresh interval of reserve for the audit let both renders pass the scaled compositor pixel checks. Their texture digests differed from each other. The pacing comparison used the ordinary reserve with pixel readback disabled.

Both runs replayed all 4,269 controller polls at their recorded guest ticks, matched all 960 original frame hashes, 498 sampled player states and 35.969 aligned seconds of DSP audio, and reached the victory cutscene on the same guest tick. Both withheld extra draws at the two observed camera cuts and from the first victory-cutscene original onward. The scene and cutscene stayed at 100% median guest speed with native dispatch and zero interpreter fallback. The results cover offscreen submission on the local tested hardware.

#### Combat pacing on two available cores

With one logical processor available on each of two physical i5-11400 cores, the private runner selected one Direct3D 11 feature-level 10.0 pose worker and a 119.88 Hz target. A matched 2× OpenGL pair averaged 120.20 and 120.41 offscreen draws/s during combat. With the short-gap guard, the worker submitted one extra render 24.84 ms after the previous original. The longest combat draw gap fell from 50.46 to 25.63 ms, and the 95th-percentile interval fell from 9.53 to 9.13 ms.

A separate repeat forced two workers and a 165 Hz target on the same two cores. Combat output rose to 159.63 draws/s, with a 95th-percentile interval of 10.99 ms and a longest combat gap of 30.13 ms. The compositor counted 50 late inputs across that capture, compared with 12 in the guarded single-worker replay. Sampled thread CPU consumption during combat rose from 1.36 to 1.62 CPU seconds per wall second. Median game speed was approximately 100% throughout the comparison, with a lowest sample of 89.0% in the forced run and 99.22% in the guarded single-worker run. The two-core policy continues to select one worker automatically.

All three replays submitted all 960 originals, matched their image hashes and 498 player-state samples, and entered the victory cut on the same guest tick. Both comparisons had 35.969 consecutive seconds of identical aligned DSP audio. The high-refresh paths preserved the camera cuts and withheld extra draws from the victory cut onward. These checks use CPU affinity and an offscreen compositor on the local i5-11400 and RTX 3060 Ti. Pacing on a physical older system and monitor delivery still need verification.

#### Disc 2 pursuit and the cutscene handoff

The private independent renderer now accepts a gameplay room for this replay. At 2× with an OpenGL game renderer and Direct3D 11 feature-level 10.0 pose workers, it treats the live pursuit room and its cutscene as separate states. Extra renders require two adjacent originals in the same eligible room, a live player and gameplay camera scale. The gameplay-to-cutscene transition closed the gate at original 181.

On three physical i5-11400 cores, a two-worker replay averaged 160.20 offscreen draws/s before the cut. Both workers fell behind while decoding commands during the cutscene, after extra draws had already stopped. The eight-frame producer queue filled at original 869. The game shut down with native dispatch and zero interpreter fallback, but the independent capture failed.

A matched single-worker pair completed all 960 originals. It matched all 960 original image hashes, 195 player-state samples, the cutscene tick and 33.443 aligned seconds of DSP audio. The replay consumed the recorded controller polls through the last captured original at their recorded guest ticks with zero port mismatches. It added 164 GPU scene renders during gameplay and withheld them throughout the captured part of the cutscene. The offscreen gameplay rate averaged 116.67 draws/s against 59.92 at original cadence, with a longest draw interval of 108.21 ms. The high-refresh run's lowest game-speed sample was 46.94% in the longer timed window, compared with 98.06% in its control. The benchmark ended before the remaining recorded polls could be replayed. The Disc 2 result establishes the cut guard and exposes work still needed on sustained frame delivery.

A further single-worker replay let the game, worker and compositor use the inherited eight-logical-processor CPU mask. It reached 119.44 offscreen draws/s during gameplay, with a 9.05 ms 95th-percentile interval and a 16.85 ms maximum in that gameplay window. The lowest game-speed sample was 98.05%, and no sample fell below 95%. It added 173 gameplay renders and matched the 960 original hashes, 195 player samples, the cutscene tick and 36.160 aligned seconds of DSP audio against the control. This repeat used more CPU headroom. Lower-core stability and physical monitor delivery remain open.

#### Resuming high refresh after the Disc 2 pursuit cutscene

The pair replayed from the same Disc 2 checkpoint and began recording during the final part of the cutscene. It used a 2× OpenGL game renderer, one Direct3D 11 feature-level 10.0 pose worker, and the inherited eight-logical-processor CPU set. The game returned to the pursuit room at original 77. The extra-render guard stayed closed for about 3.17 more guest seconds until the player was ready at original 264. The first extra image was submitted between originals 266 and 267.

The high-refresh replay submitted all 960 originals and 691 extra GPU scene renders. All original image hashes, 246 player-state samples, the return tick, and 54.097 aligned DSP seconds matched the original-cadence control. Recorded controller polls matched through the entire captured window. Both runs used native dispatch with zero interpreter fallback. The gameplay window after the first 30 eligible originals averaged 119.68 draws/s, with a 9.07 ms 95th-percentile interval and a 16.79 ms maximum. The original-cadence control averaged 59.93 draws/s. Both runs held 100% median game speed. The replay verifies offscreen delivery across the return to gameplay.

A separate private comparison skipped the headless Direct3D worker's presentation call for images the guard had already retired. The worker still decoded every packet and performed the framebuffer copies needed by later frames. It reached frame 960 in both runs. Its presenter counted 693 frames in the trial and 960 in the control. During the hold, sampled worker CPU usage fell from 152 to 75 ms per wall second. Both runs matched nine audited extra-frame pixel digests after gameplay resumed, all 960 original hashes, 246 player-state samples, the return tick and 54.257 aligned seconds of audio.

A three-core repeat ran the updated worker in the earlier gameplay-to-cutscene capture. It reached 119.48 offscreen draws/s before the cut with a 16.63 ms longest gameplay draw interval. The lowest game-speed sample was 99.29%, and none fell below 95%. The earlier three-core single-worker run reached a 108.21 ms gameplay interval and a 46.94% lowest speed sample. The updated repeat preserved the 960 original image hashes, 195 sampled player states, cutscene tick and 36.128 aligned seconds of audio against the original-cadence comparison. The three-core return window and performance on physical older hardware still need checks.

#### Continuous high-refresh capture across the Disc 2 pursuit

The private replay expanded its sequence metadata to cover 2,400 original frames in one capture. It kept the command payload to 16 reusable slots and each framebuffer lane to 24 slots. The 2× OpenGL runs committed 84.29 MiB in the shared framebuffer mapping. The producer queue peaked at one pending snapshot in both high-refresh profiles.

The game entered the cutscene at original 181 and changed back to the pursuit room at original 1455. The player became ready at original 1642. Both high-refresh replays kept the same workers through the cutscene and first resumed extra scene renders at original 1645. Both matched all 2,400 original image hashes, both room-change ticks and the controller polls through the end of capture against original cadence. The single-worker DSP comparison matched 54.033 aligned seconds, and the two-worker comparison matched 53.937 seconds.

| Offscreen profile | Gameplay before the cut | Gameplay after the return | Worst draw gap after the return |
| --- | ---: | ---: | ---: |
| Original cadence on three physical cores | 59.93 draws/s | 59.99 draws/s | 21.31 ms |
| One worker on three physical cores | 119.48 draws/s | 119.69 draws/s | 16.76 ms |
| Two workers with the inherited eight-logical-processor set | 163.43 draws/s | 164.84 draws/s | 12.17 ms |

Within the capture, all game-speed samples below 95% fell during the hold. The control and the single-worker trial each had seven such samples, with minimums of 87.76% and 88.32%. The two-worker trial had eight, with a minimum of 81.28%. The local offscreen tests cover the return in the same session. Cutscene load and physical display pacing remain open.

An additional matched three-core pair extended the player-state audit across both gameplay windows. It matched 1,024 player samples, including 827 after the player became ready again. The high-refresh replay consumed all 6,071 recorded controller polls at the same guest ticks, matched all 2,400 original image hashes and 53.777 aligned DSP seconds, and resumed at the same original frame. It averaged 119.70 offscreen draws/s in the post-return gameplay window.

#### Cost of capturing the Disc 2 pursuit

The three-core diagnostic replays used 2× internal resolution and the same recorded Disc 2 inputs. The comparison window began at the pursuit cut and ended when the player became ready again. The same private game runner ran with capture disabled, with framebuffer capture alone, and with framebuffer and graphics-command recording enabled. The two capture-only trials drained and hashed the original frames without running a pose worker or drawing them through the compositor.

| Profile | Producer CPU per wall second | Lowest game-speed sample | Samples below 95% |
| --- | ---: | ---: | ---: |
| OpenGL without capture, two runs | 677–683 ms | 99.88% in both | 0/195 |
| Direct3D 11 without capture | 678 ms | 99.96% | 0/97 |
| OpenGL framebuffer capture alone | 733 ms | 99.88% | 0/98 |
| OpenGL framebuffer and command capture | 875 ms | 82.64% | 8/99 |
| OpenGL capture and one active worker at original output cadence, earlier control | 916 ms | 77.77% | 11/100 |

The cut and loading interval sustained 99.90–100.28% guest speed without capture, 99.90% with framebuffer capture alone and 99.21% when recording the command stream without workers. In that last replay, the timed producer stages accounted for about 50 ms of elapsed time per wall second in enqueue work, 52 ms in resolving snapshots and 17 ms in framebuffer copying. The snapshot queue peaked at one pending item. Graphics-command recording is the largest observed increase in producer CPU among these comparisons and remains a priority even while extra output is held.

The capture-only trials matched all 1,024 player-state samples and consumed all 6,071 controller polls with zero tick difference or mismatches. They matched all 2,399 overlapping original image hashes after aligning the framebuffer-only capture by one frame. Standalone OpenGL and Direct3D 11 also matched all player-state samples and controller values, with a maximum poll difference of 12 guest ticks. The measured runs matched at least 53.713 aligned seconds of DSP audio against the capture-enabled control. These results cover this saved route and local offscreen graphics settings.

#### Reusing the pursuit snapshot pages

The private recorder now has a trial that keeps committed pages when recycling a sparse RAM snapshot. Before enqueueing a new frame, it decommits pages outside the new reference set and copies every page the frame actually reads. It releases idle backing when the commit budget runs low. The same 16 MiB cap applies. A fresh allocation starts with an empty page map, which fixes a fault seen in the first trial when a fresh allocation inherited the previous buffer's page map.

In a matched 2,400-frame pursuit pair with one pose worker on three physical i5-11400 cores, page-commit calls fell from 50,965 to 714. Both runs copied the same 1,312,628,736 snapshot bytes. Snapshot preparation fell from 554 to 240 ms across the capture, while peak committed snapshot backing grew from 1.02 to 2.50 MiB. The game's process used 877 and 864 CPU ms per guest second during the cut and loading interval, respectively. Both producer queues peaked at one pending snapshot.

Both runs submitted all 2,400 original frames, matched their hashes, matched 1,024 player-state samples and 54.161 aligned seconds of DSP audio, and replayed all 6,071 controller polls with zero tick difference or port mismatches. They resumed extra draws at the same frame and averaged 119.7 offscreen draws/s after the return. The lowest measured game speed during the cut improved from 90.91% to 92.34% in this pair. A separate pair enabled command and pixel auditing. All 2,400 command packet payload hashes matched after excluding the host enqueue timestamps. Eleven sampled extra renders matched pixel digests, two before the cut and nine after the return. Recording cost and physical display pacing remain open.

#### Repeated short reads in the pursuit recorder

A private trial reused verification of repeated non-dynamic snapshot reads under 128 bytes that fit in a single page. The snapshot is immutable for a packet. A write of immediate data invalidates previously verified reads on the affected pages. The recorder still compares ranges that cross a page boundary and processes dynamic reads normally.

In a matched 2,400-frame pair with packet and pixel auditing enabled, the trial reused 22.26 million comparisons and reduced exact range comparisons from 44.44 million to 22.18 million. Total snapshot resolution time fell from 2.199 to 2.078 seconds. During the cut and load, game-process CPU time was 858 and 862 ms per guest second, respectively. Each run had four of 98 speed samples below 95%. Both averaged 119.1 offscreen draws/s before the cut and 119.7 after gameplay returned. Keep the previous recorder as the baseline pending a measurable game-speed benefit.

Each replay matched all 2,400 original image hashes and command payload hashes, all 11 sampled extra-render pixel digests, 1,024 player-state samples, 6,071 controller polls and 54.257 aligned seconds of DSP audio. Both resumed extra scene renders on the same frame. Physical display pacing remains open.

#### Texture comparisons during the Disc 2 pursuit

Two opposite-order pairs tested the SSE2 texture snapshot comparison previously measured on the elevator route. Each replay used the same 2,400-frame Disc 2 input, 2× OpenGL, one pose worker, three physical i5-11400 cores and the command and pixel audits. Each timed every 128th eligible equality check. The same 11,835 sampled checks covered 457.08 MB per replay. Their total time fell from 17.88 to 14.58 ms in the first pair and from 17.79 to 14.70 ms in reverse order.

During the cut and loading interval, game-process CPU changed from 871 to 874 ms per guest second in the first pair and from 874 to 869 in reverse order. Speed samples below 95% fell from six to three in the first pair and totaled four in each reverse-order run. All those samples clustered between 15.56 and 16.78 guest seconds after the cut. The producer video thread used 383–452 ms of CPU per wall second in the surrounding 15.5–17 second window, up from 193–220 ms in the 10–12 second window. The comparison saved work in both pairs. Its effect on cutscene pacing varied, and the trial remains private.

Both pairs matched all 2,400 original-frame and command-payload hashes and all 11 audited extra-render digests. All four runs matched 1,024 player-state samples, 6,071 controller polls, and at least 54.129 seconds of DSP audio after alignment. All resumed extra renders on the same frame and averaged about 119.7 offscreen draws/s after the return.

#### Video decoding in the pursuit slowdown window

Two matched pairs replayed the Disc 2 pursuit at 2× on OpenGL with three physical i5-11400 cores. Each pair used one build for both the native reference and the full capture with one pose worker. The first build measured elapsed time and Windows thread cycles for the video FIFO's deterministic decode passes. The second also sampled one in about 32 calls to selected decoder and recorder callbacks. Time windows are aligned by guest ticks.

Between 15.5 and 17.0 guest seconds after the cut, decode occupied 205–218 ms per wall second and used 502–526 million thread cycles per wall second in the native references. Full capture raised those measurements to 405–417 ms and 984–1,003 million thread cycles. The references had zero speed samples below 95% during the cut and load. Full capture reached a 92.55% minimum with the phase probe and 86.22% with callback sampling. The added probes can affect timing, so the phase and callback data locate work in the tested window. Only 11 demand JIT compilations ran there in each case, totaling 0.41–0.48 ms.

The callback pair made the same 516,957 indexed transform loads and 573,607 vertex loads in that window. The sampled indexed transform scope averaged 0.223 μs in the native reference and 0.470 μs with capture. It includes copying the consumed transform bytes into the packet recorder when capture is active. Vertex loading averaged 0.098 and 0.102 μs, respectively. With capture, the scene also made 173,094 texture snapshot calls at 1.136 μs on average and 573,607 vertex dependency captures at 0.099 μs on average. The recorder spent 85.0 ms in the 90 measured frame enqueues. These scopes can overlap. This identifies immediate transform snapshots and texture capture as larger targets than vertex dependency capture in this window.

Each pair matched all 1,024 sampled player states and replayed all 6,071 controller polls with no port mismatches. The native reference polls differed by at most 12 guest ticks from the original recording. The callback capture matched 53.937 aligned seconds of DSP audio against its native reference, and matched all 2,400 original image and packet hashes and 11 audited extra images against the earlier capture. Extra renders resumed on the same original frame.

#### Repeated transform dependencies in the pursuit recorder

The current pursuit replay records its indexed transform dependencies against the immutable frame snapshot. A prototype for reusing copies of immediately consumed transform bytes recorded zero eligible reads on this route. A second prototype targeted the active path. It keeps the first exact indexed transform dependency within one page and expires that entry whenever an immediate update touches that page. Each packet starts with a new cache generation. A compiled model using the same cache matched replay memory and emitted updates across 2.1 million operations, including overlapping writes, cross-page ranges and counter wrap.

In a matched 2,400-frame pair with one pose worker on three physical i5-11400 cores, the trial skipped 3,513,645 of 6,780,488 eligible indexed reads. Exact comparisons in the snapshot worker fell from 44.44 million to 40.93 million and resolution time fell from 2.335 to 2.295 seconds. Game-process CPU during the cut and loading interval rose from 918 to 931 ms per guest second. Seven of 98 control speed samples and eight of 99 trial samples fell below 95%. Both replays averaged about 119.7 offscreen draws/s after the return. The dependency cache remains private because end-to-end timing did not improve in the pair.

All 2,400 original-image and command-payload hashes matched, along with all 11 audited extra-render digests, 1,024 player-state samples, 6,071 controller polls and 54.033 aligned seconds of DSP audio. Both resumed extra draws on the same original frame.

#### Disc 2 pursuit delivery on the 165 Hz monitor

The Windows scan-line query observed 165.06 cycles/s on the primary 2,560 × 1,440 display and 74.87 cycles/s on the secondary 75 Hz display over two seconds each. A non-activating 240 × 185 test window on the primary display produced readable desktop and DXGI frame IDs. [Windows scan-line query](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/nf-d3dkmthk-d3dkmtgetscanline)

The visible pursuit runs used the same 2× OpenGL producer, two Direct3D 11 feature-level 10.0 pose workers and the local six-core i5-11400. The game ran through the cut in a single session. Desktop Duplication saw every submission ID in order in the original-cadence control and both high-refresh runs, covering 2,400, 3,994 and 3,992 submissions. The window left foreground focus in place at first presentation and recorded zero occluded Presents. In the second high-refresh run, the sampler also hashed the displayed window pixels with the frame ID marker excluded. A separate static test produced 666 different marker IDs but a single picture hash, which verified the exclusion.

| Gameplay window | Original-cadence submissions/s observed | High-refresh submissions/s observed | High-refresh picture changes/s observed |
| --- | ---: | ---: | ---: |
| Before the cut, approximately 2.5 seconds | 59.94 | 162.21–162.63 | 161.84 |
| After the return, approximately 12.1 seconds | 59.93 | 163.51–163.75 | 163.51 |

The picture-hash run changed pixels on all 1,977 consecutive submissions in the sampled window after the return, including all 530 adjacent pairs of extra renders. Its 95th-percentile desktop interval was 6.77 ms in both gameplay windows. The longest intervals were 18.27 ms before the cut and 18.05 ms after it. Both high-refresh runs withheld extra renders during the cut and displayed the first extra at original frame 1645. During the cut and load, the largest desktop intervals in those runs were 84.74–87.75 ms. Their lowest game-speed samples were 77.4–80.5%, compared with 80.87% in the capture-enabled control.

All three runs matched 2,400 original frame hashes, 1,024 player-state samples, both room-transition ticks, all 6,071 controller polls and at least 53.777 aligned seconds of DSP audio. The measurements establish near-monitor-rate gameplay output for this window and route. Fullscreen high-refresh pacing, physical older hardware, and cutscene performance remain open.

#### Single-worker pursuit delivery on two available cores

A visible replay pair used the same primary 165 Hz display and small non-activating window. It restricted the i5-11400 to one logical processor on each of two physical cores. The startup policy selected one pose worker. The game, worker and compositor all negotiated Direct3D 11 feature level 10.0 on the RTX 3060 Ti, with the game at 1× internal resolution. The desktop sampler hashed the displayed picture with the diagnostic frame marker excluded in both runs.

| Gameplay window | Original-cadence picture changes/s | Single-worker picture changes/s | 95th-percentile desktop interval, control → single worker |
| --- | ---: | ---: | ---: |
| Before the cut | 60.18 | 117.38 | 26.18 → 17.98 ms |
| After the return | 59.91 | 115.13 | 25.89 → 17.99 ms |

Desktop capture saw 2,399 of 2,400 markers in the control and 3,251 of 3,271 in the single-worker run. All missing IDs fell across desktop samples that coalesced multiple updates. DXGI media statistics accounted for 14 additional IDs in the single-worker run. The longest measured gameplay interval after the return was 25.53 ms with the additional renders and 48.70 ms in the control. The first displayed extra after the cut was at original frame 1645. Game speed after the return stayed above 99.88% in both runs.

Both visible runs had nine of 99 speed samples below 95% during the cut and room startup. The minimums were 81.18% and 82.48%, respectively. A separate native reference with the same core limit, internal resolution, feature level and replay inputs ran without command or framebuffer capture. Its minimum in the same window was 98.06%, with zero of 98 samples below 95%. It matched all 1,024 player-state samples and 53.841 aligned seconds of DSP audio against the single-worker run. The native reference replayed all 6,071 controller polls within 12 guest ticks of the recording and reported zero port mismatches.

The two visible runs matched all 2,400 original hashes, 1,024 player-state samples, all 6,071 controller polls and 53.713 aligned seconds of DSP audio. The one-worker mode handled gameplay on two available cores. Capture overhead during the cut persists in both display modes. Physical older GPUs and processors remain open.

#### Keeping original pursuit frames flowing before command capture

A private 1× Direct3D 11 feature-level 10.0 prototype published the original XFBs independently of the command recorder. The native game and compositor ran continuously on two available i5-11400 cores. The prototype armed command capture at the room return, took a fresh snapshot of the graphics registers and texture memory, and published a sequence offset so a new worker could join the ongoing original-frame stream. This test used original cadence before the cut. It exercised the transition and late worker startup in the same native session.

In the matched offscreen pair, the continuous control published 2,400 command packets. The delayed recorder published 944, starting at original frame 1456. Both submitted all 2,400 original frames. The minimum game-speed sample through the cut and player startup rose from 91.09% to 99.58%. The control had six of 98 samples below 95% and the delayed run had zero. An earlier delayed run also had zero below 95%, with a 97.22% minimum. The matched replay first added an extra render at original frame 1647, two originals later than the continuous control. Both averaged 119.70 offscreen submissions/s during the gameplay window after return.

All 2,400 original image hashes, 1,024 player-state samples, the room-change ticks, all 6,071 controller polls and 54.257 aligned seconds of DSP audio matched. Original image timestamps agreed at 1,675 frames and the remaining differences were at most 8.20 ms. None of nine shared sampled extra-render hashes matched. A separate capture of the same extra render at frame 1743 found RGB differences in 39,868 of 229,376 pixels. Of those, 1,209 differed by more than eight levels in at least one channel. The late bootstrap stays private while extra-render state is reconciled and the pre-cut high-refresh segment is added to the same session.

#### Two pursuit capture segments in one native session

The private prototype now gives the pre-cut and post-cut command captures their own rings and workers. The original framebuffer stream and compositor stay active throughout. The early stream captured 180 packets starting at original frame 1 and drained before the late worker started. The late stream captured 944 packets starting at original frame 1456. The compositor follows the late worker's exit status, so the early worker's planned shutdown leaves the display lane available. Both workers consumed their final packet.

At 1× Direct3D 11 feature level 10.0 on two available i5-11400 cores, the offscreen run drew 119.09 images/s before the cut and 119.70 after the return. It added 167 early and 753 late renders. The first late render was at original 1645, the same frame as the continuous-capture reference. The cut and room startup had zero of 98 game-speed samples below 95%, with a minimum of 98.01%. The reference had six of 98 below 95%, with a 91.09% minimum. The prototype's longest submission interval in the cut was 100.19 ms.

All 2,400 original image hashes, 1,024 player-state samples, the room-change ticks, the 6,071 input polls and 54.257 aligned seconds of DSP audio matched the reference. The original image timestamps matched on 1,675 frames and differed by up to 10.24 ms. Both audited pre-cut extra images matched the continuous worker. All nine audited post-cut extra images matched the earlier restarted worker and differed from the continuous worker.

A small non-activating window on the primary display submitted 117.17 images/s before the cut and 118.91 after return. Game speed during its cut and startup stayed at or above 96.06%. That run matched the same original frame, player, input and aligned audio evidence. Desktop Duplication and DXGI returned zero displayed frame IDs for the run, so these rates measure compositor submissions.

#### Resetting pose history when pursuit gameplay resumes

The private worker reset its pose history on the first eligible gameplay frame after the hold. Both the continuous and the two-segment replay reset at original frame 1643 and first drew an extra image again at frame 1645. All eleven audited extra images matched across the pair, including all nine after the cut. The late samples also matched the earlier restarted worker. This locates the earlier difference in the pose history carried by the continuous worker across the cut.

The two-segment replay drew 119.46 images/s before the cut and 119.70 after the return offscreen. Its minimum game speed through the cut and room startup was 97.86%, with zero of 98 samples below 95%. The matched continuous reference bottomed out at 90.20%, with six of 98 below 95%. All 2,400 original image hashes, 1,024 sampled player states, room-change ticks, controller polls and 54.257 aligned seconds of DSP audio matched. The original timestamps matched on 1,675 frames and differed by up to 8.04 ms. This pair used the same two-core, 1×, Direct3D 11 feature-level 10.0 profile. Monitor delivery for the segmented mode and broader scene coverage remain open.

#### Two pose workers across the pursuit cut

The private handoff now supports both pose workers in each capture segment. The early pair drained 180 packets per worker before starting the late pair, which drained 944 each. The workers rendered at one-third and two-thirds of the original interval in both the continuous and segmented replays. Both modes used 1× Direct3D 11 feature level 10.0 and all six available i5-11400 cores. The worker histories reset at original frame 1643, and both modes first added a render after the cut at frame 1645.

The segmented run averaged 163.40 offscreen draws/s before the cut and 164.75 after it. Its 95th-percentile intervals were 6.36 and 6.32 ms. The continuous control averaged 163.42 and 164.75 draws/s. During the cut and player startup, the segmented run held at least 99.51% game speed with zero of 98 samples below 95%. The continuous run bottomed out at 88.43%, with six of 99 samples below 95%. Game-process CPU use in that window fell from 863.39 to 748.66 ms per guest second. The longest offscreen gap during the cut remained 90.87 ms in the segmented run, compared with 84.93 ms in the control.

Both matched every original image hash, all 1,024 sampled player states, the room ticks, all 6,071 input polls and 54.257 aligned seconds of DSP audio. All 15 shared audited extra-render hashes matched, including 14 after the cut. In each run, the one-third and two-thirds renders produced different pixel hashes for all seven originals where both poses were audited. The original image timestamps agreed on 1,676 frames and were within 10.28 ms elsewhere. These results measure the offscreen pipeline. Display timing for the segmented mode and a handoff driven by game state remain open.

#### Room-driven pursuit capture handoff

The private prototype now ends and restarts command capture from the pursuit room and cutscene identifiers. It keeps the original frame stream running through both events and waits for the player and camera to be ready before drawing extra frames again. The repeated replay started capture 83 originals later. Cut and room return moved from frames 181 and 1455 to frames 98 and 1372, at the same guest ticks in both runs. The two workers in each replay drained both command streams, and the late stream started two originals after the room return. Worker histories reset on the same gameplay frame when aligned by guest time. The first extra submission in the shifted run arrived two originals later than in the nominal run.

Both runs used 1× Direct3D 11 feature level 10.0 and six physical i5-11400 cores. Gameplay averaged 163.01–164.12 offscreen draws/s before the cut and 164.56–164.75 after the return. The 95th-percentile gameplay intervals were 6.30–6.33 ms. During the cut and player startup, the lowest game-speed samples were 95.50% and 96.79%, and both runs had an 84.8 ms maximum draw gap. Each replay kept all 2,400 original frames and withheld extra submissions throughout the cut and player startup.

All 2,317 overlapping original image hashes and all 14 shared audited extra-image hashes matched. All 1,024 sampled player states, 6,071 controller polls and 54.288 aligned seconds of DSP audio matched. The overlap's frame timestamps differed by up to 3.09 ms. The handoff is verified for the pursuit replay. Fullscreen display pacing, other room transitions and cutscene smoothing still need verification.

#### Source timing at the pursuit cutscene hitch

The two room-driven replays went 79.47 and 85.59 ms between original frame captures at the longest cutscene gap. Their offscreen submissions were 84.85 and 84.80 ms apart at that point. The guest advanced about 104 ms between the two originals. The output had no newer source image during that interval.

A private probe measured guest ticks and host timestamps on each external framebuffer copy around the gap. Four native 1× replays had command capture and extra renders disabled. Direct3D 11 feature level 10.0 and OpenGL each ran once with deterministic FIFO and once with ordinary FIFO. The longest gap with no framebuffer copy was 85.77–89.43 ms of host time and 103.77–104.02 ms of guest time in all four. The copies around the gap each took at most 0.51 ms. JIT fallback compilation occupied under 0.46 ms of the long gap. An earlier 44.53–48.70 ms source gap contained 17.26–17.95 ms of JIT compilation in each replay.

All four native runs shut down with zero interpreter fallback steps. Both deterministic FIFO replays and the ordinary FIFO OpenGL replay matched all 195 common player samples and their entire aligned DSP overlaps of at least 17.84 seconds. The ordinary FIFO Direct3D replay entered the cut later, matched 73 of 195 common player samples, and had a 3.77-second longest exact audio segment. Its long source gap still spanned 104.02 ms of guest time. These results locate the largest hitch before presentation on both tested backends. The game or runtime operation leaving that interval without a framebuffer copy remains unidentified.

#### Warming first-use pursuit blocks before the cut

The earlier hitch compiled 843 distinct blocks from the gameplay REL. The private trial recorded their entry addresses, CPU flags and instruction signatures during a 36-second native Direct3D 11 replay with deterministic FIFO. Two repeats verified the signatures and translations and warmed 827 blocks while gameplay was still active. The other 16 went through normal demand compilation. Each repeat spent about 21 ms warming blocks across earlier video fields, with a maximum batch of 0.65 ms.

Demand compilation during the earlier hitch fell from 18.28 ms to 0.43–0.44 ms. The gap between framebuffer copies fell from 48.11 ms to 30.06–30.19 ms. The largest later gap grew from 85.82 ms to 98.96–99.39 ms. From the start of the shorter gap through the next new image after the longer gap, all three runs took about 155 ms.

Both warm-up runs matched the three room transitions on the same guest ticks, all 895 common player samples and their entire aligned DSP overlaps of at least 39.84 seconds. All checked controller polls matched, with a maximum timing difference of 12 guest ticks.

A matched 2,400-frame replay pair enabled the two-worker, room-driven capture handoff. Here the earlier source gap fell from 64.15 to 30.41 ms, and the longest offscreen submission gap grew from 78.73 to 103.26 ms. The interval spanning both source gaps stayed near 155 ms. High-refresh gameplay averaged 163.41 and 162.60 offscreen draws/s before the cut and 164.42 and 164.67 after player return in the control and warm-up run, respectively. The pair matched 2,400 original hashes, 17 sampled extra-image hashes, 1,024 player samples, all 6,071 controller polls, the room and player-readiness transitions, and 54.32 aligned seconds of DSP audio. The profile is specific to this replay. The runner keeps demand compilation because the warm-up lengthened the worst gap in both test configurations.

#### Restarting capture at the Dock-to-Heliport handoff

The private recorder now accepts a transition between different gameplay rooms. In this test it stopped at the elevator cutscene and restarted when Heliport appeared. During the first replay the input sequence held the automation loop after Heliport loaded. The game returned at original 1470, and the late recorder first wrote a packet at original 2301. Moving late arming to the video thread let it start one original after the return, even with the same input sequence still running. The original image stream continued while command capture stopped and restarted.

The two video-thread replays started capture 83 originals apart and reached the elevator cutscene and Heliport on the same guest ticks. Each submitted all 2,400 original frames, withheld extra renders during the cutscene, and waited for a live player and gameplay camera before resuming. Both first added a frame 5.45 guest seconds after Heliport appeared, an 8.56-second improvement over the automation-thread capture. Gameplay averaged 164.61–164.74 offscreen draws/s before the cut and 165.00 in Heliport at 1× on Direct3D 11 feature level 10.0 with both pose workers. The largest cutscene draw gap was still about 1.29 seconds.

The two video-thread runs matched all 2,317 overlapping original image hashes and 14 shared extra-image hashes, all 576 player samples, all 7,675 controller polls at exact ticks, and 68.132 aligned seconds of DSP audio. They shut down with zero interpreter fallback. The comparison with the automation-thread run also matched the overlapping originals, player state and 68.196 aligned seconds of DSP audio. Its single shared extra-image hash after the cut differed with the later pose-history start. The recorder change remains in the offscreen prototype.

#### Scheduling the Dock-to-Heliport handoff at 144 Hz

The same 1× Direct3D 11 feature-level 10.0 replay with two pose workers ran on a 144.00 Hz offscreen timer grid. It averaged 143.75 draws/s before the elevator cut and 144.00 in Heliport, with 95th-percentile submission intervals of 7.25 and 7.23 ms. Extra draws stopped at the same cut and resumed at the same original frame as the 165 Hz replay. The longest cutscene interval was still 1.28 seconds.

The two rates matched all 2,400 original hashes, the ten common sampled extra renders, 576 player samples, all 7,675 controller polls and 68.196 aligned seconds of DSP audio. Both replay workers together generated 1,760 extra renders at either target. The 144 Hz run submitted 1,213 of them and logged 532 exclusions for the refresh budget, compared with 1,517 submissions and 227 budget exclusions at 165 Hz. This identifies extra geometry work the workers could avoid if they knew the schedule earlier.

The Windows desktop preflight reported the 165 Hz mode and successful test submissions. Desktop Duplication and DXGI yielded zero display samples. The 144 Hz figures cover compositor submissions. Physical display delivery for this route remains open.

#### Skipping pose exports outside the 144 Hz refresh budget

The private producer published each original frame's grid slot and which of its two poses would fit. Both replays used the fixed 144 Hz schedule with the fallback to an earlier pose disabled. The producer's slot matched the compositor's independently calculated slot for all 2,400 originals in each replay. Both workers continued replaying graphics commands to preserve state for later packets.

The workers skipped 533 pose exports. Every omission corresponded to a compositor refresh-budget exclusion. Worker presentations fell from 1,760 to 1,227, and the compositor submitted 1,214 and 1,215 extras in the control and trial. Across the omitted packets, measured replay wall time fell from 847.54 to 828.09 ms. The median fell from 3.157 to 3.044 ms in the Dock and rose from 0.863 to 0.882 ms in Heliport. These are elapsed times for individual packets across both workers.

Both runs held 144.00 offscreen draws/s in gameplay before the cut and after the return. They matched every original image, all 11 shared sampled extra images, 576 player samples, all 7,675 controller polls, both room ticks and 68.228 aligned seconds of DSP audio.

#### Framebuffer dependencies of excluded poses

A follow-up trace at 1× on Direct3D 11 feature level 10.0 with both workers counted 76,636 indexed draw batches in 159 excluded Dock poses and 12,904 in 374 excluded Heliport poses. Of those, 20,922 Dock batches and 11,908 Heliport batches followed the last non-display framebuffer copy command in their packet. Every excluded packet ended with a single 512 × 448 display copy and left framebuffer color and depth intact. In the next packet on the same worker, no copy command cleared the framebuffer before the first draw. The workers keep replaying the draw commands because later packets can still depend on that framebuffer content.

The instrumented replay matched the export-budget control on all 2,400 original images, all 11 shared sampled extra images, all 576 player samples, all 7,675 controller polls and the full 68.164-second aligned DSP audio overlap.

#### Separating the elevator hold from new-picture delays

A pixel probe repeated the 144 Hz offscreen Direct3D 11 replay at 1× with two pose workers. The longest interval between original images was 1,285.72 ms of wall time across 1,285.67 ms of game time. The images on either side were byte-identical by full-image hash, with the same 16–60 luma range across all 512 × 448 pixels. Five consecutive originals shared that hash. The compositor kept the picture for 1,333.56 ms from its first submission until the next distinct original. The source span trace recorded only the copies and readbacks at the edges of the 1,285.72 ms interval.

The largest interval between consecutive originals with different hashes was 116.76 ms during the cut, spanning 123.04 ms of game time. After Heliport loaded, the largest such interval was 143.44 ms across 93.01 ms of game time. That post-arrival interval includes about 50 ms of elapsed host time beyond the guest interval, on the same guest-time span as the earlier [checkpoint JIT measurements](#jit-compilation-during-the-remaining-original-frame-gap). The pixel-probe run matched the export-budget control on all 2,400 original hashes, 11 sampled extra images, 576 player samples, 7,675 controller polls and 68.164 aligned seconds of DSP audio.

#### Borderless fullscreen through the Dock-to-Heliport handoff

The private prototype replayed the same controller recording at 144 and 165 Hz with a 2560 × 1440 borderless output on the 165 Hz primary display. Both runs used a 1× Direct3D 11 feature-level 10.0 game producer, two pose workers, the RTX 3060 Ti and six physical i5-11400 cores. The compositor kept the existing foreground focus and recorded zero occluded presents. Windows Graphics Capture sampled a 224 × 128 crop on that monitor and decoded each frame marker. A static probe verified that changing the marker left the picture digest unchanged. [Windows Graphics Capture monitor targeting](https://learn.microsoft.com/en-us/windows/win32/api/windows.graphics.capture.interop/nf-windows-graphics-capture-interop-igraphicscaptureiteminterop-createformonitor)

| Target and gameplay window | Compositor submissions/s | Observed frame IDs/s | Picture changes/s in the crop | 95th-percentile capture interval |
| --- | ---: | ---: | ---: | ---: |
| 144 Hz, Dock before the cut | 142.72 | 142.19 | 135.35 | 12.12 ms |
| 144 Hz, Heliport after extra renders resumed | 144.00 | 140.90 | 115.54 | 12.12 ms |
| 165 Hz, Dock before the cut | 162.97 | 160.67 | 147.94 | 6.06 ms |
| 165 Hz, Heliport after extra renders resumed | 164.59 | 163.34 | 118.60 | 6.06 ms |

The Dock windows covered about 3.9 seconds and the Heliport windows about 9.6 seconds. Capture identified 3,573 of 3,607 submissions at 144 Hz and 3,879 of 3,901 at 165 Hz. DXGI reported display timestamps for 3,589 and 3,896 submission IDs, respectively. At 165 Hz the sampled crop differed from both adjacent original pictures on all 389 Dock extra renders and all 988 Heliport extra renders for which both originals were observed. The crop can miss motion elsewhere in the frame.

Both runs matched all 2,400 original framebuffer hashes, all 576 player samples, all 7,675 controller polls, both room ticks and 68.164 aligned seconds of DSP audio against the offscreen control. Extra renders paused through the cut and resumed 5.45–5.49 seconds of guest time after Heliport appeared. The largest cutscene submission interval remained about 1.28 seconds in the unchanged picture hold. The checks cover this route on one fixed-refresh monitor. Longer continuous play, other transitions, variable refresh and older hardware still need verification.

#### Starting Heliport capture when the player is ready

After the room ID changed to Heliport, the game published 313 consecutive original images without a live player. The private trial starts the later command stream after two consecutive original frames show the same live player and a gameplay camera. This moved the first captured packet from original 1471 to 1786 and reduced the later stream from 929 to 614 packets per worker. The ordinary source images continued throughout the wait.

Both offscreen Direct3D 11 feature-level 10.0 comparisons used 1× internal scale and the same recorded route. The six-core pair used two workers and the 165 Hz schedule. The two-core pair used one worker on two physical i5-11400 cores and the 119.88 Hz schedule.

| Replay profile | First extra render after room arrival, control → trial | Late Heliport draws/s, control → trial | Lowest sampled game speed before the first extra render, control → trial |
| --- | ---: | ---: | ---: |
| Six available cores | 5.454 → 5.521 s | 165.00 → 165.00 | 99.84% → 99.94% |
| Two available cores | 5.471 → 5.521 s | 119.88 → 119.89 | 99.89% → 96.04% |

The trial removed 315 unused packets per worker and resumed three to four original frames later. The slower two-core speed sample overlapped 3,053 JIT compiles and the first capture packet. The post-arrival source gap spanning the same two originals fell from 149.74 to 144.48 ms in that pair. The trace leaves the cause of the lower speed sample open.

All four runs matched the same room ticks, all 2,400 original frame hashes, 576 player samples and 7,675 controller polls. Each pair matched all shared sampled extra images, 14 on six cores and 10 on two. Aligned DSP audio matched for 68.132 and 68.228 seconds, respectively. All runs shut down with native dispatch and zero interpreter fallback.

The delayed capture also completed the route in 2560 × 1440 borderless fullscreen on the primary 165 Hz monitor. Windows capture observed 158.64 frame IDs/s in the Dock and 163.33 after extra rendering resumed in Heliport. Both gameplay windows had a 6.06 ms 95th-percentile display interval. All 977 sampled Heliport extra renders with both adjacent originals available changed the visible crop relative to both originals. The run matched all original frame hashes, sampled player states, inputs and 68.196 aligned seconds of DSP audio against the offscreen reference. The capture policy remains experimental.

#### Shortening the Direct3D bootstrap load in Heliport

On the two-core Direct3D 11 feature-level 10.0 replay, the later worker unpacked 5,007 memory updates from its first packet. The trial moved the decoded frame into the replay file and retained the original command-boundary analysis. Storing the decoded frame took 10.21 ms in the trial and 13.87–14.83 ms in the two bracketed controls. The worker finished loading and initializing 35.37 ms after the producer timestamp. The controls took 39.57–41.03 ms. The first additional scene render reached the offscreen compositor 5.504 guest seconds after room arrival, within the controls' 5.487–5.521-second range.

A separate replay also let capture start on the first valid player sample after the game had reported an unready player in Heliport. The compositor still required eligibility in both adjacent originals. Capture began one original earlier and its bootstrap packet contained no memory updates. Each worker still avoided 314 packets compared with starting capture at the room change. Extra renders resumed 5.487 guest seconds after arrival, compared with 5.471 seconds in the earlier room-change capture on two cores. The late gameplay window held 119.88 offscreen draws/s, and the lowest speed sample before the first extra render was 99.93%.

All four replays on the two physical i5-11400 cores matched the 2,400 original frame hashes and 576 player samples. Both trials matched all 613 shared Heliport worker output digests, the ten shared sampled extra-image hashes and at least 68.00 aligned seconds of DSP audio in the comparisons. The move-only run reached 7,659 of the 7,675 recorded controller polls with zero tick difference or mismatch. All three other runs consumed all polls. The results establish lower bootstrap load cost and leave display pacing with this capture policy open.

#### Dock-to-Heliport handoff on two available cores

Two 1× replays restricted the game, pose worker and compositor to one logical processor on each of two physical i5-11400 cores. The worker policy selected one midpoint renderer, and the compositor targeted 119.88 Hz offscreen. Both used a Direct3D 11 feature-level 10.0 worker and compositor on the local RTX 3060 Ti. The game producer used Direct3D 11 feature level 10.0 in the first replay and OpenGL in the second.

| Game producer | Dock draws/s | Heliport draws/s | Heliport interval p95 | Slowest game-speed sample |
| --- | ---: | ---: | ---: | ---: |
| Direct3D 11 | 119.88 | 119.88 | 8.78 ms | 96.21% |
| OpenGL | 119.61 | 119.88 | 8.80 ms | 73.68% |

Both producers restarted capture one original after Heliport appeared, completed both command streams and submitted all 2,400 originals. The longest cutscene gap remained about 1.29 seconds. Direct3D recorded zero game-speed samples below 95%. OpenGL recorded six, including five during the cut and one during Heliport startup. In the five cut samples, tracked framebuffer readback occupied 5–32 ms of each 251–267 ms observation window. Command capture was inactive at those points. The traces leave most of the elapsed time in those windows unattributed.

Direct3D matched all 2,400 original image hashes from the six-core Direct3D run and replayed all 7,675 polls. OpenGL and Direct3D matched all 576 sampled player states, both room ticks, all 7,610 polls that OpenGL reached and 67.461 aligned seconds of DSP audio. Across backends, 1,106 of 2,400 original hashes matched. All ten common sampled midpoint hashes matched. Both shut down with native dispatch and zero interpreter fallback. Older physical hardware and display delivery for these runs remain unverified.

#### Original framebuffer differences across Direct3D and OpenGL

A repeat of the two-core replay sampled 20 originals at identical guest ticks across the Dock, elevator cutscene and Heliport. Both producers supplied 512 × 448 packed YUV with identical stride. The replay again matched 1,106 of 2,400 full-frame hashes. In the 20 byte-level comparisons, 11 frames matched exactly and 1,151 of the 1,181 differing source bytes were one level apart. For the remaining sample differences, the largest luminance and chroma deltas were seven and two levels, respectively.

Decoding the samples with the compositor's color conversion gave 1,497 differing pixels out of 4,587,520, about 0.033%. Three pixels differed by more than eight levels in any RGB channel, with a maximum difference of ten. The samples establish the size of the pixel differences in this replay. Higher internal scales and other scenes need separate image checks.

#### OpenGL shader cache during the elevator cutscene

The OpenGL pixel-audit replay used a cache from the pursuit route. An asynchronous shader compiler thread used about 141 ms of CPU in the sampled interval around the largest speed dip. A repeat used the completed shader cache from the same Dock-to-Heliport route. Both used the same runner, renderer settings, controller replay and two-core affinity limit. The specialized shader cache grew from 1.31 to 2.73 MB in the first replay and stayed at 2.73 MB in the repeat.

Recorded CPU time in the game's shader compiler workers fell from 500 to 109 ms across the replay. The lowest game-speed sample rose from 75.62% to 97.64%. The three samples below 95% during the cut no longer occurred in the repeat. Both matched all 2,400 original hashes, all 20 sampled original frame buffers, 576 player samples, the room ticks, common controller polls and 67.845 aligned seconds of DSP audio. Both recorded native dispatch and zero interpreter fallback. This comparison verifies a warmed route on the local GPU. First-visit performance still needs work.

#### Lowering OpenGL shader worker CPU priority

The private Windows runner tested ordinary and below-normal priority for the game's OpenGL shader workers. Windows confirmed the requested priority on each worker. Both pairs used the same 1× replay, two-core affinity, one pose worker and a shader cache from the pursuit route. The second pair ran in reverse order and used distinct GLSL source line numbers to exercise compilation again.

In the first pair the normal-priority run held at least 98.43% game speed. The lower-priority run fell to 53.58% during Heliport startup, after the cut. The SDL hotplug thread used substantial CPU during that cluster. In the source-line pair, lowering priority raised the minimum from 80.21% to 94.72% and reduced cut samples below 95% from three to one. Recorded shader-worker CPU time fell from 437.5 to 187.5 ms in that pair. The largest cutscene draw gap stayed about 1.29 seconds, and Heliport averaged 119.66–119.88 offscreen draws/s across all four runs.

Within each pair, all 2,400 original images, 576 player-state samples, room ticks, shared input polls and at least 67.525 aligned seconds of DSP audio matched. All four recorded native dispatch with zero interpreter fallback. The different timing results across the two pairs leave the priority change experimental.

#### OpenGL shader synchronization and the program cache lock

A private trial released the program cache mutex before the shader worker called `glFinish`. It reacquired the mutex before publishing the program and reused an existing entry if another context had published first. The required GPU synchronization stayed in both builds. The two 1× two-core replays used distinct GLSL source line numbers to exercise compilation and the same pursuit-route shader cache seed.

Both recorded 24 worker synchronizations. The longest took about 238 ms with the original mutex scope and 240 ms with the shorter scope. None of the 176 measured rendering-thread cache lookups in either replay waited a millisecond. The lowest game-speed sample rose from 77.61% to 82.37%, while the number of samples below 95% rose from two to three and the longest cutscene draw gap stayed near 1.29 seconds. Heliport averaged about 119.88 offscreen draws/s in both. All 2,400 original image hashes, 576 player samples, shared polls and 67.845 aligned seconds of DSP audio matched. The measured lookup waits do not explain this slowdown, and the mutex change stays in the private prototype.

#### Using only ubershaders on OpenGL during the elevator route

The same 1× two-core replay used OpenGL's existing exclusive ubershader mode. The normal-priority hybrid control and the exclusive run started from the same pursuit-route shader cache. Both kept the original program cache locking. The hybrid run recorded 24 shader worker GPU synchronizations and grew its specialized shader cache from 1.31 to 2.74 MB. The exclusive run recorded zero compiler synchronizations and its specialized cache stayed at 1.31 MB. Recorded shader-worker CPU time fell from 500 to 125 ms.

The lowest game-speed sample rose from 77.61% to 94.34%. The two samples below 95% in the hybrid control became one in the exclusive run. After returning to Heliport, the single worker maintained 119.68 offscreen draws/s. The 1.29-second cutscene draw gap recurred in both cases. Both matched all 2,400 original images, 576 sampled player states, room ticks, common controller polls and 67.845 aligned seconds of DSP audio, with native dispatch and zero interpreter fallback. The exclusive replay consumed all 7,675 recorded input polls. This tests one partially seeded route on the local RTX 3060 Ti.

At 2×, the repeat rendered 1,024 × 896 original images on the capture stream. Exclusive mode again recorded zero shader-worker GPU synchronizations compared with 24 in hybrid mode. The minimum speed rose from 73.97% to 88.55%, and samples below 95% rose from four to eight over the complete replay. Both sustained 119.87–119.88 offscreen draws/s in the measured Heliport gameplay window and matched all 2,400 original images, 576 sampled player states, room ticks, common controller polls and 67.685 aligned seconds of DSP audio. The Windows source build exposes exclusive ubershaders as an experimental OpenGL choice and retains Hybrid as the default. The mode's cost on older GPUs and at internal resolutions above 2× still needs measurement.

#### Cargo Dock skipped draws and sustained speed

The private runner now adds a FIFO marker from the game's draw-skip branch. An empty copy carrying that marker can preserve an already-ready pose history for one copy. It cannot build the initial two-pose history. A room change, cut or state load still clears readiness. Three forced-cadence Vulkan replays at 1× with the marker enabled detected 63 skipped copies each. Preserving readiness with the one-copy limit raised the number of changed-pose extra renders from 63 to 125–128 per replay on Vulkan and 126–128 on Direct3D 11. Player identity and horizontal endpoints matched. Input began on the same video field in all runs, with reported ticks varying by up to 16 guest cycles.

Four additional 4× Vulkan replays alternated the bounded repeat option using the adaptive governor at normal process priority on the primary 165 Hz display. Another game remained active. The old readiness rule repeatedly reset the governor's speed estimate after an empty copy. It produced 61.21–66.89 rendered frames/s at 87.13–94.20% guest speed. With bounded repeats the estimate stayed active long enough to suspend extra draws under load. Those runs rendered 54.67–55.48 frames/s at 91.21–92.56% guest speed and emitted no extras during the sampled windows. A separate original-cadence run rendered 58.75 frames/s at 98.16% guest speed. All four paired runs matched at least 8.68 seconds of DSP audio and Windows loopback reported no discontinuity or gap above 2 ms. Driver timestamps covered 46–51% of Vulkan submissions, so the quoted frame rates measure rendering. The slowdown under mixed load remains open.

The older readiness rule also spent 685–879 ms waiting for the Vulkan submission worker, compared with under 5 ms in the two bounded-repeat runs with no extra draws. Some worker waits occur inside the framebuffer flush. The measured waits overlap.

A follow-up kept the adaptive governor's guest-speed estimate running through pose gaps and reset it on scene and state changes. Four order-reversed 4× Vulkan replays isolated the governor change with repeat preservation disabled. The revised governor ran at 95.96–97.23% guest speed, compared with 86.70–89.00% before the change. It drew zero to three extra frames in the measurement windows, compared with 106–113 before the change. The number of speed samples below 95% fell from 39–45 of 48 to 10–13 of 48 per run. All four replays matched at least 8.86 seconds of DSP audio and Windows loopback reported no discontinuity or gap above 2 ms. This trial protects guest timing by reducing work under load. It leaves the cost and pacing of sustained extra rendering open.

Another order-reversed sequence kept the old governor to generate comparable extra rendering and toggled the experimental 6 ms Vulkan submission spacing. With spacing it produced 125–126 extras, rendered 67.22–67.62 frames/s and reached 94.47–95.11% guest speed. With spacing off it produced 123–124 extras, rendered 66.50–66.63 frames/s and reached 93.63–93.67% guest speed. Submission-worker waits remained 877–879 ms with spacing off and 870–916 ms with spacing on. The four runs matched at least 9.56 seconds of DSP audio and exited normally. Driver timing covered 45–51% of submissions. Removing fixed spacing did not clear the worker bottleneck.

#### Waiting for the Vulkan readback submission

In the spacing comparison, 794–826 ms of submission-worker wait occurred inside the fence wait for framebuffer readback. The worker originally signaled that a command buffer had been submitted only after finishing its presentation work. The trial signals the individual buffer as soon as `vkQueueSubmit` returns. The renderer still waits for the GPU fence before accessing staging memory. Operations that use the presentation queue or recreate the swapchain still wait for the worker to finish.

Four complete 4× Vulkan Cargo Dock replays used the same executable at normal priority on the primary 165 Hz monitor, with fixed spacing disabled and another game still active. The initial comparison contained a control that did not finish the controller sequence in its measurement window. The table uses the four complete runs from the order-reversed repeat.

| Readback wait | Rendered frames/s | Guest speed | Samples below 95% per run | Worker wait inside readback | Total framebuffer flush time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full submission worker | 67.67–69.04 | 95.08–96.67% | 11–17 of 48 | 811–857 ms | 1,465–1,559 ms |
| Individual command buffer | 71.53–71.74 | 100.08–100.16% | 0–1 of 48 | 0.76–1.63 ms | 878–1,223 ms |

GPU fence wait rose from 587–633 ms to 802–1,148 ms as the renderer reached the fence sooner. The trial drew 137–139 changed-pose frames in the sampled windows, compared with 126–131 in the controls. All four matched at least 9.84 seconds of DSP audio and recorded no Windows loopback discontinuity or gap above 2 ms. First-pixel-out timestamps covered 40–42% of successful submissions, so the render gain could not be confirmed as a scanout gain.

The standard Windows source build includes this wait as an opt-in. The private trial and the standard build both passed fullscreen entry, minimize and restore, return to windowed mode, resize, and fullscreen re-entry at 4× Vulkan on the primary display. In the standard build, Vulkan swapchain sizes followed the 980 × 647 and 910 × 642 windowed client areas and the 2560 × 1440 fullscreen area. Both wait modes continued presenting after each transition and recorded native dispatch at shutdown. The standard build also produced identical Codec and Camera captures and byte-identical 24,640-byte Camera saves with the option on and off.

#### Secondary display and adaptive draw timing

The Vulkan Cargo Dock test moved to the 1600 × 900, 75 Hz secondary display. It used a 680 × 548 window and measured changes in the game-window crop with DXGI Desktop Duplication during unobscured intervals. Another game stayed active on the primary display. The private runner combined the per-command-buffer wait, the skip-copy guard and the continuous guest-speed governor. The comparison used either the latest half-second speed sample or a weighted average over two consecutive samples. The two-sample trial still cut extra draws immediately on a large slowdown.

| 4× configuration | Rendered frames/s | Changed desktop images/s | Guest speed | Changed-pose extra renders per run |
| --- | ---: | ---: | ---: | ---: |
| Original cadence | 57.26 | 55.99 | 95.39% | 0 |
| 75 FPS target, one speed sample | 57.09–57.77 | 55.56–56.67 | 95.24–96.38% | 0–1 |
| 75 FPS target, two speed samples | 55.27–55.96 | 53.91–55.03 | 92.21–93.36% | 0 |

The two-sample trials recorded more desktop updates during capture and did not improve guest speed or delivered cadence. A separate 2× comparison reached 59.85 rendered frames/s and 56.55 changed desktop images/s at 97.74% guest speed with the two-sample governor, compared with 57.41, 54.71, and 94.65% with the one-sample governor. Original cadence rendered 55.51 frames/s at 92.61% during that sequence. These results leave the two-sample change experimental.

At common guest ticks, all 554 player identities, sampled positions and life values matched at 4×, and all 549 matched at 2×. One sampled actor word differed at 4× and it differed at six ticks in the 2× set. The 4× difference followed an extra draw. Aligned DSP audio matched for at least 9.56 seconds at 4× and 9.64 seconds at 2×. All runs completed the input route without Windows audio discontinuities or gaps above 2 ms.

To reproduce the actor change, private 1× Vulkan trials on the same secondary display used a fixed extra-draw allowance and a 75 FPS target, with the desktop sampler off. Tracing recorded the actor word changing from zero to one inside the extra callback. Extending the Heliport word-restoration guard to the Dock restored it at the end of that callback. At video field boundaries, both extra-draw runs still differed from the original on that word for 104 of 555 sampled fields. All sampled identities, positions, and life values matched after matching samples by video field. The samples fell within 257 guest cycles of their field boundary. The extra-draw runs rendered 70.92 and 71.14 frames/s and hit 97.22% and 97.33% guest speed. Both had the same single 0.15-second interval of differing DSP audio against the original over 8.80 aligned seconds. The original ran at 88.44% guest speed in that sequence. Restoring the word at the callback boundary did not resolve the later differences.

A guest-tick trace of the Dock callback on the secondary display showed the ordinary render starting about 3.6 ms into a video field in both modes. At original cadence it returned about 11.3 ms into the same field. With an extra draw inserted at the callback entry, the ordinary draw began around 11.3 ms into the field and returned 2.3–2.5 ms into the next field. The field-boundary sampler could therefore observe the actor before the ordinary draw finished. Preserving a word inside the extra callback leaves that schedule shift intact. Independent rendering needs to preserve when the ordinary callback completes as well as the state it writes.

#### Running the ordinary Dock draw first

A private 1× Vulkan trial on the 75 Hz secondary display reversed the order of the two guest renders and saved and restored the embedded framebuffer around the extra draw. The original draw returned about 11.5 ms into its field. The extra draw still kept the overall callback running until about 2.5 ms into the next field, and the guest took its skip-draw branch in the following field. An earlier copy-only control produced no changed poses, kept the original callback on schedule, and matched all 549 player samples it reached. That control did not complete the route during the timed window.

The reordered trial matched all 555 sampled player identities, positions and life values. Its actor word matched on 485 of 555 fields, up from 451 with the extra draw first. DSP audio matched for 8.59 seconds in the initial replay and 10.88 seconds in the capture replay. In the capture replay, 21 of 29 ordinary images matched their original-cadence samples at the same tagged fields. The other eight differed by 2,434–211,862 pixels. All seven sampled extra images differed from their paired ordinary images. Both replays completed the route. Variable host load and capture overhead prevented a reliable throughput comparison. Reordering the callbacks leaves a scheduling and rendering regression, so this path remains private.

#### Graphics-only replay of Dock commands

A private 1× Vulkan runner recorded 60 successive framebuffer copies late in the scripted Cargo Dock run. All 60 command payloads differed. They contained 59.8 MB of GPU commands and 83,515 tracked memory updates. The recording came from the ordinary draw path with the extra guest callback disabled. During playback the graphics FIFO player drove Vulkan without executing the game's PowerPC code.

In an eight-second measurement per configuration, forcing the deterministic FIFO mode (`fake-completion`) produced 55.74 rendered frames/s at the ordinary replay rate and 50.49 without the limiter in a window on the secondary display. The offscreen runs produced 46.12 at a 2.75× playback multiplier and 48.12 without the limiter. Changing the pacing multiplier alone left replay throughput well below the 165 FPS goal.

A second offscreen sequence alternated the deterministic mode and normal asynchronous FIFO scheduling. With separate CPU and video threads and the limiter off, normal scheduling (`none` for this comparison) replayed the same commands at 101.37 and 124.82 frames/s. The paired deterministic runs reached 29.62 and 55.12 frames/s. A shared-thread run reached 114.87 frames/s. Four separately captured Vulkan replay images on the secondary monitor had different pixel data. Host load and the short sample windows limit precision. The replay measures execution of recorded graphics commands. It has no live gameplay, newly sampled animation poses or measured 165 Hz scanout.

A follow-up alternated 4×, 1×, 1× and 4× with Vulkan offscreen, the automatic FIFO mode and the limiter off. Six-second samples reached 132.32–133.66 frames/s at 1× and 127.32–133.82 frames/s at 4×. Reducing internal resolution had a small effect in this replay. Both Direct3D 11 attempts timed out before producing a frame, so the backend comparison is still open for the private graphics replay.

A separate four-run live comparison returned to native Dock gameplay at 4× on the 75 Hz secondary display. Both modes used separate CPU and video threads and the ordinary draw cadence. The automatic mode (`auto`) rendered 59.38–59.82 frames/s at 99.17–99.80% sustained guest speed. Forced deterministic mode rendered 60.16–60.39 frames/s at 100.46–100.85%. All four runs completed the route and had zero Windows audio packet discontinuities or gaps above 2 ms. Every pair matched 15.57–15.71 seconds of aligned DSP audio.

The two deterministic runs and one automatic run matched all 555 player-state samples. In the second automatic run, player identity and life remained identical. The sampled actor word differed in 148 fields, and position and simulation coordinates differed in 147 fields late in the route. The graphics-only throughput result therefore does not establish safe or repeatable live high-refresh rendering.

#### Direct execution of recorded Dock graphics commands

Profiling the 4× Vulkan replay on separate threads put about 3.4 ms per frame into command submission and memory updates, then another 4.2–4.6 ms waiting for the graphics command buffer to drain. No wait for the FIFO high-water mark occurred in the sampled blocks. The uninstrumented control reached 131.52 frames/s, and the two profiled runs reached 125.69–130.32.

A private replay mode ran each complete command span directly through the graphics decoder on the shared runner thread. It applied recorded memory updates in their original order and advanced the replay clock for each span. The normal FIFO still initialized graphics state at replay startup and loop boundaries. The game's PowerPC code remained idle.

| 4× Vulkan replay mode | Offscreen frames/s |
| --- | ---: |
| Standard FIFO, separate CPU and video threads | 126.84 and 128.35 |
| Standard FIFO, shared thread | 111.37 |
| Direct command decoding, shared thread | 186.64 and 183.97 |

After warmup, the slowest 120-frame blocks in the two direct runs averaged 183.31 and 176.19 frames/s. On the secondary 75 Hz display, four tagged 2389 × 1792 images matched pixel for pixel across two standard shared-thread runs and two direct runs. The measurements establish headroom for this recorded sequence. Live independent draws still need a way to own the scene data, stay isolated from gameplay writes, and present consistently on the 165 Hz display.

#### Live graphics handoff during the Dock route

The native runner captured 60 ordinary 1× Vulkan Dock command packets and transferred their contents to a separate Vulkan process. A bounded producer queue passed each finished packet to a writer thread. The consumer applied the ordered memory updates in its own address space and decoded the commands without executing the game's PowerPC code.

Starting the consumer after capture began put it about seven seconds behind. Starting it first with an initialized graphics context let it consume the packets as the game produced them. The median time from capture to the end of direct decoding was 16.51 ms over 59 streamed packets. Packet 1 took 117.54 ms. Across packets 7–59 the median was 16.31 ms, with a 19.62 ms 95th percentile. The native run completed the route at 98.87% sustained guest speed, compared with 99.81% in its control. All 555 player samples and 14.07 seconds of aligned DSP audio were identical.

A windowed variant transferred ownership of its completed command buffer and kept only the bootstrap frame in the recorder's archive. On the 75 Hz secondary monitor, the consumer decoded all 60 packets and reported 58 new presenter frames. Four tagged 597 × 448 images matched pixel for pixel against offline replay of the same packets. The test completed the route with 555 matching player samples and 10.36 seconds of identical DSP audio. The median handoff took 22.92 ms. The producer sustained 78.64% guest speed, compared with 90.97% in its control, under variable host load. The multiple graphics processes and the presentation costs were combined in that comparison. One earlier attempt stopped on a packet read failure even though the completed file validated afterward. The current prototype allows a bounded retry and its completed run needed none.

The live tests establish ordered ownership and rendering of ordinary frames across the process boundary. Generating additional poses in live gameplay and scheduling them with low enough overhead for 165 Hz remain open.

#### Intermediate Dock poses in the live graphics consumer

The native runner sent the ordinary Dock frame commands and existing model-owner tags to the independent Vulkan consumer. The consumer matched indexed position matrices by owner, model asset and joint. It kept the unmodified source matrices in its history, evaluated an intermediate pose for each matching draw, and updated paired normals. It restored the original transform state after the framebuffer copy. The producer continued ordinary draws at the original guest cadence.

At 1× on the secondary display, 59 of 60 decoded copies contained changes to 648–1,039 position-matrix uploads each. The consumer paired 52,009 normal uploads in the changed copies with zero mismatches. Four tagged 597 × 448 captures differed from the ordinary replay of the same packets by 554–1,406 pixels. The native game completed the route with all 555 sampled player states and 14.29 seconds of aligned DSP audio matching the control. It sustained 96.95% guest speed compared with 99.98% in the control. Capture to end of decoding took 17.99 ms median.

The same packets rendered at one-third, one-half and two-thirds of a source-frame interval in separate replays. All three poses and the ordinary frame produced distinct pixels at each of four tagged frames. The offline one-half pose matched the live consumer image pixel for pixel in all four comparisons. Each image came from a full geometry draw.

In six-second offscreen 4× Vulkan samples, direct rendering of the one-third and two-thirds poses reached 172.17 and 175.80 frames/s. The ordinary controls reached 184.27 and 166.62 frames/s. The slowest measured 120-frame blocks in the two pose runs averaged 164.06 and 162.25 frames/s. The variation across controls limits the comparison of pose evaluation cost. The live test rendered its intermediate images in a separate window. Combining original and intermediate images on an independent display schedule, keeping the game at full speed and maintaining 165 Hz pacing remain open.

#### Single-window presentation of ordinary and intermediate Dock frames

A private Windows compositor received the native frame and two independently rendered Vulkan poses through a shared-memory queue. It scheduled the three sources in display order and uploaded the selected XFB copy to one Direct3D 11 window. Both geometry streams rendered changes in 59 of 60 packets. The native XFB and both intermediate XFBs had different sampled pixel checksums in 59 of 60 matching groups.

A 165 FPS submission target on the 75 Hz secondary monitor produced 163 successful present calls, including 56 ordinary, 52 one-third and 55 two-thirds poses. The compositor averaged 75.50 calls/s. This measured present calls on the secondary display. The eight-packet prebuffer yielded a 283 ms median age from XFB capture to present submission.

With a 75 FPS software target and a three-packet prebuffer, the compositor issued 73 of its 75 presents before the last native packet was captured. It missed 49 input deadlines and averaged 38.29 calls/s. The 60-packet capture interval ran at 45.91% of original guest speed, despite a 98.87% sustained whole-route average. The native route finished, matched all 555 sampled player states and produced 17.50 seconds of identical DSP audio.

Removing both geometry consumers and the compositor from the full-capture run left guest speed at 47.11% during the 60-packet window. Capturing only the native XFB pixels reached 90.39% through the equivalent interval. With the same producer and no consumers, a diagnostic that retained command bytes and skipped the second decoder's vertex and transform dependency analysis reached 82.27% during capture. The full-analysis rerun reached 49.70%. The diagnostic omits dependencies required to render a complete frame. The comparison isolates dependency analysis and copying as the largest measured cost within the recording path. Low-overhead live capture and scanout at 165 Hz remain open.

#### Bounding the captured vertex array ranges

The recorder revisited the memory from the start of each indexed vertex array up to the largest index needed for a draw. In one 60-frame Dock profile, it inspected a median 297.57 MB per frame across 34,206 memory checks. The median newly written payload was 84.7 kB. The memory checks accounted for most of the timed dependency-analysis work. Caching the description of each vertex layout still left the recorder checking the same memory. The cached-layout trials ran at 52.20–52.52% guest speed during capture, within about a point of the faster full-analysis control at 51.84%. Another control ran at 45.61%.

A private recorder variant checked each indexed range from the smallest referenced index through the largest. It preserved byte offsets, index sentinels and the order of captured memory updates. The median bytes inspected fell by 64.5% to 105.52 MB per frame. The uninstrumented capture runs sustained 60.88% and 65.62% guest speed, compared with 44.58% for the interleaved full-range control. A complete byte comparison matched all 60 rendered 512 × 448 YUYV images against ordinary replay at the same guest ticks. The native replays matched 555 player-state samples and 17.34–17.53 seconds of aligned DSP audio.

The sparse-range variant checked groups of indices within short, widely spaced vertex streams. It reduced the median inspected volume to 48.85 MB. The additional index scan and increased memory-check count offset that reduction in this test. The uninstrumented run sustained 44.82% guest speed, and the sampled replay checksums matched on all 59 common source frames. Bounding a single range improved the capture speed more than either alternative and still needs further reductions for real-time delivery.

With the narrower ranges feeding both intermediate renderers and the same 75 Hz secondary-monitor window, the compositor averaged 50.13 present calls/s and missed 39 input deadlines. The prior run averaged 38.29 and missed 49. Native gameplay sustained 57.22% during the 60-packet capture. The route matched all 555 player samples and 18.11 seconds of aligned DSP audio against its control. The complete recording and presentation path still needs to reach original game speed before the 165 Hz target can be tested meaningfully.

#### Reusing verified vertex data during capture

Two audit runs checked the live bytes on every repeated indexed range. Each verified 309,753 repeated ranges with zero changed bytes on a cache hit. A separate page audit compared each page with the recorder shadow at its first use in a frame and still checked every subsequent reuse against live memory. It verified 467,674 cache hits without a mismatch. In the middle 54 recorded frames the page comparisons cost 0.65 MB per frame and identified a median 44.37 MB of redundant range comparisons.

The private trial that reused the earlier exact range reached 63.80% guest speed during capture, against a 55.05% bounded-range control. Reusing the verified page comparisons reached 68.65% and 64.83%, with a 63.46% bounded-range control. The host load varied between runs. At matched guest ticks, replay of the path using range reuse and replay of the path using page reuse each reproduced all 60 full 512 × 448 YUYV images byte for byte against its control. The native runs also matched 555 player samples and at least 18.10 seconds of DSP audio. Resource reuse across scenes and dynamic draws needs a runtime write-invalidation signal.

A separate Windows test verified that write-watch detects writes to a private allocation. Both views of a shared mapping rejected that API, even when a write through one view was visible through the other. Write protection detected the first writes through three views of one shared mapping, including after re-arming. Across 100 synthetic batches, arming 160 pages across all three views took 0.230 ms median, and handling 160 tracked writes took 0.375 ms median. These timings cover the standalone harness. A separate native Dock trace ran with fastmem enabled and recorded no mapping changes during capture. Runtime integration still has to invalidate cached pages on guest remapping and cover all views that can write to them.

#### Write-aware vertex page reuse on Windows

The private recorder can use Windows page protection on all three active fastmem views of Dock geometry. It arms a page after its full contents match the recorder's shadow. A write makes that page ineligible for further reuse and restores the original mapping permissions. The recorder keeps its per-command byte comparison for ineligible pages. An address-map change disarms the cache before the runtime changes any views.

The audit logged 52 write faults across 86 protected pages, including a same-value diagnostic store through a guest logical alias. It verified 435,452 subsequent reuse checks against live memory without a mismatch and logged all 86 pages restored. The bounded-range control sustained 60.32% guest speed during the capture interval. The two trials that used the protected cache sustained 67.22% and 67.23%, bypassing about 2.31 GB of redundant comparisons over each 60-frame capture.

A version that retries unavailable pages on the next field verified 443,749 reuse checks with zero differences. Its two reuse runs sustained 63.75% and 65.37% guest speed, with a 63.27% control. That version showed no clear additional speed gain under the sampled conditions.

A diagnostic rebuilt the guest's address mappings during capture. The cache restored all 86 protected pages before the rebuild and the native runner finished the route using byte comparisons. Of the three paired packet replays, the initial cache and the retry variant matched all 59 and 60 common 512 × 448 frames pixel for pixel. The rebuild trial matched all 58 common frames. All three matched the control's 555 player-state samples and 18.01 seconds of aligned DSP audio. The private result covers the scripted Dock route. Live original-speed capture and stable 165 Hz delivery remain open.

#### Capture dependencies from the live GX decoder

The private recorder now has a path that takes indexed loads and vertex layout information from the live GX decoder. It captures memory updates at the same command positions, copies the original command bytes, and uses the hardware-facing CP state to identify the source arrays. The comparison kept layout caching and write-aware page reuse enabled in both modes.

Across two order-reversed comparisons, the live decoder sustained 68.52% and 69.81% of the original guest speed during the 60-frame capture. The controls that decoded commands a second time sustained 61.86% and 63.57%. The pair that started on the same guest tick produced 59 byte-identical streamed packets. Every packet matched in command bytes, memory update positions and data.

A separate variant captured the actual matrix bytes returned by the deterministic GPU FIFO. It invalidated the vertex cache if recording those bytes changed a protected region in the recorder's shadow. The two trials sustained 62.68% and 48.08% during capture. The single-pass run between them reached 67.20%. Both matrix-source trials produced the same packets for all 59 common timestamps. Recording the consumed bytes verified a source for exact transform capture, with higher overhead in these trials.

A follow-up rearmed vertex pages after a write on the next frame. The audit verified 462,803 candidate ranges with no mismatch. Rearming brought the count of tracked write faults from 52 to 898–934 over 60 frames. The additional reuse failed to exceed the best single-pass runs.

An offscreen control separated synchronous XFB readback from the capture cost. Four consecutive runs alternated direct Vulkan texture copies, synchronous readback twice, and a return to texture copies. With the decoder and vertex cache enabled in each run, capture without CPU pixel transfer sustained 82.34–83.45% guest speed. Synchronous readback sustained 77.39–79.68%. The timing-only run used a placeholder for the compositor input and measured the native producer. GPU-only frame handoff and live 165 Hz delivery remain open.

#### Cache lookup overhead with both renderers active

On the 75 Hz secondary monitor, the compositor delivered roughly 14 presents/s in repeated runs with write tracking enabled. The single-pass decoder without write tracking delivered 60.77 presents/s and the repeat-decoder control reached 57.85. Profiling the protected cache measured a median 189 million timestamp-counter ticks per captured frame. The cache repeatedly queried an unset diagnostic environment variable while checking protected pages.

Reading that setting once reduced the median cache time to 2.41–2.44 million timestamp-counter ticks per frame. The two instrumented reruns reached 53.67–54.41 successful present calls/s while the game ran at 62.47–62.95% during capture. The previous profiled run reached 13.39 presents/s at 16.82% game speed. Both fixed runs matched all 555 sampled player states and at least 18.48 seconds of DSP audio against their controls. Each of the three render lanes matched the prior profiled run's framebuffer checksums at the common source ticks after its first shared frame. Capture startup differed by one or two source frames.

An uninstrumented pair on the same 75 Hz display kept the single-pass decoder enabled. With the fixed cache, the compositor delivered 59.87 present calls/s, missed 28 input deadlines and sustained 68.06% guest speed during capture. With the cache disabled, it delivered 55.05 calls/s, missed 35 input deadlines and sustained 63.37% guest speed. This pair measures the private three-process prototype and software submission cadence. Stable 165 Hz needs substantially lower capture overhead and verified scanout on the primary display.

#### Pipelined readback in the pose renderers

A private Vulkan trial submitted each 512 × 448 pose copy and read it back after the next copy. This used a staging queue in the two replay processes. The native game kept its synchronous guest-memory copies. Two order-reversed comparisons used a separate 704 × 584 window on the 165 Hz monitor and the same 1× Dock route.

| Pose readback | Successful present calls/s | Guest speed during capture | Median reported source age |
| --- | ---: | ---: | ---: |
| Synchronous | 118.44–130.44 | 60.08–64.65% | 30.69–37.68 ms |
| One-copy delay | 126.27–128.88 | 63.76–65.27% | 58.11–63.93 ms |

The two delayed runs completed all 60 readbacks per renderer. Reading and copying from the staging textures took 6.0–6.6 ms total per renderer. Both modes matched all 555 player samples and at least 18.46 seconds of aligned DSP audio. Checksums matched for every common original framebuffer and every common pose after the shared startup frame. The pair that started on the same guest tick matched all 59 streamed command packets and all 60 framebuffer checksums in each lane.

The delayed handoff did not give a repeatable gain in submission rate. It also increased the reported age of the images, which the delayed path timestamps when the copy enters the queue and the synchronous path timestamps after readback. These timings measure software submissions. Guest speed during the active capture window remains well below real time.

#### Comparing only writable parts of vertex ranges

The private recorder previously compared an entire vertex range when any page in it was writable. This variant compares consecutive writable bytes and skips protected pages already verified against the shadow copy. When it finds a change, it still records the full original update at the same command position. In two 60-frame Dock runs, the variant compared 275–276 MB of the 3.56 GB of ranges it handled. This count excludes the full-page checks used to arm protection and the short ranges that still use the original path. A separate audit compared 747,208 ranges judged equal against the full byte range and found no mismatch. All 133 armed pages were restored when capture ended.

Two order-reversed pairs used the 165 Hz monitor with the same 1× Vulkan producer and both pose renderers. The variant sustained 68.71–69.69% guest speed during capture and submitted 137.52–138.91 presents/s. The original range check sustained 67.80–69.38% and submitted 135.39–138.51 presents/s. The ranges overlap, and the trial stays private. Both pairs matched all 555 sampled player states and at least 18.63 aligned seconds of DSP audio. The same-start pair matched all 59 command packets and all 60 framebuffer checksums in all three lanes. Across the other runs, the first shared pose frame could differ with capture startup. The original framebuffer checksums and the later common pose checksums matched.

In a profiled pair with the pose processes removed, median dependency memory time fell from 13.61 to 12.50 million timestamp-counter ticks per frame. Time inside the page tracker rose from 2.28 to 3.00 million ticks. The profile timed individual comparisons and measured 62.13% and 64.89% guest speed for the original and updated paths, respectively. All 58 common original framebuffer checksums matched.

#### Reusing write-aware vertex range checks

A private variation cached which parts of a requested vertex range still needed a byte comparison. Writes to protected pages and changes to the memory mappings invalidate the cached checks. Across two order-reversed pairs, the cache reused 308,414–311,210 checks per 60-frame capture. It sustained 63.12–63.20% guest speed and submitted 126.00–126.12 presents/s. The mixed-range controls sustained 62.39–62.84% and submitted 125.38–125.95 presents/s. These differences were small. The same-start pair matched all 59 command packets and 60 framebuffer checksums in each render lane. The four runs matched all 555 player samples and at least 18.23 aligned seconds of DSP audio.

An audit verified 747,208 cached comparisons against the full byte ranges with zero mismatches. A same-value store through a fastmem alias caused an additional write fault, and all 133 armed pages were restored when capture ended. Keeping conservative checks for pages still waiting for protection increased reuse to 468,000–472,000 checks per capture. The additional reuse stays private pending a clear throughput improvement.

#### Display feedback from the Dock compositor

The Direct3D 11 compositor now has a private trace that pairs successful submissions with DXGI presentation IDs and refresh counts. It ran in a 704 × 584 window on the 2560 × 1440 main monitor. DXGI's refresh timestamps measured 165.00 Hz and each run reported one disjoint result at startup. The trace counts the distinct IDs it observed. A later read can miss an ID while the submitter is busy. [Microsoft DXGI frame statistics](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_frame_statistics)

| Presentation pacing | Inputs available at startup | Observed display IDs/s | Observed / submitted |
| --- | --- | ---: | ---: |
| Software timer | Eight packets prebuffered, capture continues | 119.72–126.61 | 156–157 / 163 |
| DXGI frame-latency wait | Eight packets prebuffered, capture continues | 121.75 | 153 / 163 |
| Software timer, VSync on | Entire sequence buffered | 150.27 | 154 / 163 |
| DXGI frame-latency wait | Entire sequence buffered | 151.25–153.22 | 155–157 / 163 |

The DXGI variant reserved one queued frame and waited on the swap chain before each draw. The fully buffered results had 6.06–12.12 ms 95th-percentile display intervals and about 1.2 seconds of median frame age. The live DXGI run missed 33 source deadlines and the game sustained 64.18% of normal speed during capture. Gaps in the observed display IDs persisted with every frame ready before submission. [Microsoft DXGI frame-latency wait handle](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_3/nf-dxgi1_3-idxgiswapchain2-getframelatencywaitableobject)

#### Shared-memory delivery of live graphics commands

The private Dock recorder publishes each completed command packet to a Windows shared mapping and signals both pose renderers. They decode commands in place and apply memory updates at the recorded offsets. The initial graphics-state file still boots both renderers. Across two order-reversed pairs, each capture transferred about 68 MB in 59 streamed packets. Archiving the mapped packets for comparison happened after capture. [Windows named shared memory](https://learn.microsoft.com/en-us/windows/win32/memory/creating-named-shared-memory)

| Command transport | Median packet-to-pose time | Median source age at present | Observed display IDs/s | Guest speed during capture |
| --- | ---: | ---: | ---: | ---: |
| Packet files | 18.20–19.02 ms | 29.74–36.20 ms | 113.67–117.22 | 57.66–59.32% |
| Shared mapping | 7.23–7.72 ms | 19.18–19.96 ms | 114.62–118.71 | 59.79–62.17% |

Both renderers completed all 60 frames in each run on the 165 Hz test monitor. All four runs matched 555 player samples and at least 17.96 aligned seconds of DSP audio. At common guest ticks, the payload and pose checksums differed only at the first shared frame in comparisons that began capture at different ticks. A separate headless Vulkan replay fed the exact same packets through both transports. For each of the two pose fractions, all 60 full 512 × 448 YUYV framebuffers matched byte for byte at identical replay ticks. The mapping reduced handoff delay and had overlapping display rates with the file controls. Capture still slows the game during this route.

#### Protecting partially captured vertex pages

A private variant armed pages even when some bytes still differed from the recorder's shadow. It certified only exact ranges after a byte comparison and invalidated those checks on writes to overlapping page groups. A separate three-alias test confirmed invalidation after two writes, including one to a range that crossed a group boundary. It also tested a shadow update and restored every armed page before a mapping change.

In two order-reversed pairs with shared-memory command transport, this variant reused 472,574–475,418 fully verified ranges per 60 frames, compared with 284,550 in each control. It armed 246 pages and handled 127 write faults per run, versus 133 pages and 51 faults in the controls. Game speed during capture fell to 64.00–65.20% from 67.99–68.37%. On the 165 Hz monitor, observed display IDs fell to 119.72–123.17 per second from 131.67–132.16 in the controls. The extra protection cost more time than it saved in these runs.

The audit found zero mismatches in 749,017 full-range comparisons and restored all 246 armed pages. In the same-start comparison all 59 packets and all 60 framebuffer checksums per lane matched. Both performance pairs matched 555 player samples and at least 18.48 seconds of aligned DSP audio. The broader protection stays out of the working prototype.

#### Batching contiguous commands during capture

The private live recorder now copies contiguous command spans from the deterministic graphics decoder. It flushes at display-list and decoder buffer boundaries and before handing off a finished frame. Memory updates retain their position in the full command stream, including bytes waiting to be copied.

| Command copying | Guest speed during capture | Observed display IDs/s | 95th-percentile display interval |
| --- | ---: | ---: | ---: |
| One copy per command | 66.61–66.76% | 125.33–127.61 | 18.18 ms |
| Contiguous spans | 68.43–69.52% | 132.50–132.68 | 12.12–13.64 ms |

Four order-reversed 1× Dock runs used both Vulkan pose renderers, the shared-memory handoff and the 165 Hz main monitor. The same-start comparison matched all 59 command packets and all 60 framebuffer checksums in each render lane. All four runs matched all 555 sampled player states and at least 18.64 seconds of aligned DSP audio. After the first six streamed packets, every packet reached both rendered poses within 11 ms in these runs.

In a separate profiled pair, the median number of command-buffer copies per frame fell from 37,180 to about 943. Measured copy time fell from 2.09 million to 0.59 million timestamp-counter ticks per frame. The timers measure the copies themselves. Dependency memory checks still used 12.82 million ticks per frame in the batched run. The private deterministic capture path retains batching for further tests.

#### Longer live Dock capture and memory update ordering

The batched 1× Vulkan capture was extended to 240 original frames, about four seconds of guest time. The two complete pipeline runs observed 135.15–135.45 distinct display IDs/s on the 165 Hz monitor. They saw 652–653 of 659 submitted IDs and a 12.12 ms 95th-percentile interval. The compositor waited for inputs past its target time on 212–216 submissions. After the first 10 packets, both pose renderers took about 6 ms at the median from packet enqueue through completed readback, with no packet above 13 ms.

| Native game workload | Guest speed during capture |
| --- | ---: |
| Original framebuffer capture only | 100.00% |
| Batched command recording and original framebuffer capture | 85.58% |
| Recording, two pose renderers and compositor | 79.26–79.36% |

All four native runs completed their scripted input and exited normally. They matched all 237 common original framebuffer checksums, 555 player samples and 18.02 aligned seconds of DSP audio. Capture overhead remained measurable with both pose renderers and the compositor absent.

An offline replay of the same 239 streamed packets moved the vertex updates to the start of each packet. A second variant moved both vertex and transform updates to the start. Both preserved the original decoder boundaries and replay ticks. Each variant matched all 240 full 512 × 448 YUYV framebuffers for each of the two pose fractions. The captured packets had no cases of an address receiving different bytes within one packet.

A separate live 240-frame audit compared the recorded update data with native memory at frame handoff. All 22,350 vertex and 318,624 transform updates matched. This checks the recorded ranges in the sampled Dock route. An independent snapshot producer still needs to collect the bytes, deliver them on time and preserve output across scene transitions.

#### Resolving vertex dependencies from frame-boundary snapshots

The private producer kept dependency addresses and their command positions, and copied the source bytes at frame handoff. A worker compared the snapshot with the previous replay state and emitted the ordered updates. Texture data and other reads that still needed the current bytes were copied at their original command positions. The two live controls using the original capture path sustained 82.53–84.29% guest speed. The first full-memory worker comparison reproduced the later packets and roughly doubled the packet-to-pose latency.

Two order-reversed pairs reused the same worker and compared copying all of GameCube main memory with copying only its referenced pages. Each of the 239 streamed snapshots used 24 MiB in the full path and averaged 1.05 MiB in the sparse path. The native producer's total time acquiring those snapshots fell from 345–357 ms to about 38 ms. The worker still spent about 1.0 second per capture resolving individual ranges.

| Snapshot source | Guest speed during capture | Successful present calls/s | Input deadlines missed |
| --- | ---: | ---: | ---: |
| Full main memory | 81.65–82.15% | 142.79–143.73 | 202–206 |
| Referenced pages | 88.95–89.26% | 154.98–155.31 | 155 |

Both sparse runs started on the same guest tick as the original capture control and matched all 239 command packets and all 240 framebuffer checksums in each of the three render lanes. The native path also matched the 555 player samples and 18.05 aligned seconds of DSP audio. The primary monitor was configured at 165 Hz. DXGI returned no usable display IDs in these runs, so the rates measure software submissions. The sparse worker remains private while the remaining cost and scene coverage are evaluated.

A follow-up sent whole changed pages at packet start. One run reduced worker time to 709 ms and raised streamed bytes from 279 to 334 MB over the capture window. The game sustained 88.08% guest speed and the compositor submitted 153.17 presents/s. Offline replay matched all 240 complete framebuffers at both pose fractions. The reordered path changed 238 of 240 replay tick stamps in each lane. The ordered sparse path retains its original replay timing and the higher measured throughput.

#### Reusing comparisons in the snapshot worker

The private worker tried caching the exact ranges it had already compared and recording which 64-byte blocks differed within each page. The latter reduced exact range comparisons from 6.38 million to about 5.43 million per 239 packets. Its two runs spent 944–996 ms resolving updates, versus 1,022–1,070 ms without either cache. The exact-range cache avoided about 1.85 million repeated lookups but raised the total worker time to 1,399 ms. Using both caches took 1,319 ms.

The block cache submitted 150.27–153.72 presents/s at 86.20–88.23% guest speed. The controls submitted 151.26–154.61 at 86.71–88.38%. Within the same-start comparisons, all 239 packets and all 240 framebuffer checksums per lane matched. The different-start repeat matched all common native images and all later common pose checksums after its first shared frame. All six runs matched 555 player samples and at least 18.19 seconds of aligned DSP audio. The prototype keeps the simpler comparison path.

#### Writing resolved updates directly into shared packets

The private worker wrote each resolved update into the mapped packet as soon as it determined the bytes had changed. The readers still received only finished packets in the original format. In the same-start comparison, the two direct runs spent 1,153–1,159 ms resolving and publishing 239 packets, versus 1,193 ms with the temporary copy. Both matched all 239 packet payloads and all 240 framebuffer checksums in each lane. All four runs matched 555 player samples and at least 18.03 seconds of aligned DSP audio.

| Packet output | Guest speed during capture | Successful present calls/s | Input deadlines missed |
| --- | ---: | ---: | ---: |
| Temporary update buffer | 82.91–86.81% | 144.50–151.29 | 170–210 |
| Direct mapped writes | 87.56–87.91% | 152.52–152.85 | 145–154 |

One control began capture three guest frames later. The same-start comparison puts the gain at 1.23–1.56 present calls/s. The worker still needs to resolve dependencies before each packet is ready. DXGI returned no usable display IDs in the paired runs, and a follow-up desktop-duplication trace opened the primary output but observed no desktop frames during its sampling window.

#### Tracking byte differences in the snapshot worker

The private worker built a byte mask for each referenced page on its first comparison. It cleared mask bits as it copied the corresponding updates and invalidated a page when an immediate update could change the replay state. A standalone check matched `memcmp` in 120,000 randomized comparisons, including edits, copies and ranges crossing page boundaries.

Four 1× Vulkan Dock runs alternated the mask and the ordinary comparisons. They started on the same guest tick and matched all 239 shared packets, all 240 framebuffer checksums in each render lane, 555 player samples and at least 18.25 seconds of aligned DSP audio.

| Snapshot comparison | Worker resolve and publish time | Guest speed during capture | Successful present calls/s | Input deadlines missed |
| --- | ---: | ---: | ---: | ---: |
| Ordinary ranges | 1,157–1,163 ms | 87.38–87.66% | 152.01–152.82 | 147–168 |
| Byte masks | 958–982 ms | 85.82–87.33% | 149.13–151.85 | 166–182 |

The masks reduced precise byte comparisons from 6.38 million to 347,482 and shortened the worker stage by 181–205 ms. Both pose buffers arrived about 0.6–0.9 ms sooner at the median. The complete pipeline still missed more input deadlines overall. DXGI returned no usable displayed-frame IDs. The private live benchmark continues with ordinary comparisons to measure playback overhead independently.

#### Servicing only due timing events in pose replay

The private pose renderers tested skipping the scheduler after a graphics command group while its countdown still had time remaining. They continued to service due events and synchronize at packet end. The one candidate that started on the same guest tick as both controls matched all 239 packets, all 240 framebuffer checksums per lane and all 240 timing stamps in each pose lane. The other candidate started one guest frame earlier. All four runs matched 555 player samples and 18.12 seconds of aligned DSP audio.

| Pose replay scheduler | Guest speed during capture | Successful present calls/s | Observed display IDs/s | 95th-percentile display interval |
| --- | ---: | ---: | ---: | ---: |
| Every command group | 82.15–84.68% | 143.13–147.85 | 141.27–146.12 | 12.12 ms |
| Due events and packet end | 82.70–83.54% | 144.26–146.07 | 142.40–144.32 | 12.12 ms |

DXGI again returned display data on the 165 Hz main monitor. It observed 650–651 of 659 submitted IDs per run. The pacing results overlapped, and the ordinary scheduling path remains the baseline.

#### Removing repeated indexed transform reads from snapshot capture

The private producer reused an indexed transform range once it had added that range to the packet's immutable snapshot. An immediate memory update cleared the cache so a later read could capture the range again. The two candidate runs skipped about 132,000 read descriptors each. Both matched the 239 packets and 240 framebuffer checksums in each lane of their respective same-start controls. All runs matched 555 player samples and at least 18.17 seconds of aligned DSP audio.

| Starting guest frame | Guest speed, ordinary / cached | Worker resolve and publish, ordinary / cached | Observed display IDs/s, ordinary / cached |
| --- | ---: | ---: | ---: |
| Earlier | 87.03% / 87.51% | 1,138 / 1,137 ms | 150.00 / 150.38 |
| Two fields later | 83.72% / 79.75% | 1,172 / 1,221 ms | 144.76 / 138.56 |

All four runs had a 12.12 ms 95th-percentile display interval. The reduction in descriptors had no repeatable pacing benefit. The benchmark keeps the ordinary capture path.

#### Matching late presents to completed frames

A post-run analysis matched each compositor submission to its source frame in eight Dock runs with usable DXGI data. Of 1,453 gaps longer than 1.5 refresh periods between successive software submissions, 1,445 coincided with the next frame completing too late to meet the next refresh deadline under a 0.75 ms submission allowance. Frame completion was taken from the XFB timestamp before publishing the image to the shared buffer. This identifies source delivery as the recurring limit in the measured path.

Replaying those completion timestamps against a fixed 165 Hz schedule would require starting about 0.59–1.04 seconds after the first original frame was ready to avoid all input gaps over this four-second sample. The calculation assumes a fixed refresh clock and models input availability only. Additional buffering would defer the gaps in a session where the game continues to run below its original speed. A live buffer-depth comparison could not initialize after the 165 Hz display stopped appearing in the Windows session.

An offscreen follow-up kept the native producer on Vulkan and alternated the two pose renderers between Vulkan and Direct3D 11. Once a Direct3D shader cache was available, all four runs completed. Vulkan sustained 86.31–86.44% guest speed and Direct3D sustained 84.10–85.87%. Median packet-to-pose time was 10.52–10.85 ms on Vulkan and 10.49–11.00 ms on Direct3D. Both same-start comparisons matched all 239 packets, all 240 native framebuffer checksums and every replay tick. Direct3D differed from the Vulkan reference on 131 and 133 framebuffer checksums in the two pose lanes. All four runs matched 555 player samples and at least 18.23 seconds of aligned DSP audio. Vulkan remains the reference for this prototype.

#### Steady-state cost over 480 Dock frames

Six offscreen 1× Vulkan runs alternated native framebuffer capture, native framebuffer capture with graphics command packets, and both pose renderers consuming those packets. The 480-frame window covers about eight seconds of guest time. The second column covers the whole window. The third starts after the first 60 original frames.

| Concurrent work | Guest speed over 480 frames | Guest speed after the first 60 |
| --- | ---: | ---: |
| Original framebuffer capture | 100.03% | 99.99–100.03% |
| Framebuffer and graphics command capture | 92.25–92.72% | 93.71–94.09% |
| Capture and both pose renderers | 87.22–88.08% | 88.67–90.02% |

Startup explains part of the slowdown. In the last 60 frames, capture alone reached 99.32–99.43%, and capture with the pose renderers reached 90.69–94.25%. After the first 60 frames, the two rendered poses took 10.34–10.56 ms at the median and 12.81–14.25 ms at the 95th percentile from packet enqueue. The same-start comparison with and without pose rendering matched all 479 command packets and 480 native framebuffer checksums. Across the six runs, all common native framebuffer checksums, 555 player samples and at least 17.84 aligned seconds of DSP audio matched. The runs measured throughput with output offscreen. The 165 Hz monitor was unavailable during this test.

The private pose renderers also tested reusing the Vulkan submission that already completed the XFB readback. Both candidate runs skipped 480 additional presentation submissions per lane. The same-start candidate matched all 479 command packets and all 480 framebuffer checksums and replay timestamps in each pose lane. All four runs matched 555 player samples and at least 18.14 seconds of aligned DSP audio. Across both orders, the standard path held 91.45–92.15% guest speed and the candidate held 91.21–91.84%. The 95th-percentile packet-to-pose times overlapped at about 12–13 ms. The baseline retains its existing submission timing.

#### Aligning Dock capture starts and testing shared memory initialization

The initial steady-state runs started up to four guest frames apart because the automation thread polled the guest clock every 50 ms. The private recorder now arms in advance and uses the guest timestamp of a completed XFB to start on the same frame. Four repeated 480-frame runs started at guest tick 48,787,323,432. They matched all 479 command packets and every framebuffer checksum and replay timestamp in the original and pose lanes, all 555 player samples and at least 18.05 aligned seconds of DSP audio.

Two runs initialized every page of the 1.55 GiB of command and image mappings before launching the game, at a cost of 419–423 ms. The initialized runs sustained 89.25–91.52% guest speed, versus 90.65–92.02% for the ordinary on-demand mappings. Packet-to-pose latency after the first 60 frames was similar. The benchmark retains the aligned capture start and allocates mapping pages on demand.

#### Reusing shared command slots across the Dock capture

The private command transport reuses 16 slots and waits for both pose renderers to acknowledge an older packet before overwriting it. The command-slot mapping shrank from 960 MiB to 32 MiB. A standalone test held one reader at the first packet while the writer wrapped, then verified that both readers recovered all 479 packets in order.

| Command storage | Worker resolve and publish time | Guest speed over 480 frames | Median packet-to-pose time | 95th-percentile packet-to-pose time |
| --- | ---: | ---: | ---: | ---: |
| One slot per packet | 2,200–2,252 ms | 89.55–91.67% | 9.94–10.28 ms | 12.19–12.85 ms |
| 16 reusable slots | 2,008–2,040 ms | 91.64–92.23% | 9.22–9.33 ms | 10.98–11.92 ms |

All four runs started on the same guest tick and used the same packet digest instrumentation. All 479 packet digests and sizes matched, along with 480 framebuffer checksums and timing stamps per lane, 555 player samples and at least 17.84 aligned seconds of DSP audio. Both readers acknowledged the final packet in both reuse runs. The measured latency applies after the first 60 original frames. The image mappings still use one slot per frame. The transport is private and the run was offscreen, so display pacing at 165 Hz remains unverified with this change.

#### Reusing shared framebuffer slots

The private display transport now has a version with 24 slots per lane. The reader releases an image after copying it for presentation, or releases older images that the output schedule skips. The framebuffer mapping shrank from about 630 MiB to 31.5 MiB. Tests held the reader back until the first wrap, exercised the 165 Hz selection order across all three lanes, and verified that a producer waiting for a slot exits when its reader closes the mapping.

| Framebuffer storage | Guest speed over 480 frames | Guest speed after the first 60 | 95th-percentile packet-to-pose time |
| --- | ---: | ---: | ---: |
| One slot per frame | 91.56–91.79% | 93.38–93.39% | 11.29–11.74 ms |
| 24 reusable slots per lane | 92.24–92.30% | 93.80–93.99% | 10.98–11.41 ms |

All four offscreen Vulkan runs used reusable command slots, the same starting tick, and a reader that hashed every byte of each framebuffer. They matched 1,440 full-image checksums across the three lanes, all 479 command packet digests, every sampled replay timestamp, 555 player samples and at least 18.09 seconds of aligned DSP audio. Framebuffer reuse reduced mapped storage by 95% and improved the measured game speed by less than one percentage point. The 165 Hz monitor was unavailable for this test.

The next offscreen comparison skipped explicit framebuffer readback for the 77 pose images the fixed 165 Hz selector would discard. The pose renderers still decoded the graphics packets and maintained render state. All four runs matched the 1,363 captured full-image hashes, including every original frame and the selected poses. They also matched every packet digest, 555 player samples and at least 18.12 seconds of DSP audio. After the first 60 frames, guest speed was 94.11–94.18% with selective readback and 94.06–94.25% with readback for every pose. The private baseline keeps readback for all poses because the measured speed and latency ranges overlapped.

An aligned wait trace compared native framebuffer capture with the complete three-renderer workload. Original capture held 100.00% guest speed. The full workload held 92.25% and took 671 ms longer to finish the same 480 frames. Measured native GPU fence waits rose from 341 to 376 ms, including waits inside readback. The original capture logged 1,389 ms in throttle sleeps of at least 0.1 ms, and the full workload logged zero sleeps above that threshold. These are overlapping timing scopes from one pair. They identify the loss of frame headroom and leave most of the slowdown outside the measured native GPU fence waits. Both runs matched all 480 native checksums, 555 player samples and 18.19 seconds of aligned DSP audio.

#### Appending contiguous GX commands in the decoder

A separately instrumented 480-frame run recorded a median of 37,168 command callbacks and 933 copy batches per frame after excluding the bootstrap and shutdown. This showed that most callbacks only extended a batch that was already open. Per-callback timing reduced guest speed to 87.59%, so the speed comparison ran without that instrumentation.

The private recorder now tries to extend the existing byte span inside the live decoder. The original recorder handles gaps, display-list boundaries and frame transitions. Both the ordinary and inline paths used reusable command and image slots and the same full-image and packet digest checks.

| Command path | Guest speed over 480 frames | Guest speed after the first 60 |
| --- | ---: | ---: |
| Recorder call for each command | 92.20–94.34% | 94.05–96.05% |
| Extend contiguous spans in the decoder | 93.99–96.10% | 95.75–97.92% |

The inline path improved capture speed by 1.76–1.79 percentage points in the two opposite-order pairs. All four runs started on the same guest tick and matched the 1,440 full-image hashes, 479 command packet digests, all sampled replay timestamps, 555 player samples and at least 18.17 seconds of aligned DSP audio. This measures offscreen throughput on the Dock replay.

#### Recycling the producer's command buffers

The private capture worker returns each command buffer after publishing its packet. The producer can use that buffer on a later frame. Both candidate captures reused a buffer 477 times and grew a buffer in the handoff path once. The change was compared on top of inline command span recording.

| Producer command buffers | Guest speed over 480 frames | Guest speed after the first 60 |
| --- | ---: | ---: |
| Ordinary handoff | 95.25–95.61% | 97.21–97.22% |
| Return and reuse | 96.80–96.89% | 98.46–98.55% |

The two opposite-order comparisons improved capture speed by 1.19–1.64 percentage points. The four same-start runs matched all 1,440 full-image hashes, 479 command packet digests, every sampled replay timestamp, 555 player samples and at least 18.36 seconds of aligned DSP audio. The workload still ran offscreen. Its startup and the remaining slowdown need evaluation on the live display path and through scene changes.

A final same-start pair disabled the full-image and packet hashing instrumentation. Inline span recording and buffer reuse together raised overall guest speed from 95.41% to 97.26%. After the first 60 frames the comparison was 97.14% and 98.94%. The runs matched all 480 sampled framebuffer checksums per lane, replay timing, 555 player samples and 18.52 seconds of aligned DSP audio. This pair still ran offscreen and preserves the separate requirement to measure physical 165 Hz output at normal game speed.

#### Streaming the elevator transition into Heliport

The private native runner captured 480 source frames around the elevator cutscene and Heliport transition while two independent Vulkan renderers replayed the graphics stream. The original 2 MiB slot limit failed at the first large transfer, which needed 3.74 MiB. An 8 MiB limit reached Heliport and then failed on a packet that needed 8.10 MiB. Raising the limit to 16 MiB allowed both readers to complete the route. The command mapping retained its 16 reusable slots.

The private transport then reserved address space for the larger slots and committed backing pages as each slot grew. The transition used 34.5 MiB of committed command storage out of 256 MiB reserved. A standalone test verified that both readers received an update larger than 8 MiB while the writer waited for a deliberately delayed reader at the first wrap.

The three completed runs captured 130 source frames before the Heliport boundary and 350 from that boundary onward. They matched all 479 packet digests, all 1,440 full framebuffer hashes, all 960 pose replay timestamps, 201 Heliport player samples and at least 64.76 seconds of aligned DSP audio. Native XFB timestamps differed by up to 3.46 ms between runs. The guest clock sustained 97.88–98.60% of its normal speed over the capture. This was an offscreen transport and timing check. The two pose lanes differed on 65 frames before Heliport and none after the room boundary in this window.

A separate matched pair started at the Heliport gameplay checkpoint and replayed the same movement input. Both held 100.07% guest speed across the 480-frame offscreen capture. The two pose lanes produced different full images on 473 of 480 source frames in each run. The runs matched 1,440 image hashes across configurations, all packet digests and replay timestamps, 555 player samples and 17.06 seconds of aligned DSP audio. With on-demand allocation, the command mapping used 14.3 MiB of committed pages during this replay.

#### Modeling refresh deadlines from offscreen captures

The frame-readiness benchmark uses the native XFB guest ticks for the original timeline and places the two pose renders at one-third and two-thirds of each interval. Use `--pose-count 1` for a trace with the original images in lane 0 and one render per interval in lane 1. The benchmark places that render at the midpoint. It selects the nearest rendered pose for each refresh and uses the timestamp when the shared-image reader first observed it. The model reserves 0.75 ms ahead of each refresh for submission. A late image keeps the previous image on screen in the simulation. Full-image hashes count changes between consecutive images separately from missed input deadlines. The calculation models available frames and leaves DXGI scanout and input-to-display latency to the physical display benchmark.

Run `python scripts/benchmark_frame_readiness.py PATH_TO_TRACE --first-sequence 60 --refresh-hz 165 --buffer-ms 50` against a private compositor trace. Its records are `image,LANE,SEQUENCE,WIDTH,HEIGHT,STRIDE,HASH` and `ready,LANE,SEQUENCE,GUEST_TICK,SOURCE_US,OBSERVED_US`. The timestamps share a monotonic host clock. Lane 0 is the native image, and lanes 1 and 2 contain the two renders leading up to that source frame.

Use `--refresh-hz 120000/1001` to match the 119.88 Hz target exactly. The benchmark accepts integer, decimal and fractional rates and uses integer arithmetic to select frames on the guest timeline.

The image audit counts source intervals with at least one pose image that differs from both neighboring native images. It also counts intervals where both pose images differ from the native images and from each other. `intervals_with_pose_matching_next_original` counts intervals where a pose matches only the following original, which could show that image early. The audit uses the full source interval even when the simulated refresh schedule selects only one of its poses. `--timing-only` omits the audit.

Add `--timing-only` for a trace with readiness records alone. This measures missed input deadlines and the required buffer while leaving out image-change counts.

Use `--min-distinct-pose-coverage 95` on a replay with continuous motion to require all configured intermediate images to differ from both neighboring original images and from one another in at least 95 percent of source intervals. The benchmark prints its measurements and exits with status 1 when the trace falls below the requested coverage. Select a threshold for the scene's expected motion and record image hashes for this check.

Add `--attribute-misses` to identify whether each missed deadline came before the corresponding native framebuffer was produced, during the command and pose pipeline, or while the reader was waiting to observe an already-complete frame. A late native timestamp may reflect competition for CPU time, guest execution, graphics work or synchronization.

Add `--report-source-gaps` to report the longest interval between native framebuffer publications and the interval with the greatest excess of wall time over guest time. With image hashes, it also reports the longest native interval with matching pictures and the longest with different pictures. The benchmark compares adjacent originals in the selected frame range, so a held picture can span several reported intervals.

| Offscreen replay | Modeled buffer for every 165 Hz deadline | Buffer when the model starts at frame 60 | Image changes after frame 60 with all input ready |
| --- | ---: | ---: | ---: |
| Dock movement | 494.45 ms | 312.42 ms | 1,136 of 1,153 intervals |
| Heliport movement | 124.97 ms | 42.08 ms | 1,142 of 1,153 intervals |

With a 50 ms buffer after frame 60, Heliport met every modeled deadline at 120, 144 and 165 Hz. The Dock accumulated a backlog throughout the same window. In a separate four-run Dock sequence with faster full-image hashing, using the shader caches saved from a completed Dock replay improved guest speed from 92.95–93.66% to 94.17–94.90%. The required modeled buffer after frame 60 dropped from 428–478 ms to 315–346 ms. All four runs matched the 1,440 full-image hashes and all timing stamps, 555 player samples and at least 18.26 aligned seconds of DSP audio. The Dock still needs source work reduction to hold the original game clock with low delay.

#### Reusing vertex index bounds for identical display lists

The private recorder retained min and max vertex indices from previous uses of a display list. It reused a result only after a byte-for-byte match against the immutable display-list copy and a matching component layout. Both trials reused 9.35 million bounds and rescanned 3.91 million other components. They matched the controls on all 479 packet digests, all 1,440 full-image hashes, replay timing, 555 player samples and at least 17.96 aligned seconds of DSP audio.

The first pair improved capture speed from 91.06% to 94.40%. The reverse-order pair reached 95.56% with the cache and 96.27% with the ordinary scans. Modeled buffering after the first 60 frames dropped from 677 to 342 ms in the first pair and increased from 259 to 274 ms in the reverse pair. A Heliport control and cache run both held about 100.07% guest speed and matched all packet digests, 1,440 framebuffer hashes, replay timing, 555 player samples and 17.04 seconds of aligned DSP audio. The live baseline keeps the ordinary bounds scan because the gain did not repeat.

#### CPU and GPU utilization during Dock gameplay

Three private 4× Vulkan runs used the 75 Hz secondary display, an Intel Core i5-11400 with 12 logical CPUs, and an RTX 3060 Ti. Another game remained active on the system. Windows measured CPU time for individual runner threads and sampled per-process and system-wide 3D engine utilization. These runs measured utilization and renderer throughput. They did not measure 165 Hz output.

| Render mode | Rendered frames/s | Guest speed | Runner CPU time in logical CPUs | Guest CPU thread | Game 3D engine mean / sampled peak | System 3D engine mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original cadence | 57.56 | 96.04% | 1.08 | 72.79% of one logical CPU | 11.38% / 14.44% | 33.72% |
| Adaptive, 120 FPS target | 62.09 | 98.81% | 1.08 | 73.85% of one logical CPU | 13.18% / 15.71% | 32.88% |
| Fixed extras, 120 FPS target | 41.38 | 48.24% | 0.93 | 43.14% of one logical CPU | 2.45% / 5.98% | 86.42% |

The original and adaptive runs finished the route. The fixed-cadence run missed the end of the input sequence in the measurement window. It recorded 6.78 seconds waiting on GPU fences in a 13.80-second window, compared with 0.90 seconds in 13.85 seconds at original cadence and 1.18 seconds in 17.81 seconds for the adaptive run. The mixed background workload prevents attributing that slowdown to the draw policy alone. The low per-process GPU utilization alongside long synchronization waits shows why aggregate utilization cannot identify the limiting step. The main-monitor target is 165 new frames per second at the original game clock, with approximately 6.06 ms between displayed frames.

#### Dock command capture and renderer thread cost

In a private four-run comparison at 1× Vulkan, compiling the snapshot loop without the optional equality caches took 2.00–2.04 seconds to resolve reads over 480 source frames. The ordinary loop took 1.89–2.05 seconds in the two controls, with the same 12.34 million precise comparisons. Starting at frame 60, the specialized loop took 513–564 ms of modeled buffering at 165 Hz and the control took 192–515 ms. The baseline keeps the ordinary loop. All four runs matched the 479 command packet digests, all 1,440 full-image hashes, replay timing, 555 player samples and at least 18.14 aligned seconds of DSP audio.

A separate run with original framebuffer capture alone held 100.01% guest speed after frame 60 and used 0.94 logical CPUs. With recording and both pose renderers active, four replays held 90.87–91.61% in the same guest interval. Windows reported 1.25–1.31 logical CPUs of producer work, including 0.35–0.38 for the video thread and 0.23–0.26 for the snapshot worker. Each pose process used 0.25–0.30 logical CPUs. Lowering pose process priority moved the two guest-speed results in opposite directions relative to the paired controls. All four replays matched packet digests, full-image hashes, replay timing, sampled player state and at least 18.06 aligned seconds of DSP audio. The game clock slowed while this pipeline used less than two logical CPUs in aggregate.

For those four runs, the 95th-percentile delay from frame production to reader observation was 14.69–15.16 ms across the three lanes. The capture reader sleeps for 1 ms when it finds no ready frame, and the measured delays exceed two 165 Hz refresh intervals. Those observation timestamps enter the deadline model along with the slowdown of the producer.

#### Waking the compositor when a frame is published

The private shared-image producer now signals a Windows auto-reset event after storing a frame and publishing its sequence number. The compositor checks all three lanes before waiting again. A single signal can cover several available frames. The delayed-reader, 165 Hz frame selection and reader-shutdown checks all passed with reusable slots and event wakeups.

In two opposite-order pairs on the same 1× Vulkan build, the 95th-percentile delay from frame production to reader observation fell from 14.63–15.25 ms across the three lanes to 0.17–0.20 ms. The event runs ran at 91.12–92.61% guest speed after frame 60 and the polling controls ran at 92.61–92.80%. All four runs matched 479 command packet digests, 1,440 full-image hashes, replay timing, 555 player samples and 18.16 aligned seconds of DSP audio.

The modeled buffer for all Dock refresh deadlines at 165 Hz was 582–709 ms with the event and 581–592 ms with polling. The producer's sustained time deficit was larger than the compositor delay that the event removed. These were offscreen captures, with no hardware scanout measurement.

#### Isolating the Dock command recorder from pose rendering

Two 480-frame captures ran without pose renderers, with one full-pipeline replay between them. The capture-only harness reserves a fixed slot for each packet and commits only the pages it writes. The full pipeline reuses slots after the pose readers retire them, so this comparison includes the transport difference. Both capture-only runs produced 479 matching command digests at 94.16–94.38% guest speed after frame 60. The full pipeline measured 90.96%. All three runs matched the 480 native framebuffer checksums, 555 player samples and at least 18.19 aligned seconds of DSP audio.

The capture-only runs used 0.37–0.39 logical CPUs on the producer's video thread and 0.26–0.30 on its snapshot worker. In the original-framebuffer run, the video thread used 0.21 and the game held 100.01% guest speed. The gap is present with no pose rendering, which puts recorder work on the critical path for the Dock benchmark.

#### Packing the Dock recorder's pending reads

The compact recorder stores each pending read in 16 bytes instead of 20. It keeps the original address, command position and immediate offset. The remaining word stores the size and update flags. The existing main-RAM bounds check still rejects oversized reads. A standalone check preserved the fields and range decisions across the boundary cases and one million randomized inputs.

Two opposite-order capture-only pairs used the same 480-frame Dock replay at 1× Vulkan. After frame 60, compact records held 95.83% and 94.72% guest speed, compared with 94.71% and 93.11% for the paired controls. Worker resolve time fell by 18–20 ms per capture. The four runs matched all 479 packet digests, 480 native framebuffer checksums, 555 player samples and 18.28 aligned seconds of DSP audio.

With both pose renderers and full-image audits active, guest speed was 92.19% with compact records and 92.20% with the ordinary layout. The pair matched all 1,440 full-image hashes, packet digests, replay timestamps, player samples and 18.05 aligned seconds of DSP audio.

Two further paired runs collected the reader's observation timestamps with the packet and full-image audits disabled. Compact records raised guest speed from 91.19% to 92.83% and from 90.28% to 92.95% after frame 60. The 165 Hz model's required buffer fell from 699–777 ms to 557–564 ms. The four replays matched all 1,440 sampled image checksums and replay timestamps, 555 player samples and at least 17.93 aligned seconds of DSP audio. The production deficit still exceeds the model's 50 ms test buffer.

At Heliport, the ordinary and compact layouts held 100.15% and 100.11% guest speed after frame 60, respectively. Both met all 1,154 modeled 165 Hz refresh deadlines with a 50 ms buffer. The minimum modeled buffer grew from 26.23 to 41.43 ms in this pair. All 479 packets, 1,440 full-image hashes, replay timestamps, 555 player samples and 17.08 aligned seconds of DSP audio matched. The compact layout is available in the private benchmark. These offscreen results leave physical 165 Hz output and longer gameplay coverage open.

#### Expiring cached snapshot comparisons by generation

The private snapshot worker tested advancing a generation when an immediate read can replace bytes in the replay shadow. Each cache key contains its generation and the full range. The worker clears the table before reusing a generation. The previous cache cleared the table after every immediate update.

In five capture-only Dock runs, the generation cache avoided the same 3.51 million repeat comparisons as the previous cache. Total resolve time over 479 packets was 1.80–1.85 seconds with generations, 2.52 seconds when clearing on every immediate update, and 1.90–1.91 seconds with no cache. The two generation runs held 98.77% and 100.99% guest speed after frame 60. The no-cache runs held 99.96–100.50%, so the worker savings did not establish a repeatable game-speed gain. All five runs matched 479 packet digests, 480 native framebuffer checksums, 555 player samples and at least 18.59 aligned seconds of DSP audio.

#### Recording vertex dependencies together for each primitive

The private recorder now has a path that reads the current graphics registers and command position once per primitive. It appends the ordered vertex dependencies directly to the compact pending-read buffer. This path applies to the cached vertex layout when the dependencies all use the frame-boundary snapshot. The existing path handles sparse index ranges, display-list bounds reuse and instrumentation.

Two opposite-order pairs used the same executable and checkpoint with both pose renderers at 1× Vulkan. All four runs matched 479 command packet digests, 1,440 full-image hashes, replay timestamps, 555 player samples and at least 18.05 aligned seconds of DSP audio.

| Recorder | Guest speed after frame 60 | Required buffer for all modeled 165 Hz deadlines |
| --- | ---: | ---: |
| Per-component recording | 90.21–90.44% | 763–783 ms |
| Per-primitive recording | 93.34–93.60% | 504–530 ms |

The matching Heliport pair held 100.27% and 100.31% game speed after frame 60. Both met all 1,154 modeled 165 Hz deadlines with a 50 ms buffer. The pair matched 479 command packets, 1,440 full-image hashes, replay timing, 555 player samples and 17.04 aligned seconds of DSP audio. The Dock's measured frame supply still fell behind the original game clock. These results measure the offscreen pipeline and frame readiness.

#### Heliport presentation on the 165 Hz primary monitor

The 480-frame Vulkan capture and two geometry renderers drove a live Direct3D 11 compositor window on the 2560 × 1440 primary monitor. Four runs each submitted 1,320 frames at 154.92–156.72 present calls per second without an input missing its scheduled submission. The two intermediate poses produced different checksums in 457 of the 480 captured frames per run. The native producer held 94.50–97.32% game speed after frame 60. The replays matched all 555 sampled player states and at least 16.48 aligned seconds of DSP audio.

DXGI reported a 165.001 Hz refresh rate and observed 305–313 distinct presentation IDs per run, or 35.91–36.85 per second. The 95th-percentile interval between observed IDs was about 36.36 ms. VSync did not materially change the observed rate. A whole-window visibility check rejected every sample in two desktop-capture attempts, including a repeat that raised the small test window without activating it. A follow-up encoded submission IDs in a small test marker, but the desktop capture did not detect a valid marker in any of 196 samples. These runs establish frame supply and successful submissions. They leave the actual displayed frame rate unverified.

The follow-up found other windows overlapping the capture region. Moving the same prototype to a 384 × 336 corner window above those surfaces, without activating it, let Windows desktop capture read the frame IDs from a small pixel marker. In the first visible run it read 770 distinct IDs over 4.99 seconds, or 154.05 frames/s, while DXGI observed 154.60 IDs/s. That run missed 92 input deadlines, all in the first half. The following two VSync runs used the same corner window and compared pacing from the swap-chain event with the software timer.

| Pacing | Desktop capture, distinct frames/s | DXGI observed IDs/s | Late inputs | Guest speed after frame 60 |
| --- | ---: | ---: | ---: | ---: |
| Swap-chain event | 161.85 | 158.97 | 0 | 99.62% |
| Software timer | 162.04 | 158.98 | 0 | 100.22% |

Each desktop sample covered 4.99 seconds with no skipped IDs between its first and last observed frame. The 95th-percentile gaps between desktop frame changes were 7.25–7.33 ms. The two runs matched all 555 sampled player fields and 17.05 aligned seconds of DSP audio. Median source age was 173 ms with the swap-chain event and 213 ms with the timer. This verifies live delivery close to 165 FPS in a window at Heliport. Fullscreen delivery, a 165 FPS lock and sustained results across gameplay remain open.

A second visible swap-chain pair toggled the VSync flag on the same executable. It delivered 161.65 frames/s with VSync off and 161.21 with it on. Both ran at about 99.5% guest speed and matched all 555 player samples and 16.89 seconds of aligned DSP audio. The off run had zero late inputs, and the on run had five. Changing the VSync flag alone did not close the gap to 165 FPS. Windows denied the ETW session at the current privilege level, so the display measurements use verified desktop pixel markers and DXGI feedback.

#### Monitor-sized Heliport presentation

The compositor used the same rendered inputs, VSync and swap-chain wait for two pairs that alternated the small corner window with a 2560 × 1440 borderless window. Both fullscreen runs used a swapchain matching the primary monitor. Desktop capture measured 162.06–162.27 distinct frames/s over 4.99 seconds with no skipped submission IDs. The corner runs reached 160.66–161.65. Fullscreen submitted all 1,320 frames in each run without missing an input deadline and held 100.64–101.07% game speed after frame 60. The paired runs matched 555 player samples and at least 16.96 aligned seconds of DSP audio. This scales the final compositor to the monitor while the game and pose renderers still render at 1×.

Two more fullscreen pairs started presentation when either four or eight sets of source frames were buffered. Reducing startup depth from eight to four lowered median source age from 286 to 221 ms in one pair and from 174 to 166 ms in the reverse pair. The eight-frame runs had zero late inputs. The four-frame runs had zero and 30, respectively. Desktop capture measured 159.64–162.09 distinct frames/s. Both pairs matched all 555 player samples and at least 16.99 aligned seconds of DSP audio. A smaller startup buffer alone did not establish low-latency delivery across repeats.

Four fullscreen runs kept eight sets buffered and compared the sequential schedule with a schedule that follows elapsed host time. The latter could advance past one presentation slot per refresh when the next frame was ready. It skipped 25 of 1,320 scheduled source slots in each run. Median source age fell from 250 to 188 ms in the first pair and from 217 to 207 ms in reverse order. All four displayed 162.01–162.07 distinct frames/s during the sampled window, met every source deadline and matched 555 player samples and at least 16.99 aligned seconds of DSP audio. This measures the age of the staged image at submission. Controller-to-display latency remains unmeasured.

A further pair restricted the skips to intermediate poses in one run. It kept the same 439 scheduled ordinary images as the sequential reference and skipped 25 intermediate slots. The unrestricted comparison kept 431 ordinary images. Both delivered about 162 distinct frames/s, met every source deadline and matched 555 player samples and 16.94 aligned seconds of DSP audio. Median source age was 172 ms with the restriction and 198 ms without it. This single pair verifies that preserving ordinary frames is compatible with catching up in the tested scene. It leaves the motion quality of individual skipped poses and performance on longer routes open.

#### Monitor-sized Dock presentation

Three 960-frame Dock replays used the same 1× Vulkan producer, two Vulkan pose renderers and the 2560 × 1440 Direct3D 11 compositor on the primary display. The two runs with the synchronized 200,000-cycle GPU lead limit bracketed an ordinary-scheduling run. Presentation started after eight sets of source frames were ready. The compositor used VSync and a waitable swapchain, and could drop an intermediate pose to catch up to elapsed host time.

Across frames 480–959, the ordinary run held 100.01% game speed and displayed 162.01 distinct frames/s, with a 6.65 ms 95th-percentile display interval and zero missed source deadlines. DXGI measured a 165.001 Hz refresh rate. The ordinary run matched 554 of 555 sampled player states against the first synchronized run and matched 26.93 aligned seconds of DSP audio. One actor word differed at field 188, which was also the first difference in earlier offscreen comparisons.

The synchronized runs held 73.64–84.30% game speed in the same segment and displayed 84.53–95.46 distinct frames/s. Their 95th-percentile display intervals reached 24.15–25.01 ms. Across each whole replay the scheduler discarded 786–800 intermediate slots and still missed 827–844 source deadlines. Both synchronized runs matched all 555 player samples and 25.53 aligned seconds of DSP audio. The ordinary run establishes sustained high-refresh delivery for this route with the tested graphics settings. The gameplay difference, the synchronized producer's slowdown and the gap to a measured 165 FPS remain open.

Two further synchronized runs required the pending intermediate frame's source timestamp to be at least two target refresh periods old before discarding it. They bracketed one repeat with the original catch-up rule. The new rule discarded two to three slots over the whole replay, compared with 797 in the control. All three submitted the same 881 scheduled original frames in the same order.

| Catch-up rule | Displayed FPS, frames 480–959 | 95th-percentile display interval | Median source age at submission | Guest speed |
| --- | ---: | ---: | ---: | ---: |
| Elapsed host time, one run | 93.13 | 24.23 ms | 4.2 ms | 82.16% |
| Elapsed host time and two refreshes of source backlog, two runs | 138.56–140.34 | 12.29–12.36 ms | 7.0–7.3 ms | 83.98–85.05% |

All three matched 555 player samples and at least 25.85 aligned seconds of DSP audio. The rule recovers already-rendered poses during a shortage. Each run still missed at least 800 scheduled source deadlines across the whole route, and the small difference in game speed leaves the synchronized producer bottleneck open. The private compositor now has a catch-up option that requires a source backlog.

A three-run ordinary-scheduling comparison varied the waitable swapchain between one queued frame with two buffers and two queued frames with three buffers. Both configurations used the backlog rule. In frames 480–959 the two one-frame runs displayed 159.64 and 161.88 frames/s. The two-frame run displayed 156.79 and held 96.81% game speed in that segment. All three had one or two actor-state differences against the synchronized reference. The two-frame run matched 26.93 aligned seconds of DSP audio, and both one-frame runs differed from about 15.66 seconds. The gameplay effect of queue depth remains unresolved.

A six-second synthetic test removed the guest and pose renderers and repeatedly presented a ready image through the same monitor-sized DXGI path. A marker distinguished each submission. Over five seconds of desktop capture per queue setting, the one-frame and two-frame paths delivered 162.04 and 162.03 frames/s, respectively. Every sampled frame ID was consecutive. This isolates the roughly 162 FPS rate to the tested Windows presentation path even with a ready image every time. The experiment retains the one-frame queue.

Five longer synthetic runs sampled the same borderless output at 2560 × 1440 for 11 seconds each. DXGI reported 165.000–165.001 Hz in all five. Every path delivered consecutive submission IDs in the sampled window. The draw-and-submit call took a median 6.144–6.145 ms in the four waitable-swapchain runs, including the run with tearing permitted. The direct vertical-blank wait produced 161.77 frames/s. The private compositor keeps the existing vertical-sync and waitable-swapchain settings. [DXGI variable refresh support](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/variable-refresh-rate-displays)

| Swapchain timing | Displayed FPS | 95th-percentile display interval |
| --- | ---: | ---: |
| Waitable swapchain, vertical sync | 162.02 | 6.797 ms |
| Waitable swapchain, 165 Hz software timer, vertical sync | 162.02 | 6.756 ms |
| Waitable swapchain, 165 Hz software timer, immediate present | 162.02 | 6.698 ms |
| Waitable swapchain, 165 Hz software timer, immediate present with tearing allowed | 162.03 | 6.714 ms |
| Output vertical-blank wait, immediate present | 161.77 | 6.747 ms |

A read-only NVIDIA driver query found a global **Max Frame Rate** value of **162** on the 165 Hz test system. The global profile also reported forced vertical sync. The synthetic compositor, Dock compositor and game runner executable names had no separate application profiles. The configured cap accounts for the approximately 162 FPS result across the five presentation modes. The earlier measurements remain representative of that driver configuration. Validating 165 delivered frames per second requires a test configuration that permits that rate. [NVIDIA driver settings definitions](https://github.com/NVIDIA/nvapi/blob/51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e/NvApiDriverSettings.h)

After the maintainer disabled the global cap, the query reported a **Max Frame Rate** value of **0**. The synchronized Direct3D 11 test compositor ran in a 368 × 297 client area on the 2560 × 1440 primary monitor. Desktop duplication verified 1,814 distinct submitted frame IDs at 164.93 frames/s across 10.99 seconds, with no skipped IDs and a 6.65 ms 95th-percentile interval. This validates the display path with synthetic input. The live game still needs to supply new frames at that rate.

A subsequent windowed Cargo Dock test used that primary monitor, a 1× Vulkan native producer, two independent Vulkan pose renderers and the Direct3D 11 compositor. With ordinary GPU scheduling and standard FIFO writes, the compositor submitted 2,641 frames at 128.20 submissions/s. DXGI returned 1,802 distinct displayed IDs at 87.48 per second on the measured 165.001 Hz refresh clock. The 95th-percentile interval between observed IDs was 18.18 ms. The API can miss display IDs between observations. The median age from source capture to submission was 497 ms. Late guest speed fell to 77.84%, with 4.69 seconds in FIFO flush waits. Only 187 of 555 sampled player states matched the synchronized offscreen control. All processes exited normally. The measured presentation and gameplay differences leave this configuration unsuitable for release.

An ordinary-scheduling control ran the same producer and pose renderers offscreen. Late guest speed rose to 99.95% and FIFO flush waits fell to 0.26 seconds. The 165 Hz model required a 107.46 ms buffer for every late frame and missed 91 deadlines with 50 ms. Only 188 of 555 sampled player states matched the windowed run. A second windowed run traced every measured CPU-side FIFO flush wait to `CoreTimingManager::Idle`. It spent 4.53 seconds across 602 waits in the late segment and again ran at 77.79% guest speed. DXGI observed 90.61 displayed IDs/s.

A private comparison disabled the wait on guest CPU idle with the same executable and windowed route. The late game clock returned to 100.02% with zero measured flush waits, and the compositor submitted 128.55 frames/s. DXGI observed only 587 of 2,641 submitted IDs in this run, so it does not establish a delivery gain. Only three of 555 sampled player states matched the preceding windowed run. The default idle wait remains in place. Reducing the work that the video thread must finish before releasing the emulated CPU would preserve the timing guarantee while addressing the measured wait.

#### Separating display pacing from new scene images

Two order-reversed main-monitor pairs compared the existing polling wait with the high-resolution Windows deadline timer. DXGI observed 85.80–90.49 displayed IDs/s with polling and 132.30–133.08 with the timer. The 95th-percentile interval between observed IDs fell from 18.18 to 12.12 ms. Median time from source capture to submission fell from 263–394 ms to 1.84–1.99 ms. The timer exposed 1,019–1,040 submissions that waited for a late source frame. Late guest speed reached 79.42–80.04% with the timer and 76.67–77.75% with polling. All four runs matched all 555 sampled player states against the first control and exited normally.

Every pose pass in these four runs reported zero changed matrices. Each high-resolution run showed 959 adjacent changes in the sampled framebuffer checksums, or 48.85–49.22 changes/s, despite the higher rate of displayed IDs. The timer improves delivery of available frames. The current capture replay needs to recover its intermediate poses before it can validate unlocked rendering on the main monitor.

The phase trace placed 91.8–95.7% of the late CPU idle wait inside the video thread's FIFO processing. A follow-up with the high-resolution timer attributed 0.41 of 3.62 seconds of that wait to the XFB readback and another 0.06 seconds to the XFB copy command. The trace measures wall-clock overlap and can include time the video thread was descheduled. XFB readback accounts for a measurable share of this wait, with most of the time elsewhere inside the decoder loop.

#### Recovering intermediate poses in the Dock replay

Swapping only the two pose consumers to the earlier runner left both reporting zero changed matrices. Restoring the earlier native producer while retaining the newer pose consumers recovered changed matrices on 955 of 960 frames in each consumer. The offscreen run held 99.39% late guest speed and needed 184.14 ms of modeled late buffering at 165 Hz. This isolates the pose regression to the producer or its capture data in this comparison.

A primary-monitor repeat used a frame marker read by Windows desktop duplication. The compositor retained the native frames selected by its schedule and skipped 809 intermediate slots to stay close to wall time. In the late segment, desktop duplication observed 105.61 displayed frame IDs/s with a 20.53 ms 95th-percentile interval and 5.2 ms median source age. The two pose consumers again changed matrices in 955 of 960 frames each. The windowed run matched all 555 player samples against the offscreen reference and held 95.93% late guest speed. A separate test that retained all scheduled slots submitted 164.44 frames/s at 98.23% late guest speed, with 189 ms median source age and one differing player sample. DXGI returned no display IDs for that test.

A desktop-captured run retained all scheduled frames with timer pacing. It delivered 162.88 displayed IDs/s in the late segment at 99.70% guest speed, with a 7.44 ms 95th-percentile display interval and 63.7 ms median source age. Both intermediate images differed from the native neighbors and from each other in 468 of 479 late source intervals, based on the sampled framebuffer checksums. The run missed 45 late input deadlines, and only 187 of 555 player samples matched the offscreen reference. This configuration demonstrates distinct intermediate images near the target rate and still diverges from the reference gameplay.

Enabling GPU synchronization with the same timer pacing delivered 132.87 displayed IDs/s late in the route at 80.55% guest speed. Both pose consumers changed matrices in 959 of 960 frames. The synchronized run matched 554 of 555 sampled player states and 31.08 aligned seconds of DSP audio against the earlier-producer offscreen reference. The 162.88 FPS run differed in DSP audio, and the 105.61 FPS run matched 33.64 aligned seconds. The synchronized run spent 3.16 seconds waiting at the CPU lead limit in the late segment.

The working capture's first graphics frame contained 84 model-owner and metadata tag pairs immediately before matrix bindings. The newer producer emitted none. Rebuilding the newer diagnostic runner with the earlier model-owner hook restored all 84 pairs in the first frame. With the same two newer pose consumers, both changed matrices in 959 of 960 frames. The windowed run matched all 555 player samples and 28.87 aligned seconds of DSP audio against the prior windowed run that lacked tags. In the late segment, it delivered 121.46 displayed IDs/s at 73.62% guest speed and spent 4.34 seconds in CPU idle waits. Restoring the tags recovers distinct poses in the newer producer and leaves its timing deficit open.

Linking the earlier FIFO implementation into the rebuilt tagged producer delivered 164.78 displayed IDs/s and 163.16 sampled image changes/s over frames 480–959. Late guest speed was 99.99%, with zero input deadline misses and 88.6 ms median source age. All 555 player samples and 33.48 aligned seconds of DSP audio matched the earlier-producer offscreen reference. The early segment delivered 143.63 displayed IDs/s at 87.96% guest speed. The same build with the newer FIFO implementation delivered 139.24 displayed IDs/s at 85.82% late guest speed and matched 554 player samples and 31.75 seconds of DSP audio. Both comparisons used the timer compositor and ordinary GPU scheduling.

Reversing the run order removed the late throughput advantage of the earlier FIFO. The newer FIFO delivered 164.76 displayed IDs/s and 163.01 sampled image changes/s over frames 480–959 at 100.00% guest speed, with zero late input deadline misses. It matched all 555 player samples and 33.76 seconds of aligned DSP audio. Its early segment ran at 87.56% guest speed. The earlier FIFO then delivered 164.99 displayed IDs/s early and 164.71 late, with full game speed and zero input deadline misses in both segments. That run matched only 187 player samples, differed in DSP audio and reached a median source age above 227 ms in both segments. The result leaves a repeatability and gameplay timing problem across the full route.

A follow-up seeded the newer FIFO run with the shader cache from its preceding Dock replay. It delivered 165.00 displayed IDs/s early and 163.13 late, with 100.00% and 95.91% guest speed. There were 36 late input deadline misses and about 246 ms median source age in the late segment. Player state diverged from the offscreen reference at the same field as in the earlier FIFO repeat, and DSP audio also differed. This single comparison leaves shader cache effects and the cause of the common gameplay divergence open.

#### Comparing short snapshot reads in the full Dock pipeline

Eight offscreen replays used batched vertex recording and alternated ordinary equality, inline comparisons for reads of up to 16 bytes, the generation cache and both changes together. The inline path compares fixed-width reads at the ends of the requested interval and never reads beyond it. A standalone check verified sizes from 0 to 512 at 64 relative alignments, including a mismatch at every byte position.

The inline comparisons reduced the 165 Hz model's required buffer from 633 to 540 ms in the first comparison and increased it from 189 to 209 ms in the opposite order. The generation cache cut the number of precise comparisons from 12.34 to 9.24 million, but both cache-only runs remained slower than their corresponding ordinary controls. The combined runs likewise stayed below the ordinary controls. All eight runs matched 479 packet digests, 1,440 full-image hashes, replay timestamps, 555 player samples and at least 17.93 aligned seconds of DSP audio.

Two more pairs disabled the full-image and packet hashes while retaining the readiness trace. Inline comparisons improved game speed by 0.05 and 0.38 percentage points after frame 60. Their modeled buffers were 589–607 ms, compared with 611–614 ms in the controls. All four replays matched 1,440 sampled framebuffer checksums, replay timing, 555 player samples and at least 18.13 aligned seconds of DSP audio. The timing gains were small relative to the sustained Dock frame deficit.

#### Waking for a scheduled presentation deadline

The display reader's frame-ready event wakes it when an image becomes available. A separate wait controls when an already-available frame should be submitted. The private compositor can use a high-resolution Windows waitable timer for that wait, with the existing sleep loop as the fallback. The timer is local to the compositor process. [Windows waitable timer documentation](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)

A standalone Windows test used the same deadline wait as the compositor. It scheduled 420 fixed deadlines per run at 165 and 120 Hz and reversed the order. The figures show software wakeup delay from each deadline.

| Target | Wait | 95th-percentile wakeup delay | Deadlines at least one refresh late |
| --- | --- | ---: | ---: |
| 165 Hz | Polling with 1 ms sleeps | 13.58–13.74 ms | 223–229 of 420 |
| 165 Hz | High-resolution timer | 0.539–0.544 ms | 0 of 420 |
| 120 Hz | Polling with 1 ms sleeps | 13.72–13.78 ms | 165–170 of 420 |
| 120 Hz | High-resolution timer | 0.58–0.60 ms | 0 of 420 |

The compositor built with the timer path. The test had no swapchain or game workload, so display submission, scanout and the game's own frame production remain separate measurements.

#### Extending the Dock replay to 960 frames

The private benchmark extended the input route and doubled the capture from 480 to 960 source frames. The two pose renderers completed all frames in both 1× Vulkan runs. Both runs reused the same 16 command slots, which committed 23.2 MiB of storage. All 959 packet digests, 2,880 full-image hashes, replay timestamps, 555 player samples and 27.77 aligned seconds of DSP audio matched.

| Snapshot comparison | Game speed, frames 60–479 | Game speed, frames 480–959 | Modeled 165 Hz buffer for the second segment |
| --- | ---: | ---: | ---: |
| Ordinary | 92.99% | 88.21% | 1,090 ms |
| Inline short reads | 91.14% | 86.39% | 1,281 ms |

Median packet size grew from 1,106 KiB to 1,202 KiB in the second segment. Median latency from packet enqueue to pose completion increased by about 1 ms in both runs. The longer replay exposed a sustained game-clock deficit that the shorter capture missed. The prototype keeps the ordinary snapshot comparison for this workload.

The next sequence used the same 16 reusable command slots in two recording-only runs and the full pipeline between them. Game speed after frame 60 was 92.54% and 94.48% with recording only, and 87.41% with both pose renderers. The three runs matched all 959 packet digests, 960 native framebuffer checksums, 555 player samples and at least 27.45 aligned seconds of DSP audio. This measures the cost of running the two pose processes alongside the recorder. The loop in the recording-only run retires image slots for the native lane alone.

At a modeled 50 ms buffer in the second half, the three complete-pipeline runs missed 1,178, 1,231 and 1,256 of 1,319 refresh deadlines. The corresponding native framebuffer had yet to be produced at 1,155, 1,228 and 1,247 of those deadlines, respectively. Every remaining missed image was still in the command and pose pipeline. The reader's observation delay accounted for zero misses in these runs.

#### Dropping repeated vertex reads before handoff

The producer's private trial retained the first read of each exact vertex range in the immutable frame snapshot. An immediate update invalidated the cache. Both trial runs dropped 6.68 million pending reads and reduced precise worker comparisons from 25.79 to 20.00 million. Snapshot resolve time fell from 4.54–4.64 seconds to 4.32–4.35 seconds across the 959 packets.

Guest speed in the second half fell from 85.32% to 84.08% in the first pair and from 88.18% to 85.17% in the reversed pair. The modeled 165 Hz buffer grew by 138 and 319 ms. The producer-side lookup traded worker savings for slower game-clock progression, so the capture baseline keeps the batched reads. The four runs matched all 959 packet digests, 2,880 full-image hashes, replay timing, 555 player samples and at least 27.37 aligned seconds of DSP audio.

#### Separating the Dock benchmark processes across CPU cores

Four private 960-frame runs compared ordinary Windows scheduling with a split across the i5-11400's six physical cores. The native producer could use three physical cores. Each pose process and the compositor could use one each. The split included both logical processors of its assigned cores, and the harness read the affinity masks back from the processes after setting them. [Windows processor affinity documentation](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setprocessaffinitymask)

The second half held 86.97–87.64% guest speed with ordinary scheduling and 83.43–85.54% with the split. Median pose completion age in the same segment was 10.83–10.86 ms and 10.92–10.93 ms, respectively. The baseline keeps ordinary scheduling. All four runs matched 959 packet digests, 2,880 full-image hashes, replay timing, 555 player samples and at least 27.18 aligned seconds of DSP audio.

#### Sharing the native CPU and video thread during recording

Two opposite-order 960-frame pairs alternated shared and separate threads for the native CPU and video work. Both pose renderers were active and Windows scheduled each process normally. After frame 480, the shared runs held 82.21–90.21% original game speed and the separate runs held 93.99–94.42%. The shared thread used 0.95–0.96 logical CPUs. With the work split, the CPU thread used 0.60–0.64 and the video thread used 0.36–0.38. The modeled buffer for the second half fell from 889–1,749 ms to 516–542 ms.

All 959 command packet digests, 2,880 image hashes, 1,920 pose replay timestamps, 555 player samples and at least 26.71 aligned seconds of DSP audio matched within both pairs. Native framebuffer guest timestamps differed by up to 1.82 ms. The separate-thread mode remains the baseline.

#### Scanning two vertex components in one pass

The 960-frame Dock trial scanned pairs of adjacent layout components in one pass when their index formats matched. It still wrote each memory dependency in the original command order. Both trial runs combined 13.09 million pairs. The four runs matched all 959 command packet digests, 2,880 full-image hashes, replay timing, 555 player samples and at least 29.20 aligned seconds of DSP audio.

The four runs held 99.36–100.15% game speed over frames 60–479. In the second half, paired scans held 93.49–94.72% and the ordinary scans held 94.76–94.93%. The second-half 165 Hz model required 490–593 ms with paired scans and 467–474 ms with ordinary scans. The private recorder keeps separate scans within each primitive.

#### Running the Dock producer with ordinary GPU scheduling

The first 960-frame comparison alternated deterministic GPU completion and ordinary scheduling in the native producer. Both modes used the same two independent Vulkan pose renderers. Ordinary scheduling held 100.00% game speed in both measured segments after startup. The deterministic run held 99.35% and 94.46%. Across frames 480–959, the required modeled buffer at 165 Hz fell from 499.43 to 39.85 ms. With a 50 ms buffer the ordinary run met all 1,319 modeled deadlines and selected a changed image on 1,304 of 1,318 transitions.

The pair matched 29.30 aligned seconds of DSP audio, and 2,144 of the 2,880 image hashes matched. A second ordinary-scheduling run held 100.00% game speed in the same segments and met all 1,319 modeled deadlines with a 50 ms buffer. Its required modeled buffer was 41.42 ms.

Two ordinary-scheduling native-only runs matched all 555 player samples and 957 of 960 framebuffer hashes. Compared with those controls, the two full-pipeline runs matched 930–952 native framebuffer hashes and shared-tick samples matched player position, simulation position and life. In both full-pipeline runs the same actor-state word was zero where both native-only controls recorded one. All four runs matched at least 29.85 aligned seconds of DSP audio. The benchmark establishes offscreen timing headroom. The actor-state difference and physical scanout still need validation.

Two capture-only runs used ordinary GPU scheduling and the reusable command ring without either pose renderer. Both reproduced the actor-word difference at the same guest tick as the full pipeline. One capture-only run differed on that word at one additional common guest tick. Position, simulation position and life matched at the sampled guest ticks, and DSP audio matched the native-only reference for at least 29.90 aligned seconds. The repeated difference occurs with the recorder active by itself.

Two further capture-only runs kept the same input schedule and shifted the first recorded framebuffer. Starting before the first affected field reproduced the actor-word difference on that field. Starting after it matched that field and reproduced the difference at the later field seen in the earlier capture-only run. Pairing samples by guest video field matched all 555 fields across the runs, with one actor-word difference per run and identical sampled positions and life. DSP audio matched for at least 29.70 aligned seconds. The differences occurred at the same points in the input route even though the recording had been running for different lengths of time.

Disabling full-image and packet audit hashes while keeping the frame timestamps reproduced the first actor-word difference in both a capture-only and a full-pipeline run. Matching by video field found one additional actor-word difference in the capture-only run, along with DSP differences from about 15.64 seconds. DSP audio in the full-pipeline run matched the native-only reference for 29.81 aligned seconds. That run needed 62.42 ms in the late Dock segment at 165 Hz. With a 50 ms buffer it missed eight deadlines, all after native frame production.

Disabling experimental page tracking did not establish parity. The capture-only run matched all 553 shared player samples. With both pose renderers active, 187 of 551 shared samples matched, including differences in player position and simulation position. The latter run also differed in DSP audio and missed 159 of 1,319 modeled deadlines in the second half with a 50 ms buffer.

#### Bounding the native CPU and GPU timing difference

A private pair kept ordinary GPU scheduling and enabled the existing `SyncGPU` option. The native-only control and the full pipeline matched all 555 player samples, including the actor word, and 958 of 960 native frame hashes. Their DSP audio matched for 28.88 aligned seconds. The full pipeline held 96.48% guest speed in frames 60–479 and 91.49% in frames 480–959. The modeled buffer for the latter segment grew to 765.58 ms. Synchronization improved the observed gameplay parity while reducing timing headroom.

Three additional full-pipeline runs tested larger maximum CPU lead distances. All matched the synchronized native-only control on the 555 player samples and at least 27.50 aligned seconds of DSP audio. Guest speed in the second half was 83.87–85.53% with a 400,000-cycle maximum and 89.89% with an 800,000-cycle maximum. Their modeled startup buffers for the second half remained above 900 ms.

Two opposite-order pairs at the default 200,000-cycle limit tested the Vulkan per-submission readback wait. The second half held 83.98–84.15% with the ordinary wait and 83.68–83.96% with the per-submission wait. All four matched the synchronized native-only control on 555 player samples and at least 27.13 aligned seconds of DSP audio. The per-submission wait did not recover time in this offscreen workload.

Two opposite-order pairs changed only the synchronized native producer from Vulkan to Direct3D 11. The geometry replay lanes both used Vulkan throughout. In frames 480–959, the Direct3D 11 runs held 90.08–90.86% guest speed and required 826–901 ms of modeled buffering at 165 Hz. The Vulkan runs held 90.65–91.42% and required 772–845 ms. All four matched the Vulkan reference on all 555 sampled player fields and 28.69 aligned seconds of DSP audio. With the Direct3D 11 producer, each geometry lane matched 957–958 of 960 image hashes from the Vulkan reference. The Vulkan producer remains the baseline for this offscreen benchmark.

#### Moving vertex index scans off the live video thread

The private worker reconstructed vertex ranges from the captured command bytes and recorded layout components. It resolved each range in the original packet order. With the same deterministic scheduler and two pose renderers, all 959 command packet digests, 2,880 full-image hashes, replay timestamps, 555 player samples and 26.07 aligned seconds of DSP audio matched.

The worker required a full RAM snapshot at each handoff because the video thread no longer knew which pages would be needed. It copied 22.48 GiB across the route, compared with 1.00 GiB when scanning inline and copying the referenced pages. Frame-boundary copy time rose from 188 ms to 1,713 ms. In the late Dock segment, game speed fell from 85.08% to 78.61%, and median packet-to-pose age grew from 11.07 to 13.21 ms. The recorder keeps the inline scans for this workload.

A narrower worker trial deferred a scan only when the entire possible vertex array footprint fit within 64 KiB of main RAM. It deferred 381,852 index scans and copied about 32 MiB more than the inline control over the complete capture. With ordinary GPU scheduling, both builds held approximately 100% game speed, and the modeled late-route startup buffer rose from 42.71 to 54.50 ms. The worker run matched 187 of 555 player samples by video field and differed in DSP audio. The inline comparison matched 553 of 555 sampled player fields against its native-only reference. This single ordinary-scheduling pair cannot distinguish whether the differences came from the worker's read reconstruction or its effect on native timing.

The same 64 KiB policy was repeated in reverse order with deterministic GPU scheduling. The worker handled 386,196 scans. All 959 command packets, 2,880 full-image hashes, replay timestamps, 555 player samples and 27.83 aligned seconds of DSP audio matched the inline control. Late Dock gameplay held 92.66% guest speed with the worker and 92.70% with inline scans. The offscreen 165 Hz model required approximately 656 and 653 ms of startup buffering for that segment. The limited worker reproduced the captured output under deterministic scheduling and left the sustained slowdown in place.

#### Tracing GPU completion against Dock gameplay fields

Writing each GPU completion event to the log during gameplay changed the replay. Even the two native-only controls matched on just 187 of 555 sampled player fields. Buffering completion timestamps in memory until the runner exited restored agreement on all 555 fields and 29.89 aligned seconds of DSP audio between the two native-only runs.

With ordinary GPU scheduling and no pose renderers, one buffered command capture matched every player field and differed in audio from 15.58 seconds. The other capture matched 554 of 555 fields and all 29.89 aligned seconds of DSP audio. Its actor word differed at field 188, which received two GPU completion interrupts. Field 195 received none. The other three runs received one per field across the 251 complete fields traced. All four runs recorded the same total of 253 completion interrupts in the trace window. The completion pattern coincided with the player-state difference in one run. The cause of the state and audio differences remains open.

On the primary monitor with the restored model-owner tags and both pose renderers active, a trace recorded each graphics finish when the video thread produced it and when the CPU consumed it. The ordinary-scheduling run produced and delivered 2,032 finishes over the run. The synchronized run produced and delivered 1,903. Neither recorded a second finish while one was pending. The ordinary run diverged from the offscreen reference at field 187, where the most recent finish preceded the player sample by 6.71 ms of guest time. In the synchronized run, the most recent finish preceded that sample by 14.04 ms. The synchronized run matched 554 of 555 player samples and 31.72 aligned seconds of DSP audio, with a late game speed of 82.32%. The ordinary run matched 187 player samples and had different audio. The timing of delivery remains a candidate for the divergence, with every produced finish accounted for in these runs.

Two order-reversed desktop comparisons used the same tagged producer with GPU synchronization enabled for 350 ms of guest time beginning seven fields before the first repeatable divergence. The two trial runs matched every sampled player position and life value, with the same single actor-word difference at field 188. Ordinary scheduling matched all 555 player samples in one control and 382 in the other. The trials delivered 164.58–165.00 displayed IDs/s early at 99.99–100.01% guest speed and 163.76–163.89 late at 96.37–96.64% guest speed. One trial matched 34.47 seconds of DSP audio. Its repeat matched 15.54 seconds before the first DSP difference. Both trials placed the finish interrupts around fields 187 and 188 at the same guest timings as the run that enabled synchronization throughout. The brief window reduced gameplay divergence in this comparison and left audio repeatability and late speed open.

A second 350 ms window began at field 377 to cover the later divergence seen in an ordinary control. Both runs moved the finishes around field 384 to the same guest timing as continuous synchronization. They matched 34.59 and 34.27 seconds of DSP audio and had the same single actor-word difference at field 188. Desktop capture measured 165.02 displayed IDs/s early and 161.58 late in the first run, with corresponding game speeds of 100.36% and 94.89%. The repeat reached 161.36 early at 99.40% guest speed and 165.01 late at 99.99% guest speed, with zero late input deadline misses. The late repeat changed sampled image checksums 163.51 times/s. Median source age over the measured segments ranged from 96.0 to 259.3 ms. The private harness uses the recorded route's field numbers to test timing sensitivity. A runtime change needs to derive synchronization from the event that requires it and hold game speed through the entire route.

#### Triggering brief GPU sync from controller direction

Two pairs in opposite orders used the same private producer and compared the two fixed windows with windows triggered by replayed stick movement. The trigger waited six video fields after an input changed between the vertical and horizontal axes and then synchronized for 350 ms. The four triggers fired at fields 180, 372, 648 and 828. The fixed version synchronized twice. All four runs matched 554 of 555 player samples against the earlier offscreen reference, with the same actor-word difference at field 188. All matched at least 34.05 aligned seconds of DSP audio. The fixed runs held 99.96–100.03% game speed late at 164.88–164.99 observed display IDs/s. The input-triggered runs held 99.84–99.97% game speed early at 163.86–165.05 displayed IDs/s. Late, one held 100.25% game speed and reached 164.88 displayed IDs/s with no missed input deadlines. The reverse-order run fell to 93.66% game speed and 155.02 displayed IDs/s and missed 111 late input deadlines. The input trigger reproduced the measured gameplay timing with variable output under the extra synchronization windows.

Moving the trigger into the guest controller poll removed its dependency on the replay command's schedule. The normal controller path triggered on the same four fields, approximately 64 μs later in guest time. Both 225 ms trials matched the same 554 player samples and at least 34.43 aligned seconds of DSP audio. The early segments delivered 164.86–165.02 displayed IDs/s at 100.00–100.59% game speed, with zero missed input deadlines. The late segments delivered 163.27–164.17 displayed IDs/s at 97.35–97.85% game speed, missed 5–15 of 1,321 input deadlines and had a median source age of 113.1–204.1 ms. Late sampled image checksums changed 161.54–162.43 times/s. Every sampled gameplay field received a graphics finish in both trials.

One 180 ms exploratory run matched the same player samples and 33.51 aligned seconds of DSP audio. It reached 156.47 late displayed IDs/s at 94.44% game speed, with 97 late input deadline misses and 0.67 seconds in FIFO flush waits. The run also shifted the graphics finish timing around field 384. The shorter setting has one measurement. The controller trigger still needs testing with physical input, further gameplay scenes and low-latency presentation.

#### Auditing player state through the full Dock route

The private audit now records 960 consecutive video fields and writes the samples at shutdown. The two native-only controls used continuous GPU synchronization and matched all 960 player samples, 954 of 960 sampled framebuffer checksums, and 31.27 aligned seconds of DSP audio. They delivered one graphics finish in every audited field. Their late game speeds were 100.01% and 83.45%, so the agreement covers sampled gameplay rather than consistent real-time performance.

Both full-pipeline runs with 225 ms controller-triggered windows matched the first 555 samples and 404 of the final 405. Player and simulation positions and life matched throughout. The same single actor word differed at field 848 in both runs. Each delivered two finishes in that field, after the window triggered at field 828 had expired. Neither run recorded a coalesced finish. Compared with the first native-only control, sampled framebuffer checksums matched 928–931 of 960 source frames and DSP matched at least 34.27 aligned seconds.

Both runs displayed about 165 frames/s in the early segment at 100.00–100.31% game speed. The late segment displayed 158.16–164.98 frame IDs/s at 93.37–98.60% game speed with zero or 96 missed input deadlines. Median source age in that segment was 129–195 ms. The higher-throughput run changed sampled image checksums 163.23 times/s late.

Extending the controller-triggered windows to 350 ms made three repeats match all 960 player samples and at least 34.81 aligned seconds of DSP audio against the first native-only control. Each delivered exactly one graphics finish per audited field. The nearest finish before the field 848 sample arrived about 14.16 ms before the sample, matching the first native-only reference's guest timing. The late segments held 99.66–100.00% game speed. Late FIFO flush waits totaled 2.35–4.62 ms, compared with 164–788 ms in the 225 ms runs. Sampled native framebuffer checksums matched 929–930 of 960 source frames. The compositor submitted all 2,641 scheduled frames at 164.91–165.06 submissions/s with zero missed input deadlines. Median source age across each run was 195.6–214.5 ms. Desktop duplication returned no image samples, and Windows denied access to the fallback PresentMon trace. The measured rate covers application submissions.

#### Reducing queued image age in the Dock replay

Two opposite-order pairs kept the 350 ms controller-triggered windows and compared starting after four versus eight source-frame sets were ready. All four matched all 960 player samples and at least 34.40 aligned seconds of DSP audio. At four sets, the median source age was 94–124 ms, with 14–41 missed frame-readiness deadlines and 163.79–164.71 submissions/s. At eight sets, it was 92–94 ms, with 85–97 missed deadlines and 161.75–162.46 submissions/s. Late game speed varied from 97.02% to 100.00% across both choices. Reducing startup depth did not reliably make images newer at submission. Desktop capture returned no samples.

Two more opposite-order pairs used a four-set startup and let the compositor skip one intermediate render when its source age exceeded 40 ms and both the next frame and a later reserve frame were ready. The trial preserved all 881 ordinary submissions and dropped 67–72 intermediate submissions. Median image age fell from 89–101 ms to 30–33 ms. Frame-readiness misses rose from 84–218 to 251–269, and throughput fell to 153.10–156.89 submissions/s from 156.00–161.16. All four matched all 960 player samples and at least 33.76 aligned seconds of DSP audio. Late game speed ranged from 90.72% to 99.55%. Image age measures the interval from source capture to submission. The compositor keeps its sequential schedule while the producer's frame supply remains variable.
#### Measuring host waits in the synchronized Dock replay

The Windows probe accumulated time in the CPU-side FIFO waits and printed the totals at shutdown. In the late Dock segment, the synchronized native-only run spent 1.41 seconds across 43,646 waits at the 200,000-cycle CPU lead limit. The synchronized run with command capture and two geometry renderers spent 3.11 seconds across 96,712 such waits. The two runs matched all 555 player samples and 27.02 aligned seconds of DSP audio.

The same full pipeline without the lead limit recorded 0.18 seconds of explicit FIFO flush waits over that segment. It held 100.01% guest speed, compared with 83.80% in the synchronized run. Its player samples differed at field 188, and audio differed from 15.61 seconds. The probe measures elapsed time inside the waits, including GPU work and host scheduling delays. The measurements place much of the synchronized run's host time inside the CPU lead wait.

Two opposite-order pairs tested polling the CPU lead distance for up to six microseconds before entering the same event wait. The 200,000-cycle limit and guest timer stayed fixed. Late Dock game speed increased from 82.71% to 84.71% in the first pair and from 83.97% to 84.26% in the reversed pair. The 165 Hz deadline model still required 1.46–1.51 seconds of buffering with the poll. All four runs matched 555 player samples and at least 26.85 aligned seconds of DSP audio. Both polling runs matched all 2,880 image hashes against the first control. The private prototype keeps the ordinary wait as its baseline.

#### Isolating the synchronized recorder and renderers

Five offscreen Vulkan runs used the same 200,000-cycle lead limit and lightweight frame traces. Two native-only runs bracketed two command captures and one run with command capture and both geometry renderers. In the late Dock segment, command capture alone accounted for about 12 percentage points of guest slowdown. Starting the two geometry renderers cost another 4.57–4.80 points in this comparison. All five runs matched all 555 gameplay samples and at least 26.86 aligned seconds of DSP audio.

| Late Dock workload | Guest speed | Elapsed time in CPU lead waits |
| --- | ---: | ---: |
| Native frames only, two runs | 99.99–100.00% | 1.29–1.34 s |
| Native frames and command capture, two runs | 88.10–88.33% | 2.94 s |
| Native frames, command capture and two geometry renderers | 83.53% | 3.10 s |

The command captures increased video-thread use from 0.74 to about 0.87 logical CPUs over frames 60–959. Each capture worker used about 0.25 logical CPUs. A follow-up sink let the video thread build the same command buffers and copy the same 1.00 GiB of memory snapshots, then discarded the worker's inputs. Skipping approximately 3.92–4.41 seconds of background dependency resolution raised guest speed from 95.49% to 97.31% in one pair and reduced it from 91.07% to 90.34% in the reversed pair. All four matched the gameplay samples and at least 28.18 aligned seconds of DSP audio. The sink did not establish a repeatable speed gain, so the next comparisons focus on work the recorder does on the video thread.

#### Spacing CPU and GPU synchronization checks by available headroom

The private synchronized Dock producer normally checks the CPU's lead over the GPU every 1,000 guest cycles while the GPU is active. A trial kept the same 200,000-cycle limit and the same interval near that limit. When the remaining headroom exceeded one interval, it scheduled the next check after that many cycles, up to 8,000. The producer still waits when it reaches the lead limit. The replay used two Vulkan pose renderers, 1× internal resolution and the existing reduced-polling option.

Two opposite-order pairs completed the 960-frame route. The trial reduced estimated timing checks in frames 480–959 by about 32%, from 1.23 million to 0.83 million. Both pairs ran faster with the trial.

| Late Dock measurement | Fixed interval | Headroom-based interval |
| --- | ---: | ---: |
| Game speed, control first | 86.22% | 89.29% |
| Game speed, trial first | 83.55% | 88.72% |
| Modeled 165 Hz startup buffer | 1,299–1,593 ms | 981–1,037 ms |

All four runs matched 555 player samples, at least 26.93 aligned seconds of DSP audio and all 2,880 byte-sampled framebuffer checksums. Native copy timestamps differed by up to 8.36 ms between runs. The trial still spent 2.82–2.84 seconds in CPU lead waits over the late segment. It recovers part of the lost time and remains a private option while game speed, live presentation and more scenes are tested.

A follow-up compared maximum check intervals of 8,000 and 16,000 guest cycles at the newer 2.4-million-cycle lead limit. Both kept the original check interval near the lead limit. Two opposite-order pairs used one midpoint worker, 1× offscreen Vulkan, one logical processor on each of two i5-11400 cores and the same scheduled CPU workload.

| Dock measurement | 8,000 first, control → trial | 16,000 first, control → trial |
| --- | ---: | ---: |
| Estimated late synchronization checks | 650,176 → 442,496 | 585,984 → 444,864 |
| Time waiting at the lead limit | 3.60 → 2.48 s | 2.83 → 2.34 s |
| Late guest speed | 86.16% → 100.16% | 89.56% → 99.73% |
| Late distinct offscreen images per second | 62.78 → 100.36 | 95.17 → 107.44 |
| Longest late original-frame gap | 74.27 → 61.47 ms | 60.40 → 85.97 ms |

All four matched all 960 player samples and guest ticks, with at least 34.69 seconds of exact aligned DSP audio. They stopped normally with native dispatch and zero interpreter fallback steps. Image hashes differed on two to 35 shared frames in each comparison, including two differences between controls. The longer interval reduced checks and recovered late throughput in both run orders. The reverse-order original-frame gap and windowed delivery still need investigation.

An offscreen source-build check applied the 16,000-cycle ceiling to the current native runner with no midpoint rendering. Both variants explicitly enabled synchronized GPU operation and kept its ordinary 200,000-cycle lead limit. One 1× pair per scene used the Ocelot introduction on Vulkan and Tower A on Direct3D 11 with one logical processor on each of two i5-11400 cores.

| Scene | Game speed, control → trial | CPU time per matched guest second, control → trial | Aligned DSP match |
| --- | ---: | ---: | --- |
| Ocelot | 83.38% → 80.41% | 1,647 → 1,690 ms | All 14.13 seconds |
| Tower A | 97.51% → 95.13% | 1,654 → 1,737 ms | 2.46 contiguous seconds |

Both trials retained approximately 59.9 new images per guest second. All four runs shut down normally with native dispatch and zero interpreter fallbacks. The longer interval used more CPU and sustained less game speed in both native pairs. The Ocelot audio matched, and the Tower A pair diverged. The trial stays private.

#### Batching CPU wakeups after the GPU lead limit

Four further offscreen runs kept the headroom-based check interval and alternated when the producer woke after reaching the same 200,000-cycle lead limit. The trial let the GPU retire another 8,192 guest cycles before waking the CPU. The worker could also wake the CPU when it drained its pending work. The CPU rechecked the lead after each signal.

| Late Dock measurement | Existing wake threshold | Batched wake threshold |
| --- | ---: | ---: |
| Game speed, control first | 84.64% | 90.30% |
| Game speed, trial first | 83.26% | 82.01% |
| CPU lead waits | 96,596–97,229 | 23,523–24,842 |
| Cumulative time in those waits | 2.96–3.01 s | 2.77–3.01 s |
| Modeled 165 Hz startup buffer | 1,470–1,626 ms | 879–1,773 ms |

All four runs matched 555 player samples, at least 26.58 aligned seconds of DSP audio and all 2,880 byte-sampled framebuffer checksums. The wakeup count fell by about three quarters while cumulative wait time and guest speed overlapped. The private baseline keeps the original wake threshold.

Four more runs kept the original threshold and compared the mutex-backed event with a wait on an atomic wake counter. The trial captured the counter before checking the current lead, so a concurrent wake between the check and the wait remained visible. In the late Dock, game speed went from 82.43% to 85.74% in the first pair and from 84.31% to 83.93% in the reverse pair. The atomic path spent 2.90–2.93 seconds in CPU lead waits, compared with 2.96–3.00 seconds for the existing event. Its modeled 165 Hz startup buffer ranged from 1,350 to 1,550 ms, compared with 1,508–1,723 ms for the controls.

All four matched 555 player samples, at least 26.78 aligned seconds of DSP audio and all 960 byte-sampled original frame checksums. Both trials differed from the controls on frame 22 in each intermediate render lane. The private baseline keeps the existing event. The results narrow the next profiling pass to the work the GPU thread performs while the CPU is waiting.

#### Keeping command spans across FIFO reads

The Dock recorder normally copies its pending command bytes into the capture buffer after each FIFO decode. The private trial keeps a span across successive reads from the same video buffer. It copies the span before moving or reusing that buffer, before running an asynchronous GPU request, and at the existing display-list and frame boundaries. Both arms kept the headroom-based check interval and the 200,000-cycle lead limit.

In two opposite-order 960-frame pairs, the trial reduced command-buffer insertions from 3.53 million to about 950,000, with the same 976.83 MB of captured commands. Late game speed increased from 85.49% to 85.57% in the first pair and from 82.22% to 86.65% in the reverse pair. All four matched 555 player samples, at least 26.84 seconds of DSP audio and all 2,880 byte-sampled framebuffer checksums.

With packet and full-frame auditing enabled in a separate pair, the trial matched 946 of 959 complete packet digests and 958 of 960 full-image hashes in each render lane, including the original render. The sampled gameplay state and 25.97 aligned seconds of DSP audio matched. Variations in the native copy timestamps reached 2.24 ms.

A follow-up hashed the raw command bytes separately from the complete packets, which also contain memory updates. The trial and both controls matched all 959 command-byte digests and all 2,880 full-image hashes. The trial's complete packet digests differed from the two controls on 8 and 12 packets. The controls differed from each other on 9. The raw commands match in this repeat, and the memory-update variation also occurs with the existing recorder. All three matched 555 player samples and at least 26.68 aligned seconds of DSP audio. With this instrumentation active, the trial reached 82.05% late game speed and the controls reached 84.94–86.84%.

The fullscreen comparison used the 2560 × 1440 compositor and separate deadlines for initialization and live playback after the first control exhausted a shared deadline near the end of the route. Both subsequent runs completed. The trial displayed 110.95 versus 143.96 frames/s in frames 60–479 and 134.86 versus 128.88 in frames 480–959. Game speed in those segments was 67.47% and 81.71% with the trial, compared with 87.15% and 78.09% in the control. All 555 player samples, 24.37 aligned seconds of DSP audio and the 960 byte-sampled original framebuffer checksums matched. Two checksums differed in each extra render lane. The private baseline keeps flushing at the original boundaries.

#### Waiting for the rest of a split graphics command

The private FIFO decoder reports how many bytes it needs to finish a command at the end of a partial read. The trial skips the next decode if the newly available bytes are still insufficient. The trial keeps the normal FIFO status updates, synchronization checks and GPU request handling. Handling an asynchronous GPU request invalidates the estimate. A generated test matched the full decoded command sequence and boundaries across 5,184 inputs with different gather sizes, transform loads, and indexed draw lengths.

In two opposite-order 960-frame synchronized Dock pairs, the trial skipped 3.53–3.82 million decoder calls, about 42% of the reads in each trial. Late game speed went from 84.60% to 81.67% in the first pair and from 78.09% to 80.02% in reverse order. The earlier segment ran slower in both trial runs. All four passed native shutdown checks and matched 555 player samples, at least 23.62 aligned seconds of DSP audio and all 2,880 byte-sampled framebuffer checksums. The private baseline keeps decoding at the normal FIFO cadence.

A follow-up used the newer 2.4-million-cycle lead limit and one midpoint renderer at 1× offscreen Vulkan on the RTX 3060 Ti. Windows limited the producer, pose worker and compositor to one logical processor on each of two i5-11400 cores. The four replays used the same scheduled CPU workload and two opposite run orders. The trial skipped 4.50–4.52 million decoder calls, about 42% of its FIFO reads.

| Late Dock measurement | Control first, control → trial | Trial first, control → trial |
| --- | ---: | ---: |
| Video-thread CPU time per guest second | 554 → 521 ms | 535 → 588 ms |
| Longest gap between original frames | 52.09 → 64.34 ms | 41.17 → 39.01 ms |
| Distinct offscreen images per second | 110.04 → 107.53 | 114.02 → 110.33 |

The trials improved early guest speed from 98.22% to 99.65% and from 96.78% to 99.18%. The late sections stayed between 100.69% and 100.87%. Graphics queue drain wait time fell in both pairs, while the video-thread CPU result changed direction and late image delivery fell in both. All four matched the 960 sampled player states and at least 34.78 aligned seconds of DSP audio. All exited normally with native dispatch and zero interpreter fallbacks. Image hashes differed on two to five shared frames, including three differences between the controls. The trial stays private.

#### Reducing indexed vertex ranges on the video thread

The trial used four independent accumulators to find the minimum and maximum indices, keeping the original handling for skipped vertices and empty primitives. It matched the scalar result in 400 generated comparisons spanning both index widths, all-sentinel buffers, strides from 2 to 31 bytes and counts up to 65,535 vertices.

In the first full-pipeline pair, late Dock gameplay held 83.67% guest speed with the trial and 78.84% with the existing scan. The second control failed to supply all 960 frames before the capture deadline. In a fresh reverse-order pair, the trial held 80.75% and the existing scan held 87.60%. The reverse-order pair matched all 555 state samples and 26.55 aligned seconds of DSP audio. It matched all 960 native image hashes and 959 of 960 hashes in each extra render lane. The prototype retains the existing scan.

An in-memory timing probe sampled 101,938 of 6,542,114 primitive batches in a synchronized capture-only repeat. The probe timed the complete indexed-read loop, including appending the range records. Extrapolating the recorded intervals gives about 0.47 seconds of batch work over 17.31 seconds. The sampling barriers are included in that estimate. The probe and its control matched all 555 player samples and 28.60 aligned seconds of DSP audio. The batch work accounts for only part of the roughly 1.6 seconds of additional late-segment wait time observed when command capture was enabled.

#### Wider GPU lead with the independent Dock renderer

The independent renderer runs the original guest draw schedule and generates new geometry in two host-side pose workers. The offscreen 1× Vulkan test kept the adaptive check interval at 8,000 cycles and compared maximum CPU leads of 200,000 and 1,600,000 guest cycles. These limits correspond to about 0.41 and 3.29 ms on the original 486 MHz guest clock. The private producer carried the model-owner tags and sampled the entire 960-field route. Both pose workers had to report changed matrices before a run qualified for the comparison.

An initial test of the archived runner produced no changed poses. Those runs measured capture and synchronization overhead. The frame-readiness benchmark now supports a minimum distinct-pose coverage check. At a 95% threshold it rejected the archived capture and accepted all four geometry runs. Both workers changed matrices in 959 of 960 draws per run. The sampled images showed two distinct intermediate poses in 470 of 479 late source intervals in every run.

| Measurement | 200,000-cycle lead | 1,600,000-cycle lead |
| --- | ---: | ---: |
| Guest speed, frames 60–479 | 86.86–88.16% | 100.55–100.89% |
| Guest speed, frames 480–959 | 84.45–85.20% | 98.11–98.93% |
| Late CPU wait at the lead limit | 3.02–3.03 s | 1.59–1.64 s |
| Modeled late startup buffer at 165 Hz | 1,409–1,491 ms | 176–192 ms |

Both opposite-order pairs completed the route, matched all 960 sampled player states and at least 31.94 aligned seconds of DSP audio, and exited normally with native dispatch. The two wider-lead runs matched all 2,880 sampled framebuffer checksums against each other. Compared with the first control, each matched 930 of 960 original checksums and 931 of 960 in each pose lane. The two controls differed on one sample per lane. The wider lead restored most guest speed and still changed some original frames. At a modeled 50 ms buffer, the two faster runs missed 516 and 938 late deadlines. The monitor output and older hardware remain unverified, so the wider lead stays in the private renderer.

Two further pairs tested intermediate lead limits in opposite orders. At 800,000 cycles, late gameplay held 90.47–91.07% with an 811–875 ms modeled buffer. At 1,200,000 cycles, late gameplay held 93.72–94.05% with a 568–569 ms buffer. All four matched the 200,000-cycle reference on all 960 player samples and at least 31.87 aligned seconds of DSP audio. Both intermediate settings still differed on 28–30 native frame checksums and 29 checksums in each intermediate lane. The smaller increases gave up speed while leaving most of the sampled image differences in place.

#### Image differences at wider GPU lead limits

An instrumented 200,000-versus-1,600,000-cycle pair hashed every byte in the three frame lanes, captured selected native images, and traced graphics finish interrupts. Full native hashes differed on 226 of 960 frames, compared with 30 differences detected by the sampled hashes. Each pose lane differed on 215 frames. The game received one graphics finish interrupt per field throughout both routes. All 960 sampled player states and 31.39 aligned seconds of DSP audio matched.

Ten of 13 selected 512 × 448 native images differed. Each differed in 2–55 two-pixel YUYV groups, and each changed component moved by one 8-bit level. The observed changes included localized spots in the floor and radar regions. For the sampled images with a captured neighboring field, comparing against the neighbor changed 1,396–34,027 groups. That distinguishes the small pixel changes in the selected frames from a one-frame shift or a repeated frame.

A repeat compared every byte of all 960 native images per run. The same 226 frames differed. The largest change affected 61 two-pixel groups out of 114,688 in one frame. Across the route, 2,895 component bytes differed by one level, 25 by two, nine by three, and two by four. The two replays matched all 960 sampled player states and 34.01 aligned seconds of DSP audio. Each still received one graphics finish interrupt per field.

With tracing and full-image auditing active, the two wider-lead runs held 99.99–100.00% late guest speed and needed 50–62 ms of modeled startup buffer at 165 Hz. The ordinary measurement runs needed 176–192 ms. The buffer estimates reflect different instrumented workloads and host timing. The byte audit bounds the image differences in this Dock route, and live monitor delivery remains a separate check.

#### Windowed output with the wider Dock GPU lead

Three live runs used the same 1,600,000-cycle lead, two Vulkan pose workers, and the Direct3D 11 compositor in a 368 × 297 window on the primary 2560 × 1440, 165 Hz output. The client used the high-resolution timer and started after eight source-frame sets were ready. Both workers changed matrices on 959 of 960 draws per run. All 960 sampled player states and at least 32.64 aligned seconds of DSP audio matched the offscreen reference. The producer used offscreen audio capture.

| Presentation mode | Successful submissions/s | 95th-percentile submission interval | Missed input readiness deadlines | Median age at submission |
| --- | ---: | ---: | ---: | ---: |
| Timer with VSync off, first run | 165.05 | 6.57 ms | 0 | 208 ms |
| Timer with VSync off, repeat | 160.20 | 6.82 ms | 29 | 103 ms |
| Timer with VSync on | 165.04 | 6.64 ms | 0 | 210 ms |

All three submitted 2,641 frames. In frames 480–959, guest speed held 99.99–100.01% and the submitted images changed at 163.50–163.51/s by sampled checksums. The 29 deadline misses were in frames 60–479, where the affected run held 92.84% guest speed. DXGI returned no display IDs, desktop duplication returned no image samples, and Windows denied the PresentMon trace at the current privilege level. These are application submission measurements. The frame age measures time from source production to submission and leaves physical display timing and input-to-display latency open.

#### Dock compositor startup depth

Two opposite-order windowed pairs compared waiting for source-frame set 4 or set 8 before starting, with the initial framebuffer at set 0. All four used the same 165 Hz timer, the wider GPU lead, and the same complete 960-field route with both geometry workers. Each run submitted 2,641 frames, including the 881 original frames selected by the 165 Hz schedule. The runs matched all 960 sampled player states and at least 34.17 aligned seconds of DSP audio against the offscreen reference.

| Startup depth | Successful submissions/s | 95th-percentile submission interval | Missed readiness deadlines | Median source age at submission |
| --- | ---: | ---: | ---: | ---: |
| Eight source sets | 165.05 | 6.72–6.77 ms | 0 | 178–183 ms |
| Four source sets | 158.40–159.76 | 7.50–12.37 ms | 129–192 | 70–71 ms |

The four-set runs held 96.07–97.55% game speed in frames 60–479. The eight-set controls held 100.49–100.73% over that interval. Late guest speed stayed at 99.55–100.00% in all four. The shallower queue lowered source age at the cost of early game speed and submission pacing. Windows supplied no display timestamps in this comparison.

#### Age-aware Dock compositor queue

A private scheduler kept startup depth 8. It could skip one intermediate slot when the corresponding original image was already over 85 ms old, the next scheduled image was ready, and the original image two source sets ahead was ready. It then submitted at least four images before trying another skip. The age threshold controls when it can skip an intermediate image. The same binary ran the comparison with the rule enabled and disabled.

| Measurement | Sequential schedule | Age-aware schedule |
| --- | ---: | ---: |
| Median source age at submission | 171–181 ms | 60–64 ms |
| Successful submissions/s | 164.67–165.05 | 163.72–164.21 |
| 95th-percentile submission interval | 6.74 ms | 7.04–7.21 ms |
| Missed readiness deadlines | 0 and 16 | 84 and 110 |
| Intermediate slots skipped | 0 | 18 and 26 |

Both order-reversed pairs preserved exactly the 881 original-frame selections in the same order. All four matched all 960 sampled player states and at least 34.59 aligned seconds of DSP audio. With the rule enabled, early game speed was 100.33–100.80% and late game speed was 98.77–99.94%. All 84–110 missed readiness deadlines occurred in frames 480–959. The age-aware path held the early submission rate while reducing source age throughout the replay. The remaining late readiness misses leave it private. The timestamps describe submissions on the local system. Physical display delivery and behavior on older hardware remain open.

#### Frame reserve and late pose availability

Two opposite-order 165 Hz windowed pairs required either the original image or all three images two source sets ahead before skipping an intermediate slot. The age threshold and starting depth were 85 ms and set 8 in all four runs. Each preserved the same 881 original-frame selections. All matched all 960 sampled player states and at least 33.50 aligned seconds of DSP audio.

| Reserve | Successful submissions/s | Missed readiness deadlines | Deadlines with the original image ready and its pose pending |
| --- | ---: | ---: | ---: |
| Original only | 160.74 and 164.15 | 186 and 48 | 153 and 47 |
| All three images | 158.96 and 153.74 | 136 and 660 | 85 and 632 |

Waiting for the complete reserve reduced missed deadlines in the first pair and increased them in reverse order. Across the four late segments, 472 of 484 misses occurred after the corresponding original image was ready. The test points toward reducing the amount of intermediate rendering work.

Windows desktop capture returned valid frame markers for the reverse-order pair. In frames 480–959, the original-only reserve reached 165.01 observed IDs/s and 163.51 sampled image changes/s, with a 6.44 ms 95th-percentile display interval and 66.7 ms median source age at submission. Guest speed was 100.02% in that segment. The complete reserve reached 154.70 observed IDs/s and 153.29 image changes/s at 93.39% guest speed. The other pair returned no desktop samples. This establishes delivery of the extra images in one late Dock replay and leaves repeatable pacing across the route open.

#### One Dock pose worker at a 119.88 Hz target

The private runner can let one geometry worker consume the command ring. That worker renders one midpoint per original-frame interval. Two opposite-order windowed pairs used the 165 Hz display, a 119.88 Hz software target, and the wider GPU lead. The two-worker control still evaluated one-third and two-thirds poses and selected the two-thirds image at this target. All runs submitted 960 original frames and 959 pose frames in order. Sampled checksums distinguished 943 of the chosen midpoint images and 942 of the chosen two-thirds images from both adjacent original frames.

| Measurement | Two workers | One worker |
| --- | ---: | ---: |
| Successful submissions/s | 109.62–109.73 | 112.39–112.90 |
| Missed readiness deadlines | 696–817 | 531–634 |
| Late desktop frame IDs/s | 107.64–110.59 | 110.28–111.36 |
| Late guest speed | 89.65–92.06% | 92.00–92.69% |

Every run matched all 960 sampled player states and at least 32.80 aligned seconds of DSP audio against the offscreen reference. One worker reduced missed deadlines in both orders. The late desktop rate and guest speed overlapped, and neither mode sustained the requested cadence. The pose fraction changed along with the worker count, so the comparison measures the whole single-midpoint mode.

One offscreen pair, with full framebuffer hashing active, held 97.48% late guest speed with one worker and 88.92% with two. A 120 Hz model with 50 ms of buffering missed 565 and 724 of 959 late deadlines, respectively. The original frame was still pending for 533 and 716 of those misses. The new `--pose-count 1` benchmark check found distinct full-image midpoints in 473 of 479 late intervals. Both runs matched all 960 player samples and at least 32.70 aligned seconds of DSP audio. The offscreen pair still slowed with two workers, so the window alone cannot account for the slowdown.

#### Cache batching with one Dock pose worker

Two opposite-order offscreen pairs used the same private build and toggled the current CPU cache-batching setting in the native producer. The Vulkan producer kept the synchronized 1,600,000-cycle lead and the Vulkan pose worker rendered a single midpoint per interval. The runner reported batch activation in both enabled runs. A later audit of the saved affinity masks confirmed that the producer, worker and image reader could use all six cores of the i5-11400. The helper ignored the requested four-core limit.

All four runs held 100.49–100.84% early game speed and 99.96–100.02% late game speed. In the 120 Hz model, each met all 839 early deadlines at a 50 ms buffer. The late segment missed two and three of 959 deadlines with Standard, and zero and one with batching. Late modeled startup buffering fell from 50.63 to 45.94 ms in the first pair and from 54.02 to 50.49 ms in reverse order. Over late fields 480–945, the emulated CPU thread used about 2–4% less CPU time per guest second with batching. Each run produced distinct midpoint checksums in 472 of 479 late intervals.

All four runs matched the synchronized reference on 960 sampled player fields. Both pairs matched all 960 original and all 960 midpoint checksums and at least 34.69 seconds of aligned DSP audio. All four shut down normally with native dispatch and zero interpreter fallback steps. These results measure offscreen readiness. Live low-latency delivery and older hardware remain open.

#### Live 119.88 Hz Dock delivery

Two opposite-order pairs moved the single-pose replay to a 368 × 297 Direct3D 11 output window on the primary 165 Hz display. The saved affinity masks showed that all six i5-11400 cores were available to the Vulkan producer, Vulkan pose renderer and compositor. The compositor targeted 119.88 Hz and waited for source set eight before submitting. A separate Windows desktop-capture process recorded frame IDs.

Every run submitted all 960 original frames and 959 midpoint frames in order. Midpoint checksums differed from both neighboring originals in 943 of 959 intervals in each replay. Desktop capture observed 119.36–119.87 frame IDs/s over source frames 60–479 and 119.88 IDs/s in frames 480–959 in all four runs. Joining the desktop IDs to source checksums measured 119.00–119.01 sampled image changes/s late in the route. The late desktop interval p95 was 12.41–12.79 ms. Guest speed over those segments was 99.07–101.02% and 99.99–100.02%, respectively. Batching reduced input-readiness misses from 73 to 16 over the full route in the first pair. Neither run in the reverse pair missed a readiness deadline. All misses occurred before frame 480. Median source age at submission ranged from 92–222 ms across the four runs.

All four replays matched all 960 player samples and at least 34.43 seconds of aligned DSP audio against the synchronized offscreen reference. The first pair matched 958 of 960 sampled checksums in each render lane. The reverse pair matched all 960 checksums in both lanes. All four shut down normally with native dispatch and zero interpreter fallback steps. Desktop IDs establish delivery in this window on the local system. Source age is measured at submission and leaves input-to-display latency and older-hardware performance open.

Two further pairs kept cache batching enabled and started after source set three or set eight. The source-age medians were 46.53 and 65.91 ms at set three and 53.92 and 57.77 ms at set eight. The smaller reserve missed more frame-readiness deadlines in both orders, with 196 and 272 misses against 127 and 236. Of 439 late-segment readiness misses across all four runs, 428 occurred while the original frame was ready and its pose was pending. All four submitted every original and midpoint in sequence.

One eight-set replay diverged from the synchronized reference at field 187 and matched only 187 of 960 sampled player states. Position differed on 551 fields and life matched throughout. Its longest contiguous matching DSP interval was 9.46 seconds. The other three replays matched every player sample and at least 33.60 seconds of aligned DSP audio. The state difference also occurred with the larger startup reserve, so reducing the reserve alone cannot resolve the prototype's timing or stability issues.

#### Live Dock GPU finish timing at two lead limits

Two opposite-order pairs kept the live 119.88 Hz output, cache batching and eight-set reserve, with all six cores available. The private producer buffered the GPU finish trace in memory and dumped it after shutdown. Lowering the maximum GPU lead from 1,600,000 to 1,200,000 cycles moved the last delivered finish before field 187 from about 11.16 ms before the player sample to 11.98 ms before it, a 0.82 ms shift in both orders. Every complete sampled field received one finish in all four runs, and no finish was coalesced. All four matched the synchronized reference on all 960 player samples and at least 34.37 aligned seconds of DSP audio. Both pairs matched all 960 sampled frame hashes in each lane.

The shorter lead held 95.59–97.84% game speed and 115.08–117.38 desktop frame IDs/s late in the route, with 209 and 244 missed readiness deadlines. The wider lead held 99.89–100.00% game speed and 119.87–119.88 desktop IDs/s, with zero late misses in both runs. Median source age for the full route was 28–52 ms with the shorter lead and 90–223 ms with the wider lead. The state divergence did not recur in the traced runs. The measurements give a stable finish-timing reference for field 187 and leave the trigger for the divergent run unresolved.

#### Deterministic FIFO scheduling with one Dock pose worker

Two opposite-order pairs used the same live 119.88 Hz compositor, cache batching and eight-set startup reserve, with all six cores available. The native producer alternated ordinary scheduling with the core's deterministic `fake-completion` mode, which schedules graphics finish interrupts as it preprocesses the FIFO on the CPU thread. In both deterministic runs, the finish immediately before player field 187 arrived 6.02 ms before the sample. In the ordinary runs it arrived 11.16 ms before the sample. The deterministic runs recorded one finish per complete sampled field. Each ordinary run had one early field without a finish. No run coalesced finishes.

The deterministic runs held 90.14–90.29% gameplay speed in fields 480–959 and delivered 108.09–108.24 desktop frame IDs/s. Each missed 480 late input deadlines. The ordinary runs held 99.96–100.08% speed and delivered 119.76–119.98 desktop IDs/s, with zero and 12 late misses. In fields 480–945, deterministic CPU-thread work fell to about 0.69 CPU seconds per guest second and video-thread work to 0.41. The ordinary runs used about 0.81–0.82 and 0.80–0.81, respectively. The lower host CPU use accompanied slower guest execution.

Both pairs matched all 960 sampled player states and at least 33.15 seconds of aligned DSP audio against the synchronized reference. Each cross-mode pair matched 927 of 960 sampled checksums in both image lanes. All four shut down normally with native dispatch and zero interpreter fallback steps. The prototype continues with ordinary synchronization because deterministic scheduling reduced both guest speed and display cadence in both pairs.

Three diagnostic repeats measured deterministic synchronization waits of at least 0.25 ms. In the late segment, the producer spent 3.39–3.46 seconds across 480 FIFO waits in each run. The async-request queue recorded no waits above that threshold. In the call-site trace, all 480 late waits came from the command processor's read of the high half of its FIFO read pointer. This read stalls until the video thread drains pending work, then advances FIFO preprocessing on the CPU. The trace located a per-field dependency that persists even though deterministic preprocessing already publishes a readable FIFO position at complete command boundaries. All three traced runs matched the sampled player fields and at least 32.67 aligned seconds of DSP audio.

A private runtime trial bypassed the drain for that one read in deterministic mode and still ran the same CPU preprocessing step before reading the pointer. The same executable ran two opposite-order pairs with the option on and off. Late game speed rose from 95.59% to 95.71% in the first pair and from 96.09% to 96.50% in reverse order. Late application submissions rose from 115.71 to 115.85/s and from 116.27 to 117.03/s. Readiness misses increased from 211 to 275 in the first pair and fell from 228 to 219 in reverse order. The desktop sampler returned no frame IDs in this comparison.

All four runs matched the synchronized reference on all 960 sampled player states and at least 34.33 seconds of aligned DSP audio. Both pairs matched all 960 sampled checksums in each lane. All four shut down normally with native dispatch and zero interpreter fallback steps. The bypass remains private. The small speed gain leaves the recurring late throughput deficit and the broader correctness of a nonblocking register read open.

#### Independent Dock rendering limited to four physical cores

Two opposite-order 1× offscreen Vulkan pairs kept the wider GPU lead and alternated normal scheduling with a shared four-core limit. The native producer, both pose workers and the image reader all used the same eight logical processors from four physical cores of the i5-11400 in the restricted runs. The harness read back every process mask. The GPU was the local RTX 3060 Ti in all four runs.

| Measurement | Normal scheduling | Four physical cores |
| --- | ---: | ---: |
| Guest speed, frames 60–479 | 100.16–100.47% | 94.28–97.55% |
| Guest speed, frames 480–959 | 99.99–100.00% | 100.00% |
| Modeled startup buffer at 165 Hz, frames 60–479 | 22–37 ms | 298–548 ms |
| Modeled startup buffer at 165 Hz, frames 480–959 | 42–45 ms | 43–45 ms |

Both pose workers changed matrices in 959 of 960 draws in every run. All four matched every sampled player state and at least 34.08 aligned seconds of DSP audio. The two normal runs matched all 2,880 sampled framebuffer checksums. The restricted runs differed from the first control on two or nine sample checksums in each lane. The late segments met all modeled deadlines with 50 ms of buffering, while the restricted early segments missed more than 1,100 deadlines each. Over frames 60–959, the native producer used about 1.8 logical CPUs in every run, and each pose worker used 0.28–0.36. Peak contention and the behavior of actual older processors and drivers remain unverified by this scheduling test.

#### Verified four-core limit with one Dock pose worker

The single-pose benchmark helper accepted the four-core setting without applying it. The saved Windows masks show all twelve logical processors in the earlier cache-batching, live single-pose and deterministic FIFO runs. The earlier two-worker four-core comparison used a separate limiter and retained the expected eight-processor masks. The repaired helper rejects unknown modes and verifies the applied mask for the producer, pose worker and compositor before capture.

The repaired 1× Vulkan offscreen test kept the wider GPU lead and cache batching. Two runs gave all three processes the same four physical cores and held 99.45–100.47% guest speed in fields 60–479 and 96.15–98.74% in fields 480–959. Assigning three cores to the producer and the fourth to the pose worker and image reader reduced speed to 79.03% and 90.85% in the completed run. The other attempt drained both render lanes but timed out during producer shutdown. The completed runs matched all 960 sampled player states. The successful comparison across layouts matched 940 of 960 sampled checksums in each lane and 31.65 aligned seconds of DSP audio.

Even using the source timestamps as the earliest possible frame availability, original images were pending for 1,408 of 1,427 late misses across the two shared-four-core runs at a modeled 50 ms reserve and 120 Hz target. Each run produced a distinct midpoint in 472 of 479 late intervals. The prototype keeps the cores shared. The test puts the focus on original-frame throughput when CPU headroom is limited.

One live replay on the verified four shared cores submitted all 960 original frames and 959 midpoints. The primary display showed 101.00 sampled image changes/s over fields 60–479 at 85.55% guest speed and 112.93/s over fields 480–959 at 94.49% guest speed. The late display interval p95 was 13.41 ms. Median source age at submission was 13.59 ms. All 960 player samples and 32.52 aligned seconds of DSP audio matched the original-frame capture control. Native execution shut down normally. The 1× original-frame capture control on the same four cores held 100.00% late guest speed.

#### Isolating the single-pose Dock cost on four cores

The 1× Vulkan offscreen follow-up bracketed the pose-worker runs with command capture alone and with original-frame capture alone. Windows confirmed the same eight logical processors for every launched role. The command capture and pose-worker runs used the same 16-slot command ring. The capture-only runs reused slots without waiting for a pose reader.

| Workload | Game speed, fields 60–479 | Game speed, fields 480–959 |
| --- | ---: | ---: |
| Original-frame capture | 99.35–100.37% | 99.99–100.00% |
| Original frames and command capture | 100.00–101.28% | 99.74–99.99% |
| Capture and one pose worker | 90.01–96.31% | 99.13–100.01% |

Early FIFO flush waits rose from at most 0.12 ms for command capture alone to 0.54–1.24 seconds with the pose worker. Time resolving the 960-frame command stream overlapped across both workloads at approximately 4.4–4.6 seconds. All six native runs shut down normally with zero interpreter fallback steps and matched the control on all 960 player samples and at least 33.44 aligned seconds of DSP audio. The repeatable early slowdown appears when pose replay joins capture. The local four-core limit does not establish performance on the reported GTX 1060, GTX 1070 and Core i7-7700 systems.

#### Scheduling the Dock pose worker after the original frame

Two opposite-order live pairs kept the verified four shared physical cores, a 119.88 Hz compositor target and the eight-frame startup reserve. The same private pose runner either started replay when a command packet became available or waited until 7 ms after the producer timestamp. Packets already past that point started immediately. The delayed runs waited on 698 and 868 packets for about 1.95 ms each. No replay packets were dropped.

| Measurement | Start at packet availability | Start at or after 7 ms |
| --- | ---: | ---: |
| Early game speed, fields 60–479 | 89.38–93.52% | 92.66–94.15% |
| Late game speed, fields 480–959 | 93.15–94.70% | 84.10–92.37% |
| Early distinct images/s on the primary display | 105.84–110.98 | 109.10–112.26 |
| Late distinct images/s on the primary display | 110.38–112.86 | 100.12–110.24 |
| Median pose completion age, late segment | 10.79–11.38 ms | 13.15–13.83 ms |

Early gameplay and display cadence improved in both orders. Late gameplay slowed in both orders and the compositor missed a similar number of input deadlines over the full route. All four runs submitted every original and 959 extra renders in order, matched all 960 sampled player states and at least 32.67 aligned seconds of DSP audio against the original-frame control, and shut down with native dispatch and zero interpreter fallback steps. The private benchmark retains immediate scheduling for the full route.

A follow-up tried correlating the producer's FIFO waits with the pose worker's replay intervals. Relinking the lighter producer probe stopped before playback. The existing detailed phase trace completed both offscreen runs, but reduced the command-capture control to 80.09% early and 74.36% late game speed and filled the 8,192-entry wait buffer. The resulting trace cannot locate the normal-speed contention window across the route.

#### Reducing bookkeeping in the Dock pose worker

The private pose worker tested decoding each fixed-size memory-update header with one bounds check and using a reciprocal calculated once per frame for exact replay timing. The decoder kept the same command and memory-update order. A standalone MSVC x64 check matched all 900,000 integer quotients against ordinary division, including maximum numerators and power-of-two divisors.

Two opposite-order offscreen Vulkan pairs used the same executable and the four-physical-core limit. Late game speed held at 99.99–100.01% across all four runs. Early pose process CPU time fell from 278 to 259 ms per guest second in one pair and rose from 244 to 316 ms in reverse order. Late CPU cost also moved in opposite directions. The late pose-ready median stayed within 9.40–9.54 ms across both modes. At 120 Hz with a 50 ms model buffer, the optimized worker missed 49 and zero late deadlines, compared with zero and two with the standard worker. All four matched 960 sampled player states and at least 34.46 aligned seconds of DSP audio. The standard worker remains the performance baseline.

A shared-stream check fed exactly the same live packets to both workers and used the midpoint pose for both. All 960 full-image hashes and all 960 replay timestamps matched, including bootstrap. The equal inputs distinguish replay correctness from frame differences across separate runs with independently captured inputs. Both workers completed the stream and the game shut down with native dispatch and zero interpreter fallback steps.

#### Late intermediate frames at 119.88 Hz

The private 1× Vulkan Dock renderer ran offscreen with one midpoint renderer. The game, midpoint renderer and consumer shared four physical cores with both logical processors available on each core. A timer-driven consumer read the live framebuffer stream and recorded selections without sending them to the monitor. Each run began when both renderers had reached source frame two. The consumer selected every original frame and could either wait for all midpoint images or skip optional images after their slots passed.

The median late-route midpoint was published 10.67–10.87 ms after its corresponding original frame. A 119.88 Hz output slot is 8.34 ms. Waiting for every midpoint held 112.66–114.93 distinct image selections per second in the late route. Skipping at fixed deadlines lowered the median age of original images from 25.06–27.48 ms to 4.19–6.51 ms, with 57.08–73.12 distinct selections per second. Moving deadlines forward when an original missed its slot brought the rate to 77.38–79.41 selections per second and median original-image age to 7.68–9.49 ms. These comparisons use sampled framebuffer checksums and timer slots.

Two further runs added one refresh of reserve whenever an original missed its deadline. The late route reached 50.46–61.73 distinct selections per second at 84.25–88.76% game speed. Host load was uncontrolled across the later runs. All eight replays selected all 960 original frames in order, matched all 960 sampled player states and at least 32.16 contiguous seconds of aligned DSP audio, and shut down normally with native dispatch. Waiting for every midpoint remains the private throughput baseline. The measured gap between original and midpoint publication is the target for the next renderer optimization.

Use `python scripts/benchmark_frame_readiness.py PATH_TO_TRACE --pose-count 1 --refresh-hz 120000/1001 --first-sequence 480 --buffer-ms 35 --compare-delivery` on a private midpoint readiness capture to model the trade-off on the same input. It reports original and pose submissions, skipped poses, distinct image changes per second, and median original-image age. It compares waiting for poses, skipping past fixed deadlines, and adjusting future deadlines after a delayed original. Monitor delivery still needs a live measurement.

For a paced capture that deliberately omits poses, add `--allow-missing-poses`. The analysis keeps the refresh positions of those poses and reports unavailable refreshes separately from late frames. The startup buffer estimate applies to frames with readiness records. The minimum distinct pose coverage check still includes every original-frame interval in its denominator.

Pass `--first-sequence` and `--last-sequence` together to measure one inclusive range of original frames in a capture. Use the same range for timing and distinct pose coverage so slower scene transitions cannot be averaged together with later gameplay.

Use `--hold-original-gap-ms 50` to model a hold across original-frame intervals longer than 50 ms in guest time. The preceding image stays on screen until the next original's guest timestamp. The model skips intermediate images in those intervals and keeps their capture records in the image audit.

A 119.88 Hz offscreen Vulkan Dock replay on two CPU cores submitted all 960 original images and 717 midpoint images. Over the analysis window starting at original frame 60, the trace omitted 216 of 899 midpoint images. The benchmark counted 216 unavailable refreshes and 74.64% distinct pose coverage. The replay matched all 960 player-state samples and 34.85 aligned seconds of DSP audio. It recorded availability when the paced consumer first observed each submitted frame. The model's deadline results describe those observations.

#### Timed Dock consumption with overdue midpoints dropped

Two opposite-order pairs used a live offscreen consumer with a Windows high-resolution timer targeting 119.88 Hz, one Vulkan midpoint worker, and three source sets of startup reserve. Windows verified that the producer, worker, and consumer shared four physical cores with eight logical processors on the local i5-11400. The consumer hashed each selected framebuffer when it reached the software deadline. Every run consumed all 960 original frames in order. The trial could skip an intermediate image if it missed its slot and continued to wait for any missing original.

| Late route, fields 480–959 | Wait for every midpoint | Drop overdue midpoints |
| --- | ---: | ---: |
| Sustained guest speed | 99.10–99.22% | 95.10–96.45% |
| Distinct images consumed per second | 118.39–118.45 | 57.00–72.49 |
| 95th-percentile consumption interval | 9.31–13.92 ms | 20.68–22.21 ms |
| Median original image age at consumption | 61.11–63.34 ms | 0.15–0.17 ms |

Across the full route, the two controls consumed 944 intermediate images each that differed from both adjacent originals. The trials consumed 535 and eight. The worker rendered the full stream in all four runs and changed model matrices on 959 of 960 draws each time. The fixed deadline continued to drop poses when the producer fell behind its initial guest-clock schedule. The lower image age measures the shorter application queue. It does not measure input latency or monitor delivery. The private prototype retains the waiting policy because dropping poses consistently reduced late image throughput.

All four replays matched the original-cadence reference on 960 player samples and at least 33.09 aligned seconds of DSP audio. They recorded native dispatch with zero interpreter fallbacks and shut down normally. Compared with the first control, 937–938 of the 960 original framebuffer hashes matched in the other three runs, including the second control.

Two further runs relinked the private producer and midpoint worker against the Windows build that includes unused TEV selector normalization. They retained the capture and replay overlays, waited for every midpoint, and started with eight source sets. Both consumed all 960 originals and 959 midpoint images, 944 of which differed from both adjacent originals. Early in the route the consumer reached 109.71–114.15 distinct images/s at 93.75–97.42% game speed. Late in the route it reached 116.38–118.07 distinct images/s at 96.67–98.59% game speed, with a 30.17–44.38 ms median original-image queue age. Both runs matched all 960 reference player samples and at least 33.69 aligned seconds of DSP audio. These runs confirm the pipeline still works with the newer build and leave the cause of the early slowdown and monitor delivery open. The relink and startup reserve changed together.

#### Omitting readbacks for expired Dock poses

The paced consumer already marks a midpoint slot retired when it moves on without the image. A private worker checked that shared cursor before its first host readback for each replay packet. When the slot had retired, it still applied every memory update and executed the full graphics command stream. It omitted the extra GPU-to-CPU image readback and did not publish an image for that slot.

Two opposite-order pairs used 1× offscreen Vulkan, one midpoint worker, 119.88 Hz pacing, and one logical processor on each of two i5-11400 cores. The trials omitted 233 and 121 readbacks. The worker executed all 960 packets in each run. The compositor submitted all 960 original images and used no pose whose readback was omitted.

| Dock measurement | Control first, control → trial | Trial first, control → trial |
| --- | ---: | ---: |
| Early game speed | 87.42% → 98.89% | 68.14% → 98.69% |
| Late game speed | 100.22% → 100.16% | 67.55% → 100.32% |
| Late distinct offscreen images per second | 108.06 → 100.32 | 80.27 → 112.64 |
| Time in graphics queue drain waits | 0.133 → 0.037 s | 9.928 → 0.020 s |

The reverse-order control reproduced the sustained drain episode. Its 113,670 measured drains all came from the guest idle handler. Its video thread used 904 ms of CPU per late guest second. The bounded span trace filled during the early drains, before the selected decoder windows, so the measured spans do not locate the work inside those waits. The trials' longest late original-frame gaps still reached 87.94–99.39 ms.

All runs matched all 960 sampled player-state values and shut down normally with native dispatch and zero interpreter fallbacks. Two samples in the slow control differed in time by up to 75 guest cycles. The slow control matched 28.42 aligned seconds of DSP audio and the other runs matched at least 34.81 seconds. The slow control also showed substantially more differences in shared original and midpoint image hashes. The worker avoids readbacks for images the consumer has already discarded. The two pairs leave its effect on sustained drain episodes and overall pacing unproven.

#### Where Dock midpoint time goes

Two more 1× Vulkan runs traced the same offscreen route with four shared physical cores and one midpoint worker. A third run used the same binary with tracing disabled. These runs drained every image. Host load varied, with game speed of 58.37% and 91.69% in the traced runs and 71.57% in the control over fields 480–945. The cost of tracing and timing on an idle host remain unmeasured.

| Stage, fields 480–959 | Median across the traced runs |
| --- | ---: |
| Original framebuffer readback to worker acquiring commands | 5.40–7.44 ms |
| Shared packet header decoding | Under 0.001 ms |
| Graphics command replay through midpoint readback | 6.10–8.37 ms |
| Midpoint readback to consumer observation | 0.14–0.20 ms |

On every sixteenth field, the worker also timed the memory updates interleaved with graphics commands. Those copies took a median 0.04–0.06 ms. On the producer side, resolving dependencies and emitting updates took 4.64–6.53 seconds across the 959 shared packets. That accounts for 98% of the measured time inside the producer's packet-writing call. The replay interval includes any GPU wait inside the commands. Timing Vulkan staging and stream-buffer waits would distinguish GPU stalls from CPU work in command replay.

All three runs drained 960 original and 960 midpoint images, matched all 960 player samples and at least 25.67 contiguous seconds of aligned DSP audio, and shut down normally with native dispatch and zero interpreter fallback steps. The control and first trace matched all 960 full-image hashes in each lane. The control and second trace matched 938 hashes in each lane and 958 midpoint timestamps.

Two follow-up runs sampled Vulkan fence and submission waits on every sixteenth field during replay. They used the same route and core limits, with the benchmark processes at below-normal priority. A separate gameplay window remained open. In the 30 sampled fields per late segment, the midpoint worker waited on one staging fence per field. Median staging waits were 0.82–0.84 ms and the 95th percentiles were 0.98–1.03 ms. The worker reached no stream-buffer fence waits in the sampled fields. Staging, other fences and submission waits together accounted for 14.25–14.89% of sampled late replay time.

In the run that also timed the decoder, late samples spent a median 5.20 ms executing graphics commands, including the staging waits, and 0.24 ms servicing replay timing events. Reducing timing-event calls or removing the measured fence waits alone would leave most of the replay cost in place. Both runs drained 960 images in each lane, matched all 960 sampled player states and at least 33.79 aligned seconds of DSP audio, and recorded native dispatch with zero interpreter fallback steps. The runs matched each other on 940 of 960 full-image hashes per lane. Late game speed was 92.08–92.58% over fields 480–945. The trace covers offscreen work on the local i5-11400 and RTX 3060 Ti.

A more detailed trace timed each graphics callback on every sixteenth frame. In the late segment, raster register writes (BP) accounted for 52.8% of measured decoder time, including any draws they flushed and the staging fence. Indexed transform loads accounted for 14.1%, vertex commands for 12.0% and direct transform writes for 3.8%. A sampled late frame had a median of 19,464 BP writes and 3,146 indexed transform loads. The instrumentation timed tens of thousands of short calls per sampled frame, adding overhead. These figures locate the larger scopes and include render and driver work they trigger.

The first detailed run timed out in the private image collector. A rerun with a longer collector deadline drained 960 images per lane and finished with zero interpreter fallback steps. It recorded 949 player samples in order. All 949 state payloads matched their respective samples in the reference, with exact guest tick matches for 947. The audio matched for 17.23 aligned seconds. Use the lighter trace for throughput and full-duration timing comparisons.

A private test targeted only writes that change the BP mask for the next register write. It allowed those writes to keep vertices queued until an ordinary draw-state change. Two comparisons gave both workers the same live packets and rendered the same 0.5 pose, then reversed the candidate and control lanes. Each pair matched all 960 full-image hashes and replay timestamps. The second run instrumented the changed-mask branch and observed zero visits in both workers, so the route did not exercise the proposed fast path. The optimization stays private. The larger BP cost still needs to be attributed to register handling, draw flushes and framebuffer copies.

#### Reusing adjacent snapshot comparisons

A private command recorder tried keeping one contiguous interval that was already equal to the immutable frame snapshot. It skipped reads contained in that interval and invalidated it after an overlapping immediate update. A synthetic test matched emitted updates and final memory against the ordinary resolver on 2.5 million reads. The replay also checked one in 256 skipped reads against the snapshot.

Four order-reversed 960-frame Dock replays used 1× Vulkan, one midpoint worker and four shared i5-11400 cores. All matched the reference on 960 sampled player states and at least 34.65 aligned seconds of DSP audio. The trial skipped 3.52 million range lookups per replay and reduced exact comparisons from 25.79 million to 22.98 million. Resolving dependency data took 4.140–4.141 seconds in the trial and 4.034–4.137 seconds in the controls. Late midpoint availability stayed at 9.85–9.87 ms after the original image, compared with 9.84–9.88 ms for ordinary comparisons. All four late segments held 99.92–100.00% guest speed and kept the original guest clock.

At a modeled 119.88 Hz and 35 ms reserve, the trial missed eight and 91 of 959 late refresh deadlines. The controls missed 33 and 88. When original images arrived on time, some misses occurred before the worker acquired the commands and others occurred during replay and readback. At 50 ms, misses ranged from zero to 51. The recorder keeps the ordinary comparisons. These measurements cover offscreen image delivery.

#### Reusing joint decomposition in the Dock midpoint worker

A private trial retained a matrix decomposition with each joint sample when the midpoint renderer could reuse it for the next interval. Two opposite-order comparisons fed the same 960 command packets to the two Vulkan lanes and used the same midpoint in both. The workers shared four physical cores with the native producer. Every replay timestamp and full-image checksum matched in both comparisons.

Each control performed 872,042 decompositions. The trial performed 439,709 and reused 432,333. The reduction did not produce a repeatable CPU or readiness gain. Early worker CPU cost rose by about 2% in both comparisons. In the late segment it rose from 337 to 346 ms per guest second and fell from 361 to 356 in reverse order. Median time from the original image to midpoint observation changed from 11.47 to 11.61 ms and from 11.68 to 11.61 ms. Both producer runs matched all 960 reference player samples and at least 33.37 aligned seconds of DSP audio. The prototype keeps the existing decomposition path.

#### Invalidating midpoint joint slots by generation

A second private trial stamped each joint sample with the pose-history generation. A new frame or pose pass advanced the relevant generation. A joint initialized its cached output and normal data when first touched in that generation. Both workers used the same executable and switched between clearing the arrays and advancing the generation.

In two same-packet, order-reversed comparisons, the trial replaced 1,865,468 eager joint-slot clears per replay with 126,472 generation advances. All 960 midpoint checksums and replay timestamps matched in both comparisons. Early worker CPU cost fell by 2.1% and 4.2% while late worker CPU cost rose by 5.2% and 1.6%. The late median time from original image to midpoint observation increased by 0.10–0.20 ms. Both replays used 1× offscreen Vulkan with four shared physical cores, matched all 960 original-cadence player samples and at least 33.34 seconds of aligned DSP audio, and shut down with native dispatch and zero interpreter fallbacks.

Two opposite-order single-worker pairs held the same affinity and consumed each available image offscreen. The trial cut early worker CPU cost by 8.6–11.4%, and increased it late by 2.5–16.9%. Late game speed held at 100.00–100.65%. Across the early segment one trial held 100.00% and the other fell to 86.46%. In the slower run, the source intervals averaged 19.29 ms and 83 of 419 exceeded 20 ms. The longest was 37.07 ms. The median midpoint observation followed the original by 8.45 ms, compared with 8.34 ms in its control. The slow run built up delay across multiple original frames. The measurement does not establish which part of the producer accounted for the delay.

All four single-worker replays consumed 960 images per lane, matched all 960 player samples and at least 33.47 aligned seconds of DSP audio, and exited normally with native dispatch. At a modeled 119.88 Hz schedule with 50 ms of buffering, the late segment missed 13 deadlines in one trial and zero in the other three runs. The prototype retains the existing history reset because late worker CPU cost increased in both run orders.

#### Recurring original-frame stalls in the Dock

Four offscreen 1× Vulkan replays shared four physical i5-11400 cores among the game, one midpoint worker, and the image reader. Two normal-priority processes added ten 90 ms bursts each on logical processors from distinct cores. Two opposite-order comparisons ran the game process at normal and below-normal priority. All four held 99.99–100.83% guest speed in the measured segments, matched all 960 player samples and their guest ticks, and matched at least 34.65 seconds of aligned DSP audio. Each drained both 960-image lanes and shut down with native dispatch and zero interpreter fallback steps. Three runs each differed from the first normal-priority run on 11 full-image checksums per lane. Those differences occurred before sequence 32, outside the measured pacing segments.

The original images at sequences 285 and 676 arrived 28.59–31.20 ms after the previous original image in all four runs. The guest advanced 16.81–16.95 ms in those intervals. The CPU thread spent 12.12–13.83 ms waiting at the graphics lead limit, and the final XFB copy and readback scopes overlapped that wait for only 0.69–1.15 ms. No explicit FIFO flush wait reached the 100 μs sampling threshold. In a model of the late section at 119.88 Hz, a 35 ms buffer missed 2–3 of 959 deadlines at normal priority and 1–24 at below-normal priority. All four met every modeled deadline at 50 ms.

Two further replays traced the video thread immediately around the slow images. The same two original-frame gaps remained at 28.56–29.61 ms, with one draw batch taking 10.89–11.51 ms within each gap. At sequence 757 the original-frame gap was 22.78–23.33 ms, while all measured draw batches together accounted for less than 0.29 ms. All 960 player samples and at least 34.75 seconds of aligned DSP audio matched in both runs. The scope durations describe elapsed time on the video thread.

Two nested draw traces placed 10.91–11.09 ms of each slow batch inside the texture load call. No draw-pipeline lookup, graphics-pipeline creation, or draw submission scope reached the 100 μs threshold in the traced windows. Both runs matched all 960 player samples and at least 34.72 seconds of aligned DSP audio.

Tracing the texture load placed 11.66–14.92 ms inside the experimental frame recorder's call that captures the texture bytes for replay. The parent texture lookup added at most 0.01 ms per slow call. Allocation of a graphics texture, texture decoding, and upload to Vulkan all stayed below 100 μs in these windows. Both replays matched all 960 player samples and at least 34.75 seconds of aligned DSP audio. The stall is in the private independent-rendering prototype's capture path.

Two further traces found the recorder growing its existing 68,952,417-byte snapshot buffer to 103,428,625 bytes at both stalls. The triggering reads requested 2,048 and 88,704 bytes. The growth and insertion took 11.39–22.64 ms across the four events. Both replays matched all 960 sampled player states and at least 33.31 seconds of aligned DSP audio.

#### Reusing texture snapshots in the Dock recorder

A private trial reuses previously captured bytes when the texture address, length, and complete byte comparison match within the same frame. Each read keeps its own command position and replay order. The cache expires at the next frame and leaves explicit snapshots and dynamic updates on their existing paths.

Two opposite-order pairs ran the same build with reuse on and off under the same four-core 1× Vulkan workload. The controls copied 42.50 GiB of snapshot data per route and retained up to 70.03 MiB of snapshot data in one frame. The trial reused 38.60 GiB and copied 3.91 GiB per route, and its peak retained data was 4.89 MiB. These totals measure the immediate snapshots in the recorder, including repeated reads.

| Measurement | Reuse off | Reuse on |
| --- | ---: | ---: |
| Sequence 285 original-frame gap | 36.52–42.21 ms | 20.57–23.49 ms |
| Sequence 676 original-frame gap | 32.60–33.47 ms | 19.62–20.01 ms |
| Sequence 757 original-frame gap | 23.27–24.19 ms | 23.95–25.15 ms |
| Late guest speed | 98.469–99.985% | 98.999–99.282% |
| Late modeled deadlines missed at 119.88 Hz, 50 ms buffer | 532–743 of 959 | 381–750 of 959 |

The two trials and the first control matched all 960 original and 960 midpoint image hashes. The other control differed at the same 44 sequences in both lanes, all before sequence 137. All four matched the 960 reference player samples and their guest ticks, matched at least 33.82 seconds of aligned DSP audio, and shut down with native dispatch and zero interpreter fallback steps. The guest timestamps sampled separately at original-image publication differed by up to 10.12 ms across paired runs. The two 12.45–18.61 ms texture-recorder calls fell below 100 μs in both trials. Timing at sequence 757 and sustained delivery at 119.88 Hz remain open.

#### Timed delivery with texture snapshot reuse

Two new opposite-order pairs used the same 1× Vulkan producer and midpoint worker, with four shared physical cores and the same scheduled CPU bursts. The timer targeted 119.88 Hz offscreen, waited for both lanes to reach eight source sets at startup, and consumed all 960 original and 959 midpoint images. The replay kept the recorder's detailed tracing off. Snapshot reuse still brought the two recurring source gaps down from 32.31–40.95 ms to 19.98–26.80 ms.

Both controls and one trial delivered about 119.13 distinct images/s in the late route and recorded no missing inputs during software delivery. Their median late original-image ages ranged from 190 to 231 ms. The other trial slowed to 83.91% game speed in the early route, with 98.40 distinct images/s and 357 early readiness misses. It recovered to 98.40% game speed and 117.08 distinct images/s late, with 218 readiness misses and a 20.94 ms median late age. The faster trial matched the second control's 1,919 image hashes. The slower trial differed on 103 images in each lane, all before sequence 354. All four matched the 960 player samples and at least 33.05 seconds of aligned DSP audio and recorded zero interpreter fallback steps.

Over the early source interval, the video thread used about 755–765 ms of CPU time per guest second in the controls and about 823–855 in the two trials. The snapshot worker's CPU cost fell from about 267–305 to 192–200 ms per guest second. Copying fewer bytes reduced the snapshot worker cost in both orders. Sustained pacing remained variable, and the timer's frame-age measurements cover the application queue.

#### Rescheduling the timer after a delayed original frame

The next two opposite-order pairs kept snapshot reuse, started with three sets, and allowed the offscreen consumer to skip overdue midpoint slots. Both versions kept at least one full target interval between consumed images. The trial shifted future deadlines after an original image landed at least one target interval late. The controls delivered 880 of 959 midpoints and the trials delivered 924 and 959. Late throughput stayed at 114.07–114.29 distinct images/s across all four runs.

The trials shifted the schedule 76–79 times, for a cumulative delay of 667–698 ms. Late median original-image age rose from 182–188 ms to about 417 ms. Late guest speed fell from about 100% to 95.97–96.08%. One trial matched every image it shared with both controls. The other differed on 22 original images and up to 13 shared midpoints, all before sequence 32. All four consumed every original in order, matched all 960 sampled player states and at least 34.33 aligned seconds of DSP audio, and shut down normally with native dispatch. Moving the deadline recovered some midpoint slots while leaving the consumer's elapsed interval too long.

#### Keeping the offscreen timer on cadence after a late wake

Two opposite-order pairs used the same offscreen build, snapshot reuse, three-set start, 119.88 Hz target, and controlled CPU bursts. Both versions could move their deadlines after an original arrived at least one target interval late. The trial allowed the next software submission to keep its scheduled time if it was at least half a target interval after the previous submission. The controls required a full interval between submissions, which let timer overshoot accumulate.

Both trials consumed all 960 originals and 959 midpoints without a readiness miss or a deadline shift. They delivered 118.59 distinct images/s during the early route and 119.13 late. Late game speed held at 100.00–100.06%. The median late original-image age was 120–214 ms. The late 95th-percentile consumption interval was 8.73–8.75 ms, and the individual intervals ranged from 4.52 to 16.27 ms. These are software timer and queue measurements. Monitor scanout and interactive responsiveness remain open.

The full-interval controls delivered 113.68–114.20 distinct images/s late, shifted their deadlines by a cumulative 811–1,213 ms, and held 96.48–96.60% late game speed. Their median late original-image age was 340–402 ms. All four runs matched all 960 player-state samples and at least 28.93 seconds of aligned DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks. The two trials differed on seven original and seven midpoint image hashes, all before sequence 17. All four agreed on matched image hashes after sequence 136. The shorter minimum interval is the next offscreen baseline for diagnosing startup queue age.

#### Starting offscreen delivery before the midpoint worker catches up

The private consumer can start when the original lane is ready and let the midpoint worker join at the first available slot. Two opposite-order pairs kept the same three-set startup reserve, half-interval timing guard, texture snapshot reuse and controlled CPU load. The controls required both lanes to reach sequence three before starting. The trials started as soon as the original lane reached sequence three.

The first original reached the offscreen consumer in 76.24–76.40 ms in the trials and 143.54–157.70 ms in the controls. The midpoint worker published its initial image 127.67–137.73 ms after the first original was produced. The trials skipped five and six midpoint slots before sequence 60 and consumed every later midpoint and all 960 originals. They both delivered about 119.13 distinct images/s late at about 100% game speed, with median late original-image ages of 108.25–142.98 ms. The controls delivered the same late throughput, with median late ages of 91.56 and 209.38 ms. Starting with originals consistently improved the first image's queue age. Late queue age varied with run order.

The trials matched every image they shared with the first control. The second control differed from that control on 22 originals and 11 shared midpoints before sequence 32. All four matched 960 player-state samples and at least 29.57 seconds of aligned DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks.

#### Startup reserve under controlled CPU load

With the failed benchmark process gone, two opposite-order pairs compared starting after original sequence three or eight. Both settings waited only on the original lane at startup and kept the same timer, CPU affinity, and planned bursts of competing work. The three-set start reached the offscreen consumer in 72.35–75.13 ms from the first original. The eight-set start took 162.93–166.57 ms.

The eight-set reserve kept all midpoints through sequence 479 and reached 101.81–108.33 distinct images/s late with 91.77–123.33 ms median late original-image age. The three-set reserve reached 79.51–88.69 distinct images/s late with median age of 6.18–19.19 ms. Late game speed held at 96.57–97.52% across all four runs. The larger reserve reduced late misses while source production still ran below the original clock rate. Every run consumed all 960 originals, matched 960 sampled player states and at least 34.85 aligned seconds of DSP audio, and agreed on all shared image hashes. All four recorded native dispatch and zero interpreter fallbacks and shut down normally.

#### Scheduling offscreen output from original-frame timestamps

The next trial scheduled each original for 40 ms after the producer timestamp. It scheduled the midpoint halfway between the adjacent original timestamps with the same allowance. The half-interval minimum still prevented the consumer from sending a burst of frames after a late wake. Both settings kept original-first startup at depth three, with the same four-core affinity and workload.

| Late route, sequences 480–959 | Fixed timer schedule | Original-frame timestamps |
| --- | ---: | ---: |
| Distinct images consumed per second | 90.84–102.05 | 114.55–115.45 |
| Midpoint slots skipped | 127–223 | 0–2 |
| 95th-percentile consumption interval | 17.60–17.86 ms | 10.01–10.31 ms |
| Maximum original-image age | 101.92–102.34 ms | 49.51–51.88 ms |
| Sustained game speed | 98.35–98.60% | 96.36–96.89% |

The trial's median late original-image age was 40.34–40.35 ms. The controls measured 25.66 ms and 45.58 ms. Both trials carried all original frames and consumed 950–952 of the 959 intermediate renders across the route. All four runs matched every shared image hash, the complete set of 960 sampled player states, and at least 34.78 seconds of aligned DSP audio. They shut down normally with native dispatch and zero interpreter fallbacks.

Using the source timestamps kept most midpoints available at their deadlines across both run orders. Guest production still slowed under load in both trials. The following windowed comparison measures the same scheduling policy at the desktop.

#### Source-timestamp pacing in a Windows window

Two opposite-order pairs moved the 119.88 Hz Dock prototype into a small non-activating window on the 2560×1440, 165 Hz primary display. The original and midpoint renders used 1× Vulkan. A Direct3D 11 flip-model swap chain submitted the resulting images with VSync on. The runs shared the same four physical cores and scheduled CPU bursts. This first set used the recorder with texture snapshot reuse disabled.

Windows desktop duplication read a numbered marker on each captured image. The marker associated desktop updates with the image checksums recorded before the compositor added its marker. DXGI reported a similar late display rate in each run, within 0.13 FPS of the desktop measurement. No Present call reported occlusion.

| Late route, sequences 480–959 | Fixed timer schedule | Original-frame timestamps |
| --- | ---: | ---: |
| Distinct images observed on the desktop per second | 66.37–74.85 | 111.25–113.88 |
| Midpoint images observed on the desktop | 72–157 | 478–479 |
| 95th-percentile interval between marked desktop updates | 19.40–23.70 ms | 12.86–12.87 ms |
| Median age of an original image at desktop update | 7.19–7.65 ms | 45.16–45.43 ms |
| 95th-percentile age of an original image at desktop update | 79.18–99.45 ms | 48.14–48.39 ms |
| Sustained game speed | 93.52–95.58% | 93.45–95.76% |

Each run submitted all 960 original images to the window. All four matched the 960 reference player samples and at least 34.62 seconds of aligned DSP audio. They shut down normally with native dispatch and zero interpreter fallback steps. The trials matched their paired controls on all shared image hashes except 23 original images through sequence 336 in the reverse-order pair. Both orders agreed on shared late image hashes.

Two further opposite-order pairs enabled texture snapshot reuse in both the control and trial. Captured copies dropped from 42.50 to 3.91 GiB per route, and the recurring source gaps at sequences 285 and 676 fell from 33.87–38.41 ms to 19.90–22.52 ms across the two sets of window runs. With reuse enabled, the trials reached 116.27–116.35 distinct desktop images/s in sequences 60–479 and 110.55–112.04 late. The controls reached 65.26–71.20 late. The trials held 92.90–94.10% late game speed, compared with 94.39–95.67% in the controls. The desktop sampler observed 479 late midpoint images in each trial. All four matched the 960 player samples and at least 34.81 aligned DSP seconds. Differences between paired shared image hashes occurred only through sequence 21. All four shut down normally with zero interpreter fallbacks.

The timestamps made delivery steadier and preserved more midpoint renders. Across the four timestamp-paced trials, production still ran at 92.34–95.15% game speed over sequences 540–959, after the last scheduled CPU burst. The desktop timing measures when Windows updated the presented image. Controller-to-display latency, normal-size windows, other routes, and physical older GPUs need separate measurements.

#### Isolating the cost of producing additional Dock frames

The follow-up used the same 1× Vulkan native producer and Dock input replay. The offscreen consumer released each image as soon as it arrived. The three workload levels were original-image delivery alone, delivery with the graphics command recorder enabled, and delivery with the recorder and midpoint renderer active. Recorder runs had texture snapshot reuse enabled. All levels used the same four-core affinity and scheduled CPU bursts.

| Late route, sequences 480–959 | Original images only | With recorder | With recorder and midpoint renderer |
| --- | ---: | ---: | ---: |
| Sustained game speed | 100.00–100.02% | 98.62–100.00% | 94.27–96.88% |
| 95th-percentile original-frame interval | 18.04–18.65 ms | 19.26–20.07 ms | 20.39–20.95 ms |
| Original process CPU per guest second, sampled after sequence 540 | 1,443–1,447 ms | 1,861–1,900 ms | 1,944–2,053 ms |

Both test orders showed higher CPU cost with recording. The producer's video thread went from 606–615 to 836–861 ms per guest second, and the snapshot worker used another 178–200 ms. With the midpoint worker active, the midpoint process used 324–347 ms per guest second. The producer's video thread then used 870–912 ms. The combined path slowed the game in both orders even with immediate offscreen consumption.

All six runs delivered 960 original images, matched all 960 sampled player states and their ticks, and matched at least 34.78 aligned DSP seconds against the reference. Both midpoint runs changed matrices on 959 of 960 draws. Original-frame publication ticks varied across runs. All six shut down normally with native dispatch and zero interpreter fallback steps. The CPU measurements isolate work in this prototype on the local Windows system. Performance on the reported older hardware remains unverified.

#### Avoiding invalidations for unchanged immediate reads

A private recorder trial held the snapshot worker's cache entries when an immediate read matched the existing replay bytes. It still expired affected entries before changing any replay bytes. Two opposite-order pairs used the same 1× Vulkan producer, texture snapshot reuse, one midpoint worker, and four shared physical cores with scheduled CPU bursts. The consumer drained both lanes immediately.

The trial cut invalidations from 1.98 million to 0.61 million per route. Both variants still did 161,151 page comparisons and 25.79 million exact range comparisons. The worker spent 3.49–3.52 seconds resolving dependencies in the trials and 3.47–3.55 seconds in the controls. Late guest speed was 95.33–95.48% in the trials and 97.25–98.69% in the controls. The number of invalidations fell without reducing the measured comparison work. The prototype keeps the existing invalidation policy.

All four runs drained both 960-image lanes, matched the 960 reference player samples and at least 34.88 aligned DSP seconds, and shut down normally with zero interpreter fallback steps. The reverse-order control and first trial matched all 1,920 full-image hashes. Differences among the other comparisons occurred through sequence 286 and appeared in both original and midpoint images.

#### Reusing exact comparisons for recorded texture bytes

The snapshot worker can remember that a particular range in its replay copy of guest memory matches an immutable texture snapshot in the current packet. A write to any page covered by that range invalidates the cached match. A dedicated audit compared all 775,472 cache hits byte for byte and completed the route without a mismatch. Each timed trial avoided comparing 38.13 GiB of repeated texture bytes over the route.

Two opposite-order pairs used the same 1× Vulkan workload with one midpoint worker and four shared cores. Both variants kept the unchanged-read invalidation policy from the preceding trial. The timed runs disabled the extra audit comparisons.

| Measurement | Ordinary comparisons | Reused verified comparisons |
| --- | ---: | ---: |
| Dependency resolution per replay | 3.51–3.52 s | 1.84–1.86 s |
| Snapshot-worker CPU time per guest second after sequence 540 | 246–266 ms | 148–165 ms |
| Median late midpoint availability after its original | 9.33–9.38 ms | 7.43 ms |
| 95th-percentile late midpoint availability | 11.61–12.30 ms | 9.86–10.05 ms |
| Early game speed, sequences 60–479 | 100.42–100.83% | 79.10–80.30% |
| Late game speed, sequences 480–959 | 96.52–98.51% | 95.08–96.14% |

The early graphics queue drain waits totaled 2.29–3.00 seconds in the unaudited trials. They stayed below 1 ms in both controls and the trial that rechecked every cache hit. All five runs drained both 960-image lanes, matched the 960 sampled player states and at least 34.08 seconds of aligned DSP audio, and shut down normally with zero interpreter fallback steps. All paired late image hashes matched. Earlier differences appeared in both original and midpoint images. The improvement in midpoint readiness comes with a game-speed regression under this load. The ordinary comparison path remains the private benchmark baseline.

A follow-up pair ran the recorder with the midpoint process disabled. Dependency resolution fell from 3.62 to 1.89 seconds. Early game speed was 98.00% with reuse and 100.01% in the control. Early graphics queue drain waits totaled less than 1 ms in each run. Late game speed was 95.19% and 96.44%, respectively. Both matched every original-image hash, the 960 sampled player states and at least 34.81 aligned DSP seconds, with zero interpreter fallbacks. The multi-second waits recurred only in the trials that ran faster comparisons and the midpoint renderer together. The exact scheduling interaction remains open.

#### Rechecking verified textures after a memory write

A private trial reused a verified texture match while the snapshot worker's copy of guest memory remained unchanged. After a write, it still checked the covered pages and recorded a new verification only if none of them had changed. Two opposite-order pairs used 1× Vulkan, one midpoint renderer, four shared Core i5-11400 cores and controlled CPU bursts. The offscreen compositor kept its 119.88 Hz schedule and 40 ms allowance.

The trial reused 417,136 texture verifications per replay. Page checks fell from 10,716,257 to 6,822,070, and exact byte comparisons remained at 25,013,463. Dependency resolution took 1.856–1.893 seconds in the trials and 1.906–1.917 seconds in the controls. A separate audit compared all 775,472 cached texture matches byte for byte and found no mismatch.

Both pairs held about 100% game speed late and submitted 118.99–119.12 distinct images per second offscreen. The longest late interval between original frames was 31.23–41.99 ms in the trials and 24.64–27.72 ms in the controls. All five runs matched all 960 sampled player states and at least 34.75 aligned seconds of DSP audio. Each exited normally with native dispatch and zero interpreter fallback steps. One timed trial differed at frame 893 on both render lanes. The other three timed runs agreed on all shared image hashes. The private benchmark retains the existing page checks.

A separate trace of the existing path captured the recurring gap at original frame 757. The interval was 23.65 ms in wall time and 17.88 ms in guest time. The longest measured graphics FIFO processing pass occupied 15.84 ms of that interval. Its nested framebuffer readback took 1.45 ms, and the measured draw scopes across the interval totaled 0.51 ms. The emulation thread spent 1.79 ms waiting at the graphics lead limit, overlapping the FIFO pass. The replay matched all 960 sampled player states and 34.88 aligned seconds of DSP audio, and shut down with native dispatch and zero interpreter fallbacks. Late traced game speed was 97.78%.

#### Video-thread CPU work during the Dock frame gaps

Two private 1× Vulkan Dock replays used the existing four-core affinity and scheduled CPU bursts, with offscreen output paced at 119.88 Hz. The probe read Windows video-thread cycle counts at the boundaries of FIFO processing passes around three selected original frames. The pass drains 32-byte FIFO gathers and includes command decoding, command-processor status updates, and any asynchronous video requests it serves. The Windows thread-time samples advanced in 15.625 ms steps on this host, which was too coarse for these passes. Over comparable intervals on a producer core, a busy loop recorded a median 2.321 million cycles per wall millisecond and sleeping recorded 0.009 million. The cycle rates compare activity on the local host. [Windows cycle counter](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-querythreadcycletime)

| Original frame | Wall gap between frames | Longest overlapping FIFO pass | Video-thread cycles in that pass | FIFO gathers in that pass |
| --- | --- | --- | --- | --- |
| 285 | 21.57–24.39 ms | 15.65–16.84 ms | 38.13–38.50 million | 6,184 |
| 676 | 17.41–17.54 ms | 10.30–10.31 ms | 24.77–24.94 million | 5,872 |
| 757 | 23.53–23.57 ms | 13.75–13.84 ms | 31.72–32.26 million | 5,824 |

Across the nine measured passes longer than 4 ms in each replay, the video thread recorded 2.348 and 2.404 million cycles per wall millisecond. The rates were close to the busy-loop control. Near frame 757, the preceding pass read 6,394 gathers in 6.73–6.91 ms. The slower pass read fewer gathers and included 1.41–1.47 ms of framebuffer readback and 0.41–0.52 ms of draw work.

Both replays held 99.96–100.03% game speed late and submitted about 119 distinct images per second offscreen. Each matched all 960 sampled player states and at least 34.81 aligned seconds of DSP audio. Both shut down normally with native dispatch and zero interpreter fallback steps. The runs agreed on 1,898 of 1,908 shared image hashes, with the last difference at startup frame 31. The probes stayed in the private diagnostic build.

#### Where the Dock FIFO processing time goes

Two further offscreen replays split the same passes into FIFO data preparation, command decoding and its callbacks, command-processor bookkeeping, and asynchronous request handling. One timed each 32-byte gather in the selected passes. The second sampled approximately one gather in sixteen using a hash of the gather index. Both kept the same 1× Vulkan profile, four-core affinity and CPU bursts.

| Original frame | Complete FIFO pass | Decoder and callbacks | Prepare data | Update status and sync | Serve video requests |
| --- | --- | --- | --- | --- | --- |
| 285 | 12.55 ms | 11.54 ms | 0.25 ms | 0.45 ms | 0.15 ms |
| 676 | 14.72 ms | 13.75 ms | 0.27 ms | 0.38 ms | 0.17 ms |
| 757 | 16.87 ms | 15.68 ms | 0.22 ms | 0.66 ms | 0.16 ms |

The table uses the longest overlapping pass during the full per-gather trace. The decoder and callbacks accounted for 40.97 of 44.13 ms across those three passes. The sparse replay also put that scope first in all three. Extrapolating the sparse timings overestimated the full pass at frame 285 because individual commands vary substantially in cost. Its frame 757 producer gap was 24.13 ms, compared with 27.08 ms with full tracing and about 23.5 ms with only the cycle probe.

Both replays held 100.00–100.01% late game speed and submitted about 119 distinct images per second offscreen. Each matched all 960 sampled player states and at least 34.81 aligned seconds of DSP audio and shut down with native dispatch and zero interpreter fallback steps. They matched 1,880 of 1,909 shared image hashes, with all differences through startup frame 24.

A third replay timed display-list calls, framebuffer-copy commands, and the command-buffer flush at the end of each gather decode. The display-list measurement includes the commands executed from the list and any recording done during that execution.

| Original frame | Complete FIFO pass | Display lists | Framebuffer-copy commands | End-of-gather flushes |
| --- | --- | --- | --- | --- |
| 285 | 13.37 ms | 8.82 ms across 620 lists | 1.27 ms | 0.18 ms |
| 676 | 10.55 ms | 6.64 ms across 566 lists | 1.17 ms | 0.15 ms |
| 757 | 15.96 ms | 10.06 ms across 728 lists | 2.32 ms | 0.18 ms |

At frame 757 the producer gap was 23.69 ms. Display lists ran in 3.91 ms in the preceding pass, which processed 545 lists. The longest single display-list call in the slower pass was 0.33 ms. The larger cost accumulated across many lists, making their command mix and recording work the next target for profiling. The replay held 100.08% late game speed, matched all 960 player samples and 34.88 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallback steps. The probes stayed private.

A separate trace measured three callbacks within the display lists. Across the longest passes at frames 285, 676 and 757, indexed transform loads and their capture took 10.76 ms, compared with 3.12 ms for vertex loading and 2.95 ms for vertex dependency capture. These callbacks accounted for 16.83 ms of the 31.44 ms spent in the display lists. The transform measurement includes address resolution, loading, transform-state updates, and any recording of the bytes read. The per-callback probes added work, so these timings identify the larger measured operations within the lists. This replay held 99.99% late game speed, matched all 960 player samples and 34.78 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks.

#### Retaining the vertex loader after identical register writes

The candidate kept the existing vertex-loader cache entry when the guest rewrote the exact same vertex descriptor or vertex attribute value. It still executed each register write, charged the original guest cycles, refreshed array pointers, and ran the existing transform-state consistency checks. Two opposite-order pairs used the same offscreen 1× Vulkan Dock profile and measured the video thread at the three selected FIFO passes.

| Pair | Cycles across the selected passes, control → candidate | Longest late gap between original frames, control → candidate |
| --- | --- | --- |
| Control first | 91.28 → 90.20 million (−1.2%) | 29.94 → 29.25 ms |
| Candidate first | 89.10 → 95.76 million (+7.5%) | 23.31 → 32.03 ms |

All four held 100.00–100.04% game speed in the late route and submitted about 119 distinct images per second offscreen. Each matched all 960 sampled player states and at least 34.75 aligned seconds of DSP audio. All shared image differences were in the first 19 frames, and differences also occurred between the controls. Native dispatch completed with zero interpreter fallbacks. The candidate stays private because the CPU saving did not repeat and the longest gap increased in reverse order.

A separate audit counted 557,964 identical register writes. Of these, 543,496 would have marked at least one clean cache entry dirty. Several writes can occur before the next draw, so this count does not measure avoided loader lookups. The audit matched all 960 player samples and 34.85 aligned seconds of DSP audio.

#### Reusing indexed transform reads until an overlapping write

The private recorder retained the first read of each exact transform range in the immutable frame snapshot. A write invalidated prior reads on the pages it touched. At frame handoff and for addresses outside the tracked memory region, the recorder expired the whole cache. The existing command order, recorded bytes for nonredundant reads, and separate texture reuse remained in place. A compiled model exercised 1.5 million operations, including overlapping writes, page crossings and version-counter wrap, and agreed with the baseline on every emitted update. It checked 76,160 skipped reads.

Two opposite-order 1× Vulkan Dock pairs each omitted 1,751,340 repeated dependencies and reduced exact snapshot comparisons from 25,013,463 to about 23.26 million. Copied snapshot bytes were identical between the runs, at 1.005 GiB each.

| Pair | Total snapshot resolution, control → trial | Late game speed, control → trial | Longest late original-frame gap, control → trial |
| --- | --- | --- | --- |
| Control first | 2.081 → 1.764 s | 98.73 → 71.16% | 28.14 → 33.99 ms |
| Trial first | 2.056 → 1.814 s | 95.33 → 100.05% | 39.79 → 23.91 ms |

The slower trial matched the 960 sampled gameplay values, with two sample timestamps differing by 75 guest cycles. It matched 30.46 aligned seconds of DSP audio against the original-cadence reference and 1,414 of 1,875 shared image hashes against its control. Both runs in the reverse pair matched all 960 complete samples and at least 34.85 aligned seconds of DSP audio against the reference. They agreed on 1,893 of 1,897 shared image hashes, with the last difference at startup frame 12. Each run supplied 960 original frames and shut down normally with native dispatch and zero interpreter fallbacks. The worker saving repeated. End-to-end timing and image agreement still varied enough to keep the change private.

A separate replay tagged all 1,751,340 reads the trial would skip. At each command position, the worker compared the entire range in the replay shadow against the frame snapshot before skipping the update. Every byte matched. That replay matched all 960 complete player samples and 34.14 aligned seconds of DSP audio. It ran at 76.07% in the early segment and 100.00% late. The audit establishes that the skipped updates were redundant in that replay. The variation in frame delivery remains unresolved.

#### Keeping the polling grace period after a graphics queue drain

The slow indexed-read trial spent 8.50 seconds waiting across 114,193 FIFO drains in the two captured intervals. The measured caller was the guest CPU idle handler. The other three timed runs spent 0.52–3.93 ms in those waits. The slow trial also used 1,005 ms of late video-thread CPU time per guest second, compared with 707 ms in the reverse-order trial. These measurements separate the additional waiting and video-thread work from the faster snapshot resolver.

A private trial kept the existing requirement that the graphics queue drain before the guest continues. It removed the request that the video thread sleep immediately after this wait, letting the existing 125 μs polling policy decide when to sleep. The change applied only to the synchronized FIFO profile with reduced polling enabled. A threaded test using this same queue implementation retired 40,000 work items per run with both policies. The wait elapsed time changed from 27.78 to 20.74 ms in the first pair and from 26.70 to 28.55 ms in the reverse pair.

Two opposite-order offscreen 1× Vulkan Dock pairs used indexed-read reuse in all runs and shared four physical cores. The earlier long drain wait did not recur in any of the four runs, which spent less than 1 ms in measured drains. Late game speed ranged from 99.32 to 100.02%. The longest late original frame interval went from 23.83 to 24.33 ms in the first pair and from 62.38 to 41.41 ms in reverse order. All four matched every complete player sample and at least 34.81 aligned seconds of DSP audio. They agreed on their shared image hashes after startup frame 4 and exited normally with native dispatch and zero interpreter fallbacks.

A further pair limited the producer, pose worker and compositor to one logical processor on each of two i5-11400 cores. With the existing wait, guest speed was 97.13% early and 100.57% late. With the polling grace retained, it was 100.32% early and 100.01% late. Measured drains occupied 21.67 and 21.18 ms, while lead-limit waits occupied 1.89 and 1.76 seconds. The two runs delivered 113.77 and 114.54 distinct offscreen images per late second. They matched all 960 complete player samples and 34.88 aligned seconds of DSP audio each against the reference. Two of their 1,562 shared image hashes differed, both on the original lane. The trial stays private. The imposed CPU limit reduced frame supply without reproducing the sustained idle drain episode.

#### Skipping repeated work after the queue drains

A private follow-up skipped the vertex flush and framebuffer peek-cache refresh on repeated empty polling passes. It still serviced asynchronous requests, updated command processor status, and completed any outstanding graphics work before releasing the guest. The two opposite-order pairs used 1× offscreen Vulkan, one midpoint worker, and one logical processor on each of two physical i5-11400 cores. All four used the existing drain wait and the same scheduled CPU workload.

| Late Dock measurement | Control first, control → trial | Trial first, control → trial |
| --- | ---: | ---: |
| Video-thread CPU time per guest second | 549 → 602 ms | 562 → 565 ms |
| Longest gap between original frames | 59.44 → 93.89 ms | 82.98 → 93.21 ms |
| Distinct offscreen images per second | 108.15 → 109.50 | 113.02 → 109.19 |

The trials skipped 212,132 and 272,144 empty passes. Across the measured route intervals, graphics drains took 33–86 ms per replay while CPU lead-limit waits took 1.83–2.23 seconds. All four held 100.00–101.26% guest speed during the late section, matched all 960 player samples and at least 34.78 aligned seconds of DSP audio, and exited normally with zero interpreter fallback steps. Image hashes differed on one to four shared frames in each comparison, including three differences between the controls. Skipping the empty passes did not reduce measured video-thread CPU time, and the largest original-frame gap grew in both orders. The trial stays private.

#### Queue depth during the guest-idle waits

A follow-up sampled one in 32 guest-idle waits to cover the route without filling the trace buffer. In the slower control, the runtime waited 0.793 seconds across 7,678 calls. Of 241 samples, 217 started with more than eight 32-byte gathers pending and ended with the graphics read pointer advanced. They accounted for 95.9% of the sampled wait time. The queue still had pending work on exit in samples that accounted for 91.7% of the measured time. The samples establish that most of this wait occurred with actual FIFO work pending. They cover a shorter episode than the earlier runs with several seconds of sustained drains.

The same two-core Dock profile compared retaining the polling grace against the existing wait in opposite orders. The trial changed total graphics drain time from 0.793 to 0.057 seconds in the first pair and from 0.052 to 0.090 seconds in reverse order. All four still spent 2.40–2.79 seconds waiting at the CPU lead limit. Late video-thread CPU cost fell from 672 to 647 ms per guest second and from 666 to 593 ms. Late game speed moved from 89.40% to 88.18% and from 87.34% to 90.46%. The tests used the same scheduled CPU bursts. Actual background scheduling varied across runs.

All four completed the 960-frame route, matched every player-state sample and its guest tick, and matched at least 33.57 aligned seconds of DSP audio. All exited normally with native dispatch and zero interpreter fallbacks. Shared image hash differences also occurred between controls. The higher cost of waiting at the CPU lead limit and the variation in sustained speed leave the polling change private.

#### Delaying the start of Dock midpoint replay

Two opposite-order pairs enabled verified texture comparisons in both configurations. The trial started a midpoint packet at least 4 ms after its original packet's timestamp. The control started as soon as the packet was ready. Both used the same four-core allocation, scheduled CPU bursts, and an offscreen consumer that drained both lanes immediately.

| Measurement | Start when ready | Start at or after 4 ms |
| --- | ---: | ---: |
| Median late midpoint availability | 7.46–7.74 ms | 9.77–9.80 ms |
| Early guest speed | 79.22% and 97.65% | 97.34% and 97.54% |
| Late guest speed | 90.80% and 95.97% | 92.11% and 92.50% |

The reverse-order immediate-start control reproduced 2.86 seconds of early graphics queue drain waits. The other control and both trials spent less than 1 ms in those waits. The logged return address resolved to `CoreTimingManager::Idle` in the producer executable. All four drained both 960-image lanes, matched the sampled player states and at least 34.37 aligned DSP seconds, and shut down normally with zero interpreter fallbacks. The two delayed runs agreed on 1,918 of 1,920 full-image hashes and differed only at sequence 4. The delay avoided the early stall in this pair of trials and did not establish a late game-speed improvement.

#### Reserving a core for the independent renderer

Two more opposite-order pairs used immediate midpoint replay with the faster texture comparisons. The controls let each process use four shared physical cores. The trials gave three cores to the producer and reserved the fourth for the midpoint renderer and image reader. Windows confirmed all three process masks, and the scheduled competing workload used the same two logical processors in every run.

Late game speed was 93.22–96.58% on shared cores. The two reserved-core runs held 79.50% and 96.83%. The slower trial spent 3.93 seconds in early graphics queue drains and 2.95 seconds in late drains. These waits came from `CoreTimingManager::Idle`. The other three runs each spent less than 3 ms in those drains. The trial's median late midpoint was available in 7.10–7.20 ms, compared with 7.21–7.59 ms on shared cores.

The slower run matched all sampled player-state values. Two of the 960 sample timestamps differed, and original and midpoint image hashes differed through sequence 775. It matched 31.84 aligned DSP seconds. The other three matched all sampled states and their ticks and at least 34.75 aligned DSP seconds. All four drained both 960-image lanes and shut down normally with zero interpreter fallbacks. Restricting the producer to three cores did not reliably protect the game clock. The benchmark keeps shared cores.

#### Direct3D 11 as the Dock midpoint renderer

Two opposite-order pairs kept the original renderer on Vulkan and changed only the midpoint process between Vulkan and Direct3D 11. Both midpoint backends used warmed caches, a 4 ms minimum start age, and the same four shared cores. The original-side texture comparison optimization was enabled throughout.

| Measurement | Vulkan midpoint | Direct3D 11 midpoint |
| --- | ---: | ---: |
| Early game speed | 87.43% and 100.41% | 100.70% and 100.81% |
| Late game speed | 95.33–95.72% | 96.74–97.49% |
| Median late midpoint availability | 9.66–9.70 ms | 9.56–9.58 ms |
| Midpoint process CPU per guest second after sequence 540 | 325–365 ms | 402–445 ms |

One Vulkan run reproduced a 1.43-second early graphics queue drain. The other Vulkan run and both Direct3D 11 runs spent less than 1 ms in early drains. The 4 ms delay therefore did not eliminate the stall in repeated Vulkan runs. Both Direct3D 11 runs matched every original and midpoint image hash with each other. Cross-backend midpoint hashes differed on 950–955 of 960 images. This comparison did not grade those pixel differences. All four matched the 960 sampled player states and at least 34.85 aligned DSP seconds and shut down normally with zero interpreter fallbacks. Direct3D 11 remains a candidate for the extra renderer. The test covers one offscreen route on the local GPU.

#### Increasing the CPU lead for Dock rendering

Two opposite-order pairs kept the midpoint renderer on Vulkan and compared limits of 1.6 million and 2.4 million cycles on the CPU's lead over the graphics queue. Both kept the 4 ms minimum midpoint start age, verified texture comparisons, four shared physical cores and scheduled CPU bursts. Both allowed the CPU to wait for graphics completion on guest idle.

| Measurement | 1.6 million cycles | 2.4 million cycles |
| --- | ---: | ---: |
| Early game speed | 97.59–97.98% | 99.93–99.96% |
| Late game speed | 94.18–97.60% | 100.06–100.10% |
| Late time waiting at the CPU lead limit | 1.56–1.63 s | 0.27–0.32 s |
| 95th-percentile late original-frame interval | 20.59–22.37 ms | 19.52–19.58 ms |
| Median late midpoint availability | 9.55–9.65 ms | 9.40–9.51 ms |

All four delivered one graphics finish interrupt per sampled field, without coalescing. The finish closest to player sample 187 arrived about 11.16 ms before the sample in both controls and 9.51 ms before it in both trials. Original-image publication ticks also moved. All runs still agreed on the 960 sampled player states and their ticks, all 1,920 original and midpoint hashes, and at least 34.85 aligned DSP seconds. They shut down normally with native dispatch and zero interpreter fallbacks. This result qualifies the wider lead for further private testing. The interrupt timing shift needs coverage in other scenes and modes.

#### Wider CPU lead on the 165 Hz display

Two more opposite-order pairs used the same lead settings in the small Windows compositor window. Both variants scheduled from original-frame timestamps at a target of 119.88 Hz and used the same 40 ms allowance. The tests retained the four-core limit and the 4 ms minimum midpoint start age.

| Measurement | 1.6 million cycles | 2.4 million cycles |
| --- | ---: | ---: |
| Early game speed, sequences 60–479 | 91.11–93.70% | 99.90–100.06% |
| Late game speed, sequences 480–959 | 90.20–90.80% | 94.47–99.99% |
| Late distinct images observed on the desktop per second | 107.37–108.03 | 114.01–118.89 |
| 95th-percentile late interval between desktop updates | 12.97–13.01 ms | 12.91–13.01 ms |
| Median age of a late original at desktop update | 45.26–45.41 ms | 45.54–45.83 ms |
| Longest observed gap between marked desktop updates | 29.95–30.45 ms | 71.70–187.06 ms |

Both trials improved sustained output. The reverse-order trial had several long gaps in original-frame production near sequences 478–496. It also spent about 50 ms uploading, drawing and presenting original 478. It recovered to 100.98% measured game speed across sequences 540–959. The window trace did not identify which graphics or host scheduling work caused the outliers.

The desktop sampler observed all 480 late originals in each run, and no Present reported occlusion. All four matched the 960 sampled player states and at least 34.88 aligned DSP seconds. Shared image hashes agreed after sequence 31, and the wider-lead trials differed on one common original at sequence 4. Both trials delivered one graphics finish per sampled field with the same shift seen offscreen. One control had no finish in field 24. All four shut down normally with zero interpreter fallbacks. The results leave interactive responsiveness, occasional long gaps, other scenes and physical older hardware open.

#### Timing uploads in the high-refresh compositor

The Dock prototype split the compositor's CPU time into uploading the source image, setting up and submitting the draw, and calling DXGI Present. The comparison used the same 119.88 Hz schedule, 40 ms source allowance, Vulkan producer and geometry worker, a 2.4-million-cycle CPU lead, and the 165 Hz primary display. The trial mapped a dynamic Direct3D 11 texture with write-discard and copied each image row using the returned pitch. The existing path used `UpdateSubresource`. [Microsoft Direct3D 11 texture updates](https://learn.microsoft.com/en-us/windows/win32/direct3d11/overviews-direct3d-11-resources-textures-how-to-fill-manually)

The two opposite-order pairs reached 119.13–119.23 distinct late desktop images per second at about 100% game speed. The desktop sampler saw all 480 late originals and all 480 late midpoint images in every run. Of those midpoint images, 474 differed from both adjacent originals. Median late upload time was 0.028–0.029 ms with `UpdateSubresource` and 0.036–0.037 ms with the dynamic texture. `Present` accounted for most of each measured submission's elapsed time, with medians of 0.241–0.267 ms. Both upload paths had late desktop interval p95 values between 12.43 and 12.64 ms. The prototype keeps `UpdateSubresource`.

One control had a 24.64 ms desktop gap between adjacent images with no intervening submission. DXGI independently measured 24.24 ms across four refreshes. The two submissions began 8.23 ms apart, and both upload calls took 0.029 ms. The other three runs had no late desktop gap above 13.54 ms. The earlier 187 ms outlier did not recur in these runs. All four matched all 960 player-state samples and at least 34.81 aligned seconds of DSP audio, and shut down normally with zero interpreter fallback steps. All matched the submitted image hashes from sequence 137 onward. The early image differences also occurred between the two controls.

A separate dynamic-texture replay read back 18 sampled YUYV uploads from GPU memory. Every row matched the compositor input byte for byte, and the replay completed at original game speed with matching player states and DSP audio. The readback checks were disabled in the timed pairs.

#### Frame-latency waits with source-timestamp pacing

A windowed Direct3D 11 trial waited for a slot on a waitable swap chain after the 119.88 Hz source deadline and image availability checks. It allowed one queued present and retained the same 40 ms source allowance, four-core workload, Dock replay, and 165 Hz primary display as the upload comparison. The existing control continued to use the source deadline alone. The trial measured each slot wait separately from the texture upload, draw, and Present call. [DXGI frame-latency waitable object](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_3/nf-dxgi1_3-idxgiswapchain2-getframelatencywaitableobject)

In the late route, the trial's DXGI waits had a median of 2 μs and stayed below 0.41 ms in both runs. The largest confirmed display gaps were 24.24 ms and 18.18 ms. The submissions that ended those gaps had reached the slot wait 9.42 ms and 7.02 ms after their source-based deadlines. Each DXGI wait took at most 3 μs. The image was available when the compositor checked for it in both cases. The trace places these delays before the DXGI wait.

The trial delivered 118.88–119.22 distinct late desktop images per second, with 119.13–119.21 in the controls. Both controls' longest confirmed late DXGI gap was 12.12 ms. Trial waits before the late segment sometimes exceeded one refresh and reached 15.08 ms. Both trials and both controls held original game speed late, matched all 960 sampled player states and at least 34.81 aligned seconds of DSP audio, and exited with normal native shutdown and zero interpreter fallback steps. The prototype keeps timer-only pacing while the earlier submission delays remain unresolved.

#### Windows compositor thread scheduling

The Dock prototype timed the compositor's high-resolution timer wake, image waits, DXGI statistics calls, window message handling, and the image hash before submission. The private trial registered only the compositor thread with Windows' Multimedia Class Scheduler Service under the Games task. Both choices kept the timer-only policy, the 119.88 Hz source schedule and 40 ms allowance, and four shared physical i5-11400 cores. [Microsoft Multimedia Class Scheduler Service](https://learn.microsoft.com/en-us/windows/win32/procthread/multimedia-class-scheduler-service)

The desktop sampler could not recognize the window markers in this test set. Frame statistics covered only a subset of submissions. The comparison uses application timestamps to measure wakeups and submissions.

Both orders reduced the worst late timer wake delay, from 5.06 to 1.03 ms and from 9.32 to 0.68 ms. Worst lateness at submission fell from 5.10 to 1.07 ms and from 9.38 to 0.74 ms. Both controls had three late submissions at least 2 ms after their deadlines, and both trials had zero. The 95th-percentile timer wake delay remained 0.52–0.54 ms across all four runs. The worst delay in each control closely matched its late timer wake. A separate control frame spent 3.58 ms hashing and logging before submission, after its timer woke only 0.53 ms late.

The trials held original game speed late and submitted about 119.15 distinct images per second. Controls reached 99.09–100.00% late game speed and submitted 117.55–119.12 distinct images per second. All four completed the route, matched all 960 sampled player states and at least 34.78 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallback steps. The compositor scheduling trial is ready for a visible-window comparison with desktop frame markers.

#### Visible-window compositor scheduling

Two opposite-order pairs repeated the 119.88 Hz Dock replay on four shared physical cores of the Core i5-11400, with the RTX 3060 Ti and 2560 × 1440 desktop at 165 Hz. The 1× Vulkan producer and midpoint renderer fed a small Direct3D 11 window. A temporary topmost window kept the markers visible and preserved keyboard focus when shown. The desktop sampler matched at least 99.8% of observations to submitted frame markers in all four runs.

| Late replay measurement | Control A | Scheduled A | Scheduled B | Control B |
| --- | ---: | ---: | ---: | ---: |
| Worst compositor timer wake delay (ms) | 13.99 | 1.00 | 0.83 | 1.10 |
| Guest speed relative to original | 100.01% | 95.15% | 100.01% | 100.04% |
| Distinct desktop images per second | 118.77 | 112.53 | 119.20 | 119.14 |
| Longest gap between new desktop frame markers (ms) | 54.69 | 49.00 | 14.19 | 14.18 |
| Desktop marker gaps over 15 ms | 3 | 19 | 0 | 0 |

DXGI statistics confirmed a 54.55 ms gap in Control A and a 36.37 ms gap in Scheduled A. The latter spanned a 44.45 ms gap between originals at the producer. Scheduled A also spent up to 9.55 ms waiting for an original image after the timer woke. The 95th-percentile wake delay stayed between 0.52 and 0.54 ms in all runs. The CPU burst workers received different amounts of processor time in the four runs, so the slowdown in Scheduled A cannot be attributed to the scheduler change alone.

All four runs matched 960 sampled player states and at least 34.65 seconds of aligned DSP audio, and shut down normally with zero interpreter fallback steps. Shared frame hashes matched after field 136. The first pair matched all 1,875 shared images, and the second pair differed on 82 early images. Shorter worst-case wakes did not yield a repeatable improvement in desktop pacing. The private prototype keeps ordinary scheduling while producer stalls are investigated.

#### Wider CPU lead in Heliport gameplay

Two opposite-order pairs compared the 1.6 and 2.4 million-cycle limits in a Heliport gameplay replay. Both variants used 1× offscreen Vulkan, four shared physical cores, one midpoint renderer with a 4 ms minimum start age, and the same input sequence and scheduled CPU bursts. All four held roughly 100% game speed. Late original-frame intervals were 17.51–17.63 ms at the 95th percentile, and late midpoint images were available in 7.45–7.54 ms at the median.

All four replays matched 555 sampled player states at the same ticks, 1,920 original and midpoint image hashes, and at least 36.09 seconds of aligned DSP audio. Each midpoint renderer reported changed matrices in 953 of 960 draws. At player sample 60, the last graphics finish arrived 12.28 ms before the sample at the shorter lead and 10.64 ms before it at the wider lead. One wider-lead run had a single field without a finish at field 15. No run recorded a coalesced finish. All four shut down normally with zero interpreter fallbacks. Heliport gameplay held full speed with either setting.

#### Graphics scheduling after the pre-elevator checkpoint restore

The synchronized, separate-thread Vulkan prototype restored the pre-elevator Dock checkpoint and processed the recorded input with both lead limits. At both limits, the guest clock and vertical blank events advanced and the render counter stayed at the restored value. No original images reached the capture trigger. Both processes shut down normally with zero interpreter fallbacks.

A deterministic FIFO comparison started the midpoint renderer closer to capture so its bootstrap wait covered the first packet. The replay passed through the elevator cutscene and entered Heliport. It drained both 960-image lanes and changed geometry matrices on 79 midpoint draws. None of the last 480 midpoint images differed from both adjacent originals. Early game speed was 99.45%, with a 263.76 ms maximum original-frame interval. Late game speed was 100.01%. This verifies transport through the transition with the earlier scheduling mode. The CPU lead change remains unverified through this checkpoint.

Removing capture and midpoint rendering reproduced the zero-render interval in both the private producer and the source-built runner with separate threads and ordinary scheduling. Disabling `SyncGPU` also reproduced it in both. The source-built shared-thread and separate-thread deterministic runs processed the same shortened input and drew 699 and 695 frames, respectively, in their 18-second measurement windows. Those shorter controls cover the checkpoint restore and elevator approach. This isolates a restore problem in the tested ordinary separate-thread path. A natural playthrough through the scene uses a different entry path and needs its own check.

#### Restoring an orphaned command processor interrupt flag

The pre-elevator state restored a command processor interrupt-waiting flag without a corresponding `CPInterrupt` in the timing queue. Separate-thread ordinary FIFO then accumulated 178,272 bytes of graphics commands while its read pointer stayed fixed. A paired source-built trace confirmed that clearing this orphaned flag restored rendering. The control produced zero frames in the measurement window, and the repaired run produced 703 at a median of 100% game speed.

The source patch checks for the missing event after all state components have been restored and before the video thread resumes. Normal queued interrupts remain scheduled. The final source change restored the checkpoint and reached Heliport in two separate-thread Vulkan runs at 1×, one at each lead limit. Both completed the 3,000-field input sequence and shut down normally with native dispatch and zero interpreter fallbacks. Median game speed was 100.00% at 1.6 million cycles and 99.99% at 2.4 million cycles. Both had a roughly 1.27-second maximum interval between new renders during the route. The two aligned DSP tracks shared 35.04 continuous exact seconds and differed in three short sections. The wider lead still needs validation for the audio difference with extra rendering active.

The final Direct3D 11 source build also restored the checkpoint at 1× with separate threads and produced 694 frames during the 18-second approach replay. It completed the 660-field input and shut down normally with zero interpreter fallbacks. This test covers the restore and approach on the local GPU. Physical older GPUs and the full Direct3D 11 transition remain open.

The independent Vulkan midpoint renderer then completed the same offscreen transition at both lead limits with the repair in place. Both runs entered Heliport at the same guest tick, matched all 201 sampled player states and all 1,920 original and midpoint frame hashes. Each changed geometry in 79 of 960 midpoint draws. The wider lead held 92.90% early game speed versus 93.33% at the shorter limit, and both reached 100.00% late. The aligned DSP tracks differed in 143 sample frames within one 4.7 ms interval. Both shut down normally with zero interpreter fallbacks. These runs verify the repaired transition with the independent renderer and leave full-speed pacing during the early part of the route open.

#### Transition shader cache warmth

Two opposite-order pairs kept the 2.4 million-cycle lead, offscreen 1× Vulkan, four shared cores, and one midpoint renderer. The controls started with the original shader cache seeds. The trials used both the producer and midpoint caches from a completed elevator-to-Heliport replay. Both trial caches ended at the same sizes as their seeds.

Early game speed was 94.65–94.68% in the controls and 94.61–94.96% with the warmer caches. Both variants reached 100.00% late. The longest gap recurred at original sequence 443 and took 140.45–144.85 ms in the controls and 139.61–139.88 ms in the trials. About 93.1 ms of guest time elapsed between the two original frames. No scheduled competing CPU burst overlapped that gap. Cache warmth left most of the transition slowdown in place.

All four replays reached Heliport at the same guest tick and matched every original and midpoint image hash, the player-state values at all matching ticks, and 67.46 continuous seconds of aligned DSP audio. Three early player sample timestamps differed in some comparisons. All four shut down normally with zero interpreter fallbacks.

#### Tracing recurring gaps through the transition

Two focused traces used the warmed caches and the same four-core Vulkan profile. One retained the scheduled competing CPU bursts. The other omitted them. The original-image gaps recurred in both runs, including a 69.62–69.74 ms gap at sequence 280 and a 141.11–142.32 ms gap at sequence 443. The latter covered roughly 93.1 ms of guest time. Its graphics queue drain waits occupied 11.92–12.63 ms, and its measured XFB readback occupied 1.94–2.08 ms. No timed pipeline creation span reached 0.50 ms of overlap across the measured windows.

Over the early guest interval as a whole, CPU idle calls spent 1.33–1.36 seconds waiting for the graphics queue to drain. Waiting at the CPU lead limit accounted for about 41 ms. Disabling the scheduled bursts raised early game speed from 94.03% to 95.21%, and both runs held full game speed late. Both matched 201 sampled player states, every original and midpoint image hash, and 67.55 continuous seconds of aligned DSP audio. Both shut down normally with zero interpreter fallbacks. The longer gaps persisted without the competing workload, while the traced graphics scopes covered only part of each gap.

A follow-up kept the original-frame recorder active and disabled the midpoint renderer, using the same warmed caches, processor affinity, and CPU lead limit without the scheduled workload. The longest gap fell from 141.11 to 138.63 ms at frame 443, with about 93.14 ms of guest time in both runs. The gap at frame 280 grew from 69.62 to 70.84 ms. Early game speed rose from 95.21% to 95.34%, and early graphics-queue drain time fell from 1.33 to 1.31 seconds. Both runs held full game speed late. All 960 original image hashes and 198 same-tick player state samples matched, along with 67.69 continuous seconds of aligned DSP audio. The largest stalls persisted without the midpoint renderer.

#### Elevator transition without command recording

Two Vulkan comparisons kept original-frame readback and hashing active and disabled the experimental GX command recorder. Both used the same warmed shader profile, a four-physical-core affinity limit and the 2.4-million-cycle CPU lead limit. Over the same early guest interval, the command-recording runs held 95.34–95.46% game speed. The direct image runs held 100.00–100.01%, and their 95th-percentile frame interval fell to 18.65–18.72 ms from 23.83–24.06 ms. Both modes held full game speed late and reached Heliport with zero interpreter fallback steps.

Early graphics-queue drains fell from 7,460–7,522 calls and 1.31–1.32 seconds with command capture to 1,448–1,459 calls and 0.38–0.39 seconds without it. All traced drains came from the guest idle path. The longest image gap still took 134.12–140.95 ms without command capture, compared with 138.63–144.80 ms with it. Both modes went about 93.15 ms of guest time between images at that point. A second recurring gap near the same guest tick lasted 69.76–72.36 ms without capture and 69.99–70.84 ms with it.

The two command-recording runs matched all 960 image hashes and 67.69 aligned seconds of DSP audio. The direct image runs matched all 959 overlapping images and 68.07 aligned seconds of DSP audio. Across modes, the first 443 image hashes matched after aligning their start. The two modes then diverged in frame cadence, and two same-tick player samples differed in the tracked actor word. The longest matching DSP interval between modes was 41.31 seconds. Disabling command recording reduces sustained overhead in this replay. The image and audio differences, and the long gaps that remain in both modes, still need to be understood before changing the high-refresh path.

A follow-up sampled the Windows threads during a direct-image run at approximately 2.6 ms intervals. During the 135.81 ms gap, the emulation thread was running in 45 of 54 samples and waiting in nine. The video thread was running in 16 of 54. During the 70.29 ms gap, the emulation thread was running in 24 of 28 samples while the video thread was waiting in 27. The sampler recorded no Ready states for either thread during those two gaps. The replays with and without the sampler matched 33.41 contiguous seconds of aligned DSP audio and differed elsewhere, so the snapshots describe the sampled run. The emulation thread was active through much of both gaps, and the active work still needs attribution to specific guest tasks or runtime functions.

#### Intermediate images through the elevator cutscene

A private four-core comparison on the i5-11400 and RTX 3060 Ti captured the end of the elevator cutscene and the entry to Heliport. Both replays used 1× offscreen Vulkan and warmed caches with no scheduled competing workload. The control captured original frames only. The independent renderer run started its worker earlier to resolve a graphics warm-up timeout in the first attempt. Both completed the replay with native dispatch and zero interpreter fallback steps.

The independent renderer produced a distinct intermediate image in 68 of 129 captured cutscene intervals and 2 of the next 830 intervals. At the five largest sampled picture changes in the cutscene, each intermediate luma grid matched the following original. Three of those five changes involved a uniform picture at one or both ends. Camera-cut verification still needs a camera marker or a visual check alongside the sampled images.

Over the cutscene window, a 119.88 Hz readiness model with 50 ms of reserve missed 172 of 273 refresh deadlines. Of those misses, 168 were waiting for original frames. The measured 95th-percentile interval between original images was 30.82 ms in the original-frame control and 52.06 ms with command recording and the independent renderer. Across the two runs, 508 of 960 original image hashes matched by capture order, and the longest contiguous DSP audio match was 31.21 seconds after alignment. This comparison measures the combined effect of command recording and independent rendering. The high-refresh trial remains private.

An earlier capture started just before the cutscene. The eight-entry command queue filled at source frame 26 when recording began before the worker was ready. Preparing the worker before launching the producer let both lanes drain all 960 images. Within the cutscene, 481 of 952 source intervals produced a distinct intermediate image. With the same 119.88 Hz model and 50 ms reserve, 234 of 3,048 modeled refreshes missed their deadlines, including 184 while waiting for original frames. Both runs had a gap between original images that spanned about 1.29 seconds of guest time and 1.25–1.28 seconds of wall time. Both reached Heliport with native dispatch and zero interpreter fallback steps. The longest contiguous DSP audio match was 31.84 seconds after alignment.

#### Separating command capture from midpoint rendering

Two recorder-only replays used the same early and late cutscene windows at 1× offscreen Vulkan. Each matched all 960 original image hashes against the corresponding recording-plus-rendering run. Their aligned DSP audio was identical across 66.89 seconds early and 65.70 seconds late. The early original-frame-only control matched the recorder-only run for 31.81 contiguous DSP seconds after alignment.

In the late cutscene, the two recording modes ran at 54–55% of the original game clock with detailed tracing enabled. The image-only control held 84%. Original-frame intervals at the 95th percentile were 30.82 ms for the image-only control, 48.59 ms for command capture, and 52.06 ms with the midpoint renderer. The GPU queue drains accumulated 375 ms in the control and 1,414–1,434 ms in the other two replays. The drains overlap graphics-thread work.

With detailed tracing disabled, the late window ran at 90.08% with image capture, 75.77% with command capture and 76.94% with the midpoint worker. The image-only and midpoint runs matched 67.53 aligned DSP seconds exactly. The recorder-only and midpoint runs matched 32.61 contiguous seconds. The slower recorder path persisted without detailed tracing, and DSP alignment varied across replay repeats.

One follow-up doubled the private GPU synchronization interval limit from 8,000 to 16,000 guest cycles between two 8,000-cycle midpoint controls. The wider limit reduced route-wide synchronization checks by about 5%, down to 4.26 million from 4.49–4.50 million. Late-cutscene speed fell to 71.00% from 76.17–76.94%. The trial matched all 960 original image hashes against the second control. DSP differences occurred between the two controls as well. All three reached Heliport and shut down with native dispatch and zero interpreter fallback steps. The private cutscene test keeps the 8,000-cycle limit.

Modeling a hold for original-frame intervals exceeding 50 ms reduced the early cutscene's modeled misses from 234 to 104 at 119.88 Hz with 50 ms of reserve. Misses waiting for originals fell from 184 to 58. The model held the previous picture through the 1.29-second guest interval. In the late cutscene, misses fell from 172 to 162, and approximately two seconds of modeled startup reserve were still required to meet every deadline. These are offscreen timing models.

#### Comparing repeated texture snapshots in the elevator recorder

The private recorder reused about 7.92 GB of immediate texture data over the elevator-to-Heliport route. It checked the byte content before each reuse. A trial performed the same equality check with SSE2 for full 64-byte blocks and the existing comparison for the tail. A standalone check detected a mutation at every byte position for lengths through 259 bytes and 31 offset combinations. For equal buffers from 4 KiB to 6 MiB, the trial reduced comparison time by 15–35% on warm buffers and 5–9% when rotating over two 24 MiB buffers on the i5-11400.

The first pair used command capture at 1× offscreen Vulkan with warm caches, lighter tracing, and four physical cores. The trial and control reused and copied the same byte counts, matched all 960 original image hashes, matched all 67.33 aligned seconds of overlapping DSP audio, and shut down with native dispatch and zero interpreter fallback steps. Late cutscene speed rose from 74.47% to 78.39%. The 95th-percentile interval between original images rose from 29.88 to 34.16 ms.

The trial ran first in a second pair with the midpoint renderer active. Late cutscene speed rose from 74.37% to 77.18%, and the 95th-percentile original-frame interval fell from 31.92 to 30.14 ms. Both workers changed geometry in 79 of 960 draws. The pair matched 508 image hashes per lane by capture order and 20.11 contiguous seconds of aligned DSP audio. Each run matched all 1,920 original and midpoint image hashes from a different earlier run with the existing comparator. The image differences reproduced an existing replay variation.

An audit replay ran both comparators on each eligible texture lookup. All 173,151 comparisons agreed and both lanes drained all 960 frames. The trial stays private while cutscene pacing and repeatable audio remain open.

#### Locating the elevator replay audio difference

Six earlier replays applied their first controller input on the same guest tick. Matching their DSP dumps against a timestamped capture found an offset change of 480 stereo sample frames during the cutscene. That is 14.99 ms at the captured sample rate. The matching regions regained the earlier offset later in the scene.

A private trace recorded the guest tick, source address, remaining blocks, and 32 PCM bytes for each audio DMA event. Two offscreen Vulkan runs with the 8,000-cycle GPU synchronization limit matched all 269,503 DMA blocks in their overlap, all 960 original image hashes, and 67.46 aligned DSP seconds. A third replay with a 16,000-cycle limit reproduced the earlier audio difference. All 269,719 paired reads used matching addresses and block counts. The maximum timestamp difference was 339 guest cycles, and 75,241 blocks contained different PCM bytes. The first changed block occurred about 6.44 seconds after the first controller input and one video field after the wider run entered the cutscene. The measured difference was already present when the DMA callback read guest memory.

Another pair reproduced the same result. The 8,000-cycle run matched all 269,719 overlapping DMA blocks against the first control. The 16,000-cycle run changed PCM in the same 75,241 blocks at the same guest ticks. The first difference occurred before the midpoint worker's launch threshold.

A trace of the active high-level DSP mixer compared 681 incoming mailbox values across a 1.13-second window around cutscene entry. The values matched throughout. All 21 mailbox writes within 18.52 ms of the first changed DMA block matched at the same guest ticks. This pair reproduced the longer PCM difference with 75,261 affected blocks and an onset one DMA buffer earlier. Both replays reached Heliport and shut down with native dispatch and zero interpreter fallback steps.

#### Voice parameters during the elevator cutscene

The earlier command-level probe linked the standard AX mixer object. After correcting the link input, two full traces captured 227 mixer calls apiece and agreed on all executed command lists, voice data, and PCM in the traced window. A narrower probe copied voice data for offline analysis around the first affected buffers. The narrow pair executed the same command lists on the same guest ticks in all 18 calls and used the same output addresses. Four active voices arrived at the first differing call with different mixing flags, channel gains, and gain ramps. One run held equal left and right levels for those voices. The other applied different left and right gains and nonzero ramps. All four voices had zero queued subframe updates in both runs.

Against the matching full-trace control, the narrow wider-interval replay wrote the first differing DMA payload about 5.21 ms before the DMA read. Each DMA payload matched the bytes already written by its mixer. Audio also differed between two replays using the 8,000-cycle limit. The capture identifies the affected voice parameters at the mixer input. The guest-side timing that sets those parameters remains open.

#### Writes to an affected elevator voice

A private Windows data watchpoint followed one left-channel gain across seven mixer calls. Each call had one native guest copy into the DSP voice block and one write-back from the mixer. The watched writes in the two replays occurred within six guest cycles of one another. The first changed gain appeared in the mixer write-back at the same guest tick in both runs. One run held the gain at 16,613 and the other reached 23,173. The next native copy supplied 23,197 in the latter run. The control matched all 269,775 shared DMA blocks against the earlier reference. The paired replay differed in 75,261 blocks and reached Heliport normally.

Disassembly and a follow-up watch linked the native copy to the guest voice staging block. The follow-up captured six writes to the staging gain. In its first changed buffer, the mixer again wrote 23,173. The game then stored 23,197 in the staging block about 0.10 ms after the mix and copied 23,197 into the DSP block on the next pass. The trace follows one channel through the feedback path. The updates that choose the voice's pan and ramp before the first changed mix remain open.

#### Scheduling the elevator gain ramp

The next watchpoint pair traced the same voice's left-channel ramp through 15 staging writes, DSP input copies, and mixer write-backs per replay. Both applied a ramp of 41 gain units per sample for one 160-frame audio buffer. The game staged that ramp one approximately 5 ms buffer earlier at the wider GPU polling interval. The copy and mixer write-back ticks matched at the first divergent ramp. The pair differed across 40 consecutive DMA blocks, about 10 ms of PCM. This measures one timing difference at cutscene entry. Earlier captures also showed longer audio differences.

An original-frame replay at the 8,000-cycle limit matched all 45 ramp writes and their guest ticks against the earlier-ramp replay with the midpoint renderer. It staged a gain change from 16,613 to 23,197 and used a ramp of 41 for the next 160 samples. The original-frame run and the later-ramp replay differed across the same first 40 DMA blocks and again after entering Heliport. Both ramp timings have now occurred at the 8,000-cycle limit. The earlier timing also occurs on the original-frame path.

#### Holding original frames in the timed cutscene compositor

A private 119.88 Hz offscreen pair ran the live Vulkan producer, midpoint worker, and timed compositor through the early elevator cutscene. Both runs used a 40 ms presentation reserve. The trial held the preceding original across all six gaps longer than 50 ms of guest time. The control skipped four of those slots and submitted repeated pictures in the other two. The longest original-frame interval remained about 1.28 seconds in wall time, matching the roughly 1.29-second guest interval.

Both runs submitted all 960 originals and 479 distinct intermediate images. Readiness misses fell from nine to six. The median age of an original frame at submission was 40.35 ms in the control and 40.34 ms in the trial. All 960 original image hashes matched by capture order, as did 68.07 seconds of aligned DSP audio. Both runs reached Heliport and shut down with native dispatch and zero interpreter fallback steps. This comparison measures timed software submissions in one offscreen pair.

A Windows pair ran the same 119.88 Hz scheduler in a 240×185 D3D11 output window on a 2560×1440 display at 165 Hz. Desktop capture saw every submitted frame in the common interval from originals 60 through 840, including 781 originals per run and 476 distinct intermediate images in the control versus 479 with the hold rule. The control displayed the following original about 24 and 30 ms early in two of the six long gaps. The trial kept the preceding original visible across all six gaps. The longest hold lasted 1.28 seconds, and both runs delivered about 69 frame IDs and 50 image changes per wall-clock second over the common interval.

All 960 original image hashes matched by capture order, and both runs reached Heliport and shut down with zero interpreter fallback steps. The desktop-sampled pair matched 98.11% of aligned DSP bytes, with 38.59 seconds of contiguous matching audio. A separate windowed pair with an obscured frame marker matched its full 67.85-second DSP overlap. The two control captures also differed in DSP output. Audio timing and camera cuts outside these long gaps remain open.

#### Deferring copies of the next original during short cutscene intervals

The early elevator capture contained 170 intervals between originals 60 and 840 where an intermediate image matched only the following original. In a desktop-sampled run with the long-gap hold already enabled, 167 such copies appeared in intervals of 50 ms or less. The six largest short-interval changes in the luma capture all had intermediate images identical to the following original. Desktop capture saw two of those changes about 30 and 20 ms before the originals' presentation slots.

A private compositor trial compared each eligible pose byte for byte with the following original, including its image layout. When the pose matched the following original and differed from the preceding original, the compositor skipped that submission. With the same long-gap rule enabled in both runs, the control submitted 289 such copies. The trial deferred 275 copies at matching source positions and submitted zero. It retained all 467 distinct intermediate images from the control and submitted 12 more. Both runs submitted the same 960 original image hashes in order, reached Heliport with zero interpreter fallback, and matched their full 66.57-second aligned DSP overlap.

The first trial's desktop capture lost access to the output window. A retest on the 165 Hz display captured every submitted frame ID over originals 60 through 840. It confirmed 166 deferrals and zero early copies, compared with 167 early copies in the earlier desktop-sampled control. The retest displayed all 781 originals and 477 distinct intermediate renders. Their hashes matched the corresponding renders in the control. Two additional control renders were absent from the retest submissions and fell outside the deferral rule. Over the 22.57-second interval, desktop frame IDs fell from 1,554 to 1,370 while distinct image changes stayed near 50 per second.

The retest submitted all 960 matching original hashes, reached Heliport with zero interpreter fallback and matched 67.62 aligned DSP seconds against the compositor's control run.

#### Preserving the original timing of elevator camera cuts

A read-only trace sampled the camera basis and position at the guest's draw dispatcher. It captured 1,241 view samples at a median interval of 16.83 ms. The trace run matched all 960 original and 960 intermediate image hashes against the earlier capture and matched 65.22 aligned seconds of DSP audio. Six short intervals with distinct midpoint images had large camera changes 2.53–12.74 ms before the following original. At each, the midpoint already showed the following camera view.

A private compositor trial flagged a change above 0.25 in any camera basis component or above 128 guest units on any position axis. The producer passed the game-clock timestamps to the compositor, which held the preceding original when a change fell between two source images. Both runs recorded the same 16 mapped intervals. The trial held all 16, including the six cuts where the control submitted a distinct midpoint. All 960 original image hashes matched. The runs shared 465 identical distinct intermediate images outside the holds. Seven other control midpoints were absent from the trial, and one appeared only in the trial. Both runs reached Heliport with zero interpreter fallback and matched their full 66.92-second aligned DSP overlap.

The windowed attempt logged the same 16 holds at submission. The desktop marker was obscured, leaving display verification open. Use `--camera-cut-ticks PATH_TO_TICKS` with `scripts/benchmark_frame_readiness.py` to model the hold at different refresh rates from a private capture. The file contains one cut's decimal guest-clock tick per line.

#### Omitting midpoint readbacks at cutscene holds

The original-frame producer published each guest timestamp before making its graphics packet available to the midpoint worker. This let the worker recognize the same long gaps and camera cuts as the compositor before capturing an image. The worker still applied the packet's memory updates and ran the full graphics command stream.

In a paired 1× offscreen Vulkan replay, the trial omitted 22 output readbacks, covering all 16 camera holds and all six long gaps. Both workers executed and rendered all 960 packets. Every one of the 938 retained midpoint images matched the control's full image hash, including images the compositor passed over. Both runs submitted identical original images and reached Heliport with zero interpreter fallback. The aligned DSP overlap matched for 67.56 seconds.

Worker replay and capture time summed to 75.35 ms in the control and 73.35 ms in the trial over the 22 held packets. Timing also varied across retained packets. This pair establishes image parity when the readbacks are skipped and leaves the end-to-end speed effect open.

#### Dropping expired cutscene midpoints

After a late timer wake, a ready midpoint could still enter the submission path. The compositor then waited its minimum interval before submitting the next original. The private trial checks the host clock immediately before scheduling the midpoint and drops it when the next original is already due or too close to leave that interval.

In paired 1× offscreen Vulkan replays, the compositor deliberately paused at four ready, distinct midpoints until their following originals were overdue. Once the pause ended, the control took 4.45–4.72 ms to submit those originals. The trial took 0.03–0.10 ms and skipped all four expired midpoints. It also discarded eight naturally expired midpoints. Both replays submitted 960 originals, reached Heliport at 100% median game speed and reported zero interpreter fallback steps.

The two game captures started one original apart. All 959 overlapping original image hashes matched after alignment, and both runs held the same six long gaps. The DSP tracks matched for 30.66 contiguous seconds and differed elsewhere. Visible-monitor behavior remains unverified for this trial.

A separate 119.88 Hz compositor test fed both runs the same generated image stream and source timestamps. All 960 original images and guest timestamps matched, and both runs held the same scripted camera cut and long gap. The control submitted all four expired midpoints and took a median 4.52 ms to submit the following original after detecting the delay. The cutoff skipped all four and took 0.002 ms.

#### JIT compilation during the elevator transition

Two native Windows Vulkan replays sampled host instructions on cores outside the four-core replay limit. The roughly 71 ms gap showed the emulation thread in memory writes routed through the runtime, with the video thread waiting. The roughly 140 ms gap showed JIT analysis and code generation in both runs. Host suspension and timer jitter made these instruction samples unevenly spaced, so they identified functions for direct timing.

The timed JIT entry point handled 3,050 blocks from the main game module during the longest gap in each of two replays. The calls occupied 63.32–64.74 ms of the 144.01–147.17 ms interval. Of those entries, 3,049 had no earlier compile in the trace since the last cache clear. The last clear occurred during checkpoint restoration, before the transition. The JIT work recurred with warm Vulkan shader caches, both with and without experimental GX command recording. There were no JIT compilation calls during the shorter recurring gap, which used about 30.26 ms of guest time in both runs. Both replays reached Heliport with zero interpreter fallback steps. Their longest aligned DSP match was 41.24 seconds, consistent with the audio timing difference seen between the recording modes.

A third Vulkan replay timed the same 3,050 compilations at 74.36 ms within a 163.34 ms gap. It also looked for writes translated to graphics or MMIO addresses around the shorter gap. The trace recorded none in the selected interval. The earlier instruction samples were in a write routine that also handles ordinary memory, so the shorter gap remains unattributed.

On the same Windows runner, a Direct3D 11 replay without command recording reached the same room and repeated both gaps. The 3,050 compilations occupied 65.37 ms of the 154.23 ms gap. The shorter gap lasted 85.01 ms and had no JIT compilation. The Direct3D 11 run held 98.81% early game speed and 100.01% late, and it shut down normally with zero interpreter fallback steps. The two backends matched 41.24 contiguous seconds of aligned DSP audio, with differences elsewhere. This Direct3D 11 profile started without a scene-specific shader cache. The compile burst occurred on both backends on the local RTX 3060 Ti.

One Vulkan replay timed the compiler phases within the same 3,050-block burst. Code generation accounted for 53.49 ms of the 70.55 ms in the JIT entry point. Block analysis took 7.20 ms and block finalization took 7.05 ms. The full gap lasted 155.24 ms. Compared with the Vulkan run without phase probes, the first 443 images matched. Image cadence, a tracked actor word at two sample ticks, and DSP alignment then differed. The phase breakdown measures the captured compile burst and points to code generation as the main cost to address.

#### Warming elevator JIT blocks before use

A private Vulkan runner recorded the demand compile entries for the long elevator gap. The profile stored each entry's CPU feature flags and a short instruction signature. Test replays checked those fields and the current address translation before compiling the entries in small batches during earlier ordinary JIT calls. The trial skipped register-value specialization in the warmed blocks. The profile and the instrumented runtime stayed local.

Two controls left all 3,050 compile calls in the gap, which took 136.75–138.96 ms. The two warm-up replays compiled 3,049–3,050 profile entries earlier. They recorded zero or one demand compilation in the gap and shortened it to 97.65–97.84 ms. All four runs reached Heliport and shut down normally with zero interpreter fallback steps. About 93.14 ms of guest time elapsed between the images in every run. Earlier compilation occupied about 75 ms in each warm-up replay, across 193–194 guest video fields. The longest batch of timed compile calls was 0.66 ms. The shorter hitch remained near 80 ms.

The controls matched all 960 images, all 201 sampled player states and 67.94 seconds of aligned DSP audio. Both warm-up runs changed image cadence and audio alignment. Their longest contiguous DSP matches against the controls were 10.52 and 41.21 seconds. One paired comparison matched all 194 common-tick player samples. The other differed at two ticks in the tracked actor word. The hitch was shorter in both warm-up runs. The trial remains private while the timing differences are open.

A follow-up required at least 1.2 ms of clock headroom before starting another warm-up block. It compiled 659 entries ahead of the transition across 44 guest fields. The gap took 124.56 ms and still included 2,391 demand compile calls. The run reached Heliport. It differed from the control in image cadence and in the same tracked actor word at two sample ticks, and matched 33.32 contiguous seconds of aligned DSP audio. This deadline check limited how much work could move earlier and did not restore timing parity.

#### Link-time optimization of the Windows JIT

A private Windows build enabled MSVC link-time optimization for seven translation units covering JIT compilation, register caching, instruction analysis, constant propagation, and x64 emission. The build kept demand compilation, the target instruction set, and guest timing settings. Two Vulkan runs replayed the elevator with warm shader caches, the same four-core affinity limit, and no GX command recording. A fresh control used the same settings and the ordinary optimized MSVC objects.

The link-time optimized runs took 141.27–149.15 ms in the long gap, with 61.61–64.60 ms in demand compilation across 3,050–3,051 calls. The control took 140.49 ms, with 62.63 ms in 3,050 calls. The shorter gap took 80.76–82.12 ms versus 83.28 ms. Process CPU use over the wider measured route was 511–542 ms per guest second versus 516 ms in the control. All three runs reached Heliport and exited normally with zero interpreter fallback steps. The longest DSP matches against the control were 33.38 and 41.21 seconds. Both comparisons differed in image cadence and in the tracked actor word at two sampled ticks. The trial produced no repeatable compile-time or frame-pacing improvement.

#### Register transaction tracking during elevator JIT compilation

A private Windows trial used a bitset to track pending guest register-cache transactions in the x64 code generator. Commit and revert visited only the marked registers, and compiler forks saved and restored the bitset with the register state. Two opposite-order pairs ran the Disc 1 elevator route on offscreen Vulkan with warm shaders, separate video and CPU threads, Standard cache handling, and one logical processor on each of two i5-11400 cores.

Across the four runs, about 3,050 JIT blocks compiled during the transition. The trial spent 58.78–59.28 ms compiling those blocks, compared with 61.39–62.55 ms in the controls. Code generation accounted for 45.12–45.49 ms in the trial and 47.57–48.39 ms in the controls. The worst vertical blank interval across each replay ranged from 60.48 to 113.04 ms in the trial and 56.32 to 104.63 ms in the controls. All four completed the input sequence and shut down normally with native dispatch and zero interpreter fallback steps. The controller sequence started on different guest fields. The longest aligned DSP match between the two controls was 5.18 seconds, within the 5.18–5.21 second range of the trial comparisons.

The follow-up used the first guest field after a fixed guest-clock target for controller input in both runs. Both compiled the same 3,053 transition blocks in the same order. The trial reduced transition compilation from 65.04 to 59.52 ms (8.5%) and code generation from 50.85 to 45.52 ms. The two runs had identical exit screenshots during the codec call and exactly matched 63.11 seconds of overlapping DSP audio with zero alignment shift. Both held 100.23% sustained game speed and completed with native dispatch and zero interpreter fallbacks. The longest replay-wide interval between emulated video fields rose from 56.23 to 66.00 ms. That trial stayed private while the frame-pacing effect was unresolved.

The later comparison kept the shipped register-location optimization in both variants and replayed recorded controller polls through the Heliport handoff. Two opposite-order pairs ran at Direct3D 11 feature level 10.0 with one high-refresh worker on two physical i5-11400 cores. Both pairs compared the same 3,049 compile entries in the longest source gap. Compile time fell from 58.65–58.86 ms to 55.98–56.20 ms. The source gap fell from 138.58–139.53 ms to 135.96–137.20 ms, with 93.01 ms of guest time across that interval in each run. Post-arrival output stayed near 114 draws/s offscreen. The 95th-percentile original submission interval increased by 0.23–0.55 ms.

Both pairs matched all 960 original image hashes and at least 67.87 aligned seconds of DSP audio. The Heliport arrival tick and all controller polls consumed by each run matched the recording. Across the pairs, 934–937 framebuffer timestamps matched by sequence. Every run shut down with native dispatch and zero interpreter fallback. The optimization reduces compilation work during the restore hitch. The gap still spans several display refreshes.

The standard runner was relinked with the changed objects and ran nine-second headless checks at 1×. It covered the Disc 1 Ocelot checkpoint on Vulkan and the Disc 2 pursuit checkpoint on Direct3D 11 and OpenGL. Both variants advanced gameplay and drew new frames at the original guest clock, and all six runs shut down with native dispatch and zero interpreter fallback. The source patch also applied cleanly to both the pinned checkout and a checkout with the earlier register-location patch applied. A second application left each checkout identical to its first result.

#### Single-mask register-cache transactions

A follow-up kept the pending x64 register transactions in one bit mask. Commit cleared the mask, revert visited the marked registers, and compiler forks saved and restored the mask with cached register state. A Windows control and trial replayed the elevator at 1× offscreen Vulkan, starting controller input on the same guest field with warm shaders and the original game clock.

Both compiled 3,054 blocks during the transition. The matching address sequence covered 3,052 blocks. Measured wall time inside the compiler went from 74.42 to 76.18 ms, while time in code generation stayed near 58 ms. Process CPU time over 59.64 matched guest seconds fell from 650 to 639 ms per guest second. The replay-wide 95th-percentile VBlank interval was about 17.3 ms in both runs, and the longest intervals were 65.88 and 65.62 ms. Both advanced the same number of frames per guest second, completed the controller sequence and exited with native dispatch and zero interpreter fallback steps. The screenshots differed, and the DSP comparison matched 41.31 contiguous aligned seconds with variation elsewhere.

The same control executable replayed the route again from the same input field. This run compiled 3,053 transition blocks in 68.10 ms and recorded a 126.20 ms maximum VBlank interval. Its screenshot differed from the first control, and the two controls matched 10.58 contiguous aligned DSP seconds. This repeat establishes variability even with the fixed input field. The single-mask trial was dropped after measuring a longer compile burst than either control.

#### Reusing JIT code range nodes

When the JIT uses the front of a free code range, the runtime reuses its nodes in the address and size indexes. The remaining range keeps its position in address order and is reinserted under its new size. In a Windows microbenchmark, 210,000 trims allocated 420,140 nodes in the control and 140 in the trial, including the same 140 initial allocations. A randomized comparison matched the address and size order after all 250,000 insert and erase operations in optimized and iterator-checked Windows builds.

Two opposite-order pairs replayed the recorded Dock-to-Heliport input through the 144 Hz offscreen prototype. All four used the same six physical i5-11400 cores, RTX 3060 Ti, Direct3D 11 feature level 10.0 and 1× internal scale. The pairs compiled the same 3,049 blocks at the same game ticks in the post-arrival gap.

| Replay order | Compilation in the gap, control → trial | Source-frame gap, control → trial |
| --- | ---: | ---: |
| Control first | 65.84 → 61.62 ms | 151.88 → 144.92 ms |
| Trial first | 64.66 → 61.31 ms | 148.95 → 144.43 ms |

All four matched the 2,400 original hashes, shared audited extra images, 576 sampled player states, 7,675 controller polls and at least 68.13 aligned seconds of DSP audio against the export-budget reference. They shut down normally with native dispatch and zero interpreter fallbacks. These measurements cover the checkpoint replay. The post-arrival gap still spans multiple refreshes.

The standard Windows runner rebuilt from 40 verified pinned checkouts and passed nine-second 1× headless checks on Vulkan with the Disc 1 Ocelot checkpoint and on Direct3D 11 and OpenGL with the Disc 2 pursuit checkpoint. All three used the original 486 MHz clock, sustained 99.39–99.57% guest speed and shut down with native dispatch and zero interpreter fallback. The two pursuit checks still recorded long render holds while video fields advanced, with maximum frame intervals of 2.43 seconds on Direct3D 11 and 3.01 seconds on OpenGL. This checks the standard runner at original cadence. Older physical hardware and fullscreen high refresh remain open.

#### Reusing JIT register locations across blocks

The x64 JIT computes the PowerPC register memory operands when it constructs the integer and floating-point caches. Starting a block resets each entry with its existing operand. Stores also use that operand. The previous reset called the virtual address lookup 64 times per block. A Windows microbenchmark timed five samples of 300,000 integer and floating-point reset pairs after one warm-up. Median thread cycles per pair fell from 1,151 to 961, and wall time fell from 459 to 385 ns.

Two Vulkan pairs replayed the Disc 1 elevator transition with warm shaders, two physical i5-11400 cores, and controller input beginning on the same guest field. The ordinary FIFO pair ran the control first. The deterministic FIFO pair ran the patch first.

| GPU scheduling | Transition compile time | Full traced compile time |
| --- | ---: | ---: |
| Ordinary | 90.45 → 75.52 ms | 519.28 → 528.99 ms |
| Deterministic | 101.47 → 77.94 ms | 534.68 → 469.45 ms |

The deterministic pair compiled the same 3,053 transition blocks and all 17,198 traced blocks in the same order at identical guest ticks. Its full aligned DSP overlap matched for 63.05 seconds. The ordinary pair matched 28.42 contiguous seconds. End-of-route screenshots differed within both pairs. Game speed was 99.15–99.79% in the ordinary pair and 92.60–100.23% in the deterministic pair. All four completed with native dispatch and zero interpreter fallback steps. Host pacing varied enough that the replay-wide speed figures cannot isolate the effect of the register change. The reset microbenchmark measures its direct CPU saving.

The uninstrumented Windows source build replayed the Ocelot introduction on Vulkan and the Disc 2 pursuit on Direct3D 11 at 1×. Both completed at the original 486 MHz guest clock setting with native dispatch and zero interpreter fallback steps. The short smoke runs sustained 94.20% and 85.35% game speed respectively. Sustained pacing on older physical hardware remains open.

#### Deterministic FIFO as an elevator audio reference

Two 1× offscreen Vulkan replays used the same Windows control executable, save, shader cache, two-core affinity and guest input field as the ordinary-FIFO controls. The trial used the runtime's deterministic `fake-completion` GPU scheduling mode with separate CPU and video threads. Both trial runs matched the entire 62.89-second aligned DSP overlap. The ordinary controls matched 10.58 contiguous aligned seconds. A comparison across scheduling modes matched 27.98 contiguous seconds, with differences elsewhere. The end-of-route screenshots differed within both settings. The deterministic runs established a repeatable audio reference for this pair.

The deterministic runs sustained 99.13–100.19% guest speed. Over 59.63 matched guest seconds they used 528–543 ms of process CPU per guest second, versus 647–650 ms in the ordinary controls. All four drew about 41.7 original images per guest second. The deterministic runs measured 19.53–20.13 ms at the 95th percentile for VBlank, versus about 17.30 ms in the ordinary controls. The longest intervals were 77.25–150.15 ms and 65.88–126.20 ms, respectively. Both modes completed the route with native dispatch and zero interpreter fallback steps.

A separate private pair used deterministic scheduling to compare command capture alone with capture and the midpoint renderer. The pair matched all 960 original image hashes in order and the entire 67.97-second aligned DSP overlap. Guest timestamps were identical for 954 originals and within 0.24 ms for the remaining six. Both reached Heliport with 100% median guest speed, zero samples below 95% and zero interpreter fallback steps.

The midpoint worker replayed all 960 packets and changed geometry matrices in 497 draws. The timed compositor submitted 960 originals and 647 midpoints offscreen. Of the midpoints it submitted, 477 differed from both neighboring original images. It held the preceding original across six long gaps and dropped nine expired midpoints. The result covers this deterministic gameplay-to-cutscene replay on the local PC.

#### Deterministic elevator frames on the 165 Hz display

The initial visible run used a 240 × 185 compositor window on the primary 2560 × 1440 display at 165 Hz. Desktop capture recorded all 781 originals and all 457 distinct intermediate images in the interval spanning originals 60 through 840. The capture missed the opening and closing originals because it began after the first submission and stopped at its fixed time limit. The follow-up waited for the desktop capture to initialize before starting the replay and sampled through the compositor's last frame. The window remained out of the foreground in both valid runs.

The full desktop capture observed all 1,610 submitted frame IDs, including all 960 originals and all 479 intermediate images that differed from both neighboring originals. Over 25.52 seconds, the display showed 63.05 frame IDs and 49.18 distinct image changes per second. The longest interval was 1.29 seconds during an original-frame hold. DXGI's frame-statistics polling observed 1,218 submitted IDs in the same run, while the desktop marker identified every submitted ID.

Compared with the offscreen capture-only reference, the full visible run matched all 960 original image hashes and 68.07 aligned seconds of DSP audio. The guest timestamps matched exactly for 956 originals. The other four differed by no more than 0.173 ms. The run reached Heliport at 100% median game speed with zero samples below 95%, zero interpreter fallback steps and normal shutdown.

#### Elevator midpoint frames with the ordinary GPU scheduler

The Windows diagnostic used ordinary separate-thread Vulkan scheduling, GPU synchronization off, and Standard cache handling. A capture-only control and two runs with the midpoint worker reached Heliport at 100% median game speed with zero interpreter fallback. Both worker runs matched all 960 original image hashes and submitted 477–478 distinct intermediate images. The guest timestamps on the original images matched exactly for 828–888 originals. Their largest differences were 12.19–14.13 ms. All three had zero samples below 95% game speed during the 960-image interval. Slow samples elsewhere fell after that capture interval.

The primary-monitor run matched the full 66.41-second aligned DSP overlap against the capture-only control. The secondary-monitor run matched 41.24 contiguous seconds, with differences elsewhere. The focus guard hid both probe windows when it detected overlap with the foreground application. Desktop delivery remains unverified under ordinary scheduling.

A second capture-only run matched all 960 original image hashes and the entire 62.22-second aligned DSP overlap against the first control. It recorded 43 of 118 speed samples below 95% during the capture interval, compared with zero of 102 in the first. Its original guest timestamps matched for 899 of 960 images, with a maximum difference of 11.20 ms. Its DSP audio also matched the full overlap with the primary-monitor run, and matched 41.24 contiguous seconds with the secondary-monitor run. This repeat demonstrates timing variability with capture alone. The secondary audio difference remains unattributed.

#### Pacing elevator frames from guest timestamps

The private offscreen compositor projected each original frame's deadline from the previous deadline and the elapsed game time. It constrained that projection to a window after the producer's publication timestamp. On a previously recorded slow replay, a schedule tied to the opening guest timestamp would have fallen behind frame availability by up to 5.51 seconds. The projection window let deadlines follow the producer through delays. Each independent midpoint draw kept the existing cutoff that reserves time for the following original.

The Windows replays used warm caches, ordinary Vulkan GPU scheduling, the Standard cache setting and a 119.88 Hz compositor timer. The control targeted 40 ms after publication. The two trials allowed the game clock to advance that deadline by up to 20 ms or one nominal refresh interval (8.34 ms).

| Schedule | Original interval error p95 / max | Median original publication-to-submission time | Distinct extra renders | Missing input at deadline |
| --- | ---: | ---: | ---: | ---: |
| Publication only | 7.15 / 45.40 ms | 40.33 ms | 476 | 7 |
| Guest time, up to 20 ms earlier | 1.30 / 95.46 ms | 33.74 ms | 411 | 78 |
| Guest time, up to one refresh earlier | 2.81 / 27.52 ms | 35.82 ms | 476 | 8 |

Interval error is the absolute difference between the interval separating consecutive original submissions and the elapsed time on the guest clock for those same images. The one-refresh trial and control each submitted 476 images that differed from both adjacent originals. Of those, 473 matched at the same sequences. Across all submissions, including the midpoint lane, the p95 interval was 20.40 ms in the one-refresh trial and 19.22 ms in the control.

All three runs submitted all 960 original images in the same order, with matching hashes and the same six long-gap holds. Both trials matched their entire aligned DSP overlap with the control, covering 67.97 and 68.16 seconds respectively. The three replays reached Heliport at 100% median game speed with zero interpreter fallback steps. During the capture, the control and one-refresh trial had zero speed samples below 95%. The 20 ms trial had two. These measurements cover one offscreen run per setting. Monitor presentation remains unverified for this scheduler.

#### Guest-clock pacing during Heliport gameplay

Two opposite-order Windows pairs replayed the same Heliport movement inputs with the elevator test's ordinary Vulkan scheduling, warm caches, and independent midpoint renderer. The private offscreen compositor used the 119.88 Hz timer and compared the 40 ms publication deadline with the one-refresh guest-clock advance. All four submitted 960 originals, matched all 555 sampled player states at the same guest ticks and ran at 100% median game speed. Each pair matched its full aligned DSP overlap, at least 35.90 seconds. All four completed the route and exited normally with zero interpreter fallback steps.

| Replay order | Original interval error median / p95, control → trial | Median original publication-to-submission time, control → trial | Distinct extra renders, control → trial | Offscreen submissions/s, control → trial |
| --- | ---: | ---: | ---: | ---: |
| Publication first | 0.91 / 4.26 → 0.17 / 0.45 ms | 40.36 → 39.08 ms | 919 → 945 | 117.59 → 119.16 |
| Guest clock first | 0.76 / 2.92 → 0.20 / 3.65 ms | 40.36 → 38.53 ms | 940 → 935 | 118.81 → 117.83 |

The player state and DSP results held across both run orders. Original image hashes matched at 938 and 932 sequences in the two pairs. The two unmodified controls matched at 937 sequences, and original frame timestamps also varied between repeats. The trial reduced typical original timing error and publication-to-submission time in both orders. Tail latency varied. The longest all-submission interval fell from 105.49 to 19.22 ms in the first pair and rose from 34.12 to 84.56 ms in reverse. These are offscreen results from the local i5-11400 and RTX 3060 Ti. Physical display timing and behavior on older hardware remain open.

#### Keeping the original frames at 165 Hz

Two independent Vulkan workers rendered poses at one-third and two-thirds of each original Heliport frame interval. The previous 165 Hz scheduler selected the image nearest each timer slot. The trial reserved one slot for every original frame and used elapsed guest time to decide how many extra slots fit in each interval. On intervals with room for one extra frame, it selected the two-thirds pose. The original deadline followed guest time, up to one 165 Hz interval ahead of the 40 ms publication deadline.

| Offscreen schedule | Original images submitted | Changed images/s | Median original publication-to-submission time | All-submission interval p95 |
| --- | ---: | ---: | ---: | ---: |
| Nearest timer slot | 881 | 162.70 | 85.38 ms | 6.35 ms |
| Preserve every original | 960 | 161.20 | 38.92 ms | 10.78 ms |
| Preserve originals and skip unused readbacks | 960 | 161.36 | 38.96 ms | 10.80 ms |

The first trial submitted 1,615 extra images distinct from their adjacent originals and from each other within the same interval. Both runs held 100% median game speed, matched 555 player-state samples at identical guest ticks and matched 36 seconds of aligned DSP audio. Of the 881 originals observed in both runs, 833 matched by full-image hash.

The follow-up gave the workers the same guest timestamps and slot rule as the compositor. The workers replayed the graphics commands and bypassed all 248 readbacks for poses outside the slot budget. The run again submitted 1,615 distinct extras, matched all 555 player-state samples and 36 seconds of aligned DSP audio, and matched 918 of 960 original image hashes against the first trial. Readiness misses fell from 36 to 29. The two workers used approximately 7.52 CPU seconds during 15.76 seconds of capture, versus 7.24 during 15.87 seconds in the first trial. One run per setting establishes the readbacks avoided. It leaves the effect on worker CPU cost and pacing open.

All three runs used ordinary Vulkan GPU scheduling at 1× and completed with zero interpreter fallback steps. These tests exercised software submission on Windows. Display timing and older-hardware performance remain open.

#### Aligning submissions to fixed 165 Hz slots

The compositor trial aligned the projected original deadlines to a 165 Hz timer grid. It reserved a separate slot for each original and placed its two available poses on intervening slots. Replaying publication timestamps from the continuous control estimated 161.62 distinct images/s at 6.06 ms p95 spacing with a 40 ms source allowance. Replaying timestamps from the slower grid run estimated 139.69 images/s. Adding one refresh of reserve raised that estimate to 143.78 images/s.

The first live grid run submitted all 960 originals and missed 536 pose readiness deadlines. Game speed reached 72.36% at the median. The producer completed the route and shut down normally. The harness stopped the workers before they finished processing all packets, so this run did not pass the full comparison.

The grid repeat completed both geometry streams. Compared with the continuous schedule, it submitted the same 960 originals. Changed-image output fell from 160.49 to 128.99 images/s, and p95 submission spacing rose from 10.87 to 17.77 ms. During capture, one of 59 game-speed samples fell below 95% in the control and 24 of 61 in the repeat. Median original age at submission fell from 39.18 to 37.15 ms. The repeat matched the control on all 555 player-state samples at the same guest ticks, 899 original image hashes and 34.75 aligned seconds of DSP audio. Both completed the route and shut down normally with native dispatch and zero interpreter fallback steps. The grid trial fell short of the 165 Hz pacing target in both runs.

#### Heliport fixed slots with one refresh of extra reserve

The offscreen prototype tested an optional 46.06 ms reserve against its 40 ms reference. The trial also anchored the first slot to startup readiness if its planned time had already passed. Both runs used the same Heliport input, 1× Vulkan rendering, two independent pose renderers and the 165 Hz software grid. The extra-reserve run went first.

| Reserve | Originals submitted | Distinct extra images | Image changes/s | Submission interval p95 | Median original age at submission |
| --- | ---: | ---: | ---: | ---: | ---: |
| 40.00 ms | 960 | 1,628 | 162.15 | 6.36 ms | 37.28 ms |
| 46.06 ms | 960 | 1,607 | 161.05 | 6.46 ms | 43.32 ms |

Both runs submitted the originals in order, matched all 555 sampled player states and matched 35.91 aligned seconds of DSP audio. They matched 928 original images by full hash. Neither sampled game speed below 95% during capture. Both completed the route with native dispatch and zero interpreter fallback steps. Six reference submissions and ten trial submissions were at least one target refresh interval late. The extra reserve added 6.04 ms to median original age in this pair.

A separate 40 ms repeat submitted all 960 originals and produced 121.39 changed images/s, with 17.98 ms p95 submission spacing and 23 of 62 capture speed samples below 95%. This repeat shows that near-target software pacing still depends on producer and worker delivery. The primary display reported 2560 × 1440 at 165 Hz. The visible test found no placement clear of the foreground application and exited before presenting. The measurements above cover offscreen submissions.

#### Heliport output on the 165 Hz display

The 40 ms schedule next ran in a 240 × 185 window on the primary 2560 × 1440 display at 165 Hz. The non-activating probe submitted all 960 originals and 1,594 distinct independently rendered poses. Desktop Duplication observed 2,501 submission IDs in order over 15.97 seconds, or 156.54 distinct images/s, with a 12.03 ms p95 interval. It saw 938 originals and 1,563 poses. DXGI frame statistics independently reported one more original. Every original absent from the desktop samples fell across a capture that accumulated multiple desktop updates, leaving full display coverage unverified.

The Desktop Duplication sampler initially read the two ID bytes in reverse order. Reversing those bytes in the captured records gave the counts above. The updated sampler decodes the BGRA pixels directly and queues crop readbacks so acquisition can continue while the GPU finishes earlier copies. A follow-up identified 596 images before the probe hid to avoid the foreground application. It recorded zero full staging-ring events. Another repeat hid the probe as the first frame arrived and yielded no desktop IDs. [Direct3D nonblocking maps](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_map_flag)

The full desktop run matched 555 player-state samples at identical guest ticks, 951 of 960 original image hashes and 36.10 seconds of aligned DSP audio against the offscreen reference. The median game speed during capture was 100%, with one of 58 samples below 95%. The game completed the route with native dispatch and zero interpreter fallbacks. The test covers this scene on the local PC.

#### Submission delays during Heliport pacing

The longest desktop capture interval was 98.44 ms between consecutive submission IDs with one accumulated desktop update. The second submission began 118.40 ms after its planned deadline and took 3.19 ms to update, draw and present. The source timestamp preceded the deadline by 38.18 ms. That timestamp records when the producer captured the image. The producer copied it to shared memory and committed it separately, so the timestamp alone leaves image readiness at the deadline unknown.

The private compositor traced its original-image wait, timer wake, message pump, image hash and submission. Two opposite-order pairs of offscreen Windows replays used the 40 ms reserve and the same 165 Hz scheduling settings. The trial registered only the compositor thread with the Windows Games multimedia scheduling class. Every replay submitted all 960 originals. [Microsoft Multimedia Class Scheduler Service](https://learn.microsoft.com/en-us/windows/win32/procthread/multimedia-class-scheduler-service)

| Run order | Compositor scheduling | Distinct extra renders | Changed images/s | Submission interval p95 | Longest interval | Longest timer wake overrun |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Ordinary first | Ordinary | 1,578 | 158.66 | 6.52 ms | 122.12 ms | 37.16 ms |
| Ordinary first | Windows Games | 1,624 | 159.16 | 6.35 ms | 30.64 ms | 0.93 ms |
| Windows Games first | Windows Games | 1,588 | 159.53 | 6.36 ms | 42.33 ms | 1.06 ms |
| Windows Games first | Ordinary | 1,604 | 157.82 | 6.54 ms | 119.12 ms | 92.94 ms |

Ordinary scheduling produced a 42.98 ms gap in the first pair and a 98.60 ms gap in the reverse pair with the next images already readable at least 5.60 ms ahead of their deadlines. The timer returned 37.16 ms and 92.94 ms late, respectively. The two longest ordinary intervals approached 120 ms and each crossed a dropped pose. The original images were available when the compositor next checked, and the recorded scopes leave the exact cause open. The reverse-order Games run's longest interval spanned 42.42 ms on the planned grid and ended within 0.54 ms of the deadline. Every recorded Games submission started within one refresh of its adjusted deadline.

Both pairs matched all 555 sampled player states. They matched 914 and 928 of 960 original image hashes and 35.87 and 35.81 aligned seconds of DSP audio, respectively. All four replays held 100% median guest speed and shut down normally with native dispatch and zero interpreter fallbacks. In the first pair, one of 58 capture samples fell below 95% with ordinary scheduling and three of 59 did so with Games scheduling. Neither mode fell below 95% in the reverse pair. The primary display preflight found no clear corner for the test window. Display delivery with this scheduling change remains unverified.

#### Timer overruns in dropped pose slots

The expanded compositor trace measured all 2,878 scheduling attempts per Heliport replay, including slots dropped before submission. With ordinary thread scheduling and the existing trace output, the longest offscreen submission gap was 124.72 ms. A timer wait inside a subsequently dropped pose slot returned 121.63 ms after its deadline. The next original was already readable when the compositor reached it and was submitted 0.05 ms later.

A second ordinary-scheduling run used a 1 MiB output buffer. The longest measured submission logging call fell from 7.83 ms to 0.12 ms, while a timer in a dropped pose slot still returned 114.81 ms late and produced a 119.57 ms submission gap. Guest speed fell below 95% in 22 of 65 capture samples with ordinary logging and in two of 60 with buffered logging, so the difference in image throughput across these runs also includes differences in source timing. Both runs submitted all 960 originals, matched all 555 player-state samples and 32.80 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks.

With the same output buffer and Windows Games scheduling enabled for the compositor thread, the worst timer return overrun across submitted and dropped slots was 0.99 ms. The run submitted all 960 originals and 1,593 independent poses at 159.78 changed images/s with 6.37 ms p95 submission spacing. In the longest gap of 54.87 ms, the scheduler waited 19.02 ms for the next original to become readable. Around that gap, consecutive original source timestamps were 50.85–51.38 ms apart across only 14.02–18.38 ms of guest progress. This puts source delivery on the critical path once compositor wake overruns are smaller. The buffered pair matched all 555 player-state samples, 885 original image hashes and 35.84 aligned seconds of DSP audio. Both ran at 100% median guest speed and shut down normally with native dispatch and zero interpreter fallbacks. The foreground application occupied the primary display's test positions, so the comparison ran offscreen.

#### Waking the compositor ahead of its deadline

The private compositor trial requests the high-resolution Windows timer 300 μs before a submission deadline and finishes the bounded remaining wait against the monotonic clock. Both modes keep the same 165 Hz software grid, 40 ms reserve, buffered logs and Windows Games scheduling. [Windows high-resolution waitable timer](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)

| Run order | Deadline timer p95 wake error / p95 submission interval / longest interval | Early wake p95 wake error / p95 submission interval / longest interval |
| --- | ---: | ---: |
| Deadline timer first | 0.561 / 6.411 / 24.402 ms | 0.259 / 6.298 / 18.295 ms |
| Early wake first | 0.548 / 6.360 / 18.331 ms | 0.261 / 6.306 / 18.072 ms |

Both pairs submitted all 960 originals and 1,665–1,668 independently rendered poses at 164.22–164.51 software submissions/s. The early wake used 16.62 ms of compositor CPU per wall second, compared with 5.87–8.81 ms in the controls. Both pairs matched all 555 movement samples and at least 36.03 aligned seconds of DSP audio. They matched 954 and 960 original image hashes and completed with native dispatch and zero interpreter fallback steps. The active test desktop exposed one 1600 × 900 display at 60 Hz and had no clear test-window placement. These comparisons measure offscreen submission timing. The early wake remains optional pending a high-refresh display test.

#### Using an earlier Heliport pose when the later pose misses its slot

The private Heliport compositor can use either of two independently rendered poses when the 165 Hz grid leaves one extra slot between originals. It prefers the later pose. If that pose is unavailable at the deadline, it uses the earlier pose from the same graphics packet if it is ready and there is enough time before the scheduled original. The compositor keeps the original slots on the same guest-clock schedule.

In an offscreen test, the reader deliberately hid selected later poses while both Vulkan workers continued rendering. The number of eligible holes depended on each run's original-frame grid. The original policy left all 11 affected slots empty. The earlier-pose policy filled all 16 affected slots in its run. Fifteen of those images differed from both adjacent originals. All substitutions were submitted between their corresponding originals, and both runs preserved all 960 originals. Offscreen submission rates were 163.02 and 164.34 images/s. The 95th-percentile original submission delay was 0.28 and 0.30 ms, respectively. Each run completed with native dispatch and zero interpreter fallback. They matched all 555 sampled player states and 36.00 aligned seconds of DSP audio.

With fault injection disabled, the control and trial submitted all 960 originals at 164.41 and 164.29 total images/s. The trial never needed the earlier pose. Both runs matched 555 player-state samples and 36.06 aligned seconds of DSP audio and exited normally with zero interpreter fallback. The trial stays private. The desktop exposed a single 60 Hz display, so these runs measured offscreen timing and did not cover the elevator transition.

#### Original-frame delivery on three CPU cores

A Heliport diagnostic traced the original producer's video FIFO phases, thread cycles, framebuffer copies and JIT compilation. With the four-physical-core profile it submitted 161.10 changed images/s and the longest interval between source timestamps was 24.52 ms. The same build limited to one logical processor on each of three physical cores submitted 160.81 changed images/s. Its longest source gap was 81.95 ms across 19.22 ms of guest progress.

A video FIFO decode pass occupied 45.65 ms of the longer gap and used 23.69 million thread cycles over the full 45.96 ms pass. By comparison, the dominant decode pass in the four-core run's longest source gap used 22.19 million thread cycles in 9.86 ms. The emulation thread spent 6.49 ms of the longer gap waiting on the FIFO, overlapping the decode pass. The measured readback accounted for 0.79 ms and no JIT compilation overlapped the interval. The trace locates much of the delay inside the decode pass. It leaves waiting and CPU scheduling within that pass unresolved.

Both runs advanced all 960 originals, matched all 555 sampled player states and matched 36.03 aligned seconds of DSP audio. The runs began their image captures one frame apart. Aligning by that offset matched 911 of 959 original image hashes. Both shut down normally with native dispatch and zero interpreter fallbacks. The processor limit applies to the local i5-11400.

A follow-up registered the producer's video thread with Windows Games scheduling, keeping the compositor registration and the three-core limit. The producer confirmed registration. Compared with the three-core run using ordinary video-thread scheduling, throughput fell from 160.81 to 113.30 changed images/s. Source gaps over 50 ms increased from one to 35, and the longest reached 496.32 ms. Guest speed fell below 95% in 26 of 75 capture samples, compared with one of 59. In the longest gap, the compositor spent 462.00 ms waiting for the next original, and its timer overruns stayed within 8.25 ms. Only the last 45.78 ms of that gap overlapped the final measured FIFO decode pass.

The follow-up kept all 960 originals, matched all 555 player-state samples and 31.40 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks. It was one offscreen trial. The video thread keeps ordinary scheduling in the prototype.

#### CPU affinity for Heliport pose workers

The production trace runner tested process affinity on the same three physical i5-11400 cores, with one logical processor per core. The video producer used ordinary thread scheduling and the compositor used Windows Games scheduling. The dedicated layout gave the producer two cores and placed both pose workers and the compositor on the third. The shared layout let all four processes use the same three cores. A third layout let the producer and compositor use all three while both pose workers were limited to two. The benchmark read back the actual Windows process masks before assessing each capture.

| Process affinity | Changed images/s | Submission interval p95 | Longest source gap | Source gaps over 50 ms |
| --- | ---: | ---: | ---: | ---: |
| Two cores exclusively for the producer | 146.89 | 12.10 ms | 69.60 ms | 6 |
| Three shared cores | 135.06 | 12.32 ms | 128.74 ms | 9 |
| One core clear of pose workers | 155.83 | 6.50 ms | 67.39 ms | 1 |

All three runs submitted all 960 originals, matched the shared run on all 555 sampled player states and at least 31.75 aligned seconds of DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks. Same-index original hashes matched the shared run for 570 images in the dedicated layout and 594 with one core clear. Ten of 60 speed samples fell below 95% in the dedicated layout, 19 of 64 in this shared run and one of 58 with one core clear. The earlier shared three-core run reached 160.81 changed images/s, with one of 59 speed samples below 95%. Keeping one core clear of pose workers is a private test candidate pending repeat runs and physical display verification.

#### Elevator comparison with the standard cache setting

The same Windows Vulkan replay used the launcher’s Standard cache setting with hybrid execution, warm graphics caches, and no command recording. The previous hybrid control used the launcher’s opt-in cache batching setting. The Standard run used 698 ms of process CPU per guest second over the matched route interval, compared with 516 ms with batching. Its recurring gaps took 87.22 and 155.59 ms, compared with 83.28 and 140.49 ms in the batched control. Both reached Heliport with zero interpreter fallback steps. The comparison matched the first 443 image hashes and 41.31 contiguous seconds of aligned DSP audio. The same tracked actor word differed at two sampled ticks. The shorter gap persisted with both cache settings. This was one comparison on the i5-11400 with the runner limited to four physical cores.

Two JIT-only control runs kept the same runner, backend, warm shader cache and affinity. They used 452–461 ms of process CPU per guest second, versus 516 ms in the batched hybrid control. The image gap nearest the shorter hybrid stall lasted about 51 ms and spanned approximately 52.55 ms of guest time. Hybrid execution spent 83.28 ms there across 30.26 ms of guest time. The JIT-only runs also reproduced a long gap near the same part of the transition, taking 104.86–114.81 ms and spanning about 94.55 guest ms. Neither JIT-only gap contained demand compilation. The two JIT-only runs reached Heliport, matched all 960 image hashes against each other, and matched 68.04 aligned seconds of DSP audio. Against the hybrid control, image cadence differed and the longest DSP matches were 17.33–17.36 seconds. The comparison identifies a shorter host delay with JIT-only execution in this route and leaves the timing differences between CPU modes open.

Two separate hybrid runs probed the generic runtime write handler. One traced a narrow guest-clock window, and the other sampled one in 1,024 calls over a wider window. Neither captured write events, so neither verified the earlier host instruction samples in that routine. The narrow-window run matched all 960 image hashes and 67.94 aligned seconds of DSP audio against the batched hybrid control. The two gaps lasted 196.52 and 81.61 ms, each spanning the same 30.26 ms of guest time. The source of the excess host delay remains open.

#### Machine-state checks in native memory hooks

A private Windows build used the CPU core's existing state reference to check the machine-state register directly in the native memory hooks. MSVC inlined the unchanged case. The changed case still updates the register and calls the same runtime notification. Both builds used the Standard cache setting at 1× offscreen Vulkan with the process limited to one logical processor on each of two physical cores. Tower A on Disc 2 and the Ocelot fight on Disc 1 each ran in two opposite-order pairs.

In Tower A, process CPU use went from 1,430 to 1,441 ms per guest second in one order and from 1,449 to 1,412 in the other. Emulation-thread time moved from 795 to 798 and from 794 to 784 ms per guest second. Both pairs matched at least 17.74 aligned seconds of DSP audio. In Ocelot, process CPU use fell by 0.71–1.45%. Each pair differed on 289 DSP sample frames. The values matched the alternate audio already seen in the earlier texture hash comparison, including its unmodified controls. All eight runs completed their windows at 98.94–101.19% sustained game speed and exited normally with native dispatch and zero interpreter fallback steps. The patch remains private because savings were small and varied with the run order.

#### Trimming queued midpoints during offscreen delivery

Two opposite-order pairs started with original frames and used the same 119.88 Hz timer and three-set reserve. The trial set a 55 ms queue-age threshold. When a midpoint slot was due and both lanes had the required future images, the consumer could use the slot for the next original and advance future deadlines by one refresh period. It preserved all 960 originals.

The first control finished before an aborted run left a headless producer active on the same cores. The remaining queue, refill, and consumer comparisons below include that uncontrolled load. Their relative pacing results need isolated reruns.

The trials intentionally skipped three and four midpoint slots to advance the schedule. They subsequently delivered 69.86–71.32 distinct images/s at 95.64–95.67% game speed late, with 366–379 skipped midpoint slots in that segment and under 0.6 ms of median late original-image age. The two controls ranged from 56.79 to 119.14 distinct images/s and from 94.81 to 100.07% late game speed. The slower control also ran out of ready midpoints. The low-throughput runs spent the rest of the route repeatedly waiting for originals. All four matched the sampled player states and at least 29.09 seconds of aligned DSP audio. The trials and slower control matched every image they shared.

#### Restoring a small reserve after a late original

Two more opposite-order pairs kept the 55 ms queue-age threshold and the same startup conditions. The trials postponed the schedule by 25 ms after an original missed its slot, in addition to accounting for its measured delay. They rebuilt the reserve 22 and 27 times. Late delivery improved from 68.79–76.54 distinct images/s in the paired controls to 84.64–85.64 in the trials. Median late original-image age rose from 0.17–2.00 ms to 17.90–18.24 ms, and game speed fell from 94.83–94.93% to 93.87–94.17%.

All four delivered 960 originals in order and matched all 960 reference player samples and at least 28.90 seconds of aligned DSP audio. The trials and second control matched every image they shared. The first control differed at 22 original sequences before sequence 32. This refill policy still fell short of original game speed and sustained high-refresh output. The private baseline uses original-first startup with the half-interval guard.

#### Separating timed consumption from original-frame production

Two opposite-order pairs used the same 1× Vulkan producer, snapshot reuse and midpoint worker on four shared physical cores with controlled CPU bursts. The same offscreen consumer alternated between timed original-first output at 119.88 Hz and consuming each image as soon as it became available. Both immediate-consumption runs received all 960 images from each lane. The timed runs retained every original and consumed 278 and 433 midpoint images.

Late guest speed was 94.95–97.85% with timed output and 93.76–97.18% with immediate consumption. The faster policy changed with run order. The original-frame handoff scope, which includes publishing the framebuffer and enqueueing its graphics commands, accounted for 112–116 ms across each late segment. No individual call reached 2 ms during either measured segment. Late CPU-thread waits at the graphics lead limit accounted for 452–479 ms. The Windows video thread used 851–886 ms of CPU time per guest second late. Taking the timer out of the path left the slowdown and the longer original-frame gaps reproducible.

All four matched the sampled player states and at least 28.80 seconds of aligned DSP audio, and shut down normally with native dispatch and zero interpreter fallbacks. The second immediate-consumption run agreed on every image it shared with the first timed run. The other two runs differed from that reference only on startup frames through sequence 31.

#### Sampling the game and video threads in the Dock

Two immediate-consumption replays used the same four-core 1× Vulkan profile and controlled CPU bursts. A Windows sampler ran on the remaining cores, recorded both thread states and briefly suspended a thread for its instruction pointer when Windows reported it running. Samples arrived at approximately 13 ms intervals. Both runs drained all 960 images per lane. Late game speed was 95.88–95.98%.

A later process audit found a headless producer left running after the failed queue benchmark. It shared the benchmark's CPU affinity and was active throughout these captures and the following 80 μs comparison. These measurements include that additional load.

The blocking loop, FIFO loop body and command-processor status update accounted for 147–156 of 499 late running video-thread samples per run. Across the captures, the most frequent single instruction address was the branch immediately after the blocking loop's locked compare-and-exchange on the sleep flag. The two threads were running in most samples around original-frame gaps over 21 ms. The sampler locates code executing near those gaps. It also introduces brief interruptions, and instruction-pointer counts measure sampled residency.

Both runs matched the 960 original-cadence player samples and at least 28.26 seconds of aligned DSP audio. They agreed on 1,832 of 1,920 image hashes, with all differences through sequence 136. Both shut down normally with native dispatch and zero interpreter fallbacks.

#### Shorter idle polling in the Dock prototype

Two opposite-order pairs used the same build and immediately consumed both render lanes. The trial shortened the video thread's idle polling grace period from 125 μs to 80 μs. The 80 μs trials held 67.66–94.46% game speed early and 87.54–96.08% late, compared with 92.69–98.25% early and 88.20–94.28% late in the controls.

During original fields 60–479, the trials spent 0.28 and 2.39 seconds waiting for a FIFO drain, compared with at most 0.13 ms in the controls. The return addresses placed the recorded drain calls in the emulated CPU idle path. All four drained 960 images per lane, matched the 960 sampled player states and at least 23.62 seconds of aligned DSP audio, and exited normally with native dispatch and zero interpreter fallbacks. One trial differed from the first control on 218 image hashes across both lanes through sequence 462. The private Dock prototype keeps its 125 μs grace period.

#### Avoiding a locked instruction when the video thread keeps polling

The trial reads the sleep flag before attempting to clear it with a locked compare-and-exchange. A cleared flag leaves the loop polling as before. The build kept the 125 μs grace period. The first control ran partly alongside the leftover producer and held 87.13% late game speed. The leftover process exited through its automation stop command. The harness now requests that shutdown on error and can terminate the benchmark wrapper and its child processes together. A Windows process-tree test verified the fallback cleanup.

After excluding the overlapping control and repeating that order, the two opposite-order controls held 98.08% and 99.34% late game speed. The trial runs held 90.39% and 98.36%. The video thread used 823–825 ms of CPU per guest second in the controls and 817–925 ms in the trials. All four drained both 960-image lanes and matched the sampled player states and at least 34.75 seconds of aligned DSP audio with normal native shutdown. One control differed on 36 image hashes across both lanes through sequence 27. The other three runs matched all 1,920 hashes. The trial yielded no repeatable CPU saving and stays outside the prototype baseline.

#### Texture-only copies in the Dock pose worker

Two Vulkan workers replayed the same 960 command packets at the same midpoint fraction. One worker used texture-only XFB copies. Its median time from original image to observed midpoint fell from 10.59 to 9.94 ms over the late route, and all 960 replay timestamps matched. The original worker published 960 distinct image hashes. The texture-only worker published the same hash for all 960 images despite reaching the same geometry commands. The image channel reads the XFB bytes from guest memory, so it needs a GPU texture source before it can use texture-only copies. Both lanes drained and the original game process completed the route and shut down normally.

A follow-up added a private RGBA path from the cached Vulkan XFB texture to the offscreen image consumer. The two workers replayed the same 960 packets at the same pose fraction with 1× resolution and a shared four-core affinity. Each published 960 distinct 512×448 images at matching guest ticks. Across 53,760 luma samples from 60 matched pairs, the GPU image and the guest-memory YUYV reference had 0.991 correlation and a mean absolute difference of 1.05 on an 8-bit scale. The game completed the replay with native dispatch and zero interpreter fallback steps.

The synchronous GPU readback took a median 11.47 ms from the original image to the observed midpoint over the last 480 frames, compared with 11.18 ms for the guest-memory path. The 95th percentiles were 15.47 and 14.85 ms. These measurements include two concurrent pose workers and offscreen image transport.

Two further runs reversed the order of the Vulkan workers while comparing a reusable mapped staging buffer with a fresh staging allocation and CPU-side copy on each image. All 960 RGBA hashes and replay ticks agreed in each run. The reusable buffer took 11.43–11.56 ms at the median and 16.29–16.88 ms at the 95th percentile. Fresh allocation measured 11.50–11.76 ms and 16.33–16.38 ms respectively. Removing the allocation and CPU-side copy did not consistently improve readiness. Both variants still waited for the GPU before reading the mapped image.

All three runs matched 960 player-state samples and their guest ticks against the original-cadence reference. After alignment, all overlapping DSP audio bytes matched, covering 33.32–34.21 seconds of continuous audio.

#### Waiting at the end of the Dock replay packet

The private deferred variant queued the RGBA copy before the normal headless Vulkan submission, processed the rest of the replay packet, then waited for the staging buffer before publication. Two runs swapped the synchronous and deferred workers. All 960 image hashes and guest ticks matched in each run. The late samples showed about 0.10 ms of CPU work between queuing the copy and waiting. The deferred worker still spent a median 0.88–1.24 ms inside the staging wait, compared with 0.85–0.91 ms synchronously. The median time from original image to observed midpoint was 11.40–11.57 ms deferred and 11.28–11.34 ms synchronous. The late guest clock ran at 93.10–93.61% with both pose workers active on four shared cores.

With one pose worker on the same affinity, the deferred run's late guest clock was 97.12%, compared with 95.12% for the synchronous run. The median time from original image to observed midpoint fell from 10.73 to 10.57 ms. Both runs matched all 960 original and midpoint image hashes, 960 sampled player states and the full aligned DSP overlap with the original-cadence reference, at least 34.27 seconds. A modeled 119.88 Hz schedule with a 35 ms starting buffer missed 705 of 959 late refresh inputs deferred and 795 synchronous. Late original images accounted for most misses in both runs. The GPU readback remains a private experiment.

The guest-memory YUYV control used the same build, replay and affinity. It held 100.00% late guest speed, reached the consumer in 9.19 ms at the median and missed two of the 959 modeled late refresh inputs with a 35 ms buffer. It matched the same player-state reference and 34.82 contiguous seconds of DSP audio. The private Dock benchmark continues to use the guest-memory path for timing measurements. The refresh model uses offscreen readiness timestamps.

#### Draw flushes and framebuffer copies during Dock replay

A lighter probe timed draw flushes and framebuffer copies on every sixteenth frame, with one midpoint worker at 1× Vulkan on four physical cores. In the 30 late-route samples, 128,079 of 596,235 raster writes (21.5%) reached the renderer's state-update path. The others returned on the existing no-change check. Flushes with queued vertices took a median 1.10 ms per sampled field and accounted for 22.2% of late decoder time. The eight framebuffer copy commands per sampled field took a median 1.14 ms and accounted for another 23.2%. These timings use disjoint scopes. Sampled texture invalidation and palette operations accounted for less than 1%.

The run drained both 960-image lanes and matched all 960 player samples, including guest ticks, and 33.25 contiguous seconds of DSP audio against the original-cadence capture. Native execution exited normally with zero interpreter fallback steps. These measurements isolate the costs in this offscreen replay. They leave monitor delivery and the performance of older devices open.

Two same-packet comparisons deferred the raster command's shader-manager lookups until after the existing unchanged-register check. One worker used the trial and one used the baseline, with the same midpoint fraction in both lanes. Their roles were reversed for the second comparison. Late median replay time was 6.01 ms in both trials, compared with 6.09 and 6.22 ms in their controls. The 95th percentiles were 9.23 and 9.62 ms versus 9.30 and 9.90 ms. Both pairs matched all 960 full-image hashes, replay timestamps and sampled command counts between workers. These are replay timings with both workers active.

Two opposite-order single-worker pairs used the same four physical cores at 1× offscreen Vulkan. The trial's late median replay time was 5.91 and 5.69 ms, versus 5.56 and 5.45 ms for the controls. The full midpoint delay reached 11.44–11.50 ms at the median in the trial, versus 11.06–11.16 ms. The producer reached 87.10–92.49% late game speed in the trials and 86.08–93.58% in the controls. Both trials and the first control matched all 960 player samples and at least 33.12 aligned seconds of DSP audio. The second control first differed in an actor word at field 848, where an earlier shorter synchronization window also had a difference. It later differed in position or simulation coordinates and matched the reference for 15.60 contiguous seconds of audio. Its producer logged 780 ms of late FIFO flush waits. There is no per-field finish trace for this run. All four drained both 960-image render lanes and recorded zero interpreter fallback steps. The single-worker results leave the lookup change outside the private Dock baseline.

Two subsequent baseline runs enabled the buffered GPU finish trace in the producer. Both delivered one graphics finish in every complete sampled field. The finish preceding field 848 arrived 10.96 ms before the sample in each run. Both runs matched all 960 player samples and at least 31.14 contiguous seconds of aligned DSP audio, even though late game speed was 78.47–82.35%. The field 848 divergence remains intermittent. These runs show that a lower sustained guest rate alone did not reproduce it.

The same lookup change was tested at original cadence on Windows, without the pose renderer or its probes. Each scene ran two pairs in opposite orders at 1×, with one logical processor on each of two physical cores. Process CPU time is measured over the guest-clock interval shared by all four runs for that scene.

| Scene and backend | Control CPU ms per guest second | Trial CPU ms per guest second | Control game speed | Trial game speed |
| --- | ---: | ---: | ---: | ---: |
| Tower A, Vulkan | 1,582–1,665 | 1,512–1,734 | 98.08–100.44% | 90.36–99.50% |
| Ocelot, Direct3D 11 | 1,245–1,637 | 1,173–1,267 | 98.78–100.12% | 99.52–99.93% |

All four pairs matched their full aligned DSP overlap, with at least 18.41 contiguous seconds per pair. All eight runs recorded native dispatch, zero interpreter fallback steps and normal shutdown. The Tower A comparison showed no repeatable reduction in CPU use. The lowest game speed occurred in a trial, so the lookup change stays private.

#### Released runtime baseline for the older-PC reports

The dev.77 manifest defaults to 1× internal resolution and Vulkan. On the i5-11400 and RTX 3060 Ti test system, the packaged runner replayed the Disc 2 Tower A checkpoint offscreen at original cadence. Two opposite-order 1× and 4× Vulkan pairs held 99.49–100.38% game speed and drew 59.52–60.05 frames per second. None of the 420 speed samples fell below 95%. Across the common 25.98 guest seconds, process CPU time was about 1,438 ms per guest second at 1× and 1,423–1,483 ms at 4×. All four runs recorded native dispatch and zero interpreter fallbacks.

Two more order-reversed pairs used 1× Vulkan and compared the packaged hybrid native path with JIT-only execution. All four held 99.30–100.64% guest speed. Across 15.97 matched guest seconds, the hybrid runs used 1,448–1,523 ms of process CPU time per guest second and the JIT-only diagnostics used 655–689 ms. The measurements prioritize profiling the native path independently of render resolution. Direct results on a GTX 1060, GTX 1070 or Core i7-7700-class CPU are still needed.

The staged 80 μs package also ran two opposite-order Vulkan and OpenGL pairs at 1× in windowed Tower A with standard polling. OpenGL held 99.01–99.15% game speed, and both Vulkan runs held 98.88%. All four reached 59.02–59.26 new frames/s and recorded no speed samples below 95%. Over 11.83 matched guest seconds, OpenGL used 1,556–1,579 ms of process CPU time per guest second versus 1,424–1,481 for Vulkan. Maximum vertical blank intervals were 18.46–20.48 ms on OpenGL and 21.82–22.78 ms on Vulkan. Each started with a fresh runtime profile. The first runs took 17.94 and 16.33 seconds to their first advancing frame on OpenGL and Vulkan respectively. The repeats took 5.52 and 5.26 seconds. The test did not reset the system's driver cache between runs. All recorded native dispatch with zero interpreter fallbacks and exited normally. This verifies the OpenGL benchmark path on the i5-11400 and RTX 3060 Ti. Audio equivalence and older hardware remain open.

#### Older x64 runtime paths

The Windows runtime build uses the default x64 MSVC target for the runner. The bundled Clang reports `x86-64` as its default CPU when generating Windows x64 code, and the module template sets optimization and floating-point options without raising the CPU target. Some dependencies compile optimized objects and select them after checking CPU capabilities. The independent tool binaries and physical minimum CPU still need verification.

A private runner masked the core's optional SSE3, SSE4, AVX, FMA and BMI feature flags to exercise its older x64 paths on the same i5-11400. In two opposite-order 1× windowed Vulkan Tower A pairs, masked runs held 100.38–100.62% game speed with no samples below 95%. Process CPU cost rose by 0.9–4.8% over 14.06 matched guest seconds. Both masked runs matched the same unmasked run for at least 17.77 seconds of DSP audio. The other unmasked run had a short audio difference. The same test in the Ocelot introduction held 98.72–99.33% game speed with the mask and 100.28–100.39% without it. CPU cost rose by 2.9–4.7%, and both pairs matched at least 19.43 seconds of DSP audio. All eight replays recorded native dispatch with zero interpreter fallbacks and shut down normally. The mask exercises choices made by the core's feature detector. The host CPU, driver and independent libraries keep their own instruction support.

The pinned zlib-ng detector previously selected its AVX paths from CPUID feature bits alone. Its patch now checks operating-system register support before selecting AVX2 or AVX-512 code. Ten simulated feature combinations verified the dispatch flags, including missing OSXSAVE, incomplete register state and incomplete AVX-512 support. Three 256 KiB compression round trips with the rebuilt Windows library matched the original input and CRC32. The patched detector compiled with MSVC and bundled Clang. A source-built Windows runner then booted both prepared discs offscreen at original game speed, recorded native dispatch with zero interpreter fallbacks and exited normally. [Upstream zlib-ng feature detector](https://github.com/zlib-ng/zlib-ng/blob/develop/arch/x86/x86_features.c)

#### Windows package instruction audit

The dev.285 audit disassembled x64 functions listed in the PE unwind tables for the launcher, runner, disc tool and recompiler, plus the bundled Python, CMake, Ninja and Clang toolchain binaries used by Easy Setup. It identified AVX instructions in several tools. The inspected launcher comparison routed to an SSE2 path when its dispatch flag was clear. The inspected DolRecomp routine branched around its AVX2 instructions when the runtime ISA level was below 5. The scanned Clang driver, linker and LLVM libraries contained no decoded AVX instructions. The reported Core i7-7700 supports AVX2. The audit covers instructions in the scanned ranges and selected dispatch branches. Whole-process execution with CPU features unavailable and performance on the reported machines remain unverified. [Intel Core i7-7700 specifications](https://www.intel.com/content/www/us/en/products/sku/97128/intel-core-i77700-processor-8m-cache-up-to-4-20-ghz/specifications.html) · [iced-x86 1.21.0](https://pypi.org/project/iced-x86/1.21.0/)

The generated boot module's unwind ranges covered 99.8% of executable bytes. They contained two `TZCNT` instructions, both in the mingw-w64 relocation helpers. Each path excludes a zero input and overwrites the flags before using them. On earlier CPUs the encoding executes as `BSF`, which returns the same bit index for those inputs. An isolated test copy used explicit `BSF` at both sites. The packaged runner booted both discs offscreen in Vulkan with the original module and with that copy. Each boot reached at least 240 presentation callbacks, ran with the original guest clock configuration and shut down with native dispatch and zero counted interpreter fallback steps. The test used the local i5-11400 and retained the original package and prepared module. [Intel instruction reference](https://cdrdv2-public.intel.com/782151/253667-sdm-vol-2b.pdf#page=715)

#### Profiling the Tower A native dispatch loop

On packaged dev.77 at 1× Vulkan, a 10-second instruction-pointer sample in Tower A placed 278 of 640 hybrid samples in the runner and 150 in the generated native module. A separately linked diagnostic runner with a matching symbol map repeated the capture. Of 637 samples, 98 landed in the native execution loop, 25 in the instruction fallback hook and 17 in state synchronization. The most frequent instruction address in the run loop was the branch that checks for a dispatch trace. Samples include the time the busiest thread spent waiting.

The diagnostic trial selected a specialized loop once at entry when tracing, lockstep and dispatch sampling were disabled. In two order-reversed 1× Vulkan pairs over 20.74 matched guest seconds, CPU cost went from 1,443 to 1,607 ms per guest second and from 1,347 to 1,436 in the reversed pair. One trial recorded nine samples below 95% game speed, and the other three runs recorded zero. All four completed normally. The profile located a frequently executed branch, while removing it increased CPU cost in both pairs. The regular loop remains the baseline.

A second trial kept the original loop structure, moved the exit checks ahead of the address lookup, removed a redundant program-counter write for fixed modules, and used 32-bit timebase arithmetic when the total fit. Over 17.03 matched guest seconds, CPU cost went from 1,405 to 1,448 ms per guest second in one pair and from 1,444 to 1,411 in reverse order. All four runs held 99.19–100.55% game speed and exited normally. Both loop trials stay private because neither produced a repeatable CPU saving.

#### Caching native dispatch readiness by instruction address

A private fixed-address module trial kept one byte per guest instruction word to record whether native code was ready. Verification set the bytes for an eligible chunk, and invalidation cleared them. Audit runs in Tower A and Ocelot compared every checked lookup with the existing chunk-state path and found no differences. The trial allocated 100,496 bytes for the tested module.

Two opposite-order pairs per scene used 1× offscreen Vulkan with two logical processors on separate i5-11400 cores. In Ocelot, process CPU cost fell 0.75–3.33% and time on the game CPU thread fell 3.0–4.9%. In Tower A, process CPU cost rose 0.12–2.99%. The slower trial held 97.63% game speed while the two controls held 99.91–100.33%. All four pairs matched the full aligned DSP audio. The readiness table stays private because it regressed the more CPU-intensive Tower A checkpoint.

#### Reusing cache state in native instruction fallback

A second private trial retained the fallback JIT's block-cache pointer for the life of the CPU core and read the cache-batching settings during initialization. It kept the existing cache invalidation and cycle charges. With cache batching disabled at 1× offscreen Vulkan, process CPU use fell by 0.38% and 9.11% in Tower A and by 0.81% and 2.72% in Ocelot across the opposite-order pairs. On the game CPU thread alone, one run per scene used more CPU while the other used less. With cache batching enabled in Tower A, the trial used 0.78–1.48% more process CPU. The twelve runs held 99.16–100.83% game speed and each pair matched its full aligned DSP recording. These tests used two logical processors on distinct physical cores.

Two more Tower A pairs used the Null renderer and one logical processor. Over 13.93 matched guest seconds, the trial used 0.38–0.84% more process CPU. Game speed held at 99.41–100.35% across all four runs, and both pairs matched their full aligned DSP recording. All sixteen runs shut down normally with native dispatch and zero interpreter fallback steps. The trial stays private because the isolated CPU measurements showed no saving. Physical older hardware remains unverified.

#### JIT entry for experimental boot profiles

Two 1× offscreen Vulkan pairs per scene compared the staged Windows runner with and without a private profile for vector math and a byte-copy routine. The existing runner still single-stepped an instruction when native code entered a requested range. The profile runs recorded 23.44 million interpreter fallback steps in Tower A and 22.60 million in Ocelot over each full session, including startup. Both default pairs recorded zero. This made the experiment a mixture of JIT execution and interpreter fallback.

The private runner sends entries into boot-profile ranges directly to the existing fallback JIT. It retains the original behavior for the default boot profile and explicit fallback-range overrides. The benchmark now reports interpreter fallback steps separately from instruction fallback calls so the two can be distinguished in later comparisons.

With the same private profile and the rebuilt runner, two opposite-order 1× offscreen Vulkan pairs per scene used fresh profiles and separate CPU and video threads. All eight replays held 99.39–100.77% of the original guest clock, retained native dispatch, recorded zero interpreter fallback steps, and shut down normally.

| Scene | Common guest time | Default CPU ms per guest second | Profile CPU ms per guest second | Reduction in each pair |
| --- | ---: | ---: | ---: | ---: |
| Tower A | 17.92 s | 1,368–1,371 | 1,297–1,326 | 3.3–5.2% |
| Ocelot | 17.85 s | 937–951 | 829–833 | 11.1–12.8% |

Tower A DSP output matched within the two default runs and within the two profile runs after alignment. Across the modes, it matched for only about 2.1 contiguous seconds in each pair. Ocelot matched at least 11.86 contiguous seconds and about 99.95% of the aligned bytes. These comparisons cover the local i5-11400 and RTX 3060 Ti. The combined routing profile stays private while the audio differences are isolated.

A separate Tower A trial sent just the three-instruction bodies of four data-cache loops to the JIT. Across 17.93 matched guest seconds, CPU cost fell from 1,362 to 1,345 ms per guest second in the first pair and from 1,379 to 1,374 in reverse order. Each pair matched at least 21.64 aligned seconds of DSP output sample for sample. All four runs held 99.58–99.66% game speed, recorded native dispatch and zero interpreter fallback steps, and shut down normally. The reduced number of instruction fallback calls saved at most 1.3% process CPU in this scene.

A vector-only profile, with the byte-copy range removed, matched at least 17.58 aligned seconds of Tower A DSP output in both pairs. Over 13.90 matched guest seconds, CPU cost rose from 1,381 to 1,388 ms per guest second in the first pair and fell from 1,355 to 1,335 in reverse order. Both candidate runs held 100.24–100.36% game speed with zero interpreter fallback steps and shut down normally. The repeatable CPU gains and audio difference in the combined profile did not recur in this Tower A sample.

The same vector-only profile reduced Ocelot CPU cost from 977 to 884 ms per guest second in the first pair and from 984 to 917 in reverse order. All four runs held 100.12–100.36% game speed and exited with native dispatch and zero interpreter fallback steps. The reverse pair matched the full 17.74-second aligned DSP overlap. The first pair matched 9.88 contiguous seconds and about 99.98% of the aligned bytes. That small difference also appeared when comparing the two profile runs.

A 12-second Tower A pass with the staged runner sampled one site per 4,096 native dispatches. About 74% of samples landed at the first instruction after a data-cache invalidate, within a loop missed by the earlier four-loop trial. The pass sustained 98.32% game speed with zero interpreter fallback steps and exited normally.

Routing just that three-instruction loop to the JIT reduced Tower A process CPU cost from 1,423 to 1,037 ms per guest second in the first pair and from 1,381 to 1,017 in reverse order. The 26.3–27.1% reductions cover 17.92 matched guest seconds at 1× offscreen Vulkan. The candidate runs held 99.47–99.48% game speed and matched the full aligned DSP overlap in each pair, at least 21.67 seconds. Native dispatch stayed active throughout the trial. The two candidate sessions each logged about 5.5 million instruction fallback calls, compared with about 159 million in the controls, and all four logged zero interpreter fallback steps. The existing x64 JIT checks its own block-validity map when skipping a cache invalidation. Native code needs its own invalidation check before this loop is eligible for the release profile.

#### Native batching of the Tower A cache-invalidation loop

The private native trial verifies the loop's instructions and processes consecutive lines together within the current CPU timing slice. The native module and fallback JIT keep their existing invalidation checks. The batch stops before an address translation boundary or a line covered by native or cached JIT code, and preserves the cycle charges for the skipped loop iterations.

In two opposite-order 1× offscreen Vulkan pairs over 17.90 matched guest seconds, CPU cost fell from 1,393 to 1,061 ms per guest second in the first pair and from 1,388 to 1,029 in reverse order. The candidate executed about 58 million native dispatches per session, compared with about 206 million in the controls, while retaining the count of guest instruction fallback calls. The candidates held 99.56–99.65% game speed with zero interpreter fallback steps and matched the full aligned DSP overlap in both pairs, at least 21.58 seconds.

Two more opposite-order pairs used 1× offscreen Direct3D 11, a shared starting shader cache and a limit of two physical cores with four logical processors. Over 17.93 matched guest seconds, CPU cost fell from 1,458 to 1,216 ms per guest second in the first pair and from 1,401 to 1,054 in reverse order. The candidates held 99.38–100.76% game speed. All four draws advanced at 59.83 frames per guest second, all four runs exited normally with native dispatch and zero interpreter fallback steps, and each pair matched the full aligned DSP overlap of at least 21.58 seconds. These tests cover Tower A on the local i5-11400 and RTX 3060 Ti. Broader gameplay, windowed pacing and older hardware remain open.

In Ocelot at 1× offscreen Vulkan, the same batch ran in both candidate sessions. CPU cost changed from 900 to 914 ms per guest second in the first pair and from 905 to 897 in reverse order over 11.83 matched guest seconds. Both candidates ran at 100.12% game speed, exited with native dispatch and zero interpreter fallback steps, and matched the full aligned DSP overlap of at least 15.60 seconds. A separate scalar model matched the batching limit in 50,000 cases spanning page and address wrap boundaries, native code bounds, JIT cache occupancy and cycle budgets.

The source build exposes **CPU cache batching** as an opt-in RecompLauncher setting. The staged Play command booted Disc 2 and ran the Tower A checkpoint with the default configuration, with batching enabled, and after returning to Standard. The runner reported activation only during the enabled launch. All three advanced guest time and video and shut down with native dispatch and zero interpreter fallback steps.

Two more opposite-order Tower A pairs used the staged runner at 1× in a Direct3D 11 window. Over 22.99 matched guest seconds, CPU cost fell from 1,524 to 1,185 ms per guest second in the first pair and from 1,481 to 1,165 in reverse order. All four held 99.98–100.20% game speed. Candidate render interval p95 was 16.73–16.80 ms versus 16.72–16.87 ms in the controls. Candidate maximum vertical blank intervals were 17.16–17.17 ms versus 19.60–22.33 ms. Both pairs matched the full aligned DSP overlap of at least 26.63 seconds. These are render and guest video timing measurements on the local i5-11400 and RTX 3060 Ti.

#### Cache batching at Heliport and in the Raven fight

The staged Windows runner compared standard and batched cache handling in opposite orders on a Heliport gameplay checkpoint and the active Vulcan Raven fight. All runs used 1× offscreen Vulkan with the same shader-cache seed and one logical processor on each of two physical i5-11400 cores. The runtime reported activation in all four batched runs. Across both scenes, all eight runs held 99.09–100.95% game speed and shut down with native dispatch and zero interpreter fallback steps.

| Scene | Standard CPU ms per guest second, first and second order | Batched CPU ms per guest second, first and second order |
| --- | ---: | ---: |
| Heliport | 1,142 and 1,124 | 1,105 and 1,134 |
| Vulcan Raven fight | 1,095 and 1,127 | 1,240 and 1,132 |

Heliport matched the full aligned DSP overlap in both pairs, with at least 19.53 contiguous seconds. Raven audio matched for 4.47–4.60 contiguous seconds across all six pairings, including the two standard runs compared with each other. The later Raven audio varies between runs under the same setting, so this checkpoint does not establish audio parity for either option. The CPU result supports retaining cache batching as an opt-in setting. Physical older-hardware results remain open.

A separate Raven dispatch sample covered startup and a 10-second replay under the same CPU limit. The current batchable invalidate loop accounted for 879 of approximately 8,869 native dispatch samples. An adjacent data-cache flush loop accounted for 791 more. The two loops use the same increment-and-branch shape, and the runtime currently batches the invalidate loop. The profile measures dispatch frequency, with about 98.3% sustained game speed during the replay. It gives the flush loop a specific follow-up without changing the default setting.

Two further pairs used the staged source runtime and enabled the existing invalidate batching in every run. The trial also batched the adjacent flush loop after checking its exact instruction and branch sequence. Both trials reached that path. Native dispatches fell from about 47.7 million to 43.0–43.2 million per session, with every run holding 100.13–100.23% sustained game speed. Process CPU cost went from 1,097 to 1,107 ms per guest second in the first pair and from 1,118 to 1,105 ms in reverse order. One trial matched both controls across the full DSP overlap. The other matched about 12.5 contiguous seconds and then differed. The narrower flush-loop change stays private while CPU savings and audio parity remain unverified.

#### OpenGL cache batching and GPU scheduling

In two 1× windowed Tower A pairs, the unguarded OpenGL build used 13.3–16.2% less process CPU with batching and matched the aligned DSP audio sample for sample. Despite the CPU saving, batching reduced sustained game speed to 91.8–96.0% versus 99.7–99.8% in the controls. Both batched runs dipped to 57.4% and recorded 7–10 render intervals above 50 ms. Neither control recorded a render gap over 50 ms.

Repeating the OpenGL comparison with `SyncGPU = True` in all four profiles kept the batched runs at 99.37–99.70% game speed. The controls held 99.79–99.87%. Batching cut process CPU use by 26.3–28.2% against those synchronized controls, and both pairs matched at least 23.65 seconds of aligned DSP. One batched run recorded a 53.25 ms render interval. The four-run measurement does not compare display scanout or establish performance on older graphics cards. The first pacing guard enabled batching only with synchronized GPU scheduling and kept the player's scheduling preference.

The guarded Windows package repeated both run orders with default OpenGL scheduling. Batching stayed inactive in the two runs that requested it. All four held 100.25–100.46% sustained game speed. The windowed render interval peaked at 33.62 ms, and both pairs matched the full aligned DSP overlap of at least 18.48 seconds. All four advanced guest time and frames and shut down normally with native dispatch and zero interpreter fallback steps.

Two shorter synchronized OpenGL pairs with the same package verified both settings and retained full-rate rendering. The enabled runs held 98.47–98.92% game speed, with no render interval over 35 ms. Their aligned DSP streams matched each other and the second Standard run for at least 10.58 seconds. The first Standard run differed from all three. All four exited normally with native dispatch and zero interpreter fallback steps.

#### Smaller batches with ordinary OpenGL scheduling

An eight-line limit includes the first cache operation and up to seven additional lines. It applies when the experimental setting is enabled with ordinary OpenGL scheduling. The existing checks on timing, native coverage, address translation and fallback JIT coverage still constrain the batch.

At 4× in windowed Tower A, the limit reduced process CPU time by 12.5–14.7% over 15.87 matched guest seconds in two opposite-order pairs. At 1×, total CPU use improved in two pairs and rose in two. Windows thread timing in the second 1× comparison measured 6.9–18.0% less CPU time on the emulated CPU thread. Video-thread time varied enough to change the total result.

All twelve runs started from the same warmed shader cache and used ordinary asynchronous scheduling with a two-logical-processor limit on separate i5-11400 cores. Game speed stayed between 99.02% and 100.95%, the longest render interval was 34.63 ms and each comparison matched at least 15.60 seconds of aligned DSP audio. All twelve shut down normally with native dispatch and zero interpreter fallback steps. The smaller batch remains experimental and still needs testing on older CPUs, GPUs and drivers.

The Windows source build repeated both settings in the Disc 1 Ocelot encounter at 1× under the same CPU limit. All four replays held 99.17–100.83% game speed, and the longest render interval was 27.02 ms. CPU cost fell by 1.3% and 19.2% across the two orders over 13.91 matched guest seconds. Both pairs matched at least 17.32 seconds of aligned DSP audio. All four runs shut down normally with native dispatch and zero interpreter fallback steps. A patch-application check produced identical source files when adding both cache patches together and when starting with the earlier scheduling guard already applied.

#### Command-processor write pointer

A private build computed the next command-processor write pointer once per 32-byte gather and reused it for the linked CPU-interface register. The emulation thread owns the register writes, and state restores run with execution stopped. The Windows assembly removed the locked update of the write pointer and retained the atomic update that publishes the FIFO byte count to the video thread.

With one logical processor on each of two i5-11400 cores and an RTX 3060 Ti, the offscreen 1× Vulkan Ocelot trial reduced process CPU cost by 4.0% in one order and increased it by 1.9% in reverse. At 4× offscreen Direct3D 11 in Tower A, CPU use fell by 6.3% in one pair and differed by less than 0.1% in reverse. All eight runs held 99.55–100.57% sustained game speed, recorded native dispatch with zero interpreter fallbacks and exited normally. Both Tower A pairs matched the full 24.65-second aligned DSP overlap. Both Ocelot candidate replays matched the same original run throughout their aligned audio overlaps, while the other original run differed briefly from all three. The candidate also passed 12 offscreen Vulkan Dock pause, restore and resume cycles.

Two further Tower A pairs sampled the emulation and video threads over 20.92 matched guest seconds. The emulation thread used 1.1% and 3.8% fewer CPU cycles in the two orders. Its reported CPU time rose by 0.8% in one order and fell by 5.7% in reverse. Whole-process CPU time also moved in opposite directions. Both candidate runs held 100.52–100.68% game speed, their longest VBlank intervals were 38.29–41.76 ms, and both pairs matched the full 24.65-second aligned DSP overlap. The source build uses the single-write update. Verification of a whole-game speedup and older hardware remains open.

#### Reduced FIFO writes in the original-cadence build

The staged dev.84 runner replayed the same Tower A checkpoint at 4× in windowed OpenGL and Direct3D 11. Windows pinned the runner to two logical processors on distinct cores of the i5-11400. Separate CPU and video threads used ordinary asynchronous scheduling. Both orders used fresh profiles, the same shader-cache seed within a backend, and standard CPU cache handling and video polling.

| Backend | Standard writes, CPU ms per guest second | Reduced writes, CPU ms per guest second | Longest render interval, standard and reduced |
| --- | ---: | ---: | ---: |
| OpenGL | 1,386 and 1,169 | 1,185 and 1,467 | 44.51 ms and 33.38 ms |
| Direct3D 11 | 1,492 and 1,520 | 1,424 and 1,352 | 41.20 ms and 229.19 ms |

Each backend shared 13.90 guest seconds across its four samples. The Direct3D 11 pairs used 4.6% and 11.1% less CPU with reduced writes. OpenGL improved in the first order and worsened in reverse. All eight runs held 98.94–101.07% sustained guest speed and matched their paired DSP audio for at least 17.48 aligned seconds. Each recorded native dispatch with zero interpreter fallbacks and shut down normally. One reduced-write Direct3D 11 run had a 229.43 ms vertical blank interval alongside the 229.19 ms render gap. The cause and behavior on older hardware remain open, so reduced writes remain opt-in.

Four longer Direct3D 11 runs repeated the 4× windowed Tower A comparison with the same packaged runner and two-core limit. Over 23.97 matched guest seconds, reduced writes saved 6.5% and 7.8% process CPU in opposite run orders. All four held 99.70–100.12% game speed. The longest render and vertical blank intervals were 40.55 ms and 40.28 ms, respectively. Both pairs matched about 27.5 seconds of aligned DSP audio.

Four more runs with a private diagnostic build captured `Present`, staging texture maps, FIFO flushes and Windows thread snapshots. The longest render and vertical blank intervals were 41.27 ms and 27.60 ms. The longest measured staging map was 13.23 ms, the longest `Present` was 10.04 ms and the longest FIFO flush was 8.21 ms. Summing calls of at least 1 ms within each gameplay window, staging maps took 881–939 ms with Standard and 92–104 ms with Reduced. FIFO flushes took 1.38–1.64 s with Standard and 4.32–4.41 s with Reduced. These are elapsed times from separate threads and can overlap. Both pairs matched about 27.5 seconds of aligned DSP audio. All eight repeat runs shut down normally with native dispatch and zero interpreter fallback steps. The original 229 ms gap still needs a trace from a run that reproduces it.

Two more opposite-order pairs at 1× OpenGL kept FIFO writes at Standard and compared the 80 μs reduced polling option against Standard. Over 14.01 matched guest seconds, reduced polling saved 3.6% and 1.3% process CPU. All four held 100.00–101.43% sustained guest speed, recorded zero speed samples below 95%, and matched at least 17.42 aligned seconds of DSP audio in both pairs. The longest render intervals were 34.63 ms with Standard and 41.24 ms with reduced polling. These observations cover Tower A on the local i5-11400 and RTX 3060 Ti under the imposed two-processor limit.

#### Opening and Escape Route replays

With the guarded package, four Disc 1 power-on samples used fresh profiles at 1× offscreen Vulkan and reached the opening sequence without restoring a state. Both enabled launches activated batching. All four recorded 43.84 new frames per guest second over 15.72 matched seconds, held 99.08–100.64% game speed and exited with native dispatch and zero interpreter fallback steps. Both pairs matched at least 19.47 seconds of aligned DSP. Process CPU savings in this sample ranged from about 0.6% to 5.0%.

Two more pairs used the Disc 2 Escape Route checkpoint at 1× offscreen Vulkan. Batching lowered process CPU cost by 5.1–8.3% over 15.92 matched guest seconds. All four held 99.29–100.63% game speed, advanced at least 59.94 new frames per guest second, avoided video pauses of two seconds or longer, and shut down with native dispatch and zero interpreter fallback steps. The two batched runs matched 19.79 seconds of aligned DSP sample for sample. Both Standard runs differed from each other and from the batched runs. The cause of that variation and the remaining route through the ending still need verification.

#### Tower A on two logical processors

Windows restricted the guarded, staged runner to one logical processor on each of two physical i5-11400 cores. These runs used offscreen rendering, separate CPU and video threads and the local RTX 3060 Ti. The two scale pairs kept cache batching enabled and started from the same Direct3D 11 shader cache. The 1× runs held 99.63–99.83% game speed. At 4×, one run held 99.73% and the other held 92.79%, with six samples below 95% late in the replay and a minimum of 18.5%. The aligned guest DSP output matched sample for sample for at least 19.27 seconds in each pair.

Two further 4× Direct3D 11 pairs compared Standard and Batched cache handling. Batching lowered process CPU by 23.0–24.0% over 16.93 matched guest seconds. All four runs held 99.33–99.73% game speed with no samples below 95%. A separate 4× comparison at the same affinity with batching enabled used about 5% less process CPU on Vulkan than on Direct3D 11. The four runs held 99.44–99.82% game speed with no samples below 95%. Both comparisons matched at least 20.68 seconds of aligned DSP in every pair. The isolated 4× slowdown did not recur in these two comparisons. Actual older CPU and GPU performance still needs hardware verification.

Four 25-second instrumented Direct3D 11 runs repeated the scale comparison. The trace measured readback staging texture maps taking at least 1 ms. Within the gameplay measurement windows, those calls accounted for 19–29 ms per 4× run and 0–5.5 ms per 1× run. All four sustained 99.92–100.65% game speed, and both pairs matched at least 28.58 aligned seconds of DSP audio. The trace measured normal runs and did not reproduce the intermittent slowdown, so the source of that slowdown remains open.

Two 4× windowed Direct3D 11 pairs with the same CPU limit and cache batching enabled compared standard FIFO and polling behavior against both reduced options together. The two options reduced process CPU cost by 5.3–7.4% over 16.97 matched guest seconds. All four replays held 99.44–100.12% game speed, had no render intervals above 50 ms, and matched the full aligned DSP overlap of at least 20.46 seconds in both pairs. The comparison measures the two options together.

With the same settings in Ocelot, both reduced options lowered process CPU cost by 1.8–9.6% over 16.90 matched guest seconds. All four runs held 99.43–100.70% game speed. The longest render interval was 23.26 ms in the two reduced runs and 63.58 ms in the controls. The first pair matched 20.49 seconds of aligned DSP output. In reverse order, the Standard run had a short difference from the other three runs, which also appeared when comparing the two Standard runs. Both reduced runs matched each other for 20.59 seconds. The launcher keeps the options independently selectable while broader gameplay and hardware coverage remain open.

#### Direct3D 11 readbacks and CPU contention

Five 32-second offscreen Tower A traces used the dev.135 code, two logical processors on distinct i5-11400 cores and the RTX 3060 Ti. The two 4× runs without added load held 99.91–100.17% game speed and had longest VBlank intervals of 30.48–40.52 ms. Direct3D 11 staging scopes of at least 0.75 ms accounted for 1.06–1.08 seconds per run. The corresponding 1× sample spent 29.50 ms in those scopes and recorded 83.80 and 79.15 ms VBlank gaps. The staging scopes overlapped those two gaps by zero and 0.75 ms. The emulation thread was ready to run in 19 of 32 and 16 of 27 snapshots taken during the respective gaps.

Two further replays ran with a bounded burst of competing CPU work on each restricted processor. The longest VBlank intervals were 47.76 ms at 4× and 56.77 ms at 1×. In total, 21 of 22 gaps of at least 35 ms overlapped a burst. These traces place part of the pacing cost in host CPU scheduling at both scales. The earlier gaps above 100 ms and performance on physical GTX 1060 and 1070 systems remain open.

#### CPU-saving settings under contention

Eight 4× offscreen Direct3D 11 Tower A runs used the source-built Windows runner, a warm shader cache, two logical processors on distinct i5-11400 cores, and 16 bursts of competing CPU work per processor. The trials enabled cache batching and reduced video polling independently and together. Each setting was tested in both run orders. CPU time is normalized to the same 21.91 seconds of guest progress in all eight runs.

| Settings | Process CPU time per guest second | Sustained game speed | 95th-percentile VBlank interval | Longest VBlank interval |
| --- | ---: | ---: | ---: | ---: |
| Standard | 1,268–1,334 ms | 99.90–100.35% | 17.50–19.94 ms | 43.71–45.10 ms |
| Reduced polling | 1,186–1,280 ms | 99.82–100.35% | 17.80–19.60 ms | 45.38–46.28 ms |
| Cache batching | 992–1,029 ms | 99.96–100.19% | 17.30–17.43 ms | 54.03–69.82 ms |
| Both | 923–943 ms | 99.28–99.67% | 17.34–17.36 ms | 43.02–51.58 ms |

Cache batching saved 21.8–22.8% process CPU by itself. Combining both settings saved 25.6–30.8%. All eight runs recorded normal shutdown, native dispatch, and zero interpreter fallback steps. Each single-setting pair matched at least 25.57 aligned seconds of DSP audio. One combined replay matched its control for 25.64 seconds. The other matched 99.51% of aligned bytes and 15.12 contiguous seconds. The existing settings remain experimental with the standard defaults.

#### FIFO write cursor trial

A private trial used the ordinary decoder's ownership of the FIFO write cursor to replace a locked atomic increment with a release store. MSVC generated an ordinary store in the revised path. In two opposite-order 4× Direct3D 11 Tower A pairs, process CPU cost rose from 1,309 to 1,310 ms per guest second and fell from 1,331 to 1,291 in the reverse pair. Video-thread cycle counts rose 0.5% and fell 6.9%. Both pairs matched at least 19.63 aligned seconds of DSP audio. The trial stays private while the CPU saving varies by run order.

A separate copy probe checked a bounded MEM1 fast path for 32-byte FIFO reads. It took the direct path for 2,681,427 reads with ordinary scheduling and 2,660,491 with deterministic scheduling. All 1,305 sampled lookups matched the normal address lookup.

#### Direct MEM1 copies for FIFO reads

The private trial inlined the 32-byte FIFO copy when the full address range fell in MEM1 and used the normal memory lookup elsewhere. The Windows compiler emitted two unaligned 16-byte loads and stores for the direct path. Two opposite-order offscreen Direct3D 11 pairs replayed Tower A at 4×, using one logical processor on each of two physical i5-11400 cores and the same warm shader cache.

Over 20.87 matched guest seconds, the direct path increased process CPU use by 2.71% and 7.16%. Video-thread cost rose from about 585 ms per guest second to 618–639 ms. The original path's longest VBlank gaps were 32.81 and 42.90 ms, and the direct path's were 39.30 and 92.40 ms. All four sustained 99.09–100.52% guest speed, recorded native dispatch with zero interpreter fallbacks, and shut down normally. Both pairs matched at least 24.68 seconds of aligned DSP audio. The runtime retains the normal FIFO memory lookup.

The headless producer left by the Dock harness overlapped one of the two logical processors used in these comparisons. The CPU and pacing results include that load.

#### FIFO watermark status lookup

A ten-second instruction-pointer capture targeted the named Direct3D 11 video thread after loading Tower A and warming up at 4×. Of 626 samples, 386 were in `ntdll.dll` and 200 in the runner. The runner samples included 93 in the FIFO loop and its idle loop, 35 in command-processor status updates, and three across the guest-memory copy and address lookup routines. The sampled replay used two logical processors on separate i5-11400 cores with cache batching enabled and ordinary video polling. The capture includes wait time.

A private build moved the reduced-watermark-stores setting lookup out of the command-processor status function and into the video loop. It still evaluates watermark transitions and interrupt conditions on each original call and retains the synchronized and deterministic paths. The compiled status function lost the settings initialization and its lookup of the FIFO manager on the normal path. Two opposite-order pairs at 4× offscreen Direct3D 11 used the same two-core limit, enabled cache batching and kept standard watermark stores and polling. Across 18.02 matched guest seconds, process CPU rose from 998 to 1,016 ms per guest second in the first pair and from 979 to 1,015 ms in reverse order. Video-thread cycle counts rose 4.8% and 5.8%. All four held 99.84–100.86% guest speed, recorded native dispatch with zero interpreter fallback and matched at least 21.71 seconds of aligned DSP audio per pair. The rewrite stays private.

#### Scanning no-op padding in the graphics FIFO

A private Windows build tried reading eight bytes at a time while scanning consecutive GX no-op commands. It kept the byte scan for the tail and preserved the decoder's command boundaries and cycle charges. The exact scan code matched the byte-by-byte reference in 263,680 compiled checks spanning all first-command positions in buffers up to 512 bytes. The checks placed each buffer against both ends of an accessible page, with protected pages on either side.

An instrumented run through startup and the Tower A checkpoint counted 323,706 no-op runs, of which 92.9% had at least eight bytes after the first opcode. The equivalent Ocelot run counted 220,215 runs, of which 86.2% met that condition. These counts measure how frequently the proposed scan could skip a full word during each session.

Two opposite-order Tower A pairs used 4× offscreen Direct3D 11, a shared warm shader cache, separate CPU and video threads, and one logical processor on each of two physical i5-11400 cores. Over 17.97 shared guest seconds, the trial lowered process CPU time by 3.1% in one order and raised it by 0.7% in reverse. Video-thread CPU time changed from 594 to 568 ms per guest second in the first pair and from 595 to 598 in reverse. The longest emulated video-field intervals were 22.29–29.69 ms in the trial and 22.74–24.28 ms in the controls. Both pairs matched the full aligned DSP overlap of at least 21.67 seconds.

Two opposite-order 1× offscreen Vulkan pairs in Ocelot used the same CPU limit and a warm shader cache. Process CPU time rose by 2.2% and 4.1% over 17.87 shared guest seconds. Video-thread CPU time rose from 362 to 379 and from 357 to 385 ms per guest second. Both trial runs matched the same control throughout their aligned DSP overlaps, and the other control differed briefly from all three. Across both scenes, every run held 99.48–100.86% sustained game speed, recorded native dispatch with zero interpreter fallback steps, and exited normally. The scan stays private because it did not improve CPU use consistently.

#### FIFO polling after passes without decoded commands

A private asynchronous FIFO trial kept the existing 80 μs reduced-polling grace period when the decoder had made progress. The first idle iteration could otherwise request sleep through the existing event mechanism. Synchronized and deterministic FIFO kept their previous policy. The instrumented runner recorded about 1.84–1.93 million immediate sleep requests over each Tower A session. These counters measure requests and do not establish that every request entered a sleep.

In two opposite-order 4× offscreen Direct3D 11 Tower A pairs, both profiles enabled the existing cache batching and reduced polling options. Windows restricted the process to one logical processor on each of two i5-11400 cores. Over 15.87 matched guest seconds, CPU time fell from 1,008 to 892 ms per guest second and from 1,017 to 900 in reverse order. Video-thread cycle counts fell 27.3–28.0%. The trials held 99.39–99.91% game speed and matched the full aligned DSP overlap in each pair, at least 19.63 seconds. The 95th-percentile VBlank interval stayed within 0.05 ms of the matching control. Maximum VBlank intervals increased from 20.11 to 36.91 ms and from 38.40 to 47.64 ms. The reverse-order trial also recorded a 54.97 ms render interval, compared with 41.80 ms in its control.

Two opposite-order 1× Vulkan Ocelot pairs used the same CPU limit and settings. Process CPU fell 3.6–5.2%, and video-thread cycle counts fell 15.2–24.5%. The trials held 97.94–99.29% game speed. The slower trial recorded a 347.78 ms VBlank gap. Its control peaked at 27.36 ms. Both trial DSP recordings matched one of the two controls throughout their aligned overlaps. The other control differed briefly from all three. The immediate sleep policy stays private because its pacing regressed.

A second variant gave passes without decoded commands a 20 μs grace period. In two opposite-order 4× Direct3D 11 Tower A pairs, this lowered process CPU by 4.7–6.0% and video-thread cycles by 12.1–13.3% over 15.92 matched guest seconds. The trials held 99.39–99.61% game speed. The longest trial render interval was 42.68 ms, compared with 42.12 ms across the controls. The trial maximum VBlank intervals were 41.67 and 24.18 ms, versus 36.91 and 31.49 ms for their controls. Both pairs matched at least 19.63 seconds of aligned DSP audio throughout their overlap. The tests used the local hardware with a two-core affinity limit.

At 1× offscreen Vulkan in Ocelot, the 20 μs variant lowered CPU time 3.6% and 2.1% in the two run orders. Both pairs matched at least 19.41 seconds of aligned DSP audio. One trial recorded a 254.95 ms VBlank gap and one control recorded a 332.26 ms gap. The other two runs peaked below 19 ms. The frame interval logs and thread snapshots leave the causes of those stalls unresolved, and the runtime retains its existing reduced-polling policy.

The immediate variant in Vulkan and the 20 μs variant in OpenGL each passed 12 Cargo Dock pause, restore and resume cycles. Both runs advanced 60 or more frames at original speed after every resume, recorded native dispatch with zero interpreter fallback steps and shut down normally.

#### Locating long Ocelot video-field gaps

Four 32-second 1× offscreen Vulkan traces compared the 20 μs and 80 μs polling variants in opposite orders. All four held 99.70–100.17% game speed. Both pairs matched their complete aligned DSP overlap, at least 35.36 seconds. The known in-game hold lasted about 492–494 ms between new renders in every run. The separate 145.32 and 235.68 ms VBlank gaps both occurred in the shorter-grace runs. FIFO drain waits overlapped 142.51 and 228.20 ms, and the observed framebuffer-copy commands took 141.89 and 225.55 ms. Nearly all of each copy command elapsed before the texture-cache copy returned. No measured Vulkan fence or submission wait covered either long interval.

The emulation thread was waiting in 57 of 58 and 91 of 94 snapshots during those two gaps. The video thread was running in 51 of 58 and 81 of 94 snapshots. In contrast, during the 51.69 ms gap in the slower control, the emulation thread was ready to run in 12 of 15 snapshots and spent only 1.69 ms in the measured FIFO wait. The snapshots distinguish these cases and leave exact wait durations to the runtime timestamps. [Windows CPU thread states](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/cpu-analysis)

Four follow-up traces timestamped both ends of the video request and broke down the framebuffer copy. Across 2,118–2,141 requests per run, the median queue delay was 0.021–0.043 ms. The median framebuffer lookup was 0.027–0.028 ms, with no lookup longer than 0.70 ms. One short-grace run had a 159.94 ms VBlank gap, including 147.00 ms setting up the framebuffer copy to guest memory. No measured shader compilation or staging readback accounted for that copy. In the same run, two other gaps of 343.92 and 227.51 ms overlapped 332.11 and 222.54 ms of asynchronous video event processing. An 80 μs control also spent 158.88 ms processing events during a 163.85 ms gap. These longer spans began after the request reached the video thread. All four replays completed with native dispatch and zero interpreter fallback steps. The paired audio was identical across 35.36 seconds in one order and through 25.93 contiguous seconds in the other.

With per-frame file logging disabled, two replays still recorded VBlank gaps of 285.49 and 452.06 ms. The first spent 274.59 ms recycling a Vulkan command buffer during offscreen submission. The second spent 447.99 ms in the same recycle path during a copy to guest memory. Splitting the recycle path by API call then measured a 146.07 ms `vkResetCommandPool` call during a 157.26 ms field gap. The offscreen control grew to 492 descriptor pools in one frame slot because its end-of-frame submission did not advance Vulkan's frame resources. [Vulkan command pool recycling](https://docs.vulkan.org/samples/latest/samples/performance/command_buffer_usage/README.html)

The Windows source build advances the Vulkan frame resources on each new offscreen frame, using the backend's existing fence-protected descriptor management. In two opposite-order private comparisons, both previous runs grew to 492–495 descriptor pools in a frame slot, while both updated runs used one pool per slot. Both pairs matched their full aligned DSP overlap, at least 35.46 seconds. The updated runs held 98.87–99.86% game speed, and the controls held 99.76–100.07%. A 395.37 ms command-pool reset still occurred in one updated run. Descriptor reuse corrects resource growth. The separate command-pool reset stalls remain open.

The regular Windows build replayed the Disc 1 Ocelot and Disc 2 Tower A checkpoints using offscreen Vulkan. It ran at 98.25% and 100.33% sustained guest speed, respectively, with native dispatch, zero interpreter fallback steps and normal shutdown. Ocelot still recorded a 418.02 ms VBlank gap. The source audit reproduced the applied patch set from all 40 pinned checkouts.

A separate private comparison used Vulkan's implicit per-command-buffer reset after fence completion. Both run orders used the new descriptor-pool rotation and kept one descriptor pool per frame slot. The new reset path peaked at 4.75–5.68 ms per `vkBeginCommandBuffer` call. The existing pool resets peaked at 3.99–4.98 ms. The largest VBlank gaps were 21.23–27.09 ms in the trials and 19.59–19.66 ms in the controls. The long stalls did not recur in any of the four runs. The reverse pair matched 35.84 seconds of aligned DSP output throughout its overlap. The first pair matched 25.90 contiguous seconds, and its control differed from the other control by about the same amount. The production runtime retains pool reset pending a comparison that reproduces the outlier. [Vulkan command buffer lifecycle](https://docs.vulkan.org/spec/latest/chapters/cmdbuffers.html)

Two more order-reversed Ocelot pairs ran at 1× with the same two-core affinity and 16 scheduled bursts of competing CPU work per processor. Per-frame file logging was disabled. Guest speed held at 99.81–100.02%. Both controls logged 12 VBlank gaps longer than 50 ms and the per-buffer runs logged 12 and 14. All 50 long gaps overlapped the competing workload. The longest field gap outside the load was 27.27 ms. Whole-pool reset peaked at 32.72–36.88 ms, and the per-buffer begin calls peaked at 22.74–37.18 ms. Both methods saw fence waits of about 33 ms. Process CPU time fell from 633 to 607 ms per guest second in the first pair and rose from 589 to 597 ms in reverse order. Both pairs matched their full aligned DSP overlap, at least 35.65 seconds. This comparison reproduces long field gaps under CPU contention with both reset methods. It leaves the earlier 395 ms command-pool reset outlier unverified under matched load.

Two opposite-order 4× Tower A pairs used the same test. The controls had 16 gaps over 50 ms each and the per-buffer runs had 12 and 17. Peak intervals were 127.13–141.14 ms in the controls and 129.87–151.29 ms in the trials. Of 61 long gaps, 60 overlapped the competing load. The exception was a 55.27 ms gap in a control. Process CPU time fell by 0.2% and 1.6% with per-buffer reset. Both pairs matched at least 35.59 seconds of aligned DSP audio. All eight loaded replays across the two scenes shut down normally with native dispatch and zero interpreter fallback steps. These offscreen replays support retaining the existing reset method. They do not establish performance on physical older hardware.

#### Direct Vulkan submission under CPU contention

Two order-reversed 1× Ocelot pairs compared the existing Vulkan submission worker with submitting directly from the video thread. All used whole-pool reset, the new descriptor-pool rotation, and 16 bursts of competing work on each of two logical processors. Trace thread IDs confirmed the queue submission moved to the video thread. With the worker off, process CPU time rose from 694 to 701 ms per guest second in one order and fell from 700 to 691 in the other. The direct runs peaked at 131.17–134.59 ms between VBlanks, compared with 132.17–138.71 ms in the controls. They recorded 13 and 16 gaps over 50 ms versus 15 and 17 in the controls. The worker waits measured at most 5.36 ms and were absent with direct submission. One pair matched the full 25.74-second aligned DSP overlap. The other direct run matched 25.71 seconds of an earlier control, including the 289 sample frames that differed from its paired control.

Two more order-reversed pairs used 4× Tower A. The direct runs recorded 15–16 gaps over 50 ms versus 12 in each worker run. Peak intervals were 133.56 and 151.70 ms, versus 149.41 and 137.36 ms in their respective controls. One worker wait lasted 104.95 ms. A separate direct run took 93.93 ms to reset a command pool outside the scheduled CPU load. Process CPU time fell from 938 to 922 ms per guest second in the first pair and rose from 906 to 931 in reverse order. Both pairs matched their full aligned DSP overlap, at least 25.55 seconds. All eight replays on the local i5-11400 and RTX 3060 Ti held 98.68–100.12% guest speed, recorded native dispatch with zero interpreter fallback steps, and shut down normally. The runtime keeps threaded submission. The comparison covers offscreen rendering.

#### Raising both emulation and video thread priorities

Two opposite-order pairs per checkpoint used the same Windows source runner and default game settings. Windows limited it to one logical processor on each of two i5-11400 cores. Two normal-priority workers each ran 16 scheduled 150 ms CPU bursts during playback. The trial raised only the emulation and video threads one priority level. The sampler verified both priority changes, and the Vulkan submission worker kept its normal priority.

| Checkpoint and backend | Normal priority, longest VBlank interval | Raised priority, longest VBlank interval | Raised priority, sustained game speed |
| --- | ---: | ---: | ---: |
| Tower A, 4× Direct3D 11 | 46.72–47.63 ms | 30.01–30.47 ms | 99.47–99.69% |
| Ocelot, 1× Vulkan | 91.29–102.07 ms | 55.72–384.63 ms | 93.17–100.12% |

Tower A used 1.3–5.6% less process CPU per guest second with raised priority. Ocelot used 6.1% more in one order and 0.5% less in the other. The slower raised-priority Vulkan run recorded 19 VBlank intervals above 50 ms, versus 12 in its control. The reverse pair recorded one interval above 50 ms with raised priority and 15 with normal priority. The workers ran for fixed wall-clock windows and received different amounts of CPU time across the comparisons. All eight replays completed with native dispatch, zero interpreter fallbacks and normal shutdown. Every pair matched its full aligned DSP overlap, at least 22.95 seconds. The runtime retains normal priority on both backends.

#### Direct3D 11 occlusion query allocation

The runtime now creates occlusion query objects as the ring needs them. A diagnostic Tower A boot counted 512 calls to create query objects in the previous runner and zero in the updated runner with the game's normal settings. The aligned DSP output matched for 11.57 seconds. With queries enabled for a diagnostic run, the updated runner completed 321,080 Begin/End pairs and kept polling pending results. A failed creation and failures in both query-read paths each stopped further queries after one error, continued rendering at original pace and shut down normally. The blocking read keeps retrying while Direct3D returns `S_FALSE`. [Direct3D 11 query return values](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-getdata)

The regular Windows build restored the Disc 1 Ocelot and Disc 2 Tower A checkpoints in separate Direct3D 11 runs. They held 99.09% and 99.48% of normal game speed, recorded native dispatch and zero interpreter fallback steps, and exited normally.

#### Wider native cache batches

A private trial scanned up to 256 lines of the fallback cache bitmap per batch while retaining the timing, address mapping and native coverage limits. A scalar scan matched the wider bitmap scan in 100,000 generated cases. With the same two-logical-processor limit in Tower A, the wider scan reduced CPU cost by 0.7–1.3% across two 4× windowed Direct3D 11 pairs. Two 1× offscreen Vulkan pairs saved 0.3% and 4.1%. Across all eight runs, game speed stayed between 99.54% and 100.91%, and every pair matched at least 20.46 seconds of aligned DSP audio. All recorded native dispatch with zero interpreter fallback steps. The source build keeps its one-word bitmap scan.

#### Reusing address translation in a native cache batch

A private trial reused the first cache line's physical address for the next line when both were in the same PowerPC block address translation (BAT) mapping. Crossing a mapping boundary or starting without a BAT translation still used the existing lookup. An address model matched the separate translation in 212,992 cases, including mapping and address-space boundaries.

Two opposite-order pairs per backend used the dev.217 runtime as the baseline for 1× offscreen Tower A. All runs enabled cache batching, used separate CPU and video threads and warm shaders, and limited the runner to two logical processors on distinct Core i5-11400 cores. The GPU was an RTX 3060 Ti. In Vulkan, the trial raised CPU use per guest second by 0.6–0.9%. Direct3D 11 rose by 1.5–5.9%. One Direct3D 11 trial sustained 96.49% game speed and recorded a 260.48 ms vertical blank interval. The other seven runs held 99.30–100.85% game speed.

All eight runs completed with native dispatch, zero interpreter fallback steps and normal shutdown. The four pairs matched the full aligned DSP overlap, with at least 18.95 contiguous seconds per pair. The existing translation stays in the source build.

#### Packaged Tower A threading at 1×

Four offscreen dev.77 Vulkan runs compared the existing CPU and video threading options in opposite orders. All retained native dispatch with zero interpreter fallbacks and held 100.02–100.21% guest speed. None of the 292 speed samples fell below 95%. Over 17.87 matched guest seconds, the shared profile used 899–913 ms of process CPU time per guest second. The separate profile used 1,409–1,460 ms. Each pair matched at least 16.60 aligned seconds of DSP audio. This checkpoint comparison covers the local i5-11400 and RTX 3060 Ti. The separate profile remains the default based on pacing in broader scenes, including Ocelot.

#### Measuring video-thread idle work

A second packaged dev.77 Tower A comparison sampled Windows thread CPU time across the loaded checkpoint. With separate threads, the CPU thread used 794–795 ms and the video thread used 596–608 ms per guest second. The combined CPU and video thread used 871–878 ms with the shared profile. The four captures completed normally and matched at least 13.62 aligned seconds of DSP audio in each paired comparison.

The video worker can keep checking its queue after it catches up. A private trial let it sleep immediately after draining its work and kept the existing wakeup signal. Two opposite-order Tower A pairs at 1× Vulkan reduced total CPU cost from 1,583 to 1,066 ms per guest second and from 1,469 to 1,123 in reverse order. The video thread itself went from 628–658 to 273–293 ms per guest second. The trial ran at 99.04–100.27% guest speed. All four runs recorded native dispatch without interpreter fallback. Pairs matched at least 13.31 aligned seconds of DSP audio. The first trial took 9.86 seconds to reach its first advancing frame, compared with 4.51–4.55 seconds in the other three runs.

Immediate sleep also went through two separate synchronized Dock pairs with the command recorder and both extra renderers active. Late guest speed fell from 88.31% to 78.92% in the first pair and from 80.28% to 64.50% in the reverse pair. The slowest trial spent 5.43 seconds waiting for the FIFO to drain, compared with negligible drain wait in its control. All four matched 555 player samples and both pairs matched at least 20.54 aligned seconds of DSP audio. The private synchronized renderer retains the existing idle behavior.

The original-cadence Ocelot fight checkpoint also used less process CPU time with immediate sleep, falling from 1,037 to 846 ms per guest second and from 986 to 854 in reverse order. All four offscreen Vulkan runs stayed between 98.75% and 99.86% of game speed. One pair matched 13.69 seconds of DSP audio. In the reverse pair, 289 audio frames differed in a short interval about ten seconds into the comparison. The immediate-sleep version remains private.

A follow-up kept polling for about 125 microseconds after the queue emptied before letting the worker sleep. Across two opposite-order synchronized Dock pairs, the video thread used 0.78–0.79 logical CPUs with the grace period and 0.86 in the controls. Late game speed rose from 84.03% to 85.63% and from 85.28% to 85.82%. All four matched 555 player samples, and the two pairs matched at least 27.34 aligned seconds of DSP audio. Late-segment modeled 165 Hz buffering remained above 1.34 seconds. This comparison used the offscreen frame supply at 1× and the original 200,000-cycle CPU lead limit.

The source build exposes the grace period as the experimental **Video thread polling** setting. A Windows diagnostic build read the same `Dolphin.ini` key written by the launcher manifest. In four 1× Vulkan Tower A replays, enabling it lowered process CPU cost by 2.4–3.4% over 14.08 matched guest seconds. The video thread used 569–576 ms per guest second with the option and 633–642 ms under default polling. All held 100.05–100.42% game speed and exited with native dispatch and zero interpreter fallbacks. The two enabled runs and one default run matched at least 12.86 aligned seconds of audio. The other default run differed from all three across the same short interval. The setting defaults to standard polling while windowed pacing and older hardware remain open.

In the windowed Ocelot fight at 1× Vulkan, two opposite-order pairs used the same runner and a warmed shader cache with separate CPU and video threads. Over 23.91 matched guest seconds, reduced polling lowered process CPU cost from 925 to 859 ms per guest second and from 920 to 905 in reverse order. All four runs held 99.69–100.03% game speed, with no speed samples below 95%, and exited normally with native dispatch and zero interpreter fallbacks. Render interval p95 stayed between 17.49 and 17.64 ms. Each run recorded one render interval of about 484 ms while vertical blank intervals remained below 22 ms. One pair matched the full 27.46-second aligned DSP overlap. The other matched 17.65 contiguous seconds, and its standard-polling run differed by the same amount from the other standard-polling run. The test used the i5-11400 and RTX 3060 Ti. Standard polling remains the default pending wider scene and older-PC coverage.

A JIT-only Vulkan replay of the same checkpoint at 1× recorded one 494 ms render interval while vertical blank intervals stayed below 18 ms. It held 100.26% guest speed, recorded no speed samples below 95%, and exited normally. Its DSP waveform differed for most of the replay. The render gap also occurs without native dispatch or reduced polling. Its source remains unverified.

A native Direct3D 11 replay of the checkpoint reproduced a 482.68 ms render interval at 100.34% game speed and matched 27.59 seconds of aligned DSP audio with the native Vulkan control. A second Vulkan run allowed duplicate framebuffer presentations. It recorded 60.06 presentation callbacks per second while drawing 58.90 new frames per second. The 483.54 ms new-frame gap remained, and all 28 extra calls occurred around the gap. One sampled span advanced 12 presentation callbacks over 0.20 guest seconds with no new image. Both runs exited normally with native dispatch and zero interpreter fallbacks. The runtime continued submitting the previous image during the gap. The source of the repeated framebuffer content remains unverified.

A buffered trace then sampled framebuffer copy commands and the display interface's image selection on 35-second offscreen replays at 1×. The native Vulkan and Direct3D 11 replays began the hold at guest second 431.124. They reused the same nonblank framebuffer for 28 and 29 consecutive video fields, respectively. The Vulkan JIT-only replay did the same for 30 fields beginning at guest second 431.224. Direct3D 11 went 478 ms between framebuffer copy commands, and Vulkan JIT went 482 ms. The game supplied no new framebuffer during most of those holds. All three replays held 99.74–100.26% sustained game speed. The native Vulkan run also recorded a 236 ms host interval between consecutive video fields during the hold. That extra wall-clock hitch did not recur in the other two runs and still needs separate attribution.

Five further offscreen native Vulkan runs recorded calls of at least 0.75 ms in draw flushes, framebuffer copies and fetches, FIFO synchronization, and Vulkan pipeline creation and submission. The repeated-frame hold remained, and the transition from the last duplicate to the next new image took 16.04–23.07 ms. The 236 ms hitch did not recur. The largest intervals between consecutive video fields elsewhere in the five runs were 58.38–89.99 ms. The longest overlapped a 4.12 ms XFB copy, including 3.76 ms waiting on the Vulkan submission worker. The trace did not account for most of that interval.

On two physical cores of the i5-11400 and the RTX 3060 Ti, seeding two isolated profiles from an earlier run of the same fight cut time to the first frame from 5.51–6.45 to 4.51–4.76 seconds. The cache from a different scene had four Vulkan pipeline creations of at least 0.75 ms on the video thread during each measured fight, totaling 13.48–22.64 ms per run. The same-fight cache had none above that threshold. The largest video-field intervals still spanned 75.22–79.63 ms with the same-fight cache, versus 58.38–58.48 ms with the other cache. All five replays held 99.41–99.80% sustained game speed and exited normally with native dispatch and zero interpreter fallback steps. One same-fight cache replay matched the full 38.75-second aligned DSP overlap with its comparison run. The other matched 28.78 contiguous seconds and differed briefly. Shader cache reuse improved startup in these runs, while the longest gameplay stalls still need host scheduling and CPU-thread attribution.

The follow-up recorded when the emulation thread queued each video field, when the video thread took it, and when framebuffer lookup completed. Windows thread-state samples arrived about every 2.54 ms. With one logical processor on each of two physical cores, the normal-priority replays' largest video-thread gaps were 87.74 and 104.67 ms. The emulation thread took 85.49 and 104.67 ms between requests and was Ready in 27 of 29 and 36 of 41 snapshots around those gaps. Once queued, the late requests reached the video thread within 0.96 ms. Most of the delay occurred before the video thread received the field, while the emulation thread was often runnable. The snapshots leave the exact scheduling delay unmeasured. [Windows CPU scheduling states](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/cpu-analysis)

In the two order-reversed comparisons, raising only the emulation thread to above-normal priority yielded worst video-thread gaps of 31.68 and 112.41 ms. In the second run, the emulation thread was Ready in 39 of 45 snapshots around the worst gap. Across both normal and raised replays, maximum emulated VBlank intervals were 51.66 and 95.05 ms at normal priority and 30.56 and 114.04 ms at raised priority. The separate four-core run peaked at 30.98 ms between emulated VBlanks. All five held 99.79–100.31% sustained game speed and shut down normally with native dispatch and zero interpreter fallbacks. Both priority pairs matched 28.90 contiguous seconds of DSP audio and differed briefly. Thread priority showed no repeatable pacing gain under this local CPU limit.

Offscreen runs now process the performance samples on the video thread, where windowed runs already processed them for the overlay. This enables the existing timing logs and the benchmark's new VBlank limit without a visible window. An offscreen Vulkan fight replay held 100.06% game speed and logged a 482.46 ms render gap and a 39.56 ms maximum VBlank interval. It passed a 180 ms VBlank limit. A second run correctly exited with a failing benchmark result when a 1 ms test limit was set and its longest measured VBlank interval was 20.39 ms. Direct3D 11 also wrote both logs in an eight-second offscreen replay, which held 99.10% game speed and recorded one VBlank interval of 135.77 ms. Windows OpenGL requires a window in this build. Both runners exited before native execution with that backend offscreen.

With both profiles using reduced polling, the staged Windows runner's 125 μs grace period was compared with a 50 μs build compiled against the same FIFO header and linked to the same runtime libraries. In two opposite-order windowed Ocelot pairs, the shorter wait reduced process CPU cost from 930 to 873 ms per guest second and from 925 to 867 in reverse order. Video-thread CPU cost fell from 306–314 to 276–278 ms per guest second over 22.96 matched guest seconds. All four replays held 99.54–100.48% game speed and exited normally with native dispatch and zero interpreter fallbacks. The first pair matched 16.82 contiguous seconds of DSP audio, and the first 125 μs control had the same difference against the other 125 μs control. The reverse pair matched the full 26.67-second aligned overlap.

Two opposite-order Tower A pairs ran at the same 1× windowed Vulkan settings. At 50 μs, process CPU cost fell from 1,424 to 1,374 ms per guest second and from 1,463 to 1,412 over 17.73 matched guest seconds. Video-thread cost fell from 518–550 to 492–508 ms per guest second. The 50 μs runs held 99.44–99.53% game speed and the controls held 100.04–100.12%. No speed samples fell below 95%, and all four runs recorded native dispatch with zero interpreter fallbacks and exited normally. The first pair matched the full 21.45-second aligned DSP overlap. The reverse pair matched 11.13 contiguous seconds, while both 125 μs controls matched throughout their aligned overlap.

A third pair ran 50 μs first and matched the full 21.61-second aligned DSP overlap. The shorter wait used 1,322 versus 1,428 ms of process CPU time per guest second and held 99.34% game speed versus 100.02%. The new 125 μs run also matched the earlier controls' audio. The differing 50 μs run had 7,130 unmatched DSP sample frames within a 231 ms span and returned to the same alignment afterward. The 50 μs trial remains private.

Two opposite-order pairs per scene compared an 80 μs wait with the 125 μs reduced-polling setting at 1× windowed Vulkan. Process CPU cost fell by 3.9–7.0% in Tower A over 19.72 matched guest seconds and by 2.8–8.0% in Ocelot over 21.91 matched guest seconds. Both Tower A pairs matched DSP audio throughout their aligned overlaps of at least 23.28 seconds. Ocelot's reverse pair matched throughout a 25.58-second aligned overlap. The first pair differed briefly, and the 80 μs run matched 25.64 seconds from an earlier standard-polling run and an earlier 125 μs run with the same audio variation. The 80 μs runs held 99.72–100.56% game speed with no speed samples below 95%. All eight replays recorded native dispatch with zero interpreter fallbacks and shut down normally. Measurements used an i5-11400 and RTX 3060 Ti.

Both reduced-polling variants also passed 12 separate-thread Vulkan pause and reload cycles from the same Cargo Dock checkpoint. After each resume, the scene advanced at least 60 new frames and reported at least 95% game speed. Both exited normally. The experimental setting now uses 80 μs in source builds. Standard polling is still the default, and representative older hardware still needs testing.

The normal Windows build compiled and staged a local package. Its RecompLauncher Play entry point reached 47 presents with standard polling and 37 with reduced polling. Both isolated Vulkan launches recorded native dispatch, zero interpreter fallbacks and normal shutdown. Both settings persisted. The launcher, runtime and manifest matched their hashes in the staged package index.

#### Reduced polling under constrained CPU affinity

The staged 80 μs Windows runner replayed Tower A at 1× windowed Vulkan twice per polling choice with opposite run orders. Windows limited the runner to two physical cores and their four logical processors. The rest of the system could still schedule work on those processors. Over 17.77 matched guest seconds, reduced polling used 1,538–1,624 ms of process CPU time per guest second versus 1,718–1,719 with standard polling. The video thread used 587–618 ms versus 713–719. The four launches recorded native dispatch, zero interpreter fallbacks and normal shutdown. Both pairs matched the full aligned DSP overlap, at least 21.48 seconds.

Three Tower A runs held 99.29–99.46% speed. The reduced-first run held 88.60% and had a 711.73 ms maximum vertical blank interval. During the worst samples, the process accrued only 62–156 ms of CPU time in 250–370 ms of wall time. That identifies a period of low CPU progress and leaves host scheduling and runtime waits unseparated. Reduced polling lowered overall CPU cost under this synthetic limit without consistently protecting pacing.

The Ocelot introduction used the same package and renderer with the runner limited to four physical cores and their eight logical processors. The benchmark's `--compare-video-polling` option wrote each choice into a fresh profile. Across 23.12 matched guest seconds, reduced polling used 1,497–1,530 ms of process CPU time per guest second and standard used 1,647–1,818. Both reduced runs drew the same 58.21 frames per guest second as the controls and held 98.46–99.77% sustained speed. Standard held 96.03–99.98%. The reverse pair had 7 versus 22 samples below 95%, and the first pair had 8 versus 7. All four exited normally with native dispatch and zero interpreter fallbacks. Their DSP samples matched throughout each aligned overlap of at least 26.83 seconds. The variable pacing under CPU affinity leaves standard polling as the default. These measurements use the local i5-11400 and RTX 3060 Ti and cover the imposed scheduling limits.

Four more two-core Vulkan Tower A runs sampled Windows thread states roughly every 2.55 ms. The video thread was waiting in 42–45% of reduced-polling samples, compared with 24–29% for standard polling. Process CPU cost fell from 1,752 to 1,561 ms per guest second and from 1,682 to 1,461 in reverse order over 20.77 matched guest seconds. Both reduced replays held 99.64–100.21% game speed and had no speed samples below 95%. Standard held 98.62–100.44%, with eight or nine slow samples per run. Both pairs matched their complete aligned DSP overlaps of at least 24.52 seconds and exited normally. The earlier 711.73 ms vertical blank gap did not recur. The scheduling sample confirms increased video-thread wait time in ordinary playback. The cause of the earlier outlier remains open.

At 1× with windowed Direct3D 11 and the same two-core limit, reduced polling used 5.1–5.4% less process CPU over 19.85 matched guest seconds in two opposite-order pairs. All four replays held 99.70–100.79% game speed and exited normally with native dispatch and zero interpreter fallbacks. The reduced runs recorded zero samples below 95% speed and vertical blank gaps of at most 47.44 ms. The standard runs recorded zero and one slow sample, with maximum vertical blank intervals of 41.87 and 64.84 ms. DSP matched throughout the aligned overlaps of at least 23.47 seconds. The Direct3D 11 shader cache was cold in each run, and the first advancing frame took 33.09–36.11 seconds.

Seeding an isolated profile with the Direct3D 11 shader cache from the first control brought the first advancing frame to 6.28 seconds with standard polling. The warm replay held 99.02% sustained game speed and exited normally. This comparison identifies a separate startup cost from the sustained gameplay results.

#### Direct3D 11 cold shader startup

A private runner compared waiting for shader compilation with allowing it to finish during play. Both modes used the same executable, fresh caches, the Tower A checkpoint at 1× and a two-physical-core process limit. In both run orders, background compilation cut the first advancing frame from 31.44–38.09 seconds to 7.80–8.33 seconds. After loading the checkpoint, those two runs spent much of the sample without advancing and sustained only 55.45–60.45% game speed, with vertical blank gaps of 8.72–9.48 seconds. The blocking controls held 98.42–99.63% game speed and had maximum vertical blank gaps below 49 ms. All four exited normally, and each pair matched at least 10.48 contiguous seconds of DSP samples. The runtime keeps waiting for shaders before starting.

A second private build kept the startup wait and compared D3D compiler optimization levels 3 and 1. There was no shader cache reuse across runs. The two level-1 runs reached the first advancing frame in 30.95 seconds. Level 3 took 32.00 and 32.70 seconds. All four held 99.16–100.49% game speed with no sampled speeds below 95%, recorded native dispatch with zero interpreter fallbacks, and exited normally. Each pair matched the complete aligned DSP overlap of at least 18.67 seconds. The level-1 result covers startup and gameplay pacing in one checkpoint. The runtime retains level 3 pending broader graphics and performance comparisons.

A buffered trace on a fresh level-3 launch recorded 108 successful shader compilations before the first advancing frame. Translation to HLSL totaled 4.24 seconds across worker threads. Calls to the Direct3D compiler totaled 242.99 seconds across those threads, including 231.20 seconds for 72 pixel shaders. These per-call elapsed times overlap. At least one compiler call was active for 26.83 wall-clock seconds of the 27.52 seconds from the first recorded call to the first advancing frame. The longest individual compiler call lasted 8.19 seconds. The launch reached its first frame in 32.00 seconds, recorded native dispatch and shut down normally. This trace identifies pixel shader compilation as the largest measured cold-start cost on this configuration.

Two opposite-order pairs limited an up-to-date Windows runner to one logical processor on each of two physical cores. Each used a fresh shader cache and restored Tower A at 1× offscreen Direct3D 11. With automatic shader precompiler threads, the first advancing frame arrived at 48.16 and 47.16 seconds. With exactly two workers, it arrived at 48.42 and 47.92 seconds in the corresponding pairs. All four held 97.36–101.38% sustained game speed and matched their paired DSP audio for at least 15.09 contiguous seconds, with normal native shutdown and zero interpreter fallback steps. Capping the workers to the imposed CPU limit showed no startup gain. These are local, CPU-constrained runs on the i5-11400.

Two more opposite-order pairs changed only the order of pixel ubershader work. The trial prioritized shaders with more texture coordinate generators. At 1× offscreen on the same two-core limit, the first advancing frame took 39.14 and 47.45 seconds, compared with 38.88 and 45.91 in the respective controls. All 54 cached pixel ubershaders matched their paired controls byte for byte. The trials and controls held 99.62–101.78% sustained game speed, matched at least 13.68 aligned seconds of DSP audio per pair, and shut down normally with native dispatch and zero interpreter fallbacks. The runtime keeps its existing compile order.

#### Generating generic Direct3D shaders before packaging

A private helper initialized the pinned Direct3D 11 renderer in an empty profile without opening a game. It generated three generic Shader Model 5.0 caches. The cache headers and all 81 keyed shader binaries matched the corresponding files from a cold dev.231 Tower A run byte for byte. The renderer-only set contained 54 pixel, nine vertex and 18 geometry shaders. The private trials copied just these files into each new profile's shader cache directory. The game-specific shader and pipeline caches started empty.

The exact dev.231 runner replayed Tower A at 1× offscreen with one logical processor on each of two i5-11400 cores and the same RTX 3060 Ti. Across two empty-cache controls and two generic-cache trials, time to the first advancing frame dropped from 36.88–42.12 to 4.76–4.77 seconds. The seeded runs held 99.30–100.83% game speed and drew 59.45–60.37 frames per second. They matched at least 17.68 aligned seconds of DSP audio against the original cold run. The earlier test copied the files one directory above the renderer's cache path. Those runs did not load the seed and are excluded from the comparison.

The same three caches reached the Disc 1 Ocelot introduction in 4.52 seconds and sustained 100.12% game speed. All three seeded runs recorded native dispatch and zero interpreter fallbacks and exited normally. These measurements cover one Direct3D feature level and shader configuration.

The Windows package builder can now generate the generic caches with `--seed-d3d-shaders`. The loader seeds a missing file only when its normal shader-model and renderer-configuration cache name matches a packaged file. The staged dev.233 runner picked up all three files automatically in an empty profile and reached the first advancing Tower A frame in 4.53 seconds. It sustained 99.16% game speed and matched 15.66 aligned seconds of DSP audio against the cold dev.231 reference. The same runner with deliberately mismatched seed filenames compiled the required shaders normally, reached the first frame in 36.91 seconds and held 99.85% game speed. A second Direct3D 11 launch preserved all three existing generic caches byte for byte. An OpenGL launch used its ordinary cache. All four launches shut down normally with native dispatch and zero interpreter fallback steps.

#### Direct3D shader startup failure handling

The renderer now handles a failed Direct3D compile with no diagnostic buffer and a successful return with no bytecode. It uses bounded diagnostic text for the error dialog and local shader log, with unique log names for parallel compiler failures. [Direct3D compiler outputs](https://learn.microsoft.com/en-us/windows/win32/api/d3dcompiler/nf-d3dcompiler-d3dcompile)

An injected failure with no diagnostics previously caused an access violation in the compiler dialog path. With the diagnostic access fixed, the boot aborted cleanly and initially returned success. The runtime now reports a boot failure when the core exits during initialization. Both injected conditions returned runner exit code 1 and saved a shader diagnostic with zero native dispatches. The packaged Play entry point surfaced the failed launch as code 25 and recorded the runner's message in its local log. A separate cold Direct3D 11 launch cancelled before native execution exited with code 0. The production build also booted Disc 1 offscreen with Vulkan and OpenGL and replayed Disc 2 Tower A on Direct3D 11. All three recorded native dispatch with zero interpreter fallback steps and shut down normally.

#### GPU texture decoding in the Ocelot encounter

The same Windows runner replayed the Disc 1 Ocelot checkpoint at 1× in two opposite-order pairs per backend. Windows limited the runner to one logical processor on each of two i5-11400 cores. The Vulkan and Direct3D 11 replays used the same RTX 3060 Ti, original guest timing and a common starting shader cache within each backend. Each GPU trial recorded 166 successful decodes covering 4,480,736 source bytes during the full session. The controls used CPU decoding.

| Backend | Process CPU change with GPU decoding, by run order | Longest render gap, CPU and GPU decoding |
| --- | ---: | ---: |
| Vulkan | +2.00% and +0.50% | 37.05 ms and 36.64 ms |
| Direct3D 11 | −1.15% and +7.28% | 47.10 ms and 70.67 ms |

Each backend shared about 15.9 guest seconds across its four samples. All eight runs sustained 99.29–99.70% guest speed, recorded no speed samples below 95%, and shut down normally with native dispatch and zero interpreter fallback steps. Both Direct3D 11 pairs matched their full aligned DSP overlap. Both Vulkan pairs differed on the same 289 audio frames within a roughly 15 ms interval. The Vulkan runs matched within each decoder configuration. The cause of the brief DSP difference remains open. CPU decoding remains the default given the CPU measurements, the Direct3D pacing regression in one run and the Vulkan audio difference. These tests exercise this checkpoint on a CPU-constrained modern PC. Physical older adapters remain unverified.

#### Direct3D 11 feature level 10.0

A private Windows build requested only feature level 10.0 when creating the Direct3D 11 device. The runner confirmed the negotiated level. With fresh shader caches, 1× offscreen runs reached the Disc 1 opening and replayed Disc 2 Tower A. Both held about 102% sustained game speed over their eight-second samples and shut down with native dispatch and zero interpreter fallback steps. The first advancing frames appeared after 24.06 and 21.86 seconds respectively.

At 4×, the same runner restored the Heliport and opened the Codec with scripted input. The level-10.0 and level-11.0 devices produced byte-identical screenshots of the dark green backdrop. Both runs shut down normally with native dispatch and zero interpreter fallback steps. These checks used the RTX 3060 Ti with its current Windows driver and exercise the lower feature-level device and shader path. Physical older adapters and their drivers remain unverified.

#### Sharing specialized pixel shaders across unused TEV selectors

Specialized pixel shader keys now record a color or alpha constant selector only when that channel uses a Konst input. Existing shader and pipeline cache entries use the same rule when loaded. The renderer retains existing cache files. A native check covered 139,264 combiner argument combinations and verified both selector values and all other key bits.

Two opposite-order 1× Direct3D 11 Ocelot pairs started with the same legacy pipeline UID list and an empty shader binary cache. The renderer generated 33 specialized pixel shader entries instead of 37 in both orders. That file fell from 203,432 to 169,308 bytes. Across all 33 canonical keys, the executable DXBC instructions and shader input and output signatures matched. The first frame arrived in 33.86–34.14 seconds versus 34.09 seconds in both controls. This reduced shader compilation work and cache size, with startup times within 0.23 seconds of the controls.

A Direct3D 11 pair with the older binary cache seeded reached the first frame in 4.28 seconds in both runs. A Vulkan pair with its older binary cache reached the first frame in 4.01–4.02 seconds. The specialized pixel shader files remained byte-identical through both cache reuse tests. All eight replays reached the checkpoint near original game speed and shut down normally with native dispatch and zero interpreter fallback steps. Two pairs matched their full aligned DSP recordings. The other two reproduced the known Ocelot variants, with each recording matching an earlier control across its full overlap.

The regular Windows build passed the pinned source audit and restored Disc 2 Tower A on Direct3D 11 and OpenGL at 98.84% and 101.23% game speed. From a shared Disc 1 Codec save, the Direct3D 11 screenshot matched the baseline byte for byte. The two matched Vulkan comparisons differed at 272 and 338 pixels by one 8-bit channel level at most. The two baseline Vulkan captures differed at 1,279 pixels by at most the same amount. The captures use original-cadence rendering on the local RTX 3060 Ti.

#### Direct3D 11 shader cache across feature levels

A Windows diagnostic build forced the Direct3D 11 device to negotiate feature level 10.1 or 10.0 on the same adapter. The original 1× offscreen Tower A run saved 111 Shader Model 4.1 binaries in five files. A subsequent 10.0 run seeded with those files regenerated 111 Shader Model 4.0 binaries and appended them to the same five files. The existing renderer settings produced identical cache names at the two feature levels.

The updated build keys Direct3D 11 shader binaries by shader model for feature levels 10.0 and 10.1. Existing Shader Model 5 cache names retain their format. Profiles with untagged Shader Model 4 files compile the correctly tagged variant on first use.

The updated runner started with the older mixed files, ran at feature level 10.1, switched to 10.0, and then repeated both with their caches populated. Parsing the Direct3D binaries confirmed that all five tagged files per shader model contained only the matching bytecode. Both tagged sets remained byte-identical across the warm repeats, and the legacy mixed files stayed byte-identical throughout. The first runs took 23.91–24.00 seconds to advance their first frame. The warm 10.0 and 10.1 launches took 4.52 and 4.50 seconds. An 11.0 control reused the untagged Shader Model 5 cache and took 4.52 seconds. All five runs advanced the checkpoint and exited normally with native dispatch and zero interpreter fallback steps. The standard source build also advanced the Disc 1 opening offscreen with Direct3D 11 in 4.55 seconds with a seeded cache. It used native dispatch and exited normally. The tests exercised negotiated feature levels on the RTX 3060 Ti. Older devices and drivers still need direct verification.

#### Direct3D 11 default adapter recovery

A Windows diagnostic build requested an unavailable DXGI adapter during device creation and both startup capability checks. The old runner passed a null adapter with an incompatible driver type. The multisampling and logic-op probes and the game device all returned `E_INVALIDARG`, and the game never booted. The updated build uses the Windows default hardware adapter when the explicit adapter cannot be found. Adapter enumeration also stops on a failed query. [Direct3D 11 device creation contract](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-d3d11createdevice)

The capability probes and device creation succeeded with both the unavailable index and a valid explicit adapter on the RTX 3060 Ti. The first advancing frames appeared after 4.56 and 4.51 seconds with a warm cache. A separate fallback run requested the Direct3D debug layer. Windows reported that the SDK debug layer was unavailable, and the runner retried successfully with the regular driver. All three fixed runs advanced the Disc 2 Tower A checkpoint and shut down normally with native dispatch and zero interpreter fallback steps. The regular Windows source build advanced the Disc 1 opening offscreen and passed the same shutdown checks.

#### Vulkan startup with older device API versions

A private Windows runner capped the device's reported version at Vulkan 1.0 or 1.1 while the current loader created a 1.2 instance. For 1.0 it also cleared the newer memory entry points. The diagnostic rejected the old runner's Vulkan 1.2 allocator request against the simulated 1.1 device before allocation. Vulkan Memory Allocator requires a version supported by both the active instance and the physical device. [Allocator version contract](https://gpuopen-librariesandsdks.github.io/VulkanMemoryAllocator/html/struct_vma_allocator_create_info.html)

The fixed runtime caps device queries and memory allocation to the supported version. The Vulkan 1.0 path uses core memory allocation without the optional memory-budget query. Two Vulkan 1.0 runs and one Vulkan 1.1 run restored the same 1× offscreen Tower A checkpoint, rendered 59.01–61.18 frames/s at 98.45–102.35% of the original guest tick rate, and exited normally with native dispatch and zero interpreter fallback steps. The Vulkan 1.0 run seeded with a newer shader cache reached its first advancing frame in 5.08 seconds. The warm Vulkan 1.0 and 1.1 runs took 4.02 and 4.27 seconds. Requesting a real Vulkan 1.0 instance on the 1.4-capable adapter also reached the Disc 1 opening with the 1.0 allocator. The standard source build advanced Tower A at 61.01 FPS with a median guest speed of 100% and exited normally.

Before adding a cache variant, both diagnostic device versions wrote different SPIR-V versions into identically named files. The fixed Vulkan 1.0 path wrote 95 SPIR-V 1.0 shaders to five tagged files and kept the five seeded SPIR-V 1.3 shader files byte-identical. The tagged shader files remained byte-identical after a warm Vulkan 1.0 replay and a switch to Vulkan 1.1. These checks model the older API paths on the local RTX 3060 Ti. Startup and performance on actual GTX 1060 and 1070 systems and older drivers remain open.

#### Recovering Vulkan presentation after a failed swapchain replacement

A Windows diagnostic returned `VK_ERROR_OUT_OF_DATE_KHR` during image acquisition and rejected the next swapchain creation. With the exclusive-fullscreen options present, the old runner passed the same retired swapchain into its fallback attempt and stopped advancing presentation. Vulkan retires an old swapchain on a replacement attempt even when creation fails. [Vulkan swapchain lifetime](https://docs.vulkan.org/refpages/latest/refpages/source/VkSwapchainCreateInfoKHR.html)

The updated runner releases the retired handle before retrying. It clears incomplete backbuffers and resumes acquisition once a replacement is ready. With the rejection injected in the exclusive path, it immediately created a regular swapchain. With the rejection injected in the regular path, it created a replacement on the next frame. Both windowed Tower A replays reached the checkpoint and drew about 60.9 frames/s during sampling, with a 100% median game speed and clean native shutdown.

The standard source build passed the seven startup and window-mode checks. A separate live replay advanced at least 25 presentations with each of the 900 × 617 windowed, 2560 × 1440 fullscreen and restored windowed swapchains. Both diagnostics and live checks ran on the RTX 3060 Ti. The original fullscreen report on the player's configuration remains open.

#### Vulkan presentation semaphores across swapchain sizes

A Windows diagnostic requested more swapchain images during fullscreen and windowed transitions. The driver grew the swapchain from three images to four. The old runner retained three presentation semaphores. A second diagnostic grew the swapchain to six real driver images and temporarily held the first three. A bounds check stopped the old runner when the driver returned image index 3, before the runner indexed its three-entry table.

The updated runner creates a presentation semaphore for each image in the replacement swapchain. It drains the submission worker and presentation queue before freeing the previous table. Both six-image diagnostic runs presented image index 3 and advanced through fullscreen and back to windowed mode, including with early resource submission enabled. An injected allocation failure after two entries freed both, rebuilt the table and resumed presentation. The standard source build also presented at all three stages of the windowed → 2560 × 1440 fullscreen → windowed transition. A separate offscreen Tower A replay rendered 59.03 FPS at 100% median guest speed and exited cleanly with native dispatch. These tests ran on the local RTX 3060 Ti. [Vulkan presentation semaphore guidance](https://docs.vulkan.org/guide/latest/swapchain_semaphore_reuse.html)

#### Recovering a lost Vulkan window surface

The Windows runtime now rebuilds a lost Vulkan surface using the same native window handle and resumes presentation once a new swapchain is available. It releases the previous swapchain and its presentation resources before destroying the surface. A temporary failure to create the new surface leaves the game able to retry on the next frame. [Vulkan surface lifetime](https://docs.vulkan.org/spec/latest/chapters/VK_KHR_surface/wsi.html)

A native Windows diagnostic injected surface loss during image acquisition, queue presentation and a surface-capabilities query on the local RTX 3060 Ti. It rejected the first two attempts to create a replacement after the acquisition error. A second replay also injected presentation loss while a resize notification was pending. Each lost surface was destroyed after its last swapchain. Presentation resumed with the 1536 × 871 client extent through all replacements, and the driver accepted at least 200 presents per replay. The tests used a hidden window and the Disc 2 pursuit checkpoint at 1×. The standard source build replayed the same checkpoint with the same extent. All runs held original guest speed, reported zero interpreter fallback steps and shut down normally. The first diagnostic and the standard run matched 3.97 contiguous aligned seconds of DSP audio, with differences elsewhere. The reported player fullscreen setup remains unverified.

#### Recovering Direct3D 11 backbuffers after resize

When Direct3D 11 loses the backbuffer during a resize, the renderer now skips drawing and presenting until it can rebuild the backbuffer from the existing swapchain. It releases the previous backbuffer bindings before resizing and only updates the presentation size after the replacement is ready.

A Windows diagnostic sent resize notifications to the test window and injected an out-of-memory result from DXGI's `GetBuffer` call. The control terminated with an access violation after the first failure. The corrected build recovered after two consecutive failures at present 30 and one at present 110, then logged its 200th successful DXGI present. The fault-injected run advanced at 63.99% sustained game speed. The uninstrumented source build ran the Disc 2 opening at 99.69% sustained game speed with a median of 59.22 rendered frames per second. Both corrected runs used the original guest clock setting, recorded native dispatch with zero interpreter fallback steps and exited normally. These tests used the RTX 3060 Ti and 1× internal resolution. Device removal and the reported older hardware remain unverified.

#### Windows game-clock waits

Instruction-pointer samples from offscreen Vulkan runs found the precision timer on the game CPU thread in Tower A and Ocelot. The existing Windows timer woke early and kept the thread active for up to 1,020 microseconds before each deadline. The revised runtime spins for up to 200 microseconds for game-clock and video presentation waits when Windows creates a high-resolution timer. The guest clock and target deadlines use the same calculations. The normal Windows timer keeps the longer spin interval. [Windows high-resolution timer documentation](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createwaitabletimerexw)

Each 1× windowed comparison ran both orders on two logical processors on distinct cores of the i5-11400, with the same cache seed, standard asynchronous video scheduling, and CPU cache batching on. The CPU numbers cover the common guest-clock interval across all four runs of each configuration.

| Checkpoint and backend | Process CPU use saved across the two pairs | Original game speed with the shorter spin | 95th-percentile render interval with the shorter spin |
| --- | ---: | ---: | ---: |
| Tower A, Vulkan | 5.5–6.0% | 100.03–100.13% | 17.74–17.87 ms |
| Ocelot, Vulkan | 3.6–6.7% | 100.03–100.12% | 17.88–17.93 ms |
| Tower A, Direct3D 11 | 7.2–9.5% | 99.84–100.03% | 17.59–18.26 ms |

All six pairs matched their full aligned DSP audio overlap. All twelve replays shut down normally after native dispatch with zero interpreter fallback steps. The longest render gap in a shorter-spin run was 67.65 ms in Vulkan Tower A. The two controls for that checkpoint peaked at 34.22 and 40.74 ms. These measurements use runtime render events on the local RTX 3060 Ti. Physical GTX 1060 and 1070 systems and display scanout timing remain unverified.

Two more pairs compared the staged Windows source build with the previous source build in 1× OpenGL Tower A, with CPU cache batching disabled. Both updated runs held 99.84–100.58% game speed and peaked at 38.57 ms between renders. The two controls held 78.00% and 100.21%, and the slower control had a 398.37 ms gap. The CPU saving against the full-speed control was 2.6%. Both pairs matched their full aligned DSP overlap. The wide variation between controls leaves the cause of the slow run open.

The Windows wait now checks that the timer was armed before blocking. A private diagnostic opened a high-resolution timer without permission to arm it and observed Windows return `ERROR_ACCESS_DENIED`. The runner used the standard sleep path and completed Ocelot at 98.46% game speed. Forcing only the high-resolution timer unavailable let the ordinary timer complete the same scene at 100.28%. Forcing both timers unavailable exercised the sleep path at 100.78%. All three used offscreen Vulkan and shut down normally after native dispatch. [Windows timer return values](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-setwaitabletimerex)

Two 35-second Ocelot pairs used the staged source runners with CPU cache batching disabled. Both updated runs held 100.12% game speed, and both controls also held roughly original speed. Each run had one gap of roughly half a second between new renders. The controls peaked at 483.60–483.72 ms and the updated runs at 486.69–493.15 ms. One updated run matched both controls for the full 38.69-second aligned DSP overlap. The other differed on 289 sample frames in a roughly 15 ms interval and matched an earlier Vulkan control's audio there. Both known variants occurred with the updated runner. [Earlier audio comparison](PERFORMANCE.md#gpu-texture-decoding-in-the-ocelot-encounter)

#### Longer Windows high-resolution timer waits

A diagnostic build compared the existing 0.95 ms limit on each timer arm with letting the high-resolution timer wait until the existing 200 μs spin margin. Both modes ran the same executable at the original guest clock. The tests used warm shaders, offscreen output, separate CPU and video threads and one logical processor on each of two physical i5-11400 cores with an RTX 3060 Ti. At shutdown, the CPU thread reported about 2.6–6.8 timer arms per timed call with the cap and one per timed call with the longer wait.

| Replay and order | Process CPU ms per guest second, control → trial | Sustained guest speed, control → trial | VBlank 95th percentile, control → trial | Maximum VBlank interval, control → trial |
| --- | ---: | ---: | ---: | ---: |
| Tower A 4× Direct3D 11, control first | 1,549 → 1,599 | 100.25% → 100.00% | 19.14 → 19.49 ms | 45.08 → 40.99 ms |
| Tower A 4× Direct3D 11, trial first | 1,479 → 1,602 | 100.63% → 99.36% | 18.27 → 19.92 ms | 38.48 → 43.32 ms |
| Pursuit 1× Vulkan, control first | 1,006 → 832 | 99.48% → 100.12% | 27.57 → 18.82 ms | 119.88 → 36.81 ms |
| Pursuit 1× Vulkan, trial first | 826 → 784 | 99.99% → 99.60% | 17.31 → 17.07 ms | 70.22 → 32.89 ms |
| Tower A 4× Vulkan, control first | 2,119 → 1,686 | 58.41% → 90.53% | 79.70 → 28.58 ms | 278.72 → 113.09 ms |
| Tower A 4× Vulkan, trial first | 1,616 → 1,385 | 91.17% → 86.33% | 26.70 → 40.04 ms | 298.97 → 174.74 ms |

The CPU comparisons cover 7.19–12.88 matched guest seconds per scene and backend. Each Tower A pair matched its entire aligned DSP overlap of at least 10.93 seconds. In the pursuit, controls themselves differed in draw counts and DSP output, with aligned audio matching for 1.57 contiguous seconds between controls and 1.57–1.73 seconds in the trial comparisons. All twelve replays used native dispatch with zero interpreter fallback steps and shut down normally. The longer wait saved CPU time in the Vulkan runs and cost 3.2–8.4% more in Direct3D 11. The slower control and opposite speed changes in Vulkan Tower A leave the pacing effect unresolved. The longer wait stays a diagnostic option.

#### OpenGL staging and Tower A frame gaps

Three private windowed Tower A traces used the i5-11400 and RTX 3060 Ti, with the process pinned to one logical processor on each of two physical cores. In the warm 1× and 4× traces, OpenGL buffer swaps occupied 6.97 and 6.90 seconds of each 18-second sample. The CPU spent 4.40 and 3.10 seconds in sampled waits for the graphics queue. Sampled framebuffer copies to guest memory took 0.52 and 0.80 seconds. The scopes can overlap. No sampled shader links of 0.2 ms or longer occurred during warm gameplay. An empty emulator shader cache added 107 sampled links totaling 1.21 seconds before the measurement window. Sustained guest speed was 98.75–100.58% across the three traces.

A 4× trial deferred persistent readback submission until the client waited for the fence. Its traced run shortened the longest render gap from 44.17 to 29.55 ms. The untraced trial ran at 100.86% speed in one order and 73.58% in the other. One completed control ran at 92.88%. The reverse-order control was stopped while the PC was in use. The submission trial stays private, and the cause of the player-reported slowdown remains open. [OpenGL fence wait behavior](https://github.com/KhronosGroup/OpenGL-Refpages/blob/main/gl4/glClientWaitSync.xml)

The staging recovery change handles a missing fence or a failed wait by finishing queued OpenGL work before the CPU accesses the persistent mapping. A compiled test with simulated OpenGL calls exercised the normal signaled states, timeout, failed wait, missing fence, nonpersistent mapping and repeat flush. The old staging path exposed a pending copy after the failed wait. A separate native test used a hidden one-pixel WGL context on the RTX 3060 Ti. It verified the exact readback color after a successful fence, a driver-returned `GL_WAIT_FAILED`, and a missing fence. The Windows source build passed.

If the initial persistent mapping fails, the staging allocator releases the first buffer and tries a fresh streaming buffer. The selected storage mode belongs to each buffer, so other staging buffers can keep using persistent mappings. A native WGL test rejected a persistent map and an immutable allocation separately and verified the exact readback pixels in both streaming fallbacks. It also exercised a failed streaming allocation and the capability path without persistent staging. [OpenGL immutable buffer storage](https://github.com/KhronosGroup/OpenGL-Registry/blob/main/extensions/ARB/ARB_buffer_storage.txt)

Four short Tower A replays used a private hidden WGL surface. The fault-injection runs recovered from 51 rejected maps, exercised 51 streaming buffers with persistent staging disabled, or recovered from 17 failed fence waits. All advanced native gameplay and exited normally. Sustained guest speed was 98.88–101.78% including the control. Each run matched the control over its full aligned DSP overlap. This covers the local RTX 3060 Ti driver and simulates missing capabilities and failed calls. Physical older hardware and windowed display timing remain open.

#### On-screen font upload recovery

The shared on-screen renderer now checks that a font staging texture was allocated and mapped before writing to it. On failure it releases the staging allocation and uploads the complete font atlas through the same texture-loading path used at creation. A successful update copies each rectangle in one call using the atlas row pitch.

A Windows diagnostic changed two noncontiguous rectangles in the 512 × 128 font atlas and read back every pixel. OpenGL matched the expected pixels after an ordinary partial upload and after injected allocation and mapping failures on the second rectangle. Direct3D 11 also matched after an injected allocation failure. Each windowed Tower A replay advanced gameplay and shut down normally with zero interpreter fallback steps. The source build without diagnostics completed a separate 10-second OpenGL replay. These tests simulate resource failures on the local RTX 3060 Ti. Driver behavior on older GPUs remains open.

#### Reusing overlapping framebuffer copies

After a deferred framebuffer copy reached guest RAM, the texture cache calculated updated hashes for each overlapping XFB. It assigned those hashes to the texture that had just finished copying. The update now goes to the overlapping texture whose memory was hashed, so both entries describe the bytes they cover.

A native Direct3D diagnostic wrote two synthetic XFBs that shared two rows. The control copied the correct bytes, left both cache hashes stale, and missed the cached texture on the next lookup. The fixed Direct3D, Vulkan and OpenGL runs kept the same bytes, updated both hashes and reused the cached texture. Clean source-built runners also completed the offscreen Ocelot checkpoint on all three backends at the original clock, with native dispatch and zero interpreter fallback. At 4× Direct3D 11, the Heliport Codec capture matched all 4,182,528 pixels from the previous build.

#### Direct3D 11 staging rectangle copies

The Direct3D 11 backend now passes an explicit source box for partial staging copies. The previous path could request the entire source when the rectangle filled only the destination, as can happen when capturing a cropped frame. The whole-subresource path remains available for matched rectangles, including depth readback. The bounds checks use the dimensions of the selected mip. [Direct3D 11 copy requirements](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-copysubresourceregion)

A Windows diagnostic used the actual renderer to copy a patterned 4 × 4 region between 8 × 8 and 4 × 4 textures in both directions. The old runner returned incorrect pixels for both cropped copies. The corrected runner matched every expected pixel, including full depth and mip readbacks and offset copies involving a nonzero mip and array layer. The same six checks passed at feature levels 10.0, 10.1 and 11.0 on the local RTX 3060 Ti. The two lower feature levels were requested explicitly. Both Disc 2 pursuit replays completed at 99.12–100.46% sustained game speed with native dispatch and zero interpreter fallbacks. Physical older GPUs remain untested for this change.

The uninstrumented build and the packaged control both reached the Ocelot checkpoint and advanced at 59.94 renders per guest second over 5.31 matched guest seconds with all 12 logical processors available. Sustained speed varied across runs. The two-core comparison fell short of its matched-time target, and the all-processor pair reached 73.06% game speed with the patch and 96.08% in the control. Diagnostic replays counted 643 staging readbacks in Ocelot and 757 in the pursuit. The old and new rules produced identical copy arguments for all of them. These replays leave sustained Ocelot performance open.

#### Direct3D 11 texel uploads on older drivers

The renderer checks the active device's optional `MapNoOverwriteOnDynamicBufferSRV` capability. If the driver reports that it lacks the capability or the query fails, each texel upload starts at the beginning of a discarded buffer allocation. With the capability present, later uploads still append while space remains. Paletted uploads align the cursor to both element sizes so a prior odd-sized upload cannot shift the shader's palette lookup by one byte. [Direct3D 11 driver capabilities](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ns-d3d11-d3d11_feature_data_d3d11_options)

A Windows diagnostic ran the regular upload methods and read back the texel buffer on an RTX 3060 Ti. The device's reported capability exercised the append path at feature level 11.0. At feature level 10.0, an injected false capability and a separate rejected capability query both exercised the discard path. All three checks matched the bytes for an initial upload, an odd-offset paletted upload, and an upload that wraps the stream. The append test also verified that the earlier bytes survived the paletted upload. All three diagnostic runners and the plain source build then advanced the Ocelot checkpoint offscreen and shut down normally at the original clock setting with native dispatch and zero interpreter fallback steps. The checks simulate the capability limits on a current driver.

#### Framebuffer copy allocation recovery

If the graphics backend cannot allocate the cached framebuffer copy in VRAM, the runtime completes earlier copies and writes the current copy directly to guest RAM. If it cannot allocate a new readback buffer while earlier copies still own buffers, it completes those copies in order and reuses a buffer. The normal allocation and deferred copy paths remain in use when resources are available.

A native Vulkan Tower A replay handled 16 injected VRAM-copy allocation failures by writing the copies to RAM. A separate replay with deferred RAM copies enabled handled 16 injected staging allocation failures by reclaiming a buffer each time. Both completed their windows and exited normally with zero interpreter fallback steps. A Heliport replay also handled 16 VRAM allocation failures after checkpoint restore and opened the Codec. The captures were taken at different frame boundaries, so that replay verifies progress through the Codec rather than exact image parity. The tests simulated allocation failure on the local RTX 3060 Ti.

A Direct3D 11 Tower A replay handled 16 injected staging allocation failures with deferred RAM copies enabled. The diagnostic verified the strided guest RAM rows against a compact staging readback on 128 copies. The replay completed with native dispatch and zero interpreter fallback steps.

#### Display framebuffer allocation recovery

The texture cache now returns an empty result when it cannot allocate the display framebuffer texture. The presenter clears the missing image's rectangle and identity, and waits for the next usable framebuffer. The same handling applies when the framebuffer address is unavailable.

A Windows fault-injection runner replayed Disc 2 Tower A at 1× offscreen on Vulkan, Direct3D 11, and OpenGL. Each run injected 12 failures in the RAM-backed display texture allocation path and found a usable cached frame after every failure. The runs held 100.29–100.68% sustained game speed, recorded zero interpreter fallback steps, and shut down normally with native dispatch. The longest interval between emulated video fields across the three runs was 20.96 ms.

The Windows runner built from the production patch without fault instrumentation completed the Disc 1 Ocelot replay on Vulkan and the Disc 2 Tower A replay on Direct3D 11 and OpenGL. All three completed their nine-second offscreen windows at 98.08–100.86% sustained game speed, with no speed samples below 95%, and shut down normally with native dispatch and zero interpreter fallback steps.

#### Dev.208 backend and resolution comparison

The packaged Windows runner replayed Tower A for 18 seconds at 1× and 4× on Direct3D 11, OpenGL, and Vulkan. Two opposite-order pairs per backend used warm shader caches, Standard cache handling, standard FIFO writes, and separate CPU and video threads. Windows restricted the process to one logical processor on each of two physical i5-11400 cores. The RTX 3060 Ti rendered offscreen.

| Backend | 1× game speed | 4× game speed | 1× CPU ms per guest second | 4× CPU ms per guest second | Longest vertical blank interval at 1× / 4× |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct3D 11 | 100.50–100.58% | 100.68–100.76% | 1,341–1,377 | 1,371–1,373 | 28.30 / 27.51 ms |
| OpenGL | 99.47–100.58% | 100.58–100.67% | 1,324–1,337 | 1,304–1,359 | 34.29 / 23.90 ms |
| Vulkan | 99.38–100.31% | 99.47% | 1,249–1,326 | 1,304–1,341 | 31.38 / 76.64 ms |

All twelve runs completed their windows and shut down normally with native dispatch and zero interpreter fallback steps. One 4× Vulkan run recorded a speed sample below 95%, and the other eleven runs recorded none. Direct3D 11 and Vulkan matched the full aligned DSP overlap in both scale comparisons. Three OpenGL runs, including both 4× runs, matched throughout their aligned overlaps. The second 1× run differed from all three and matched at most 2.24 contiguous seconds. The audio variation also appeared between runs at the same resolution. These measurements cover the local offscreen replay, with visible presentation and physical older hardware outside the comparison.

A separate 4× OpenGL comparison used the same CPU limit and ran both cache settings in opposite orders. Opt-in cache batching reduced process CPU time per guest second by 14.8–16.1% over 17.851 shared guest seconds. Aligned DSP samples matched throughout the 21.677-second overlap in both pairs. No run sampled speed below 95%, and peak intervals between emulated video fields decreased from 26.16–27.75 ms to 19.67–25.42 ms. Sustained game speed was 98.92–99.20% with batching and 99.75–100.67% with Standard. The result covers one checkpoint with warm shaders.

#### Dev.217 Ocelot introduction comparison

The released dev.77 package and the staged dev.217 package each replayed the same Disc 1 checkpoint in Ocelot's introduction twice, in opposite order. Both used their own locally prepared native module, 1× offscreen Vulkan, separate CPU and video threads, and a shared starting shader cache. Windows limited both runners to one logical processor on each of two physical Core i5-11400 cores. The GPU was an RTX 3060 Ti. CPU time covers 19.54 seconds of guest progress common to all four replays.

| Run order | Dev.77 game speed | Dev.217 game speed | Dev.77 CPU ms per guest second | Dev.217 CPU ms per guest second |
| --- | ---: | ---: | ---: | ---: |
| Dev.77 first | 77.87% | 99.20% | 1,699 | 1,465 |
| Dev.217 first | 99.39% | 100.25% | 1,496 | 1,447 |

Both pairs used less CPU time with dev.217, by 13.8% and 3.3%. Dev.217 recorded 4–6 of 101 game-speed samples below 95%, compared with 6 and 33 for dev.77. The new package's longest intervals between emulated video fields were 31.65 and 42.72 ms. Dev.77 did not emit the offscreen interval logs. The slow dev.77 run occurred once, so its size does not establish a repeatable speed gain.

All four runs completed their 25-second measurement windows, shut down normally with native dispatch and zero interpreter fallback steps, and matched the full aligned DSP audio overlap in every comparison. Each opposite-order pair matched at least 22.89 contiguous seconds. The test compares complete packages on the local PC. It leaves the contribution of individual changes and performance on the reported older hardware open.

#### Dev.234 final-pursuit backend comparison

The staged Windows package replayed the Disc 2 checkpoint after the second gate with the original 486 MHz guest clock, 1× offscreen rendering, separate CPU and video threads, and warmed shader caches. Each backend ran Standard and Batched cache handling in both orders. The runner was limited to one logical processor on each of two physical Core i5-11400 cores, with an RTX 3060 Ti. CPU cost covers 18.20 seconds of guest progress common to all eight replays.

| Backend | CPU ms per guest second | Sustained game speed | 95th-percentile VBlank interval | Longest VBlank interval |
| --- | ---: | ---: | ---: | ---: |
| Vulkan | 1,137–1,211 | 91.15–94.14% | 26.47–29.72 ms | 97.01–207.73 ms |
| Direct3D 11 | 1,008–1,051 | 98.95–100.12% | 18.74–20.11 ms | 60.19–96.20 ms |

Batching increased Vulkan process CPU cost by 2.1–2.4% in the two pairs. In Direct3D 11 it lowered cost by 1.0% in the first pair and raised it by 3.8% in reverse over 19.85 shared guest seconds. The two most frequent sites in the Vulkan dispatch sample came from the adjacent cache invalidate and flush loops. The current batching path covers the invalidate loop. These samples measure dispatch frequency, and the CPU cost still needs attribution to each loop.

All eight runs recorded native dispatch with zero interpreter fallback steps and shut down normally. The two Vulkan batched runs matched their full aligned DSP overlap of 22.13 seconds. Standard repeats differed on both backends. One Direct3D 11 pair matched 23.53 aligned seconds and the other matched 16.88 contiguous seconds. The launcher now points players to Direct3D 11 when Vulkan runs slowly or has fullscreen problems. The measured speed advantage covers this offscreen checkpoint on the local PC.

#### Adjacent cache-flush loop batching

A private Windows build extended the existing opt-in cache batching to the adjacent data-cache flush loop. It recognized the exact three-instruction loop and reused the existing checks for guest timing, address translation and native or JIT code coverage. It used the shortcut only with data-cache emulation disabled.

Two opposite-order Direct3D 11 pairs replayed the final pursuit at 1× offscreen with separate CPU and video threads on two physical i5-11400 cores. The control used the current source build with the experimental invalidate batching enabled. Both trials confirmed successful batches in the flush loop.

| Run order | Control CPU ms per guest second | Trial CPU ms per guest second | Control longest VBlank | Trial longest VBlank |
| --- | ---: | ---: | ---: | ---: |
| Control first | 909.4 | 924.1 | 84.50 ms | 37.46 ms |
| Trial first | 966.8 | 943.0 | 43.27 ms | 37.44 ms |

The four runs shared 14.96 measured guest seconds and held 99.79–100.90% sustained game speed. VBlank p95 stayed within 17.25–17.35 ms. Every run shut down normally with native dispatch and zero interpreter fallback steps. The paired DSP streams matched for 3.87 and 1.66 contiguous seconds. The two controls also differed, matching for 1.70 contiguous seconds. The flush extension stays private because CPU cost moved in opposite directions and this replay could not establish audio equivalence.

#### Final-pursuit thread time under CPU contention

Four more dev.234 replays used Standard cache handling, the warmed shaders and the same two-core affinity. With no added workload, Vulkan held 99.37–100.20% game speed and Direct3D 11 held 99.54–100.12%. Across the same guest interval, Vulkan used 966–1,077 ms of process CPU per guest second and Direct3D 11 used 991–1,010 ms. The Vulkan submission thread used about 6 ms per guest second. The earlier slowdown varied between replays of the same backend and settings.

Two more order-reversed pairs added 16 scheduled 150 ms CPU bursts per pinned processor. The runner and both workload processes ran at below-normal Windows priority. The workload processes received 0.78–2.16 seconds of actual CPU time each. Vulkan held 64.71–90.23% game speed, and Direct3D 11 held 62.35–86.90%. The first backend in each pair ran faster than the second.

The slow Vulkan run recorded a 2.05-second VBlank interval. In the surrounding 3.43-second window, the guest advanced 0.22 seconds and the runner used 0.31 CPU seconds. The Windows System log recorded zero events from the checked display providers during that run, and the runner exited normally. The counters establish low CPU progress during the slowdown. Thread waits and host scheduling still need to be separated.

All eight runs used native dispatch and recorded zero interpreter fallback steps. The Vulkan repeats without added load matched 23.44 seconds of aligned DSP audio. Under the scheduled workload, the longest contiguous aligned matches were 3.90 seconds on Vulkan and 3.81 seconds on Direct3D 11.

#### Windows thread states during the pursuit

Four further 1× offscreen Vulkan runs used the same two physical cores. The game and workload processes ran at the same priority within each run. The below-normal and normal priorities ran in opposite orders. Each workload process delivered 1.41–1.50 CPU seconds in 16 bounded bursts. Below-normal replays held 98.37–98.96% guest speed with maximum VBlank intervals of 76.74–99.86 ms. Normal-priority replays held 97.37–99.13% with maxima of 113.56–145.43 ms.

During one 254 ms sample interval in the slower normal-priority run, the guest advanced 67 ms. Windows recorded the emulation thread ready in 21 of 31 snapshots, running in seven and waiting in three. The Vulkan submission thread was waiting in all 31 snapshots. A slow interval in a below-normal run showed the emulation thread running in 20 of 30 snapshots. The longest VBlank interval in this series was 145.43 ms. The earlier 2.05-second interval remains unattributed.

Two opposite-order pairs at normal process priority compared Default and Reduced video polling with the same bounded workload. Default polling held 95.98–98.30% guest speed, with maximum VBlank intervals of 105.34–146.96 ms. Reduced held 42.13–71.04%, with maxima of 259.90–306.50 ms. Over 5.82 matched guest seconds, CPU cost fell from 790 to 674 ms per guest second in one pair and rose from 814 to 1,177 in reverse order. The workload received 0.64–1.50 seconds of CPU per core across these runs. That variation limits attribution of the slowdown to the polling change alone.

In the slowest Reduced run, the guest advanced 1.15 seconds across a 5.93-second window. The emulation thread was ready in 212 of 419 snapshots, and the video thread was ready in 221. The Vulkan submission thread was waiting in 386 snapshots. The two Reduced runs matched 9.30 contiguous seconds of aligned DSP audio, and the two Default runs matched 3.81 seconds. All four replays exited normally with native dispatch and zero interpreter fallback. The launcher setting now explains when to return to Default polling after trying Reduced.

#### Exact no-work checks in the video loop

A diagnostic runner skipped calls to pull queued video requests, flush vertices and refresh the framebuffer peek cache only when each routine's existing checks would return without doing work. Both variants used the same executable, original game clock and standard wakeup policy. Two opposite-order pairs per scene shared warmed shaders and ran offscreen on an RTX 3060 Ti with one logical processor on each of two i5-11400 cores. Tower A ran at 4× on Direct3D 11 below normal priority. The Disc 2 pursuit ran at 1× on Vulkan with normal priority and no added CPU workload.

| Replay and order | Process CPU ms per guest second, control → trial | Sustained guest speed, control → trial | Maximum VBlank interval, control → trial |
| --- | ---: | ---: | ---: |
| Tower A, control first | 1,601 → 1,933 | 99.47% → 99.38% | 93.23 → 69.01 ms |
| Tower A, trial first | 1,939 → 1,658 | 48.68% → 97.16% | 615.57 → 98.29 ms |
| Pursuit, control first | 434 → 491 | 97.30% → 88.44% | 72.19 → 118.88 ms |
| Pursuit, trial first | 477 → 870 | 67.45% → 20.17% | 438.23 → 1,197.08 ms |

The CPU figures cover 8.81 matched guest seconds in Tower A and 2.10 in the pursuit. Tower A matched the entire aligned DSP overlap in both pairs, with at least 12.02 seconds of audio. The pursuit controls matched 16.50 aligned seconds. The trial-first pair matched 6.01 seconds, and the control-first pair matched 1.76 contiguous seconds. All eight replays exited normally with native dispatch and zero interpreter fallback steps. The slow controls show substantial run-to-run variability, and both Vulkan comparisons showed higher CPU cost and longer VBlank gaps with the trial. The optimization was dropped.

#### Separate cores for the CPU and video threads

Two opposite-order pairs replayed the Disc 2 pursuit at 1× offscreen Vulkan on the same installed dev.234 runner and warmed shader cache. The process could use one logical processor on each of two physical i5-11400 cores. The control let Windows schedule both threads on either processor. The trial assigned one to the emulation thread and the other to the video thread after the checkpoint loaded. Windows confirmed both affinity masks before measurement. The game and the competing workload used normal priority. Each core received 16 bursts totaling 1.44–1.50 CPU seconds per run.

| Run order | Process CPU ms per guest second, control → trial | Sustained guest speed, control → trial | VBlank 95th percentile, control → trial | Maximum VBlank interval, control → trial |
| --- | ---: | ---: | ---: | ---: |
| Control first | 1,147 → 1,128 | 95.89% → 90.00% | 30.48 → 37.52 ms | 116.69 → 114.63 ms |
| Trial first | 990 → 905 | 100.49% → 100.65% | 20.52 → 23.73 ms | 99.40 → 68.36 ms |

The CPU figures cover 19.87 matched guest seconds. In the slower trial, Windows sampled the emulation thread ready to run in 26.11% of snapshots during the workload, compared with 16.11% in its control. The reverse pair measured 14.04% and 15.05%. Each pair matched its full aligned DSP overlap, at least 23.59 seconds. Both placements reproduced the two audio sequences observed across run orders. All four exited normally at the original guest clock with native dispatch and zero interpreter fallback steps. Binding the threads to specific cores saved CPU time in both pairs. The higher 95th-percentile intervals and the slowdown in the first pair ruled it out for the release profile.

#### Offscreen OpenGL pacing on Windows

The source runner now gives WGL a hidden host window for its device context while selecting the offscreen rendering path. This removes window composition and buffer swaps from offscreen OpenGL measurements. Windows observed one hidden WGL window in every Tower A run and never sampled it visible or in the foreground.

The preliminary hidden-window build still used desktop presentation. One of its two 4× replays slowed to 67.30% game speed with a 228.83 ms VBlank interval. With desktop presentation removed, two opposite-order pairs held 98.93–100.60% at 1× and 94.54–98.94% at 4×. Maximum VBlank intervals were 30.88–36.12 ms at 1× and 25.20–57.57 ms at 4×. All four used the same shader-cache seed, one logical processor on each of two i5-11400 cores and the local RTX 3060 Ti. All exited normally with native dispatch and zero interpreter fallbacks. One pair matched 17.65 seconds of aligned DSP audio sample for sample. The slower 4× run matched 10.20 contiguous seconds against its paired 1× control. The initial 67% slowdown did not recur in the offscreen renderer. Driver behavior in a visible window and performance on the reported older GPUs remain open.

The same runner passed 12 offscreen OpenGL Dock pause, restore and resume cycles. Vulkan, Direct3D 11 and Null each completed a short Tower A replay, wrote timing logs and shut down normally with native dispatch and zero interpreter fallbacks.

Two 20-second 4× Tower A replays captured buffered timings for OpenGL texture readback, staging waits, shader compilation and framebuffer copies. Both ran on the same two-core limit with the same shader-cache seed. Sustained game speed was 91.32% and 94.98%. Staging flushes of at least 0.75 ms accounted for 1.03 and 0.78 seconds of the respective samples and were largely inside framebuffer copies. The longest single staging flush took 31.70 ms. The longest VBlank intervals were 92.67 and 64.14 ms. Those intervals overlapped only 3.42 and 1.25 ms of measured staging flushes. The trace recorded no shader compilation or explicit staging submission spans of at least 0.75 ms during either sample. Readback accounted for part of the timing cost, and most of the longest intervals occurred outside those calls.

Two opposite-order 4× pairs on the offscreen source runner compared the existing standard and reduced video-thread polling options. Reduced polling saved 5.3% and 1.2% process CPU time over the 15.87-second shared guest interval. Game speed stayed between 98.88% and 100.12% across all four runs. The reduced runs had longest VBlank intervals of 48.93 and 76.57 ms, compared with 36.65 and 52.20 ms with standard polling. The reverse pair matched 19.63 seconds of aligned DSP audio throughout its overlap. The first pair matched 10.20 contiguous seconds and differed elsewhere. The results support the CPU saving and leave standard polling as the default while the longer gaps and audio variation remain open.

A separate trace sampled Windows thread state during the same 4× replay about every 2.54 ms. The two longest VBlank intervals took 86.46 and 77.09 ms. The emulation thread was ready to run in 19 of 25 and 25 of 31 snapshots around those intervals. The first interval overlapped 1.15 ms of measured staging flushes and the second had none above the 0.75 ms threshold. The run held 99.30% game speed and shut down normally with native dispatch and zero interpreter fallbacks. As in the Vulkan Ocelot trace, the samples place some of the delay in host scheduling under the imposed CPU limit. [Windows CPU scheduling states](https://learn.microsoft.com/en-us/windows-hardware/test/wpt/cpu-analysis)

#### OpenGL and Direct3D 11 in the final pursuit

The installed Windows dev.265 runner restored the same Disc 2 checkpoint used in the earlier Vulkan and Direct3D comparisons. The warm runs used offscreen rendering, separate CPU and video threads, Standard cache handling, and one logical processor on each of two physical i5-11400 cores with an RTX 3060 Ti. The 1× backends ran in opposite orders with the warm 4× OpenGL replay between the pairs. All replays used the original guest clock, recorded native dispatch with zero interpreter fallback steps and shut down normally.

| Backend and scale | Sustained guest speed | CPU ms per guest second | VBlank 95th percentile | Longest VBlank interval |
| --- | ---: | ---: | ---: | ---: |
| OpenGL 1×, OpenGL first | 84.99% | 1,124 | 38.94 ms | 459.36 ms |
| Direct3D 11 1×, OpenGL first | 86.76% | 1,022 | 24.24 ms | 753.76 ms |
| OpenGL 4× | 100.95% | 1,011 | 19.20 ms | 44.76 ms |
| Direct3D 11 1×, Direct3D first | 88.39% | 1,117 | 32.72 ms | 261.83 ms |
| OpenGL 1×, Direct3D first | 99.30% | 1,028 | 19.48 ms | 89.17 ms |

CPU cost uses 15.22 matched guest seconds. A separate 4× OpenGL warm-up ran at 100.81% guest speed. During the slowest Direct3D replay, the guest advanced 0.20 seconds in a 2.53-second window and the process used 0.20 CPU seconds. OpenGL advanced 0.42 guest seconds and used 0.67 CPU seconds during a 1.77-second window in its slower run. The replays also contained a gap between new images of about 2.44 seconds even when VBlank kept advancing at original speed. The longer slowdowns involved the guest clock as well. The paired DSP comparisons matched 1.63–4.06 contiguous aligned seconds, with variation even between repeats using the same backend and scale.

Two more Direct3D 11 replays sampled the emulation and video thread states at about 8.3 ms intervals. The two-processor run held 100.50% guest speed with a 50.48 ms longest VBlank interval. The run with all 12 logical processors available held 100.76% with a 50.76 ms longest interval. The earlier sustained stall did not recur, so its thread states and cause remain unknown. The OpenGL replays establish that this checkpoint runs on the local GPU at both scales. Measurements on the reported older hardware are still needed to guide backend selection.

#### Dev.285 threading on Direct3D 11 and OpenGL

The installed Windows dev.285 runner compared Shared thread and Separate threads in opposite orders on two checkpoints. Each run used 1× offscreen rendering, a common warm shader cache for that checkpoint, and the original 486 MHz guest clock. Windows limited the runner to one logical processor on each of two physical Core i5-11400 cores. The GPU was an RTX 3060 Ti.

In the Disc 1 Ocelot introduction on Direct3D 11, Shared held 83.22–83.67% game speed and Separate held 91.43–97.82%. Shared used 1,212–1,216 ms of process CPU per guest second while Separate used 1,631–1,655 ms over 14.13 matched guest seconds. Maximum VBlank intervals were 118.00–131.60 ms on Shared and 83.13–93.85 ms on Separate. Each pair matched the full aligned DSP overlap, at least 17.9 seconds. All four completed with native dispatch, zero interpreter fallback steps and normal shutdown.

In the Disc 2 final pursuit on OpenGL, Shared held 99.76–100.04% game speed and Separate held 98.64–100.21%. Over 17.62 matched guest seconds, Shared used 776–777 ms of process CPU per guest second and Separate used 1,019–1,056 ms. All four recorded a 2.44–3.01 second gap between new images. The longest VBlank intervals were 90.47–105.93 ms on Shared and 62.63–101.81 ms on Separate. Both Shared runs and one Separate run matched at least 21.6 aligned seconds of DSP audio. The other Separate run matched each for 3.87 contiguous seconds. All four completed with native dispatch, zero interpreter fallback steps and normal shutdown.

A JIT-only control on the same OpenGL runner and checkpoint reproduced a 2.77-second gap between new renders with 100.67% game speed and a longest VBlank interval of 34.28 ms. A trace of emulated GX commands and video output then reproduced the hold in both modes. The video interface selected the same framebuffer for 144 consecutive fields with native execution and 165 fields with JIT. During the hold, GX completed 144 copies to a second framebuffer in the native replay. The JIT replay completed 164 copies to that second framebuffer and one to the selected address. Both presenters repeatedly received the same texture identity until the video interface switched to the second address. The trace places the hold at framebuffer selection while GX keeps copying frames. Whether the original console selects the same framebuffer during this interval remains open.

A follow-up traced both halves of the top and bottom display address registers. The guest updated the addresses on consecutive fields before the hold. From the start of the hold, the next address write came after 3.00 guest seconds in the native run and 2.78 in the JIT run. Those writes selected the second framebuffer about 1.87 ms before the first new image. Both runs kept advancing guest video fields and held 100.35–100.95% game speed. This confirms that presentation followed the guest's register writes in these replays.

An additional native replay completed 600 fields of controller input with firing and alternating aim. It held the old image for 145 fields, about 2.45 seconds, while copying each field to the second framebuffer. The game switched the display address 1.87 ms before the next image. The replay sustained 99.53% game speed with zero speed samples below 95%, zero interpreter fallback steps and a normal shutdown.

These two checkpoints favor keeping Separate as the default and testing Shared where it can sustain original game speed. Both comparisons used a CPU limit on a newer PC. Performance on the reported older CPUs and GPUs remains open.

#### Dev.300 packaged runtime at original timing

The installed dev.285 and dev.300 Windows runners matched the executables in their respective ZIPs. Both restored the same Disc 1 Ocelot checkpoint using the same prepared data and native module. The 1× offscreen comparisons used opposite run orders, separate CPU and video threads, and identical starting shader caches within each backend. The host used an i5-11400 and RTX 3060 Ti. The replays used the original 486 MHz guest clock.

With one logical processor on each of two physical cores, dev.300 on Vulkan used 1.8–3.2% less process CPU per guest second over 18.94 matched guest seconds. Its VBlank 95th percentile fell in both pairs, and the longest interval varied. Direct3D 11 process CPU cost changed by +0.8% and −1.9% over 18.59 matched guest seconds, while dev.300 ran slower in both pairs. All eight runs completed with native dispatch, zero interpreter fallback steps and normal shutdown. The full aligned guest DSP overlap matched in all within-backend comparisons, with at least 22.38 contiguous seconds.

| Two-core run order | Dev.285 speed | Dev.300 speed | Dev.285 CPU ms per guest second | Dev.300 CPU ms per guest second | Dev.285 VBlank p95 / max | Dev.300 VBlank p95 / max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Vulkan, dev.285 first | 95.89% | 99.52% | 1,507 | 1,459 | 25.01 / 46.61 ms | 22.06 / 30.63 ms |
| Vulkan, dev.300 first | 86.52% | 95.21% | 1,508 | 1,481 | 24.94 / 44.61 ms | 23.36 / 66.39 ms |
| Direct3D 11, dev.285 first | 99.59% | 86.28% | 1,579 | 1,591 | 21.33 / 47.00 ms | 25.61 / 65.76 ms |
| Direct3D 11, dev.300 first | 99.97% | 94.90% | 1,591 | 1,561 | 21.38 / 38.77 ms | 22.99 / 34.84 ms |

With all 12 logical processors available for Direct3D 11, dev.300 held 98.99–99.44% speed and dev.285 held 97.92–99.14%. Dev.300 used 1.3–2.0% less process CPU over 21.60 matched guest seconds. The VBlank 95th percentile was 21.41–22.13 ms across both builds. The longest intervals were 31.02–36.95 ms on dev.300 and 39.65–58.67 ms on dev.285. All four runs shut down normally with native dispatch and zero interpreter fallback steps. Their full aligned DSP overlaps matched, with at least 25.35 contiguous seconds.

Prior Ocelot instrumentation found identical staging copy arguments under both rectangle rules. The new replays reproduce the Direct3D 11 slowdown under the two-core restriction and leave its cause open. The CPU limit and local GPU provide a repeatable test case. Measurements on the reported older CPU and GPU combinations remain open. [Direct3D 11 copy tests](#direct3d-11-staging-rectangle-copies)

#### Dev.317 recovery package pacing

The installed dev.309 and dev.317 Windows executables matched their respective archives. Each comparison used the same prepared game data, checkpoint and starting shader cache, normal process priority and separate CPU and graphics threads. Windows limited both runners to one logical processor on each of two physical i5-11400 cores. All runs used the original 486 MHz guest clock and the local RTX 3060 Ti.

In two opposite-order 1× Direct3D 11 Ocelot pairs, process CPU time per guest second rose by 3.0% in the first pair and fell by 0.6% in the reverse order over 16.92 matched guest seconds. The dev.317 runs sustained 99.63–100.61% game speed. Their VBlank p95 was 17.98–18.22 ms, compared with 18.30–18.46 ms on dev.309. Both pairs matched at least 20.53 aligned seconds of DSP audio. The results preserve original game timing in this checkpoint and leave the CPU-cost difference unresolved.

Two opposite-order 4× OpenGL Tower A pairs compared 17.00 matched guest seconds. Process CPU time per guest second fell by 7.1% in the first pair and rose by 0.5% in the reverse order. Dev.317 sustained 100.22–100.41% game speed and its VBlank p95 was 16.97–17.20 ms. The longest interval fell from 59.63 to 17.76 ms in the first pair and rose from 22.67 to 23.21 ms in reverse. Both pairs matched at least 20.69 aligned seconds of DSP audio. None of the eight runs across both checkpoints sampled below 95% speed. All eight shut down normally with native dispatch and zero interpreter fallback steps. These short offscreen runs establish comparable package pacing at the original clock. Testing on the reported older hardware remains open.

#### Direct3D 11 graphics queue waits

The installed dev.300 runner replayed the same 1× Ocelot checkpoint and two-core limit at Normal and Below normal Windows process priority in opposite orders. The earlier package comparison used Below normal. At Normal, the replays held 96.26–98.31% game speed. At Below normal, they held 87.28–98.91%. The change in game speed from raising process priority depended on run order. The Windows sampler ran on other cores and recorded thread states about every 4.6 ms. In two-second windows below 90% speed, the emulation thread was waiting in 18.4–28.2% of snapshots, compared with 10.5–18.4% in windows at or above 95%. The fraction sampled ready was at most 6.4% in slow windows. The four replays matched their full aligned DSP overlaps of at least 22.89 seconds and shut down normally with native dispatch and zero interpreter fallback steps.

A separate diagnostic runner linked from the dev.300 build measured individual waits of at least 250 μs. It reproduced slow windows at both process priorities. At Below normal, waits for the graphics FIFO to finish rose from 66 to 245 ms per wall second between the fast and slow windows. At Normal, they rose from 0.14 to 234 ms per wall second. Direct3D 11 staging maps stayed within 69–82 ms per wall second across the fast and slow windows. Time in the emulation throttle fell in both slow samples. This places the delay at the FIFO completion wait and leaves the source of the video-thread delay open. Both diagnostic replays used the original guest clock, matched 24.45 aligned seconds of DSP audio, and completed normally with zero interpreter fallback steps.

The installed runner then compared Default and Reduced video polling at Normal priority in opposite orders. In the first pair, game speed fell from 99.44% to 87.80% with Reduced. In reverse order, Reduced reached 82.73% and Default reached 44.67%. During the latter replay, Windows sampled the emulation and video threads ready to run in 26.3% and 29.4% of snapshots. The same default setting in the faster run had 5.1% and 2.4% ready snapshots in its fast windows. This additional scheduling delay limits the polling comparison. The four runs still matched their full aligned DSP overlaps of at least 11.63 seconds and shut down normally with native dispatch and zero interpreter fallback steps.

A private raster-register trial moved the guard for unchanged writes ahead of graphics state lookup. A compiled comparison matched 301,056 writes across all register addresses, including repeated writes with an active mask and registers that trigger an operation on every write. In two opposite-order 1× Direct3D 11 Ocelot pairs, the trial held 80.70–81.40% game speed while the dev.300 control held 97.26–98.99% on the same two-core limit. Video-thread cycles per guest second fell 6.2% in one pair and rose 4.2% in the other. All four completed natively and matched at least 20.71 aligned DSP seconds. The trial stays private.

#### Inlining the empty video request check

The video thread checks for asynchronous requests between graphics commands. The compiler can now inline the empty check and call the request handler only when work is queued. It still flushes pending draws before handling requests. A compiled Windows microbenchmark measured 79.6–80.7% fewer cycles per empty check in two run orders. The same test passed 257 ordered callbacks, including a blocking request, with each implementation.

Two opposite-order 1× offscreen Direct3D 11 Ocelot pairs compared the source-built runner with dev.300 using the original clock and one logical processor on each of two physical i5-11400 cores. Across 16.50 matched guest seconds, measured video-thread cycles fell by 4.6% and 0.4%. Total process CPU cost fell 4.1% in one pair and rose 0.4% in the other. The candidate held 99.14–99.45% game speed, and the controls varied from 76.34% to 96.81%. Both pairs matched their full aligned DSP overlaps and shut down normally with native dispatch and zero interpreter fallback steps.

Separate-thread Vulkan runs at 4× completed two Heliport checkpoint restores, Codec opens, screenshot requests, pauses and resumes per build. Each resume advanced at least eight presentation callbacks. Both builds showed the green Codec backdrop and shut down normally. Their captures were taken on different frames.

An audit of the earlier 245 ms Heliport hitch found about 226 ms between the start of an ordinary guest draw and the video thread reaching its display copy. Extra renders were suspended around that gap. The empty-check change reduces recurring queue work. The cause of that long wait remains open. [Earlier Heliport pacing comparison](#spacing-extra-renders-after-missed-slots)

#### Direct3D 11 geometry upload recovery

The Direct3D 11 renderer now checks stream allocation and map results. A failed map clears the pending geometry bindings and leaves the stream cursor and selected buffer as they were. Indexed draws require an index buffer. Non-indexed draws with a vertex input layout require a vertex buffer. Fullscreen draws that generate their vertices in the shader can still run.

A private Windows diagnostic rejected the second stream allocation and the runner exited with code 1 during graphics startup. Separate runs rejected one append map and one discard map. Each preserved the stream cursor and buffer selection, skipped the affected indexed submission and restored the bindings on the next successful upload. The production build and both map-failure trials completed the ten-second 1× offscreen Ocelot replay at the original 486 MHz guest clock. All three reached 100% median game speed, recorded zero interpreter fallback steps and exited normally. The failures were injected on an RTX 3060 Ti.

#### Direct3D 11 game constant upload recovery

The GX draw path now checks whether shader constants reached the GPU before it submits geometry. A failed vertex, geometry or pixel constant map leaves the affected constants marked for retry. A rejected custom constant buffer allocation preserves the existing buffer and capacity. The next draw can retry the required upload.

Two private Windows fault tests each skipped a draw during the Ocelot replay. One injected a constant buffer map failure and observed a retry on the same buffer. The other rejected a custom buffer allocation, verified that the previous allocation remained available and let the next draw allocate and upload the new constants. The production build also completed the eight-second 1× offscreen Ocelot replay on Direct3D 11, Vulkan and OpenGL. All five runs reached 100% median game speed with native dispatch, zero interpreter fallback steps and normal shutdown.

#### Direct3D 11 utility constant upload recovery

Utility passes now receive the upload result before submitting a draw or consuming its output. A rejected VRAM framebuffer copy can use the RAM copy path. A rejected RAM copy leaves a successful VRAM copy usable. If neither copy succeeds, the failed operation leaves the previous cache entries and RAM contents available. GPU texture decoding can use the existing CPU fallback. Direct3D 11 also allocates a larger utility constant buffer for parameters that exceed the shared game vertex buffer.

Private Windows diagnostics injected one map failure per test in the VRAM copy, RAM copy and GPU texture decode paths. They observed a synchronous RAM fallback, preservation of a valid VRAM copy and a CPU decode, respectively. A fourth test redirected an oversized upload to a buffer with verified capacity. All four diagnostics and the production build on Direct3D 11, Vulkan and OpenGL completed the nine-second 1× Ocelot replay with native dispatch, zero interpreter fallback steps and normal shutdown. The new and previous production builds each opened the Heliport Codec on Direct3D 11 at 4× with the green backdrop at 2,334 × 1,792. Those captures came from different animation frames.

#### Tank Hangar display pacing under host load

At 4× internal resolution, the updated private runner replayed the balcony in a 680 × 548 window on the 165 Hz display. The host was also running another game. Original cadence delivered 58.31 first-pixel-out events per second at 97.43% guest speed. The 75 Hz target delivered 59.93 at 96.46%, and the 90 Hz target delivered 59.15 at 96.28%. The adaptive run without a target delivered 56.59 at 91.59%. All runs completed the replay, matched 555 player samples and at least 9.68 aligned seconds of DSP audio. Windows loopback reported no packet discontinuity or gap above 2 ms. The 75 Hz run's longest display interval was 56.67 ms. The 90 Hz and unrestricted runs exceeded 103 ms.

In a second sequence alternating the runner versions, the earlier build delivered 60.92–66.51 events/s at 97.39–97.83% guest speed. The room-load build delivered 57.24–57.98 at 93.50–93.80%. The background workload was uncontrolled. These results show a slowdown on the newer build in that sequence. They leave the cause and its effect under normal host load open.

An offscreen repeat reversed the runner order at the same internal resolution. The room-load build reached 65.01–73.23 new frames/s at 97.24–98.31% guest speed. The earlier build reached 61.11–68.44 at 93.56–98.03%. Process CPU cost was 919–930 and 928–955 ms per guest second, respectively. The windowed comparison still needs a repeat under controlled load.

A private follow-up checked whether dropping an extra draw when the guest fell more than 2.5 ms behind its throttle target would protect gameplay speed. Four offscreen replays alternated the guard on the same executable. The guard skipped 7–18 draws and reached 57.89–58.87 frames/s at 93.69–95.49% guest speed. The controls reached 61.50–64.38 at 98.00–99.74% guest speed. All four matched 555 player samples and at least 8.12 seconds of DSP audio. The guard stays available for private diagnostics. A useful pacing change still needs evidence tying the long intervals to a specific source of contention.

#### Tank Hangar Vulkan wait trace

On the secondary 75 Hz monitor, three 4× windowed replays traced Vulkan waits while another game was active on the primary display. Original cadence rendered 59.25 frames/s at 98.85% guest speed. The 75 Hz target rendered 59.06 at 96.83%, and the uncapped run rendered 59.29 at 93.97%. Driver first-pixel timestamps covered 52–69% of successful submissions, which is insufficient to infer display intervals.

Each windowed replay spent 0.68–0.73 seconds in the compatible framebuffer-to-RAM flush, including 0.59–0.65 seconds in GPU fences nested inside the flush. Those waits occurred about once per ordinary frame, with a p95 below 2 ms. Image acquisition accounted for under 1 ms per run. The uncapped run had one 30.18 ms queue-present call. Its longest ordinary callback interval was 58.69 ms, and the 75 Hz run's was 67.78 ms. These gaps span more time than the measured individual waits. The trace supports reducing recurring readback overhead and measuring the residual pacing separately.

#### Overlapping Vulkan presentation with XFB readback

The private Vulkan trial queues the ordinary immediate-XFB present before flushing the framebuffer copy to guest memory. The flush still completes before the decoder proceeds to the next guest graphics command. The original ordering serialized these operations. In two order-reversed pairs on the secondary 75 Hz display at 4× internal scale, the trial's readback waits overlapped 503 of 638 and 513 of 638 queue-present entries. The original ordering had zero overlaps. Flush time fell from 677–691 ms to 587–608 ms per measurement window.

The runs targeted 75 Hz while another game was active on the main display. The updated ordering rendered 68.15–68.79 frames/s at 97.15–98.67% guest speed. The original ordering rendered 61.19–65.88 at 96.84–98.01%. All four runs matched 555 player samples and at least 9.28 seconds of aligned DSP audio. The longest queue interval still reached 81.23 ms with the change. Driver timestamp coverage was 17–24%, so the rates measure renderer throughput.

Both orderings replayed Start+A on the same guest video field at a Heliport checkpoint. The two captured Codec screens matched pixel for pixel and showed the dark green backdrop. Both boots recorded native dispatch and shut down normally.

#### Guarded readback overlap on the current Vulkan runtime

A Windows follow-up limited the reordered path to Immediate XFB when exactly one copy was pending and the cached display texture covered the requested frame. Completed RAM copies still preceded the next graphics command. Both choices used the same dev.208-based runner, warm shaders, 4× rendering, original game speed, separate CPU and video threads, and one logical processor on each of two i5-11400 cores. Every tested Immediate XFB copy in the selected scenes met the new condition.

In the two opposite-order offscreen Tower A pairs, the mean readback flush fell from 1.030 to 1.000 ms and from 1.047 to 0.972 ms. Process CPU use fell 3.0–3.1% over 13.96 shared guest seconds. One trial drew 53.25 new images per second, compared with 57.09 in its control. Both ran near original game speed. The other pair drew 58.80 and 58.52 images per second respectively. One trial matched both controls' aligned DSP audio for at least 17.78 seconds. The other matched either control for 2.33 contiguous seconds.

Two opposite-order Tank Hangar pairs ran in a window on the secondary display. The mean flush dropped from 0.941 to 0.774 ms and from 0.954 to 0.824 ms. Process CPU use rose 1.9% in one pair and fell 3.1% in reverse. One trial delivered 54.26 new images per guest second, with 59.94 in the other three runs. Both pairs matched the full aligned DSP overlap of at least 17.36 seconds. The reordered path stays private while draw cadence and Tower A audio parity remain unresolved.

#### Fullscreen and window recovery with XFB readback overlap

The original and reordered Vulkan paths ran the Tank Hangar checkpoint at 4× on the 165 Hz primary display. Both entered 2560 × 1440 borderless fullscreen with F11, minimized and restored at the same size, returned to the saved window with Alt+Enter, resized to a 910 × 642 client area, and entered fullscreen again. Each mode delivered at least 37 additional present callbacks after every display change. The runs recorded 326 and 327 Vulkan submissions and 31 and 24 extra scene renders, respectively, and recorded native dispatch at normal shutdown. The secondary display passed the same sequence at 1600 × 900 fullscreen.

Four separate 4× Tank Hangar replays used a 680 × 548 window on the 165 Hz primary display with a 90 FPS target. The reordered path spent 669–699 ms waiting for XFB readbacks compared with 761–766 ms in the original path. Windows first-pixel-out measurements reached 62.82–68.85 frames/s with the reordered path and 65.58–70.31 with the original. The 95th-percentile display interval was about 24.25 ms in both cases. All four runs matched all 555 player samples and at least 10.70 seconds of aligned DSP audio, and Windows loopback recorded no gap above 2 ms. Another game remained active during testing, and the reduced readback wait did not produce a repeatable scanout gain on this display.

A 4× Vulkan camera replay on the primary display loaded a Cargo Dock checkpoint with the Camera equipped, took a photo, and saved it to a copied memory card. The captured image and save screens matched pixel for pixel, and the two 24,640-byte photo files matched byte for byte. Vulkan queued a present during 658 of 669 guest-memory readback waits with the reordered path and during none of the 669 waits with the original path. Both runs recorded native dispatch and shut down normally.

#### Tank Hangar scheduling and render headroom

Repeats at 4× on the 165 Hz primary monitor compared the earlier below-normal benchmark process priority with the normal priority used by the launcher. Changing priority alone produced no repeatable improvement. The normal-priority runs rendered 69.18–70.18 frames/s at 97.87–99.69% guest speed, and the below-normal runs rendered 69.38–71.32 at 98.62–99.75%. All four matched 555 player samples and 10.57 seconds of DSP audio. The rate of nonzero Vulkan display timestamps ranged from 47% to 50% of submissions, so this series measures rendering and guest speed.

Four further normal-priority replays alternated adaptive and fixed extra draws on the same executable, with compatible framebuffer readback and a 90 FPS target. Another game stayed active throughout both series.

| Extra draw admission | Rendered frames/s | Guest speed | Samples below 95% guest speed per run |
| --- | ---: | ---: | ---: |
| Adaptive | 67.15–72.27 | 97.64–98.03% | 7–8 of 48 |
| Every second field | 76.98–80.57 | 88.69–92.54% | 15–36 of 48 |

All four matched the same 555 player samples and at least 8.67 seconds of aligned DSP audio. Windows loopback reported no discontinuity or timestamp gap above 2 ms. Display timestamp coverage varied from 47% to 96%. In the better-covered fixed-cadence run, Vulkan reported 45 display gaps above 30 ms. In 44 of them the two corresponding submissions were already more than 24 ms apart. Some presentation IDs inside those gaps were missing from driver feedback. The fixed cadence increased rendering work at the expense of guest speed and stays out of the release profile.

#### Dock with explicit GPU synchronization

A Vulkan hybrid Dock pair then used `SyncGPU=True` with the 546-field route. Both decoded 713 ordinary copies over 11.90 matched guest seconds. The adaptive trial decoded 80 extras and reached 66.83 new offscreen framebuffers/s versus 60.35 in the control. Both sustained about 100.5% guest speed and exited normally. The adaptive run recorded one of 49 speed samples below 95%. Its process CPU cost was 1,548 ms per guest second compared with 1,518 for its control. The earlier deterministic-FIFO adaptive pair used 926–927 ms per guest second and reached 78.44–79.36 offscreen frames/s. The synchronization mode trades throughput for compatibility in these samples.

#### Direct3D 11 Dock gameplay

On separate threads with deterministic FIFO and Immediate XFB, a headless hybrid AOT pair completed the same 546-field input sequence at 99.0% sustained guest speed without sampling any speed below 95%. The adaptive candidate reached 76.20 new framebuffers/s versus 59.35 in the control. Each entered the ordinary render callback 714 times in the common 11.91 guest seconds. The candidate decoded 204 added copies, including 12 with changed poses. Both exited normally.

A windowed Direct3D 11 hybrid pair on the 165 Hz display started the same input sequence on the same guest video field. DXGI frame statistics reported 1,126 distinct observed display IDs out of 1,170 submissions with adaptive draws and 887 out of 888 at original cadence. That measured 76.07 versus 59.91 observed display IDs per second. The 95th-percentile interval between observed display refreshes rose from 18.18 to 24.24 ms. The statistics were queried once per submission, so they can miss frames displayed between queries. A separate desktop-crop capture was obscured for most of the measurement window. [DXGI frame statistics](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_frame_statistics)

Both windowed replays completed the route and exited normally. The trial sustained 99.75% guest speed and recorded four of 60 samples below 95%. The control sustained 99.72% with zero slow samples. Both entered the ordinary render callback 885 times in the matched window. The trial decoded 884 ordinary and 282 added copies and the control decoded 885 ordinary copies. Neither Windows audio stream reported a discontinuity or gap above 2 ms. Of 14.91 aligned DSP seconds, the streams differed for 4,778 sample frames within one second of the recording. The rest matched exactly.

In reverse order, the candidate reached 74.90 observed display IDs per second from 1,108 of 1,139 submissions. The control reached 59.88 from 886 of 887 submissions. Both completed the route, recorded zero speed samples below 95%, and sustained 99.70–99.79% guest speed. The two streams matched sample for sample over 14.69 aligned seconds of DSP audio. Desktop capture was active only in the first pair, so the cause of its brief DSP difference remains unresolved.

#### Adaptive Dock rendering with two logical processors

The private runner combined the adaptive Dock renderer with the dev.84 CPU cache batching and 80 μs reduced video polling options. Windows restricted the process to one logical processor on each of two distinct physical cores of the i5-11400. The tests used 1× offscreen Direct3D 11 on the RTX 3060 Ti, separate CPU and video threads, deterministic FIFO and Immediate XFB. Deterministic FIFO bypasses the reduced FIFO writes path, so that optimization was outside this comparison.

The original-cadence control drew 59.69 new framebuffers/s. In opposite-order pairs, the adaptive renderer drew 76.82 and 80.15 with the standard options, and 80.09 and 80.07 with batching and reduced polling enabled. All five runs started the 546-field input sequence on the same guest video field, completed it, and exited normally after executing native code with zero interpreter fallbacks. Sustained guest speed was 99.59–101.05%, with zero of 56 samples below 95% in each run.

Across the scheduled route the original-cadence control decoded 546 ordinary copies. All four adaptive replays decoded 545 ordinary copies. The standard adaptive runs added 107 and 164 copies with changed indexed matrices, and the runs with both CPU options added 161 and 164. The aligned DSP audio matched sample for sample across both adaptive pairs for at least 16.65 seconds. It also matched the stock control against one optimized run over 16.75 seconds. The captured DTK audio was silent in each comparison.

The 95th-percentile time between offscreen framebuffer consumption events rose from 17.16 ms at original cadence to 24.56–24.95 ms with adaptive draws. Process CPU cost was 912–920 ms per guest second with the standard adaptive profile and 922–939 ms with both options. The options did not produce a repeatable throughput gain. The small reductions in the 95th percentile came with a longer maximum gap in both orders. These measurements are limited to the replay and the imposed CPU budget. Display delivery and behavior on the reported older systems remain open.

Two further 1× pairs enabled a single option per run. Reduced polling alone drew 79.22–80.93 new framebuffers/s and used 897–913 ms of CPU per guest second. Cache batching alone drew 80.70–81.09 and used 916–974 ms per guest second. Reduced polling produced fewer added copies in the matched route in both pairs, so the CPU figures include the change in rendering work. All four replays completed the route with no speed samples below 95%, and the pairs matched at least 16.75 seconds of aligned DSP audio.

At 4×, two opposite-order pairs compared original cadence with the adaptive renderer and both CPU options. Original cadence drew 59.77–59.84 new framebuffers/s, and the adaptive runs drew 77.43–80.96. All four held 99.66–99.85% sustained guest speed, completed the route with no samples below 95%, and exited normally. The pairs matched at least 16.68 seconds of DSP audio. The adaptive runs raised the 95th-percentile offscreen consumption interval from 17.28–17.33 ms to 24.67–25.01 ms. The adaptive comparison kept the extra draws and both CPU options together, so it measures the combined profile at 4×. The pacing gap makes the cadence of extra draws a priority before trying higher targets.

A separate 4× pair sampled guest player state during each field of the same route. Both runs matched player identity, position, simulation coordinates and health for all 546 fields. Comparing by field ordinal accounted for up to 190 cycles of sample skew. An actor word previously observed changing in the added render callback differed on 142 of the 546 fields. The pair matched 16.75 aligned seconds of DSP audio and completed the route. The actor difference leaves full guest-state parity open for this renderer.

#### Isolating the added Dock callback

Six more 4× offscreen Direct3D 11 runs used the same two-processor limit and enabled the CPU options in every profile. Original-cadence controls at the start and end matched every sampled value across all 546 input fields. All runs finished the route at 99.43–99.85% sustained guest speed, recorded no speed samples below 95%, and matched at least 16.78 aligned seconds of DSP audio against the first control.

| Trial | Offscreen framebuffers/s | 95th-percentile consumption interval | Fields with a changed actor word |
| --- | ---: | ---: | ---: |
| Original cadence | 59.70–59.77 | 17.39–17.44 ms | 0 |
| Adaptive extra callback before original draw | 80.79 | 24.72 ms | 153 |
| Adaptive extra callback with actor word restoration | 78.70 | 24.86 ms | 125 |
| Original draw first with actor word restoration | 79.61 | 25.80 ms | 139 |
| Added copies with the extra guest draw bypassed | 94.53 | 17.00 ms | 0 |

All 417 actor-word differences came one field after an added draw with changed indexed matrices. Identity, positions, simulation coordinates and health matched across all modes. At the callback boundary, the trace saw the word change from zero to one in the two extra-first variants and confirmed restoration in the guarded run. The reordered variant had no sampled inner-callback change and still produced differences at the following field boundaries.

Bypassing the extra guest draw kept all 546 ordinary copies and submitted 252 extra copies without changed indexed matrices. That diagnostic matched all 546 player samples and 16.81 aligned seconds of DSP audio. Its framebuffer rate measures copies of existing work. The result isolates the effect of executing the extra guest draw in this replay and supports generating new geometry on the host graphics path while keeping guest draw callbacks on their original schedule.

A follow-up moved the input sequence to the existing callback trace window. In the first traced extra-draw field, the original-first variant finished the game's ordinary draw 11.28 ms into the field. The extra draw extended the enclosing callback to 2.27 ms into the next field. The next field reached the game's draw decision and skipped its ordinary draw. The extra-first variant also returned 2.27 ms into the next field and skipped that draw. The copy-only control returned at 11.28 ms in the original field and ran the following ordinary draw. It again matched all 546 player samples against original cadence. This distinguishes the scheduling side effect from the word write inside the added callback.

#### Remaining validation

Prototype rendering directly from camera and animation evaluated at the presentation cadence, where the game's data supports it. Start with a known gameplay replay and an in-engine dialogue scene. Keep the original physics and script update schedule and audio clock, and verify motion, camera cuts, and dialogue timing with repeatable input. A higher simulation rate would require validating each frame-dependent update and callback. Keep the original guest speed limit during these experiments.

Check owner reuse at scene transitions and account for any extra render delay in pacing and input tests. Luigi's Mansion Recompiled tags GX draws by object lifetime and keeps replay copies separate from original graphics state. [GX replay design and tests](https://github.com/rob646464/luigis-mansion-recompiled/blob/main/docs/INTERPOLATION.md)

Measure gameplay timing, guest video cadence, and host presentation independently. Chamber of Secrets exposes separate render and presentation rates on ModernGekko while keeping the physics update at its original rate. Validate intermediate camera and pose changes independently of those counters. [Chamber of Secrets frame-rate controls](https://github.com/ant0-blase/HPCOS-GC-RECOMP#in-game-pc-settings-menu)

The opening sequence showed about 30 rendered frames per second and 60 video updates per second in an earlier capture. Static references and a relocated function pointer identified the USA movie task on both discs. The opening playback trace recorded 322 calls with a median interval of 33.367 ms. Neither the dialogue nor the gameplay replay called this task. That interval measures the task cadence. Decoder output timestamps and dialogue sync still need verification before evaluating optional video smoothing. [PAL movie task symbols](https://github.com/alphanu1/msg-twinsnakes-recomp/blob/d1fbfec2281042d2eaef43dbb20afedb0ae1d364/config/symbols/mgso_pal.rel.symbols.txt)

Measure input, simulation, render submission and presentation timing once the render path is independent. Those markers support a Reflex comparison. Evaluate DLSS Super Resolution and DLAA after confirming that the renderer can expose scene color before the HUD, depth, motion vectors, camera jitter, and history resets for the newly rendered frames. [NVIDIA Reflex programming guide](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideReflex.md) [NVIDIA DLSS programming guide](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md)
