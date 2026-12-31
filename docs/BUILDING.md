# Building from source

The source workflow currently targets Windows x64. Use a Python 3.11+ installation, Git, CMake 3.20+, Ninja and Visual Studio 2022 C++ Build Tools. Run native builds from an x64 developer shell. The runtime requires C++23; generated game modules use C11.

```powershell
python scripts/bootstrap.py
python scripts/build_runtime.py
cmake -S . -B .local/build/launcher -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build .local/build/launcher
python -m unittest discover -s tests -v
python app/twin_snakes.py --inspect --disc1 'D:\Games\Twin Snakes Disc 1.rvz' --disc2 'D:\Games\Twin Snakes Disc 2.rvz'
python app/twin_snakes.py --prepare --disc1 'D:\Games\Twin Snakes Disc 1.rvz' --disc2 'D:\Games\Twin Snakes Disc 2.rvz'
python app/twin_snakes.py
```

Windows CI runs the native regression tests for camera history, timing, room transitions, preview shutdown and SSE2 vertex-index bounds. Reproduce the suite from the same Windows developer shell with a Debug build so the runtime assertions are active. The tests use synthetic data.

```powershell
cmake -S . -B .local/build/native-tests -G Ninja -DCMAKE_BUILD_TYPE=Debug
cmake --build .local/build/native-tests --target native_tests
ctest --test-dir .local/build/native-tests --output-on-failure
```

Linux CI runs the Python suite and the portable subset of the
C++ tests. The same three native-test commands above work on
Linux with CMake, Ninja and a C++20 compiler. Ubuntu 24.04 with
GCC 13.3 passed all seven portable C++ tests and the Python
suite with 14 platform skips. These checks exercise shared
timing, room transition and replay logic. Play on Linux, Proton,
Steam Deck and Android remains to be qualified. [Platform roadmap](ROADMAP.md#7-other-platforms-and-extras)

The builder writes private disc-derived files under the chosen data directory. For a development checkout, use `--data .local/player`. Use `--runtime PATH` to select a staged open-source runtime; the default development location is `.local/runtime`.

On Windows, Easy Setup uses a short temporary workspace when the native build path is too deep for the bundled tools. If RecompLauncher's temporary folder is also too deep, setup compiles in the user's Windows temp folder and copies the verified module into the selected game's data directory.

The packaged disc converter and extractor opt into Windows long-path support for libraries whose cache paths exceed the legacy limit. Those paths require Windows long paths to be enabled. [Windows path requirements](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation)

Setup can reuse extracted disc directories across runner updates when the normalized disc hashes and extractor hash match. It checks each cached boot executable and gameplay module before reuse. When the SDK, recompiler, and other build inputs match, a runner update can also reuse the existing native module. Setup verifies its SHA-256 against the link completion record. Changes to the SDK or other build inputs still trigger compilation. Running setup again re-extracts a missing or damaged disc cache from the verified image. An older install with an empty completion record rebuilds once when setup is run again. Save files and settings live under the separate `user` directory.

Windows Release builds link DolRecomp with `/Brepro` so relinking identical inputs keeps the extractor fingerprint consistent. The first update from an older extractor may create fresh extractions as setup records the new fingerprint. [Microsoft BuildXL linker configuration](https://github.com/microsoft/BuildXL/blob/main/Public/Sdk/Experimental/Msvc/Native/Tools/Link/Link.dsc)

The development builder uses 1,024-instruction chunks for the shared boot module. Setup records code-generation options in the build identity. It can build a new module from previously verified extractions when those options change. The experimental full REL build uses 4,096-instruction chunks.

Play checks the setup record, both prepared boot executables and the native module. When a check fails, the launcher keeps the previous setup record as `prepared.needs-repair.json`. In RecompLauncher, close the error and press Play again to reopen Easy Setup. Standalone players can reopen `TwinSnakes.exe` to select the disc images again. Setup can regenerate a damaged completion record using the verified files already in the cache.

Run `TwinSnakes.exe --experimental-vector-routing` to try routing the two configured vector address ranges through the PowerPC JIT on the verified USA boot profile. The updated runtime precomputes aligned fallback ranges for fixed-address modules. [Replay measurements](PERFORMANCE.md#precomputed-fallback-dispatch) Run `--experimental-cache-loops` to test the separate cache-maintenance ranges. The diagnostic `STATICRECOMP_FALLBACK_RANGES` environment variable takes precedence, followed by a nonempty `StaticRecompFallbackRanges` runtime setting.

Both experiments default to off. With a fixed boot module and a JIT available, the runtime now sends launcher-selected ranges to the JIT even when the dispatcher enters them directly. Manual overrides keep the original interpreter behavior at that boundary. The benchmark clears inherited range settings to keep its default runs reproducible.

To compare `--experimental-cache-loops`, run the following from the source tree on Windows with a development runner that reports JIT entries. Keep output outside the repository. Repeat with the other disc and a matching checkpoint.

```powershell
python scripts/benchmark_boot.py --runner "$runner" --data "$prepared" --disc 2 --load-state "$checkpoint" --windowed Vulkan --dual-core --compare-cache-loops --process-cpu --seconds 12 --min-guest-speed 0.97 --max-guest-speed 1.03
```

To isolate the loop at 0x80025C04, replace `--compare-cache-loops` with `--compare-jit-25c04`. This option is for benchmarking only.

The test hashes the extracted executable, matches the prepared disc profile and rejects REL builds and replacement modules. It runs standard, selected routing, selected routing and standard, clearing inherited range overrides each time. Each summary records the requested ranges. The comparison requires native dispatch, JIT entries and zero ordinary interpreter steps. Those counters alone cannot show whether a particular loop ran. Compare instruction fallback counts and CPU time over matching gameplay intervals. The separate `--compare-cache-batching` test keeps the native loop and groups cache operations.

In the benchmark summary, `jit_fallback_entries` counts calls into the JIT across the session. A single call can run multiple linked blocks. Read `interpreter_fallback_steps` separately. A nonzero `failed_chunks_at_shutdown` reports verification state and does not measure how often that code ran. Older runtimes omit counters they do not provide.

RecompLauncher exposes **Graphics FIFO status writes** under advanced Video settings. The experimental choice skips redundant GPU-side FIFO status writes when CPU and video run on separate threads with ordinary GPU scheduling. Synchronized and deterministic GPU modes use standard writes. Standalone testing can set `TwinSnakesReducedFifoWrites = True` in the `[Core]` section of `user/Config/Dolphin.ini`. Start a new game process after changing it. [CPU measurements](PERFORMANCE.md#fifo-watermark-writes-with-the-current-threading-default)

To build the experimental native gameplay module, add `--experimental-rel` to `--prepare` after rebuilding the source runtime. Give the experiment its own `--data` directory. The builder links the verified REL from the selected discs and selects the new build after both discs are prepared. The regular launcher install uses the boot-only module while gameplay and timing tests are pending.

`scripts/bootstrap.py` fetches the pinned upstream source trees. `scripts/build_runtime.py` compiles the recompiler, runner and disc conversion tool, then stages the runtime and the source needed to compile game modules. No retail game files are needed to build the tools.

For a fresh native build, you can pass the same short, local `--source PATH` to both scripts. This keeps deeply nested upstream files out of the synced workspace. The source checkout includes the nested Git submodules at their pinned revisions.

The MSVC builds of DolRecomp and ModernGekko use a per-process UTF-8 manifest so Windows can pass paths with non-ASCII characters through setup and play. That manifest setting requires Windows 10 version 1903 or later. [Microsoft's UTF-8 code page documentation](https://learn.microsoft.com/en-us/windows/apps/design/globalizing/use-utf8-code-page#set-a-process-code-page-to-utf-8)

### Windows Vulkan FSR probe

Build the regular runtime first. Use its configured Ninja build directory for the probe. The probe builder applies the renderer patch to copies of the pinned RecompCore sources, builds a separate executable, and restores the regular CMake configuration. It verifies the AMD checkout, headers and license against the SDK pin, then builds its patched Vulkan provider. [FidelityFX SDK 1.1.4](https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK/releases/tag/v1.1.4)

```powershell
git clone --depth 1 --branch v1.1.4 https://github.com/GPUOpen-LibrariesAndSDKs/FidelityFX-SDK .local/fsr-sdk
python scripts/build_fsr_probe.py --build .local/build/runtime --sdk .local/fsr-sdk
```

The provider build uses the x64 Vulkan loader import library. Set `VULKAN_SDK` or supply that library with `--vulkan-lib`. The probe stages `moderngekko-fsr-probe.exe` with its own `Sys` directory and source-built FidelityFX DLL under `.local/runtime-fsr-probe`. Use an isolated test profile and a prepared USA revision 0 gameplay checkpoint from the Dock, Heliport, Tank Hangar, Ocelot fight, Tower A or the Disc 2 pursuit. Set `CPUThread=False` in the `[Core]` section of that profile’s `Config/Dolphin.ini`. Use 1× internal resolution and one sample. The opt-in records at most three accepted frames.

In the example, `$preparedDisc`, `$nativeModule`, and `$checkpoint` point to your private extracted disc, compiled native module, and gameplay save.

```powershell
$captures = New-Item -ItemType Directory -Force .local/fsr-probe-captures
$env:TWIN_SNAKES_FSR_PROBE_DIR = $captures.FullName
try {
    & .local/runtime-fsr-probe/moderngekko-fsr-probe.exe --graphics Vulkan `
        --game $preparedDisc --module $nativeModule --load-state $checkpoint `
        --user-dir .local/fsr-probe-user
} finally {
    Remove-Item Env:TWIN_SNAKES_FSR_PROBE_DIR
}
```

Set `TWIN_SNAKES_FSR_PROBE_LIVE=1` before that launch to preview consecutive eligible frames without exporting the per-frame images. Keep the capture directory configured for diagnostics and NVIDIA provider logs. The Dock, Heliport, Tank Hangar, Ocelot fight, Tower A and the tested Disc 2 pursuit room use temporal output when their scene and HUD checks pass. The original display path covers camera cuts and frames outside those checks. Unset `TWIN_SNAKES_FSR_PROBE_LIVE` to capture the three-frame audit again.

#### Optional NVIDIA provider

Add `--dlss-sdk PATH` to the probe build command, pointing to a local checkout of NVIDIA DLSS SDK 310.9.16. The builder checks the headers, x64 import library, signed release DLL and license against the digests in `dependencies.lock.json`. It stages the NVIDIA provider alongside the probe under `.local/runtime-dlss-probe`. [Pinned NVIDIA SDK](https://github.com/NVIDIA/DLSS/releases/tag/v310.9.16)

Run `.local/runtime-dlss-probe/moderngekko-fsr-probe.exe` with the same game, checkpoint, profile and capture-directory arguments. Set `TWIN_SNAKES_TEMPORAL_MODE` to `dlss` for 2× Super Resolution or `dlaa` for native-size anti-aliasing. Unset the variable to use FSR. The NVIDIA modes use the original display path if their provider or device is unavailable. `dlss` uses Performance preset K for the tested 512 × 448 scene input.

#### Starting a temporal preview from Windows Play

Use an already prepared private test profile at 1× internal resolution with one sample. Run the Windows launcher from a package containing the updated launcher scripts. Point it to the dedicated runtime built by the probe command.

```powershell
$probe = (Resolve-Path .local/runtime-fsr-probe).Path
& "$package\TwinSnakes.exe" --data $qaData --runtime $probe --temporal-preview fsr
```

Here `$package` is the package directory and `$qaData` is your prepared test profile. Use the NVIDIA runtime directory and select `dlss` or `dlaa` to preview those modes. The launcher selects Vulkan and keeps preview diagnostics in the profile's `logs/temporal-preview` directory. A supported local game shares the CPU and video thread for the preview session. The choice applies to that process, so the next ordinary Play session reads the saved threading setting. The preview has limited scene coverage and uses the game's original output when a frame or adapter cannot use the requested filter.

With **FXAA** enabled, the preview applies it to original frames whenever it falls back. Completed FSR 3.1, DLSS Super Resolution and DLAA frames use the default output scaling and color correction. The saved FXAA choice also applies to the next ordinary Play session.

For a local RecompLauncher build, pass `--stage-only --local-temporal-runtime PATH` to `scripts/package_windows.py`. Point `PATH` to the output of `build_fsr_probe.py`. This adds **Game Settings → Video → Temporal rendering preview** to the staged manifest. **Native** is the default. An FSR build adds **FSR 3.1**, and a build with the optional NVIDIA provider also adds **DLSS Super Resolution** and **DLAA**. Select **Automatic** or **Vulkan** under **Graphics backend**, choose a preview, then use ordinary **Play**. If the selected provider is missing or the preview fails to load or initialize graphics, Play uses the ordinary renderer with the saved backend and anti-aliasing settings. Direct3D and OpenGL also use the ordinary renderer. The preview flag stages local QA files and requires stage-only mode. [RecompLauncher settings](https://github.com/elripalda/RecompLauncher/blob/main/docs/DEVELOPERS.md#settings)

The opt-in performance report includes `requested_graphics_settings` for recognized choices saved in `GFX.ini`. It can show screen fit, FXAA, cutscene framing, CRT gamma correction, graphics mods and custom textures. Missing choices and custom shader names are omitted. The report describes requested settings and cannot confirm their effect on rendered frames.

If Windows cannot create `logs/temporal-preview`, a saved preview falls back to ordinary Play without replacing the blocking file or changing the selection. An explicit `--temporal-preview` request reports the setup failure instead. The opt-in performance report records `requested_temporal_preview` and, when startup falls back, `temporal_startup_fallback`. The possible categories are `unsupported_backend`, `missing_provider`, `preview_setup`, `runtime_loader` and `graphics_startup`. The report omits exception text and paths. These fields describe startup only. They cannot tell whether a particular frame used temporal processing.

#### Optional Vulkan backbuffer capture

Set `TWIN_SNAKES_REFLEX_TRACE=1`, `TWIN_SNAKES_VK_CAPTURE_PNG` to a file in ignored storage, and `TWIN_SNAKES_VK_CAPTURE_TICK` to an exact guest tick from a successful original-frame trace. The experimental Vulkan executable captures one post-processed backbuffer at that tick when the surface supports reading its swapchain images. It writes an 8-bit RGB PNG at the swapchain dimensions from a single-layer SDR swapchain and scales packed 10-bit channels as needed. The log includes the XFB ID, guest tick and source channel depth. Use the matching successful present to verify which image reached the presentation queue. [Vulkan swapchain image usage](https://docs.vulkan.org/refpages/latest/refpages/source/VkSwapchainCreateInfoKHR.html) · [Vulkan formats](https://docs.vulkan.org/refpages/latest/refpages/source/VkFormat.html)

For a sequence, use `TWIN_SNAKES_VK_CAPTURE_DIR` with an existing directory in ignored storage and `TWIN_SNAKES_VK_CAPTURE_TICKS` with a comma-separated list of distinct positive guest ticks. Keep `TWIN_SNAKES_REFLEX_TRACE=1` and unset the single-image variables. The probe writes one `TICK.png` per matched tick. Compare the tick and framebuffer ID with the successful-present log for each PNG before using it in a frame-by-frame comparison.

Collect performance timings in a separate run. The image capture waits for readback and encodes the PNG on the captured frame.

#### Optional Vulkan GPU timestamps

Set `TWIN_SNAKES_GPU_FRAME_TRACE=1` for a run with the experimental Vulkan executable. For a native FXAA control, leave `TWIN_SNAKES_FSR_PROBE_DIR` unset and select FXAA in the View menu. The probe records the first and last device timestamp for each submitted group of command buffers. It reads the results after the existing Vulkan fences retire and writes them to the session log. Queue families without timestamp support continue without the trace. [Vulkan timestamps](https://docs.vulkan.org/refpages/latest/refpages/source/vkCmdWriteTimestamp.html)

Run `python scripts/check_gpu_frame_trace.py PATH` on the private session log. Use `--first-frame` and `--last-frame` to select a one-based window of present requests. The summary counts overlapping GPU submission spans once per frame. Spans include waits within each submission. Use the same checkpoint, output size, internal resolution and gameplay interval when comparing modes.

For a matched gameplay comparison, also set `TWIN_SNAKES_REFLEX_TRACE=1` in each run. Run `python scripts/check_gpu_frame_trace.py CONTROL_LOG TRIAL_LOG --guest-ticks FIRST LAST` with the desired guest tick range. The summary joins successful Vulkan presents to the timestamp batches by fence and reports the GPU spans at unique guest ticks shared by all supplied logs.

Keep the shared guest ticks within one uninterrupted replay segment in each run. The checker rejects a comparison that spans a recorded save-state load or a backward guest clock jump, including when the jump occurs between unmatched frames. Older traces without a save-state generation can detect only backward jumps.

Add `--paired-deltas` to measure the change per matched frame. The checker subtracts the first trace's span from each trial at every shared guest tick, then reports the median, 95th percentile and maximum of those differences.

Add `--post-process` with `--guest-ticks` to compare the final Vulkan draws for native scaling and FXAA. The probe brackets the draw with device timestamps and records the shader choice and destination extent. Use ordinary SDR output with stereo, color correction and advanced resampling disabled. The checker compares matching destination extents and excludes presents without a timed draw. These spans estimate the draw and its pipeline waits. [Vulkan timestamp profiling](https://docs.vulkan.org/samples/latest/samples/api/timestamp_queries/README.html)

#### Optional Reflex trace

Use the experimental Vulkan executable with `TWIN_SNAKES_REFLEX_TRACE=1` and the shared CPU and video thread profile used by the temporal probe. Leave `TWIN_SNAKES_FSR_PROBE_DIR` unset for an original-rendering timing sample. Save the process output in ignored storage. Run `python scripts/check_reflex_trace.py PATH` for an offscreen sample. Add `--windowed` to require successful Vulkan presents or `--require-driver` to also require NVIDIA timing reports matched to successful Vulkan presents. Add `--timings` for the sample count, median, 95th percentile and maximum duration of each observed phase. Host present times describe Vulkan calls. The driver section reports coverage for input, simulation, driver processing, OS queue and GPU render intervals. It counts matched successful presents with both endpoints in order and lists reversed optional intervals separately.

The checker combines successive NVIDIA timing snapshots for the same Vulkan frame ID. It retains timestamps that arrive in a later query and counts complete intervals once. When snapshots disagree about a timestamp, the checker excludes the affected intervals and reports how many successful presents had a conflict. Earlier trace logs also work with the checker. [Vulkan timing query](https://docs.vulkan.org/refpages/latest/refpages/source/VkGetLatencyMarkerInfoNV.html)

The windowed trace also counts the first successful original present associated with each sampled digital button change. It times the return of the guest pad read to that frame's XFB copy and to Vulkan present start. Held buttons and later frames keep the same change ID. The first pad read after connecting or loading a state establishes a baseline. Current traces pair these timings when the guest frame tick, change poll tick, and digital button masks before and after the change all match. Comparisons between older traces can still pair by tick alone. Use current traces for all runs when comparing specific button changes. Physical input and monitor scanout require separate measurement.

A separate main-stick trace records a direction when an axis moves at least 32 counts from the center of the 8-bit stick range. It retains that direction while the axis stays more than 24 counts from center on the same side. The first connected read and the first read after a state load establish a baseline. The checker measures each resulting direction change once, on its first successful original present, and pairs replays only when the guest frame tick, change poll tick and both stick directions match.

The trace tracks original XFBs through the existing Vulkan submission path. Its port-one poll is the newest eligible guest input sample available before that XFB copy. A supported Windows swapchain emits NVIDIA submission and present markers with Reflex Off. On adapters without the extension, the trace retains host timestamps.

During a Windows Reflex replay, use `python scripts/reflex_gpu_telemetry.py record .local/gpu-off.csv --samples 60` in a second terminal. Select the Vulkan adapter with `--gpu` if the PC has multiple NVIDIA GPUs. The sampler keeps one NVIDIA Management Library (NVML) session open and reads graphics and memory clocks, board power in watts, and GPU utilization once a second by default. It uses `nvidia-smi` when it cannot load the driver library or when the selector uses a legacy format such as a PCI address. Both paths write the same CSV fields and bound each query with the Windows performance counter shared by the probe. The driver can report power averaged over its own recent sampling window. [NVML API reference](https://docs.nvidia.com/deploy/nvml-api/620/nvml-api-reference.html) · [NVIDIA power query fields](https://docs.nvidia.com/deploy/nvidia-smi/index.html#gpu-power-readings) · [Windows C++ clock](https://learn.microsoft.com/en-us/cpp/standard-library/steady-clock-struct?view=msvc-170) · [Python clock](https://docs.python.org/3.11/library/time.html#time.perf_counter_ns)

Use `python scripts/reflex_gpu_telemetry.py compare --run FIRST_LOG FIRST_CSV --run SECOND_LOG SECOND_CSV --guest-ticks FIRST LAST --expect-mode Off --expect-mode Off --require-render-adapter` for two captured Off runs. The trace records the Vulkan physical device UUID. The comparison checks it against each recording's NVIDIA adapter UUID and rejects an adapter mismatch. Archived traces without the device UUID can be compared without `--require-render-adapter` and are labeled `render adapter unverified`. The comparison uses the first and last successful present ticks shared by all runs and counts queries fully inside each host interval. The readings describe the whole GPU and include any other workloads active during the run. [Vulkan adapter identifiers](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceIDProperties.html)

Add `--min-metric-samples COUNT` to require that each run has at least that many readings for graphics clock, memory clock, power and utilization. Unavailable readings and queries outside the matched playback interval do not count.

To compare two or more windowed logs, run `python scripts/check_reflex_trace.py CONTROL_LOG TRIAL_LOG --guest-ticks FIRST LAST`. Include another log for the third mode when available. Use the same checkpoint and replay sequence with each run. The checker matches successful presents by guest tick and excludes ticks repeated within any log. Poll intervals require the same guest poll tick, and present spacing requires the same preceding matched present. Each phase reports its own shared sample count and the median of the paired differences from the first run. Add `--require-driver` to require shared driver reports. Host timings measure Vulkan calls and guest polls. Physical input-to-display measurement needs a separate test.

Add `--min-driver-phase-samples COUNT` to require a minimum number of complete samples for each NVIDIA timing phase. On a single windowed trace it counts successful presents with valid endpoints. In a comparison it counts only presents with a valid interval in every run at the same guest tick. Use it when the measurement calls for a minimum amount of driver timing data.

Both comparison tools show the driver-confirmed Reflex mode for each measured interval. Add one `--expect-mode` per input, in input order, to require `Off`, `On` or `"On + Boost"`. The check requires successful mode configuration on the swapchain used throughout the matched interval. A window spanning swapchain recreation needs a narrower guest tick range. Capture On and On + Boost after the presentation-pacing gate passes. [Vulkan swapchain latency mode](https://docs.vulkan.org/refpages/latest/refpages/source/vkSetLatencySleepModeNV.html)

Choose a continuous gameplay interval after the checkpoint load. Both Reflex comparison tools reject a range that spans a recorded save-state load or a backward guest clock jump. Earlier traces have no save-state generation and can detect only the backward jump. Present-spacing summaries and comparisons omit intervals across these boundaries and recorded Vulkan swapchain changes.

Use the normal staged runtime for launcher compatibility and packaging checks. Keep the probe captures under `.local`. [Probe measurements](GRAPHICS-INTEGRATION.md#keeping-projection-jitter-out-of-the-original-framebuffer)

The regular build uses the C backend. For a separate LLVM experiment, build the patched DolRecomp source with `DOLRECOMP_ENABLE_LLVM=ON` and point `LLVM_DIR` at LLVM's CMake package. In the Windows test, DolRecomp built against LLVM 19 emitted objects with `DOLRECOMP_LLVM_TARGET=x86_64-w64-windows-gnu`, `--backend=llvm` and `--runtime=recompcore` for linking with llvm-mingw. Use the patched staged SDK and keep the generated module in a private test directory.

The portable package bundles Python, CMake, Ninja and llvm-mingw for setup. Run `python scripts/bootstrap.py --windows-tools PATH` with a new local directory, then pass the same directory as `--tools PATH` to `scripts/package_windows.py`. Bootstrap verifies the official archives and Ninja's license against the SHA-256 pins in `dependencies.lock.json` before it publishes the finished tool directory. If you supply another tool directory for development, include each distribution's license, with Ninja's `COPYING` beside `ninja.exe`.

On a Windows build machine with Direct3D 11, add `--seed-d3d-shaders` to `scripts/package_windows.py` to generate generic shader bytecode from the staged runtime. Generation initializes the renderer in a temporary profile without loading a game. It builds caches for the adapter's highest negotiated feature level and the supported lower levels down to 10.0. The packaged runner can seed a missing generic cache when its shader model and graphics configuration match the generated file. It uses the normal compiler for other configurations.

Run the packager from a Visual Studio developer shell or provide `--vc-runtime-dir PATH` pointing to the x64 `Microsoft.VC143.CRT` folder. The package includes the application-local Visual C++ runtime files used by the runner and conversion tools. A clean Windows account test, complete runtime notices and corresponding-source availability remain release checks. [Microsoft Visual C++ redistribution documentation](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files?view=msvc-170)

Use the runtime staging directory from `build_runtime.py` as the package input. The packager checks it before copying and checks the assembled package before writing its inventory. Player directories, generated runtime code, disc and save files, and diagnostic output cause packaging to stop.

When publishing a Windows package, put the corresponding-source directions next to the ZIP download. Link the exact project commit that built the ZIP and give the pinned upstream Git locations from that commit's `dependencies.lock.json`. Use `scripts/bootstrap.py` to retrieve the recursive submodules at their pins. A GitHub ZIP of ModernGekko alone omits those submodules. If you attach a project source companion, include the patches, build scripts, pins, notices, directions for retrieving the upstream source, and the Windows ZIP's SHA-256 so readers can identify the matching build.

The portable package includes CMake's command-line tools, help and license notices. It omits the GUI and its help files. The bundled compiler keeps the x64 Windows target. The player package omits the separate ARM64, ARMv7 and x86 target directories, Linux compiler runtimes, and LLDB with its bundled Python. Setup uses the separate pinned Windows Python distribution.

The Windows package includes the built-in game settings matched by `supported-builds.json`. Dolphin Qt themes and the Qt debugger's symbol database are omitted. Shared runtime data, including the GameCube and on-screen fonts and their notices, are included.

For a local installation test, add `--stage-only` with a new `--version`. If the workspace is synced, pass `--staging-root` pointing to a private, non-synced folder. RecompLauncher can place generated game data beside a portable build. In beta 68, open Settings, choose **Bring Your Games**, then **Pick a Folder**, and select the reported folder containing `TwinSnakes.exe` and `recomplauncher.json`. Choose **Go Through Them** and **Add Without Updates**. The **Add a build** screen in developer mode is also available. Check both disc prompts, prepare a fresh data directory, and verify that the display and resolution choices persist through **Play**. Test the same setup in Big Picture before submitting a release. [RecompLauncher developer guide](https://github.com/elripalda/RecompLauncher/blob/main/docs/DEVELOPERS.md#checking-your-file)

RecompLauncher checks the GameCube disc ID before setup. The setup program checks disc order, revision, and the SHA-256 of each normalized disc. The manifest leaves whole-file dump checks to setup so RVZ and GCZ files are compared after conversion.

The two `role: disc` inputs each declare `check.ids` for `GGSEA4`. RecompLauncher's Launcher Support badge is reported separately from Easy Setup's validation. RecompLauncher's guide defers whole-image hashing for named multi-disc inputs. [RecompLauncher setup-input guide](https://github.com/elripalda/RecompLauncher/blob/main/docs/SETUP-INPUTS.md)

The Windows runtime reads the Direct3D 11 choice from RecompLauncher’s Game Settings. In a standalone development build, `backend = D3D`, `backend = D3D11` and `backend = Direct3D 11` all select the same backend in `user/config.ini`. The first run with a new backend builds its shader cache.

New Windows profiles default to **Automatic** under **Game Settings → Video → Graphics backend**. Play starts with Vulkan. If graphics initialization fails before gameplay starts, Play tries Direct3D 11 and then OpenGL in fresh processes. A saved backend selection is honored, and choosing a specific backend starts only that backend. Standalone package users can select Automatic with `backend=Auto` in `user/config.ini` and start the game through `TwinSnakes.exe`. The session log records the backend attempts and renderer errors.

For deeply nested Windows installations, Play can launch the installed runner through a temporary directory junction. The runtime and its resources stay in the installation folder. Play removes the junction after the runner exits. [Windows directory junctions](https://learn.microsoft.com/en-us/windows/win32/fileio/hard-links-and-junctions)

The Windows package includes generic Direct3D 11 shader seeds. The runtime can use a compatible seed when a local generic cache is absent, empty, or belongs to an incompatible runtime revision. Compatible caches with shader entries are kept.

Under **Game Settings → Video → Show Advanced Options**, **Shader compilation (OpenGL)** defaults to **Hybrid**. **Exclusive ubershaders (experimental)** can reduce first-visit shader stutter and may cost more GPU time. The standalone setting is `TwinSnakesOpenGLExclusiveUbershaders = True` under `[Core]` in `user/Config/Dolphin.ini`. Restart to apply the setting. [Replay measurements](PERFORMANCE.md#using-only-ubershaders-on-opengl-during-the-elevator-route)

Fresh game profiles on Windows default to separate CPU and video threads for the supported USA game. RecompLauncher exposes both modes under **Game Settings → Show Advanced Options → CPU and video threading**. For standalone, add `CPUThread = False` under `[Core]` in `user/Config/Dolphin.ini` to use a shared thread. Restart to apply the setting.

In builds that include **Video thread polling**, choose **Reduced polling (experimental)** under **Game Settings → Show Advanced Options** to let the separate video thread sleep sooner when its queue empties. The default uses the standard polling behavior. Standalone builds use `TwinSnakesReducedVideoPolling = True` under `[Core]` in `user/Config/Dolphin.ini`. Restart to apply the setting. [CPU and pacing measurements](PERFORMANCE.md#measuring-video-thread-idle-work)

Under **Game Settings → Video → Show Advanced Options**, **CPU cache batching** is **Standard** by default. **Batched (experimental)** reduces CPU work in the verified USA boot module's cache-invalidation loop. Standalone builds use `TwinSnakesCacheBatching = True` under `[Core]` in `user/Config/Dolphin.ini`. Restart to apply the setting. [Replay measurements](PERFORMANCE.md#native-batching-of-the-tower-a-cache-invalidation-loop)

OpenGL limits each batch to eight cache lines with ordinary asynchronous scheduling. A profile that enables `SyncGPU` under `[Core]` uses the regular batch limit. On Windows, use `scripts/benchmark_boot.py --compare-cache-batching --windowed OGL --frame-times --process-cpu` with the runner, prepared data and a Tower A checkpoint to compare both choices in both run orders. The benchmark reports whether the cache loop activated in each replay.

On Windows, run `scripts/benchmark_boot.py` with `--compare-video-polling --windowed Vulkan --frame-times --process-cpu` and the usual data, runner and checkpoint arguments. It tests each polling setting twice in opposite orders with separate CPU and video threads. The profiles and reports are isolated from the player's install. `cpu-comparison.json` measures CPU time, game speed and presents per wall-clock second over the guest-clock interval shared by all four replays.

`--process-cpu` also records `host_cpu_busy_ratio` so benchmark reports show the CPU load alongside runner timing. A ratio of 1 means the sampled processors were fully busy over that interval. Windows reports the combined load across logical processors, or across the primary processor group on systems with more than 64 processors. [Windows system timing counters](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)

On Windows machines with one processor group, the benchmark splits that same capacity into `runner_cpu_ratio` for the game process and `other_cpu_ratio` for the remaining busy time, including system work. For example, 0.15 and 0.50 mean the runner used 15% of total CPU capacity and other work used 50%. Compare the same guest interval and check both numbers before attributing a speed change to the runner. Reports omit the split when processor group information is missing, counter scopes differ or the counters are inconsistent.

On Windows, use `--process-priority normal` or `--process-priority below-normal` to reproduce a scheduling comparison. The benchmark records the runner's actual priority at launch when you select a priority or use `--process-cpu`. Omitting the priority flag uses Windows process creation defaults. [Windows scheduling priorities](https://learn.microsoft.com/windows/win32/procthread/scheduling-priorities)

Use `--compare-fifo-writes` in place of `--compare-video-polling` to isolate the FIFO watermark optimization. The comparison sets separate CPU and video threads and ordinary asynchronous GPU scheduling in the isolated profiles. The run summary records the requested choice. Use `--windowed OGL` or `--windowed D3D` to compare on those backends.

Use `--window-position X Y` with `scripts/benchmark_boot.py --windowed` to select a starting point on the Windows desktop. Monitors to the left of or above the primary display use negative coordinates. With `--fullscreen`, the runner uses the bounds of the monitor containing that point.

Use `--windowed Vulkan --compare-backend OGL` to compare Vulkan and OpenGL in both run orders. Use `D3D` for Direct3D 11. For cold-start comparisons, use the benchmark's fresh profiles without a shader cache seed.

On Windows systems with one processor group, add `--cpu-affinity 0x5` to start each benchmark runner on logical processors 0 and 2, if both are available to the benchmark. Choose the bits for your processor topology. The summary records the mask, and the benchmark restores its own affinity immediately after launching each runner. Use this to compare CPU contention and backend pacing on one machine. Performance on older processors and graphics cards still requires tests on that hardware. [Windows process affinity](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setprocessaffinitymask)

Use `--max-vblank-interval-ms MS` to fail a replay when its longest measured interval between emulated video fields exceeds the chosen limit. The option enables interval logging and checks the measurement after startup or checkpoint warmup. Render gaps are reported separately so a scene that holds an image can still pass the video-field check. Missing VBlank measurements fail the check.

Use `--warmup-seconds 0` with `--max-video-pause` to start watching for stalls at the first running frame or checkpoint acknowledgement. The default waits three seconds before sampling. The time from launch to checkpoint acknowledgement is reported in `checkpoint_ready_seconds`.

On Windows, the source-built runner supports offscreen timing with Vulkan, Direct3D 11, and OpenGL. The `--offscreen OGL` option uses a hidden WGL window for driver rendering. Use `--windowed OGL` when testing desktop presentation, fullscreen, or monitor refresh.

For hybrid runs, `summary.json` includes the runtime's shutdown counts for native dispatches, interpreter fallback steps and instruction fallback calls when the runner reports them. These are session totals that include startup. A missing shutdown report leaves the counters unavailable.

Use `--load-state` with `--pad-sequence FILE` to measure repeatable gameplay input. The file uses the runtime command format with `command=pad_sequence`, `port=0` and numbered `step.N.fields` and control values. The benchmark submits the sequence when samples begin after the warmup, and fails if the runtime does not finish the sequence within `--seconds`. Keep checkpoints and replay files in private storage.

Use `--windowed Vulkan --vulkan-present-gap-ms 6` with a source-built runner to reproduce the experimental presentation-worker wait. Compare a run without the flag using the same checkpoint. The flag accepts 1–16 ms and applies to Vulkan presentations submitted on the worker. It leaves the guest clock and render cadence controls alone. [Pacing measurements](PERFORMANCE.md#frame-rate-investigation)

In RecompLauncher, open the advanced Video settings and select **Per submission (experimental)** under **Vulkan framebuffer readback**. Restart the game to apply it. **Standard** is the default. Standalone players can set `vulkan_resource_submit_wait=true` in `user/config.ini`. Source-built runners also accept `TWIN_SNAKES_VULKAN_RESOURCE_SUBMIT_WAIT=1` in their environment. Vulkan still waits for the GPU fence before reading staging memory. [Readback wait measurements](PERFORMANCE.md#waiting-for-the-vulkan-readback-submission)

In RecompLauncher, **Game Settings → Video → Display mode** defaults to **Automatic** (`fullscreen=auto`). Big Picture opens borderless fullscreen and desktop mode opens a window. **Window** and **Borderless fullscreen** apply the selected mode in either launcher view.

**Game Settings → Video → VSync** defaults to **Off**. Try **On** if you see tearing on a fixed-refresh display. Restart Play after changing it. Synchronizing presentation can increase input delay. Drivers and desktop compositors may still synchronize output when Off is selected. Standalone players can set `VSync = True` under `[Hardware]` in `user/Config/GFX.ini`. The opt-in performance report lists the saved request as `requested_graphics_settings.vsync`. The setting leaves guest timing and the game speed limit unchanged.

**Game Settings → Video → Screen fit** defaults to **Preserve aspect ratio**, which can show centered side bars on a widescreen display. **Fill display (stretched)** uses the entire output area and stretches the existing image. The experimental **16:9**, **21:9** and **32:9** presets draw a wider 3D projection in both windowed and fullscreen output. For a **2560x1080** or **3440x1440** display, choose the matching experimental preset for its exact proportions (64:27 or 43:18). These choices set the projection ratio and leave output resolution unchanged. The **21:9** preset keeps the literal 21:9 ratio, which leaves 20 pixels on each side at 2560x1080 and 40 at 3440x1440. For 5120x1440, use **32:9**. On the supported USA revision, 2D-only frames and the title screen use the game's original display proportions. The gameplay radar and jamming card, recognized player and boss life bars, equipped-item panels, open item and weapon selectors, Briefing timer and camera labels, and recognized real-time cutscene credits and subtitles keep their proportions in the wider view. Other HUD elements and effects drawn over a 3D scene can still stretch. Standalone profiles can set AspectRatio = 5 and wideScreenHack = True under [Settings] in user/Config/GFX.ini, then set CustomAspectRatioWidth and CustomAspectRatioHeight to the chosen ratio.

**Game Settings → Video → Monitor** preselects **Default display**, which uses the Windows primary display. Choose a numbered display or select **Last used display** to restore the last windowed position on a connected monitor. Changes take effect the next time you launch the game. If the chosen display is unavailable at startup, the game opens on the primary display and keeps your selection. Borderless fullscreen uses the desktop resolution of the display it occupies.

**Game Settings → Gameplay → Skip startup movie** is off by default. It uses the game's Start shortcut during the first startup movie, after the logos and memory card check. The standalone setting is `SkipTwinSnakesIntro = True` under `[Core]` in `user/Config/Dolphin.ini`.

**Game Settings → Gameplay → Controller Codec shortcut** defaults to **Original controls**. Select **Back / View** to send GameCube Start + A through the automatic SDL controller profile. On controllers that expose Select or Share to SDL as Back, that button sends the same chord. The standalone setting is `TwinSnakesCodecBackShortcut = True` under `[Core]` in `user/Config/Dolphin.ini`. Custom `GCPadNew.ini` profiles can add `Back` to their A and Start bindings.

**Game Settings → Video → Real-time cutscene framing** defaults to **Original framing**. Choose **Full height** to reveal the picture behind the black bars in supported scenes. The game keeps its camera and subtitle positions. The standalone setting is `TwinSnakesFullHeightCutscenes = True` under `[Settings]` in `user/Config/GFX.ini`. Changes apply on the next launch.

**Game Settings → Video → Anti-aliasing → FXAA** smooths edges in the final image at any internal resolution. You can also toggle **View → FXAA Anti-Aliasing** in the Windows game window. For a standalone profile, set PostProcessingShader = FXAA under [Enhancements] in user/Config/GFX.ini. Use an empty value to turn it off. FXAA defaults to off and uses the runtime's post-processing shader slot. It can soften text and fine details.

**Internal resolution** scales both dimensions of the GameCube's 640 × 528 embedded framebuffer. Game Settings shows the resulting framebuffer dimensions beside each scale. The `resolution=auto` option chooses an integer scale from the output area. Existing values such as `2560x1440` remain supported as setting keys. That value selects 4×, which uses a 2560 × 2112 embedded framebuffer. A saved `960x720` value uses 1×. The game can draw into a smaller region of that buffer. Display mode and aspect ratio determine the size and shape on your screen.

The launcher allows one visible game per user across package folders. Setup and headless diagnostics use the lock for their own data directory. Close a running game before opening another package for interactive play.

New Twin Snakes save states record the disc mounted at save time. Load a state with that disc mounted. For a local Disc 2 test, run `TwinSnakes.exe --boot-disc 2`. Older states lack disc metadata and require selecting the matching disc yourself. In-game memory-card saves still trigger the story’s automatic disc change.

The runtime’s debug automation reports `load_state` as processed after the CPU completes the load. Wait for that result before measuring or sending dependent input. A rejected load appears in the failed command directory and `last_error`.

`state_load_generation` in local automation status identifies a continuous stretch of game time. When it changes, start a new measurement window even if `guest_ticks` moved forward or stayed the same. The optional player performance report applies this automatically.

Run `python scripts/check_preview_pacing.py DIRECTORY FIRST LAST --cpu` on a completed hidden preview trace. Use original sequence numbers as endpoints. Match the reported guest ticks before comparing runs and split intervals at save restores. The tool reads `display.log` and optionally `cpu.csv` with host microseconds, polled tick and cumulative CPU seconds for the producer, compositor and two workers. It measures submission starts, including supplemental work after FIRST through LAST. The slowest window spans at least half a host second. A loading gap can span an entire window, so review the guest and host gap together. These numbers do not establish visible frame delivery.

For a paired graphics replay, run `python scripts/check_pose_replay.py DIRECTORY` on private `worker-1.log` and `worker-2.log` files. Configure both workers for the same pose fraction, budget, camera, fade and copy decisions. Enable packet proofs, full GPU image auditing and display bus traces for both. Normal two-pose play intentionally uses different fractions and sampled audits, so those logs cannot serve as an equivalence test. The checker compares packet order, sizes and digests, requires completion and checks every published texture digest, including bootstrap images. The bootstrap input itself has no packet proof. A passing comparison measures agreement between workers on this replay. It cannot establish visual accuracy against the retail game.

Use `python scripts/check_pose_replay.py BASELINE --overlap CANDIDATE` for separate launches with the same worker configuration, checkpoint and game-clock inputs. Each directory needs both fully audited worker logs and one `fresh-profile/logs/session-*.log` with original display bus records. Use the normal two-lane worker policies with full auditing and enable refresh plan logging. The report pairs GPU textures by lane, segment and exact source tick, including bootstrap frames. Bootstrap images pair only with other bootstrap images. The second lane must also match the planned midpoint or regular phase. The report counts phase changes, including bootstrap changes, within the unmatched totals. A missing plan invalidates the comparison. It returns nonzero for differences, incomplete overlap or insufficient image variation in either lane. Verify the inputs independently. This compares published worker textures only and cannot establish original frame, final display or audio equivalence.

For a private high-refresh replay with the compositor's `display.log`, the Windows Graphics Capture sampler's `monitor.csv` and the producer's `source-frames.csv`, run `python scripts/check_display_capture.py DISPLAY_LOG CAPTURE_CSV SOURCE_CSV`. The checker matches captured crops to submissions, reports picture changes over independent capture timestamps and compares supplemental crops with their neighboring originals where both were observed. The checker counts distinct intermediate crop hashes once per gap and lists inclusive original indices where a supplemental crop matched only the upcoming original. An early original crop is counted once when consecutive observed supplemental crops matching the upcoming original run right up to that original. The lead measures capture time from the first such observation to the original marker. The repeat list identifies early originals whose immediately following original was also observed with that crop. To inspect a range from A through B, pass `--original-range A-1 B+1` with the bounds evaluated first so both neighboring originals are included. If the capture has too few markers and the startup trace shows another window over the marker, the checker reports the obstruction. Keep the input traces in ignored storage.

For instrumented runs, add `--verify-gpu-crops` to require an independent window sample for every logged compositor crop in the selected range. The checker joins `gpu_crop,lane,original,hash` records to submissions by lane and original index, so GPU readback can finish out of order. Use identical regions, sampling stride, marker exclusion, channel order and 16-digit hexadecimal hashes at both stages. It rejects missing, ambiguous or mismatched observations. The reported count covers instrumented images only. A matching crop does not establish full-frame equality.

The capture checker uses timestamps to resolve the two-byte marker after it wraps at submission 65,536. Pass the complete compositor submission log, even when capture starts later. The report identifies the two original-frame indices around the longest observed gap and the guest time between their source frames. Use those fields to check whether the original scene continued producing frames during a display hold.

Use `--original-range FIRST END` to measure a cutscene or gameplay interval from the same capture. The zero-based range includes `FIRST` and excludes `END`. The checker verifies the full capture before measuring the selected interval.

Reopen and close `status.txt` on each poll. A Windows reader that holds the file open can delay publication of the next complete snapshot.

For `command=screenshot`, the processed command acknowledges the request. The video thread takes it on the next presentation. Wait for the PNG before requesting another screenshot. A request made during a pause can complete after resuming.

For timing comparisons with a source-built runner, `command=pad_fields` holds controller input for the requested number of emulated video fields. Supply `port`, `fields` and any controls you want to hold. The hold starts at the next field boundary, and the command completes after the last field. `pad_frames` remains available for scripts timed to newly drawn frames.

Use `pad_sequence` when a replay needs several consecutive holds. Each step replaces the previous controller state at a guest video field boundary. A step with only `fields` supplies neutral input. Number steps from 1 without gaps. The runner validates the entire command before applying it and clears the input override after the last step. Each command supports up to 1,024 steps and 36,000 fields total. In dev.54 and later, `status.txt` continues to report guest ticks and presents during a timed input command. `last_command` advances when the command finishes.

```ini
command=pad_sequence
port=0
step.1.fields=120
step.1.main_y=0.75
step.2.fields=20
step.3.fields=6
step.3.y=1
```

The automation status reports `guest_ticks` and `throttle_clock_hz` from emulated video fields. The throttle clock is the active limit in guest cycles per host second. A value of zero after fields have advanced means the limiter is disabled. A save-state load restores the guest clock, so `guest_ticks` can decrease across a load. For comparable replays, start from the same checkpoint and align the benchmark samples by `guest_ticks`. The benchmark keeps host time, new draws and presentation callbacks in each sample, and includes the throttle rate when the runner reports it. For a continuous guest clock, it also reports `guest_ticks_per_host_second` over the sampled interval. Normal GameCube progression is about 486 million ticks per host second.

When the runner reports `state_load_generation`, performance measurements require one generation throughout the sampled interval. A checkpoint load before sampling establishes the starting generation. A later load invalidates the sustained-speed check and matched CPU comparison even when it moves guest time forward. Reports also accept older runners that omit the generation and check for backward guest-clock jumps in their timing data.

For a compatibility replay expected to draw continuously, add `--min-guest-speed 0.95 --max-video-pause 2`. The speed check divides measured guest tick progression by the runtime's constant, positive throttle clock. The video check fails if either counter stops advancing for at least two sampled seconds. Use a checkpoint that stays in the intended scene and omit the video limit for replays with deliberate still frames. Both options retain the replay summaries on failure. When comparing runners with different defaults, pass `--shared-thread` or `--dual-core` to use the same thread mode for both.

The bundled USA revision 0 game profile enables the framebuffer copies used by the Codec and Photo Album. It also works on existing profiles that saved the old texture-only setting. Older builds can enable **Codec and Photo Album accuracy** in RecompLauncher or set `XFBToTextureEnable = False` under `[Hacks]` in the data folder’s `user/Config/GFX.ini`. Retake any photos captured with the earlier setting.

## Player settings

### Controls and controller icons

On Windows, use **File → Controls** or **F3** in the game window. The dialog pauses an active game and resumes it when closed. For Xbox and PlayStation profiles the binding list and current selection use controller labels such as LB and L1. The saved file keeps the Dolphin input names, and complex expressions stay visible as entered. It also opens without booting with **TwinSnakes.exe --settings**. Choose **Automatic device** to restore controller detection with a keyboard fallback, **Classic keyboard** for the original keyboard bindings, **WASD and mouse** for WASD movement, mouse buttons and mouse-controlled C-stick, or **Gamepad defaults** for the connected controller. Automatic selection prefers SDL gamepads and falls back to a Windows XInput gamepad or the keyboard.

With **Automatic device** selected, the dialog previews the controller or keyboard layout that will apply when you save. Leave the dialog open and disconnect the last controller to see the configured keyboard fallback. Reconnecting a controller updates the preview. Assigning an input switches to **Custom bindings**. If that controller disconnects, the dialog keeps your edits and marks it as disconnected until it returns.

Select a GameCube input and choose **Detect input**, or select a new input and click **Assign input**. **Clear input** removes the selected binding. **Save** writes the player mapping to user/Config/GCPadNew.ini and preserves saved mappings on other ports. When a Dolphin PadProfile1 is configured, saved local changes apply to port 1 in this game. Choose **Dolphin game profile** and save to use the imported bindings again.

The **WASD and mouse** preset uses the arrow keys for the D-pad and F for the right trigger. Select the preset again to apply its current defaults to a saved profile.

With **Automatic device** active, set **Game Settings → Controls → Keyboard fallback** to **Classic keyboard** or **WASD and mouse**. Apply the choice on the next Play launch. When a gamepad connects, Automatic uses that gamepad. When it disconnects, Automatic returns to your chosen keyboard layout. Saved custom bindings and Dolphin game profiles take precedence. Standalone players can set `TwinSnakesKeyboardFallbackWASD = True` in the `[Core]` section of `user/Config/Dolphin.ini`.

The Controls dialog uses the face button names of the selected device. Xbox face buttons use the same in-game icons for SDL and XInput mappings. **Game Settings → Controls → Controller button icons** selects the artwork used during play. Standalone players can set prompt_style to auto, xbox, playstation, nintendo or gamecube in user/config.ini.

Built-in Xbox, PlayStation and Nintendo icons replace four standalone face-button textures when those inputs are mapped to standard gamepad face buttons. With Automatic, Xbox, PlayStation or Nintendo selected, switching to a keyboard layout shows the assigned keys and mouse buttons, including R and LMB. Reconnecting a gamepad restores the selected icon style. GameCube keeps the original prompts. Xbox and PlayStation mappings can also show short labels such as LB and R1. Custom prompt and texture packs take priority. Long names without a compact label and complex bindings retain the original artwork. The game also contains prompts baked into larger textures. The replacements refresh when automatic controller selection switches families or you save an in-game remap.

### Title menu controls

Press Start to open the five main choices. Confirm and Back should appear under the list and disappear when entering Options or returning to the Start screen. Swap the buttons mapped to GameCube A and B in F3 and check the hints again after restarting. Nintendo shows B/A for south/east and Y/X for west/north. Missing, duplicate or unsupported Nintendo face assignments suppress the pair.

To test the generated labels, compile and run `tests/test_keycap_prompts.cpp` with C++20 and assertions enabled. Add `Source/Core` and `Externals/fmt/fmt/include` from the patched Dolphin checkout to the compiler include path. The test checks the generated pixels. To verify binding selection, use F3 in Play, save a new binding, then restart and check it again.

To test the title menu, compile `tests/test_title_controls.cpp` with C++23 (`/std:c++latest` in Visual Studio 2022), assertions enabled and the keycap test's include paths. Include `Externals/imgui/imgui` and compile `imgui.cpp`, `imgui_draw.cpp`, `imgui_tables.cpp` and `imgui_widgets.cpp` from that directory alongside the test. On Windows link `user32` and `imm32`. The test checks draw geometry, glyph order, swapped controls and missing or duplicate bindings.

The idle Codec exit hint shows **Menu** on Xbox or **Options** on PlayStation with the button assigned to GameCube A. It updates for supported button remaps and shows the assigned keys or mouse buttons for keyboard layouts. Save changes through **F3** to refresh the hint while the Codec stays open. The game keeps its original hint if the bindings cannot be shown as a simple chord. Controller prompt packs and general Dolphin texture packs can supply their own Codec hint.

The flashing title hint on the USA disc shows the active Start binding for Xbox, PlayStation and keyboard layouts. It keeps the game's original hint for GameCube artwork or a binding without a single readable button or key. A controller prompt pack or a general Dolphin texture pack can supply the title hint.

The USA memory card screens show the active GameCube A binding for **OK** and the active GameCube B binding for **Exit**. These two hints update when you save a supported remap through **F3**. Controller prompt packs and general Dolphin texture packs can supply either hint.

For additional in-game art, place a matching Dolphin-format prompt texture pack in user/Load/ControllerPrompts/playstation/GGSEA4 or the equivalent xbox, nintendo, gamecube or keyboard folder. Enable **Game Settings → Mods → Dolphin texture packs** and restart with the controller connected. The selected pack takes priority over general textures with the same filenames. Use a pack whose labels match your bindings. Existing Dolphin Dynamic Input Textures packs go in user/Load/DynamicInputTextures/GGSEA4. Saving an in-game remap through **F3** refreshes the generated textures while the game is open. [Independently distributed PS5 Controller Prompts pack](https://www.moddb.com/games/metal-gear-solid-the-twin-snakes/addons/ggsea4-ps5)

To import a replacement texture pack for a controller family, run `TwinSnakes.exe --import-texture-pack "C:\Mods\Controller Prompts.zip" --prompt-family playstation`. The same command accepts an extracted folder. Omit the path to pick a ZIP on Windows, and add `--data PATH` to import into a different installation. Enable **Dolphin texture packs** to load the imported artwork when its family is active.

### Local mods and texture packs

Easy Setup and Play create missing local mod and texture folders. Use **Open local mods and textures folder** in RecompLauncher to open the profile. For a standalone installation, **TwinSnakes.exe --user-content** creates missing content folders and opens the profile. Add **--data PATH** to choose another installation. All paths in the table start at the installation's user directory.

| Format | Location | RecompLauncher setting |
| --- | --- | --- |
| Dolphin replacement PNG or DDS textures | Load/Textures/GGSEA4 | **Dolphin texture packs** |
| Dolphin Dynamic Input Textures | Load/DynamicInputTextures/GGSEA4 | **Dolphin texture packs** |
| Dolphin graphics mods | Load/GraphicMods/GGSEA4. Copy the enabled profile to Config/GraphicMods/GGSEA4.json | **Dolphin graphics mods** |
| Dolphin Gecko and Action Replay codes | GameSettings/GGSEA4.ini with the corresponding enabled sections | **Dolphin Gecko and Action Replay codes** |
| ModernGekko native code mods | `Mods/<name>.mgm/mod.dll` for a Windows package | **ModernGekko code mods** |

On Windows, enable **Game Settings → Mods → Show mods menu before Play** and click **Play**. Choose a ZIP importer for textures, controller prompts, Dynamic Input Textures or graphics mods. For an extracted pack, choose **Import from folder**, select the pack type, then browse to the pack folder or paste its path. For controller prompts, choose the button family before selecting the ZIP or folder. You can import several packs and then select **Play** or **Close**. Imports go to the current installation. Enable the matching loading option in the table above to see them in game. The menu starts off and can be turned off again without removing any packs. Headless and automated runs skip it.

Choose **Manage texture packs** to switch individual imported texture packs, controller artwork and Dynamic Input Textures on or off before Play. Each controller family has its own entry. Switching a pack off moves it from `user/Load` to the same relative folder under `user/DisabledPacks`. Switch it back on to restore it without reimporting. Global settings still apply. For Dynamic Input Textures, the switch also moves any generated images in the matching `#Generated DIT` folder. Manually installed loose textures remain outside this menu.

Choose **Manage graphics mods** to see registered user mods. Select a mod to switch it **On** or **Off**. Each selection saves immediately, including when you leave with **Back** or **Close**. The number identifies its entry in the Dolphin profile. Switching a mod off keeps its files and load order. The global **Dolphin graphics mods** setting must also be on for enabled mods to load.

Use the D-pad or left stick to move through the Mods menu and its pack and controller choices. On an XInput controller, press A to select and B to go back or close. Release between presses. Automatic shows Xbox labels for XInput. The PlayStation label setting shows Cross and Circle for the same two positions. Enter and Esc work with or without a controller. Use the keyboard or mouse for Windows file and folder pickers.

Each Dolphin import command accepts a ZIP path or the path to an extracted pack folder. ZIP entries can use forward slashes, Windows backslashes or both. Files that resolve to the same destination are still treated as duplicates. For example, run **TwinSnakes.exe --import-texture-pack "C:\Dolphin\Load\Textures" --data "C:\Games\Twin Snakes\recompdata"** to copy compatible textures from an existing Dolphin profile. A ZIP made by compressing the **Textures** folder in File Explorer also works. Omit the pack path on Windows to pick a ZIP.

Run **TwinSnakes.exe --import-texture-pack** to open the file picker, or pass the ZIP path after the option. Include **--data PATH** for a RecompLauncher installation. The importer accepts Dolphin Resource Pack ZIPs, loose **GGSEA4** or **GGS** folders, and Dolphin-named PNG or DDS textures together at the root or inside a single enclosing folder. A ZIP of one **Load/Textures** export can include the main game folder and independently registered packs. The import keeps the matching packs' folders and recognizes **GGSEA4.txt**, **GGS.txt** or **all.txt** beside a named pack's textures or in its **gameids** folder. The importer selects the USA game folder when available and uses the region-free game folder as a fallback. Enable **Dolphin texture packs** in the profile to use the import. Move the imported folder out of **user/Load/Textures** to remove it. [Dolphin Resource Pack format](https://github.com/dolphin-emu/dolphin/blob/master/docs/ResourcePacks.md) · [Example loose pack](https://github.com/Solid-Snake-Plissken/mgstts-gchd-1#installing)

A Resource Pack can keep its **manifest.json** and **textures** directory inside an enclosing folder. The importer uses the manifest alongside the textures even when the enclosing download has its own metadata. Import each Resource Pack separately when a download contains several packs. If the download also includes a separate loose game folder, import that folder on its own. Loose ZIPs and Resource Pack ZIPs can also use named Dolphin pack folders with a **gameids/GGSEA4.txt**, **gameids/GGS.txt**, or **gameids/all.txt** marker. In a Resource Pack, put the named folders under **textures**. The importer includes the matching named folders alongside the selected region's textures and registers them for the USA profile. [Dolphin marker discovery](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/VideoCommon/HiresTextures.cpp)

A loose ZIP or extracted folder can keep its mod-manager metadata next to the Dolphin registration. A compatible registration at the root tells the importer to use the loose texture layout even when a separate `manifest.json` is present.

When you select a loose **GGSEA4** or **GGS** folder directly, its name supplies the game registration. A separate mod-manager manifest can stay in the folder. A Dolphin Resource Pack with its own valid manifest and **textures** directory keeps its manifest identity.

For block-compressed DDS replacements, the top mip level needs a width and height that are multiples of four.

Run **TwinSnakes.exe --import-input-texture-pack** to pick a Dolphin Dynamic Input Textures ZIP, or pass the path to a ZIP or extracted folder after the option. Use **--data PATH** to select a RecompLauncher installation. The pack can contain a **GGSEA4**, **GGS**, or marker-registered folder. A single loose pack can also place its Dynamic Input Textures JSON and PNGs at the root or inside an enclosing folder. If a loose download uses a six-character GameCube ID containing digits for another game as its name, enclosing folder or `.txt` marker, the importer rejects it. Explicit registrations take priority. Relative PNG paths are preserved, and the importer registers loose artwork for the USA profile. Download metadata in `manifest.json` or `metadata.json` is skipped when it contains no Dynamic Input Textures fields. An export from **Load/DynamicInputTextures** can include several matching packs. If two packs generate the same texture, import the pack you want to use separately. Enable **Dolphin texture packs** in the profile. The game generates textures for the current bindings and refreshes them when you save changes through **F3**. An Xbox-style pad using SDL can use artwork authored for a Dolphin XInput Gamepad. The fallback recognizes standard stick, D-pad, shoulder and trigger inputs, including digital trigger thresholds. The View shortcut keeps the primary Menu and A artwork. Matching device and wildcard profiles take precedence, and pack-authored expressions keep their own artwork. To remove the pack, close the game, then move `Dolphin - <pack name>` out of **user/Load/DynamicInputTextures** and `#Generated DIT - <pack name>` out of **user/Load/Textures**. [Dolphin Dynamic Input Textures format](https://github.com/dolphin-emu/dolphin/blob/master/docs/DynamicInputTextures.md)

Run **TwinSnakes.exe --import-graphics-mod** to open the ZIP picker, or pass the path to a ZIP or extracted folder after the option. Include **--data PATH** to target a RecompLauncher installation. A standalone mod can have its **metadata.json** and assets inside several enclosing download folders. For a Dolphin **Load/GraphicMods** export, the importer chooses **GGSEA4** over the shared **GGS** folder and includes independent packs registered by **GGSEA4.txt**, **GGS.txt** or **all.txt** beside the pack metadata or in its **gameids** folder. It preserves relative asset paths and adds enabled entries to **Config/GraphicMods/GGSEA4.json** after the existing entries. Reimporting the same ZIP preserves each installed mod's enabled state and load order, including ZIPs first imported with the earlier single-pack importer. Turn on **Dolphin graphics mods** in the profile to load the pack during Play.

Put Gecko definitions under `[Gecko]` and Action Replay definitions under `[ActionReplay]`. List the exact dollar-prefixed names of the codes you want in `[Gecko_Enabled]` or `[ActionReplay_Enabled]`. Then turn on **Dolphin Gecko and Action Replay codes** in the profile. Both USA revision 0 discs use the same game ID and read the same game settings file.

Standalone installations use HiresTextures and EnableMods under [Settings] in user/Config/GFX.ini, EnableCheats under [Core] in user/Config/Dolphin.ini, and native_mods in user/config.ini. Native mods execute local machine code. Gecko and Action Replay compatibility depends on the code. Changes to statically recompiled instructions may require a ModernGekko mod built for the supported revision. [Dolphin resource pack format](https://github.com/dolphin-emu/dolphin/blob/master/docs/ResourcePacks.md)

### Discord Rich Presence

The Windows package includes the game's registered Discord Application ID. Turn on **Game Settings → Social → Discord Rich Presence** in RecompLauncher or run **TwinSnakes.exe --discord-presence on** in standalone. Use **--discord-presence off** to disable it in standalone. Presence starts with interactive play and displays the game and elapsed session time through the local Discord desktop client.

To use your own application, pass its public Application ID to **TwinSnakes.exe --discord-application-id ID**. Include the installation's **--data PATH** for a RecompLauncher profile. This profile value overrides the package's ID. Pass **--discord-application-id ID** to **scripts/package_windows.py** to override the bundled ID for a build. [Discord Rich Presence documentation](https://docs.discord.com/developers/discord-social-sdk/development-guides/setting-rich-presence)

The local Play session log under `logs` records a missing Application ID, desktop connection failures, activity confirmation, and the cleanup request sent when Play closes.

## Experimental Windows compositor

This standalone CMake target is excluded by default. It builds the Direct3D 11 presenter for the high-refresh prototype. It does not include the frame producer, replay workers or their supervisor. Do not put this executable in the stable ZIP.

From a Windows x64 Visual Studio 2022 developer shell, after bootstrap, run the following in PowerShell. The hash library comes from the pinned runtime checkout. The NVAPI SDK is used for display and surface observations.

```powershell
git clone --no-checkout https://github.com/NVIDIA/nvapi.git .local/sources/nvapi
git -C .local/sources/nvapi checkout --detach 51e5aae4bc40c3ccd3fb7d4dfd94256e7bfc496e
cmake -S . -B .local/build/compositor -G "Visual Studio 17 2022" -A x64 `
  -DTSOB_BUILD_PREVIEW_COMPOSITOR=ON `
  "-DTSOB_NVAPI_DIR=$PWD/.local/sources/nvapi" `
  "-DTSOB_XXHASH_DIR=$PWD/.local/sources/ModernGekko/vendor/dolphin/Externals/xxhash/xxHash"
cmake --build .local/build/compositor --config Release --target tsob-compositor test_preview_display_bus
ctest --test-dir .local/build/compositor -C Release -R preview_display_bus --output-on-failure
& .local/build/compositor/src/preview/Release/tsob-compositor.exe --monitor-refresh
```

Configuration checks the SDK headers, import library, xxHash header and notices. Keep both files in the licenses directory alongside the executable. The monitor query prints the configured refresh numerator, denominator and millihertz. Add a selector such as `DISPLAY2` to include the resolved Windows display name. The query reports the configured mode. See the [isolated build and timing tests](PURSUIT-PLAYTEST.md#standalone-compositor) for scanout coverage.

### Original frame queue timeout

If the compositor stops retiring the 24 original-frame slots,
the producer has three seconds to acquire the next slot. On timeout
it now marks original output as failed and signals the frame-ready
event when enabled. The compositor exits its wait for the missing
sequence.
Only an original-frame timeout marks the whole queue as failed.

The native Windows fixture covers both outcomes of a full ring.
Retiring one frame before the deadline let the blocked original
publish without a failure signal. With the ring full again, the next
original timed out and signaled the wake event. The old failure path
left the consumer waiting for the missing sequence. The fixture also
passed normal slot wrap and retirement checks.

A rebuilt Vulkan preview ran at 1x and 165.003 Hz on Windows.
At the title screen, the test suspended its compositor for 4.6
seconds. The producer reached the original queue deadline and the
compositor exited with its display error 0.171 seconds after it
resumed. The producer shut down normally with zero ordinary
interpreter fallback. A separate run without the suspension
passed 650 original frames and closed normally. Both runs kept
the memory-card fixture byte for byte.

A second test restored the same Disc 2 pursuit checkpoint on each
producer at 1× and 165.003 Hz offscreen. A 1.2-second compositor
suspension let the game publish 22 more originals before it waited
for a slot. Vulkan submitted all 833 originals and Direct3D 11
submitted all 837 in order, with zero lost original textures. The
display submission gap was 1,219.60 ms on Vulkan and 1,215.80 ms
on Direct3D 11. Across resumed originals 250–790, both ran at
100.00% of original game speed when measured at publication.
The median original submission interval was 18.13 ms on either
backend. Both preserved the memory-card fixture and shut down
normally with zero ordinary interpreter fallback.

In each run the mixer recorded 23 DMA and 22 streaming shortages
during the display gap. It recorded no shortages or over-limit
reads from original 250 through 790. These are mixer queue
measurements. Windows loopback was not recorded.

## Private Windows high-refresh package

Add `--stage-only --seed-d3d-shaders --local-high-refresh-runtime <directory>` to the Windows packaging command. Supply the preview producer as `moderngekko-run.exe`, the linked `worker.exe`, `tsob-compositor.exe`, `licenses/NVAPI.txt`, `licenses/xxHash.txt` and the generic feature-level 10 shader caches under `worker-shaders/`. The packager checks the caches against the newly generated seed and copies Sys and the VC runtime from the standard stage.

For local launcher QA, choose **Game Settings → Video → High-refresh preview → Experimental**, then use **Play**. The stage defaults to **Off**. For standalone QA, run the staged `TwinSnakes.exe` with `--high-refresh-preview` and an isolated `--data` profile. The preview follows the saved **Monitor** and **Display mode** settings. Last used display reads the standard renderer's saved window position. A missing monitor falls back to the primary display, and a display without a supported high-refresh target uses original rendering. Use the matching rebuilt worker for 2× internal resolution. Both the launcher preset `1280x720` and explicit `1280x1056` select the 2× framebuffer. The default remains 1×. Other scales use the standard renderer. Automatic selects borderless fullscreen in RecompLauncher Big Picture and a window on the desktop. This setting is included in the private stage for QA. Keep the folder private.

In a private build, the existing Direct3D 11 setting selects the Direct3D producer for `--high-refresh-preview`. Automatic selects Vulkan. Both use Direct3D replay workers. Use this path to compare the producers at matching checkpoints. The public package uses the standard runtime.

### Refreshed Windows preview stage

The private Windows stage `0.1.4-dev.ded4182` includes the rebuilt
preview producer with the original-frame timeout signal and the
paused replay command. It uses the previously verified stock
runtime, worker and compositor binaries. The packager generated
the shader seed and verified the worker seed against it. All
10,717 indexed files matched their hashes, and the staged
RecompLauncher manifest passed schema validation.

The package index SHA-256 is
`3bffeccd7428ed4ed8ae8a39b8161db32af7f7c8eec56284db7a9c20532232bb`.

The packaged Vulkan preview completed the 2,304-field Disc 2
tape at 165.003 Hz. It matched all 4,642 controller polls and
gameplay state observations from the earlier rebuilt-producer
run. It submitted 2,406 originals and 3,390 supplemental renders.
It finished with 33 health at progress 345, preserved the card
fixture and shut down natively with zero ordinary interpreter
fallback. The test used the packaged Play scripts and a prepared
disc cache. The final encounter clear remains open for this stage.

The first clean Easy Setup attempt hit a Windows access violation
inside the bundled Clang optimizer. The failing object compiled
when run on its own with the same optimization flags. A second
empty-profile install completed in 64.84 seconds. Repeat setup took
4.84 seconds, and reversed disc slots returned exit 20 without
changing the prepared record. Both discs booted through the staged
Play command on Vulkan at 486 MHz with zero ordinary interpreter
fallback. These checks used the manifest commands directly on the
existing Windows account with isolated profile directories.

Easy Setup now retries Ninja once with one job when Clang reports
that its frontend crashed. Ninja reuses completed objects and the
retry uses the same compiler flags. Other compile failures and a
failed retry surface through the existing setup error.

The private `0.1.4-dev.clang-retry` stage verified all 10,717 indexed
files and the launcher manifest. Its index SHA-256 is
`68ef8b5bb08161c110282d825469f5e8c3f23f69b120796742f02e212b93f0ad`.
With only Windows system tools on PATH and isolated user directories,
fresh setup took 99.84 seconds. Setup finished the previously failed
profile in 9.11 seconds. Both profiles rejected swapped discs, then
booted Disc 1 and Disc 2 natively on Vulkan at 486 MHz with zero
ordinary interpreter fallback. The new modules matched the earlier
replay module's executable and data sections byte for byte. The
compiler crash did not recur in these runs. Source tests cover the
automatic serial retry and a second failure.

#### Dock elevator and Heliport

The updated stage replayed 6,456 controller fields through the Dock
elevator, Heliport introduction and return to steering at 1× on
Direct3D 11. The compositor used the 165.003 Hz display mode.
It submitted 5,302 original frames and 4,218 supplemental renders.
The replay advanced from story progress 6 to 18 at 486 MHz, kept
the card fixture byte for byte and exited with zero ordinary
interpreter fallback.

After the second cinematic returned to Heliport, supplemental
rendering resumed within four originals. Over the remaining 304
originals it delivered 526 extra renders and 164.01 submissions/s
at 100.01% guest speed. The submission gaps reached 6.28 ms at p95
and 18.19 ms at maximum. The first return took 587 originals to
resume extra renders. This matches the observed delay before the
playable actor and geometry passed the readiness checks. The
largest submission gap crossed the first cutscene return. The
compositor waited 5.400 wall seconds between originals separated
by 5.405 guest seconds. These are compositor submission counts.
This run did not measure physical scanout.

The rebuilt producer repeated the route twice with a single input
sequence starting at the first field after restore. One pass
disabled supplemental capture from boot. Both passes kept 4,986
original-frame guest timestamps in exactly the same order and
matched all 11,370 sampled controller, actor, health and camera
observations through the shared interval. All four cutscene and
gameplay transition ticks matched. Both preserved the card
fixture, ended at story progress 18 and shut down natively.

The originals-only pass drew zero extras. The preview submitted
4,465 and resumed within four originals after the second return.
That steering interval reached 163.82 submissions/s against
59.99 in the control. The first cutscene return held the same
original for a 5,438.77 ms guest interval in both runs. The
compositor's corresponding gaps were 5,442.38 ms with the
preview and 5,448.36 ms in the control. The trace measures a
hold in the original frame supply through this transition.
It does not measure physical scanout. The private stage index SHA-256 is
`0acf41cc26cb5913d2b4f05bd848d214d268f79ab7440175b147e0854e01ff3f`.

#### Audio through both Heliport handoffs

A repeat on the same stage restored the same checkpoint and
replayed both paths at 486 MHz with Windows Cubeb audio enabled
at the private probe volume. All 4,986 original-frame timestamps,
11,370 controller and gameplay observations and four transition
ticks matched again. The preview submitted 3,978 extra renders.
It reached 164.02 submissions/s after the second return, against
59.98 in the originals-only control.

Two overlapping 48 kHz process-loopback captures covered both
cutscenes, both Heliport returns and the first part of the final
steering interval. Across 106.26 seconds in the control and
106.30 seconds in the preview, the recorder found no gaps,
reversed timestamps or flagged discontinuities among 10,625 and
10,630 selected packets. The audit excluded the final 1.5 seconds
before the last presented original to leave room for recorder
teardown. It did not check stream shutdown. The game's 32,028 Hz
DSP dumps matched byte for byte over 116.61 aligned seconds,
using one offset of 2,136 sample frames for the different
initial boot durations. Both runs preserved the save and shut
down natively with zero ordinary interpreter fallback.

#### Cutscene timing on the readback diagnostic build

The Windows Direct3D 11 build with the larger timing trace replayed
the same Dock and Heliport route at 486 MHz. The preview and
originals-only runs matched all four cutscene entry and return ticks
and all 11,840 recorded input and state polls. Each submitted 5,303
originals. The preview added 4,703 renders, including 436 during the
first elevator scene and 3,170 during the second.

Through the last original before gameplay returned, the two scenes
averaged 48.75 and 149.86 offscreen submissions/s in the preview, at
99.743% and 100.006% of original game speed. The first scene began
with a 2.24-guest-second interval between originals in both runs.
The wait before each gameplay return also matched in guest time.
The preview's second-scene maximum submission gap was 84.99 ms
through the last cutscene original.

The 84.99 ms gap occurred on entry to the second scene, between the
same two original frames as the control's 78.96 ms gap. The game
scheduled those originals 83.42 ms apart in both runs, and the source
published them 83.47 ms apart in the preview and 83.40 ms apart in the
control. The preview held supplemental rendering for that interval.
Its staging-texture map overlapped the source gap by 0.51 ms.

The complete aligned 116.71-second DSP overlap matched byte for byte.
Process loopback covered 106.26 seconds in the control and 106.33
seconds in the preview with no packet discontinuities or gaps over
2 ms. Both runs preserved the card fixture and exited natively with
zero ordinary interpreter fallback. This check measured offscreen
submissions. The stage index SHA-256 is
`dafaf05acb202a4ec68ec3f5a8f3a012d5b44e1e50682ffd19fa1501b660d390`.

Two fullscreen replays then captured the second elevator scene on the
primary 2560 × 1440, 165.003 Hz display. Windows Graphics Capture
observed 115.86 distinct picture changes/s with supplemental rendering
and 50.99 with original rendering across the same 8.49 guest seconds.
Game speed was 99.956% and 100.003%, respectively. All 294 comparable
supplemental crops differed from both neighboring originals. The
preview's longest measured capture gap was 27.61 ms. G-SYNC was active
on all 17 surface probes in each interval, with 11 preview probes and
15 control probes also confirmed foreground. The preview capture had
355 markers sharing unresolved timestamps, so the timed picture rate
is lower than its 161.24 submissions/s. The two runs matched all
11,840 input and game-state polls and shut down natively.

#### Primary-display capture after the second Heliport return

A separate Windows Graphics Capture run sampled the visible
2,560 × 1,440 borderless window on the primary 165.003 Hz display.
Over 5.10 seconds after the second return, it observed 798 of
837 marked submissions and 156.18 distinct picture changes/s at
100.04% guest speed. Capture intervals reached 12.12 ms at p95
and 24.24 ms at maximum. All 469 supplemental crops with both
surrounding originals available differed from both originals.
The replay again matched the originals-only run's 11,370
controller and gameplay observations and shut down natively.

The capture tool had the preview window above the desktop,
while another window retained foreground focus. The driver
reported VRR inactive on all 11 probes in the measured interval.
This verifies visible high-refresh output in that configuration.

The foreground repeat used the same package, monitor, controller
sequence and original 486 MHz clock. The preview switched from
fixed presentation to tearing-permitted presentation after the
driver enabled G-SYNC. The game owned the foreground during all
793 verified capture observations. All 11 surface probes in the
second return interval reported active G-SYNC.

Over 5.10 seconds after the second return, the compositor averaged
163.63 submissions/s at 100.06% game speed. Windows Graphics
Capture observed 792 of 836 marked submissions. It assigned the
same timestamp to some different pictures. DXGI media statistics
confirmed 716 consecutive refresh intervals with a picture change,
including 210 pairs with tied capture timestamps. The verified
intervals measured 6.06 ms median, 6.18 ms p95 and 10.52 ms maximum.
Another 75 captured pairs had no confirmed consecutive refresh
interval. Keep the interval distribution scoped to the verified
sample. All 4,986 original timestamps and 11,370 input and
gameplay observations matched the originals-only replay.

The display checker reports DXGI intervals with
`--correlate-refreshes` when the compositor trace includes its
QPC frequency. It requires both pictures to match adjacent
refresh counts with their own direct QPC readings. The
Windows Graphics Capture cadence continues to use independent
capture timestamps.

## Preview worker objects

After building the pinned Release runtime with Ninja, use the same x64 MSVC developer shell and Ninja executable. From the project root run

```powershell
python scripts/build_preview_worker.py .local/sources/ModernGekko/vendor/dolphin .local/build/runtime .local/build/worker-boot
```

Use a new output directory for each build. The script reads nine translation units, the FIFO player header and two Direct3D headers from the locked RecompCore commit, patches a temporary copy and reuses the trusted build's compiler, include paths and ABI flags. It leaves the normal runtime checkout and object files untouched.

Start with a clean runtime build matching `dependencies.lock.json`. Old incremental libraries can contain incompatible decoder objects even after restoring the source. Regenerate the shader seed if the runtime cache revision changes.

The Direct3D worker imports the shared textures from the compositor on the same adapter. A failed import disables that transfer path. The game producer keeps its own graphics backend.

The worker objects handle replay geometry, the live FIFO request, in-memory stream setup, active reader exit and Direct3D device creation and shutdown. The worker requests feature level 10.0 to match its generic shader cache. Keep the shared video backend, shader cache and Vulkan objects from the configured runtime. Only the worker uses these Direct3D replacements. Never link them into the game producer.

For a private integration build, add `--link` to the command above. All worker replacements build from source. No precompiled replay directory is needed. The link uses the configured runtime's launcher, automation, netplay and runtime libraries from Ninja's expanded Release link rule. It writes a separate `worker.exe` in the new output directory. Keep it alongside the matching runtime dependencies in the local preview only.

The worker accepts a single game root for metadata and boots only the supervised live graphics stream. The game producer retains the alternate disc. A worker cannot substitute for the normal game runner. See [worker verification](PURSUIT-PLAYTEST.md#live-replay-worker).

## Preview producer objects

Use the x64 MSVC and Ninja environment described in [worker build](#preview-worker-objects). The producer and worker each need their own new output directory.

```powershell
python scripts/build_preview_producer.py .local/sources/ModernGekko/vendor/dolphin .local/build/runtime .local/build/producer --link
```

The script builds the pinned runtime translation units listed in
`scripts/build_preview_producer.py` and a local texture snapshot
helper. Only the helper uses AVX2. The pixel pipeline also uses Vulkan
headers and allocator includes from the Dolphin checkout. Omitting
`--link` compiles the objects alone. Linking uses the configured
runtime libraries and produces a separate `moderngekko-run.exe`.
No precompiled preview objects are needed.

Configure and build the pinned Windows runtime from the current
patch stack before linking the preview producer. The producer
links ModernGekko launcher and automation objects from that build.
For example, an older build can boot and accept ordinary commands
while rejecting the paused `pad_sequence` resume command. The
producer uses the runtime profile for JIT routing. The opt-in
preview selects deterministic FIFO processing for its dual-core
producer without writing to Dolphin.ini. The camera and controller
traces target USA revision 0. Keep these binaries separate from
the installed launcher and standard runtime.
[Producer testing](PURSUIT-PLAYTEST.md#release-runtime)

To collect an originals-only control with the same preview producer, set
`TSOB_QA_NO_CAPTURE_FROM_TICK` in the producer process to the first guest
tick to exclude from capture. Use `0` for the entire run. The producer
logs the boundary and keeps decoding, simulating and publishing original
frames. Check that the compositor submits no supplemental frames in the
selected interval before using the trace as a control.

## Staged Windows launcher validation

The private Windows stage `0.1.4-dev.7e90b8c` includes the preview
startup recovery. All 10,717 indexed files matched. The package index
SHA-256 is `6bcf6abf002e06019bc1d3eec71cab4c35614a4332176395259889d310abccc4`.
The native binaries matched the earlier `da871ca` stage byte for byte.
Six regenerated generic shader cache files had the same keys and
shader bytecode in a different record order.

The packaged manifest's Setup command prepared both USA revision 0
discs from a fresh non-ASCII path with a Windows-only PATH. Setup took
68.22 seconds. The 2.42-second repeat reused the module and preserved
the requested configuration. Packaged Play reached 196 native presents
on Disc 1 and 203 on Disc 2 at 486 MHz. Preview on the 59.978 Hz display
selected original rendering and reached 202 native presents.

A fault test ended the real compositor after its ready signal while a
stub held the preview producer at zero frames. The packaged launcher
then started the original renderer through the same automation
directory and reached 105 native presents on Disc 2. All four native
boot checks exited normally with zero ordinary interpreter fallback.
Managed installation and upgrade still require the release ZIP.

The follow-up stage `0.1.4-dev.ec8b80c` replaced the preview producer
with the full rebuild from `d04aea6`. All 10,717 indexed files matched,
and the package index SHA-256 is
`ddf062547c6dffa7d12e54a64be07496adb66ca98fb30a463bccd420c44cf1c5`.
With fresh test profiles pointing to the previously prepared disc
modules, packaged Play ran 205 native framebuffers on Disc 1 in
original mode and 189 on Disc 2 with the 165.003 Hz offscreen preview.
Both runs used Vulkan at 486 MHz and exited normally with zero
ordinary interpreter fallback. The offscreen target did not exercise
the physical display or variable refresh.

The monitor-selection stage `0.1.4-dev.monitorqa` matched all 10,717
indexed files. Its index SHA-256 is
`a4c3c351b6bd4eafc2c3e09ebfed686ddb5bbc39d7c57569e4ff98131b377538`.
The standalone compositor resolved the active display by name and
saved position, fell back to the primary for absent displays, and
refused a simulated refresh change between probing and window creation.
The hidden window had a 784 × 585 client area, and borderless
fullscreen matched the selected 1,600 × 900 desktop at 59.978 Hz.
Packaged Play requested that display and produced 185 native
framebuffers on Disc 1 using the original renderer. The same stage
reached 182 on Disc 2 with the 165.003 Hz offscreen test schedule.
Both runs closed normally at 486 MHz with zero ordinary interpreter
fallback. Physical secondary-display and variable-refresh coverage
remain open for this build.

The byte-identical original renderer from that stage also completed
the complementary timing samples. Two 24-second runs per checkpoint
used 1×, normal priority, separate CPU and video threads, Cubeb and
the 486 MHz clock. Vulkan Ocelot sustained 99.71% and 100.12% guest
speed, with maximum VBlank intervals of 29.243 ms and 36.123 ms.
Direct3D 11 Tower A sustained 100.25% and 100.12%, with maximum
VBlank intervals of 22.309 ms and 19.919 ms. All four used native
dispatch with zero ordinary interpreter fallback and had continuous
Windows loopback samples. Together with the earlier Direct3D 11
Ocelot and Vulkan Tower A tests, this covers both checkpoints on
both backends using the same original-renderer binary.

The subsequent `0.1.4-dev.launcherqa` stage added the private frame-rate
setting. All 10,717 files and the official RecompLauncher manifest
schema checked out. The package index SHA-256 is
`5ebe7b34bad5e5095f74ea6304d995b1b827180551912d2894fb7f6b551daac8`.
The manifest's Play command kept original rendering with the setting
off and fell back to it with the setting on at 59.978 Hz. The same
command with the setting on selected the preview at 165.003 Hz
offscreen. The three runs reached 182, 180 and 181 native framebuffers,
respectively, with the 486 MHz guest clock, normal shutdown and zero
ordinary interpreter fallback. Each run preserved the saved setting.
This verifies the command and config handoff. Desktop and Big Picture
UI coverage remains separate.

## JIT register flush preview

The preview producer skips the flush call for registers whose values
are already in their default locations and have no host binding.
The register checks still run, and every register requiring a write or
unbind uses the existing path.

At 1× Vulkan with a 165.003 Hz offscreen target, the first two restored
Tower A frames took 269.81 ms in the control and 258.47 ms in the trial.
In reverse order the control took 292.02 ms and the trial 274.69 ms.
Each pair matched all 1,621 selected guest frame intervals, 1,642 or more shared
actor and camera observations, and selected Windows audio packet
timestamps without gaps. Sustained submissions varied with run order.
The full producer rebuild took 282.27 ms through the first two restored
frames. It matched 1,621 guest intervals and 1,642 actor and camera
observations at 100.02% game speed and 154.60 offscreen submissions/s.
All 2,714 selected loopback packets passed the timestamp check.

The rebuilt producer and staged control also cleared Ocelot and
entered the same victory cutscene. Both ran Direct3D 11 at 1× with
one worker and a 119.880 Hz offscreen schedule. The same field-aligned
controller sequence matched all 1,439 selected guest ticks and all
497 shared actor checksums. Camera checksums matched in 477 of 497
observations, and the compositor held poses at the same room change.
The control and rebuild ran at 100.012% and 99.990% game speed with
77.50 and 77.51 offscreen submissions/s respectively. Neither sample
had a selected loopback timestamp gap. Both processes closed normally
with zero ordinary interpreter fallback.

A guest-tick comparison matched the game camera checksum, player
identity, health, actor checksum and controller values at all 3,468
shared controller polls. The 20 camera differences above occur in
frame-sequence samples read on the video thread, which are separate
from the guest-tick measurements.

The stock final-pursuit replay from the earlier bridge checkpoint
ran the same 1,291 controller fields used in the archived clear.
It finished with 31 health and story progress 345. The checkpoint
was about 2,774 guest fields earlier than the archived input start.
The command dispatch intervals agreed to within 1 ms with the
successful packaged replay. The original late checkpoint is
missing from the archives checked.

### Cold Vulkan pipelines in Ocelot's victory

On the exact staged Vulkan producer, the field-aligned Ocelot
replay ran with two workers and a 165.003 Hz offscreen schedule.
In a fresh profile, one synchronous pipeline build took 879.35 ms.
The surrounding frame interval exceeded its guest duration by
800.62 ms. The originals-only and classified previews reproduced
the same pipeline miss with less delay. Reusing just the local
Vulkan driver pipeline cache reduced the excess to 6.57 ms. That
cache stayed in the local test profiles.

The classified run identified three generic back-face-culled
triangle-strip pipelines in the victory scene. The preview prepares
these depth and blend variants during its existing Vulkan warmup.
The draw still requires an exact fallback key match. A broader
trial included two pipelines seen immediately after the checkpoint
restore. That trial recovered game speed and reduced the restore
delay, but the existing speed guard retired capture a second time
during combat. The package for this trial kept the victory variants.

Against the classified preview, the victory-only warmup reduced the
two cutscene overruns from 139.31 ms to 6.99 ms and from 264.13 ms
to 1.91 ms. Both runs retired combat capture once under speed
pressure. The warmed run sustained 99.85% game speed and 101.92
offscreen submissions/s. The 634 ms excess during the restored
combat frame and physical display pacing remain open.

All runs reached the victory scene with the same 1,530 original
intervals and 3,444 matched guest-tick camera, player and input polls.
The final trial kept the original 486 MHz clock, exited normally
with zero ordinary interpreter fallback, and passed the selected
3,587 Windows loopback packet checks.

The private Windows package `0.1.4-dev.621edb0` included the
verified preview producer. All 10,717 indexed files and the staged
manifest schema passed verification. The package index SHA-256 is
`92509ab094b620eca832a9071cee69499d3125e796062a2715d52427ed430e92`.
Normal Play selected the preview from the saved frame-rate setting
and reached 181 Disc 2 framebuffers on the offscreen 165.003 Hz
schedule. The boot ran at 486 MHz and shut down normally with zero
ordinary interpreter fallback.

### Restored gameplay after a slow capture startup

In two cold Ocelot tests with the broader pipeline warmup, capture
restarted 0.817 guest seconds after a measured slow startup. The
originals-only recovery window qualified for an early retry. The
next recording spent three consecutive startup windows below 93%
of game speed. FIFO decoding and the overlapping wait each covered
over 0.2 seconds. The trace recorded zero pipeline creation during
that failure.

A stream that retires after a short, measured slow startup now
waits for the full 1.6-second initial delay and a fresh steady-clock
window. The existing repeated-failure backoff and other recovery
paths retain their thresholds. This allows the preview to prepare
the two checkpoint pipelines as well as the victory pipelines.
The normal renderer keeps its existing shader startup path.

Two cold 1× Vulkan replays cut the restored-frame overrun from
633.98 ms in the prior stage to 128.36 and 126.25 ms. Capture
rearmed after 2.40 and 2.49 guest seconds and continued through
the fight until the normal victory transition. Both runs matched
the prior 1,530 original intervals and 3,444 guest-tick polls.
Game speed held at 99.94% and 99.90%, with 99.36 and 99.04
offscreen submissions/s across the full window. The prior stage
reached 101.92 submissions/s in the same window and recovered
capture sooner after the checkpoint. Both new runs passed the
selected Windows loopback packet checks and shut down normally
with zero ordinary interpreter fallback.

The rebuilt producer also passed the Vulkan Tower A restore at
100.07% game speed and 158.43 offscreen submissions/s. Its first
two restored intervals took 260.66 ms, compared with 282.27 ms in
the earlier run. All 1,621 original intervals and 3,248 guest-tick
camera, player and input polls matched that run. All 2,707 selected
Windows loopback packets passed, and the producer shut down normally
with zero ordinary interpreter fallback.

The resulting Windows stage `0.1.4-dev.660824b` matched all 10,717
indexed files and passed the official launcher schema. Its index
SHA-256 is
`3621a1b20b3c2bb16ea415ed262ccda9baf83e441d5c6f9a7802d31e13afa90b`.
Normal Play selected the saved preview mode on the synthetic
165.003 Hz schedule and reached 181 Disc 2 framebuffers at 486 MHz.
The test preserved the setting and exited normally with zero
ordinary interpreter fallback.

The same stage then passed the story door replay with the saved
high-refresh setting enabled. It mounted Disc 2 automatically,
retained the 29,340-byte file table, and reached Tower A at story
progress 209 after 2,422 additional native framebuffers. Mei Ling
wrote a separate save. A fresh Disc 2 process loaded that save and
accepted steering. Both card files retained their exact bytes.
The two offscreen runs submitted 1,474 and 920 supplemental
renders respectively and exited normally at 486 MHz with zero
ordinary interpreter fallback.

The v0.1.2 and v0.1.3 test journals confirm that both releases
cleared the final pursuit from the same archived checkpoint.
Only the later score checkpoint still exists. On the current
stage, a controller-only stock run advanced from the surviving
bridge checkpoint by 39.54 guest seconds. It saved a replacement
test checkpoint about 6.6 guest seconds before the old winning
input began, at progress 345 with 19 life. The run retained the
486 MHz clock and exited normally with zero ordinary interpreter
fallback.

A fresh process loaded that test checkpoint, advanced to the old
input window and ran the archived terminal inputs. It remained at
progress 345 with two life after 1,788 native framebuffers and
exited normally. The current build's final encounter clear remains
unverified.

### Post-Raven Codec on the packaged preview

The same package ran the Disc 2 post-Raven conversation on Direct3D 11
at 1× with the saved preview mode enabled and a 165.003 Hz offscreen
target. The opening, late dialogue and warehouse return matched the
reference image checks, with distances of 5.99, 5.24 and 4.15 against
a limit of 15. The game accepted steering after the call and preserved
the card file. The process used native dispatch at 486 MHz, exited
normally and reported zero ordinary interpreter fallback.

The 120.92 guest seconds between the two Codec samples ran at 100.00%
of original speed. The compositor submitted 7,245 original intervals
and zero supplemental renders in that window. Supplemental rendering
resumed about 1.18 guest seconds after the warehouse transition.
The 24.01-second window through the return ran at 99.95% game speed.

Guest DSP capture contained signal in 265 of 269 one-second chunks.
Against the previous stock release's capture, 257 of 268 aligned full
seconds matched byte for byte, including an uninterrupted 199 seconds.
The differences covered six seconds during the call and five seconds
near the end of the capture. Host audio output was disabled, so this
test leaves audible output and device pacing unverified.

### Preview startup with a reused automation directory

A fault test reused a status file from an earlier process with a
nonzero frame count. It stopped the real offscreen compositor after
startup and before the test producer rendered. The prior packaged
launcher treated the stale count as evidence that gameplay had started
and failed to recover.

The supervisor now waits for a fresh status file and remembers when
the current producer reports a frame. With the revised supervisor and
the same staged binaries, the injected failure started the original
Disc 2 renderer in the same automation directory. It reached 104
native presents at the original clock and shut down normally with zero
ordinary interpreter fallback. The regression tests also cover the
case where the current run rendered a frame before its counter reset.

The rebuilt Windows stage `0.1.4-dev.a5f4e2e` passed the launcher
schema and all 10,717 file checks. Its package index SHA-256 is
`23f6c07c13d08a90789f67edbd8d82c00b3d3b5aeda6eb257187e98d1ebb841d`.
The staged supervisor recovered from the injected failure and reached
117 native presents on Disc 2. With the same stale-status fixture and
no injected failure, normal Play selected the saved preview mode at
165.003 Hz offscreen and reached 190 native framebuffers. Both tests
exited normally with zero ordinary interpreter fallback.

### Startup movie on the packaged preview

Three fresh Disc 1 profiles used the current package at 1× Direct3D 11
and the original 486 MHz clock. The original renderer and the preview
each played over 77 guest seconds of the startup movie, with 2,271
and 2,270 new framebuffers in their sampled windows. In the preview's
165.003 Hz offscreen run, the median interval between original
framebuffers was 33.367 ms. The compositor submitted zero supplemental
renders during the movie. All 101 aligned whole seconds of guest DSP
audio matched the original-renderer capture byte for byte.

With the saved startup movie skip enabled, the preview returned to
the title stage about 3.75 guest seconds after the movie was first
observed. All three sessions used native dispatch with zero ordinary
interpreter fallback and exited normally. The two unskipped samples
ended during the movie. Host audio output was disabled. These tests
measure the guest framebuffer cadence and DSP signal in the sampled
window.

A separate unskipped replay on the same packaged preview completed the
movie and returned to the title stage without controller input. The
sampled movie spanned 241.425 guest seconds in 241.469 wall seconds.
The compositor recorded 7,177 original intervals with a 33.367 ms
median and no supplemental renders. Guest DSP audio again matched
all 101 aligned whole seconds available from the original-renderer
control. The title stage remained active through the final 20 samples.
The run used the 486 MHz clock and shut down normally with zero
ordinary interpreter fallback.

### Preview FPS title preference

Preview Play reads the saved `show_fps_in_title` option. When enabled,
the counter reports successful presents per second with original and
supplemental counts. The controller port 4 indicator works with either
setting. A hidden Windows compositor check confirmed both title modes
and the port 4 indication and reset. Physical scanout requires a
separate measurement.

### Matching the final pursuit approach

The staged Windows package `0.1.4-dev.a5f4e2e` ran the same 1,291
controller fields from a surviving Disc 2 pursuit checkpoint in
standard Vulkan and in the 165.003 Hz offscreen preview. Both kept the
486 MHz clock, went from 47 to 43 life and stayed at story progress 345.
Both preserved the memory card and shut down normally with native
execution and zero ordinary interpreter fallback.

From the first restored picture, the preview submitted 1,315 original
and 1,842 supplemental renders in 22.406 wall seconds, at 140.86
submissions/s and 97.84% of original guest speed. Two single-field
intervals took 278.88 ms after the restore and 240.48 ms during the
pursuit. For the latter, the compositor spent 240.13 ms waiting for
the next original and completed the eventual submission in 0.09 ms.
The test ran with host audio output disabled. A winning controller
replay, source-side attribution of the long wait, and physical display
pacing remain open.

### Source stalls after the pursuit checkpoint

Two instrumented offscreen Vulkan replays used the same staged
producer and pursuit inputs. The second copied only the first
profile's Vulkan driver pipeline cache. The first restored
single-field interval between source timestamps took 328.01 ms with
the fresh cache and 277.75 ms with the reused cache. Recorded
pipeline creation occupied 26.21 and 7.75 ms, respectively. Other
timed scopes overlapped those intervals, leaving 280.19 and 251.31 ms
outside all measured scopes. The separate 240 ms presentation gap
during the pursuit did not recur in those two runs.

Another pass with the reused cache sampled thread CPU counters
without suspending the producer. It saw a 277.55 ms source interval
after restore. Across 260.34 ms inside that gap, the two most active
producer threads accrued 109.38 and 62.50 ms of CPU time. Thread
names were unavailable in the samples. The largest later source
interval in that run was 60.68 ms and overlapped the asynchronous
command packet resolver throughout. The overlap alone does not
identify the source of the delay. All three runs ended at progress
345 with 43 life, zero ordinary interpreter fallback and normal
shutdown. Host audio was disabled.

### JIT work during the pursuit restore

CPU instruction sampling on a rebuilt producer reproduced the
restore gap at 285.29 ms. The symbol map was linked with that
diagnostic executable. Its code section differed from the staged
producer. The active samples included PowerPC block analysis,
register-cache checks, code emission and block linking.

Compilation profiling measured 3,778 calls at 3,759 distinct guest
entry addresses during the first restored field. Those calls
occupied 98.85 ms of a 304.20 ms source interval in the first
control replay. Code emission accounted for 75.51 ms within the
compilation time. The measurements leave part of the gap outside
the instrumented compiler and renderer scopes.

The preview now combines the register constraint checks in one
reduction. It still detects any active constraint. With the same
saved Vulkan driver cache, two before/after replays in opposite
orders measured 118.17 and 108.07 ms of compilation across the
first two restored intervals in the controls, and 105.93 and
98.35 ms with the new check. The first source interval fell from
304.20 to 288.28 ms and from 282.82 to 280.00 ms. All four matched
the first 1,315 original-frame guest timestamps and 2,628 shared
controller observations, including the recorded health and actor
state. They shut down normally with zero ordinary interpreter
fallback. The measurements used rebuilt diagnostic producers at
165.003 Hz offscreen with host audio disabled. The remaining
restore delay and the completed encounter still need validation.

The producer built with the repository patch and without JIT
timing instrumentation also matched all 1,315 guest timestamps and
2,628 controller observations against both controls. It submitted
1,823 supplemental renders over the full run and exited normally
with zero ordinary interpreter fallback.

### Staged preview launch and Vulkan fullscreen

The preview now removes an unconsumed shutdown request after its
producer exits. In a Windows fault-injection test, the compositor
closed during startup and the producer returned a graphics startup
error before consuming the request. The previous launcher left it
for the original renderer, which exited before producing a frame.
With the cleanup, the original Direct3D 11 runtime reused the same
automation folder, produced 86 framebuffers on Disc 2, and shut down
normally with zero ordinary interpreter fallback. The supervisor
regression test also verifies that player automation commands survive.

The local Windows build `0.1.4-dev.d923f7e` includes the current
preview producer, compositor and launcher controls. Its 10,717
indexed files and official RecompLauncher manifest schema passed
verification. The package index SHA-256 is
`65341d1a91c5399d659d64dec2201bdd137bbac7f13394f63e0cdf3e59a4ad1a`.

At the original 486 MHz guest clock, the manifest's Play command
reached 186 native framebuffers on Disc 1 with the preview off.
With it on, the 59.978 Hz display took the original-renderer
fallback and reached 181. The saved preview setting selected the
preview for Disc 2 at a synthetic offscreen 165.003 Hz and reached
185 framebuffers. The tests used an isolated profile with only
Windows system tools on PATH, preserved the settings and exited
normally with zero ordinary interpreter fallback.

Three native Vulkan Disc 2 launches used 1× internal resolution
on a separate Windows desktop. Both explicit borderless fullscreen
from desktop mode and Automatic from Big Picture filled the selected
1,600 × 900 monitor from origin (0, 0). Automatic in desktop mode
opened a 1,536 × 789 client at (32, 53). The runs reached 131 to 141
native framebuffers and shut down normally at 486 MHz without
ordinary interpreter fallback. This checks window geometry on the
local Windows configuration. Host audio was disabled and physical
scanout pacing remains unverified for this stage.

The same stage replayed the final pursuit approach offscreen with
one worker at 119.880 Hz and two at 165.003 Hz. From the first
restored picture, the profiles delivered 112.03 and 143.22
submissions/s, respectively, at 99.10% and 99.09% of original
game speed. They rendered 1,167 and 1,863 supplemental pictures and
matched all 1,318 shared original guest timestamps and 2,634
controller observations. The largest intervals between original
submissions were 283.45 and 291.17 ms at checkpoint restore.
Both runs preserved the memory card and ended at progress 345 with
43 life and zero ordinary interpreter fallback. The encounter clear
and physical refresh checks remain open.

### Preview archive install and repair

A private test ZIP of the exact `0.1.4-dev.d923f7e` stage matched
all 10,717 indexed files. Its SHA-256 is
`2bbcba8edab73e3c0b3a112b8f154564d05158bf5d79ef2528f908bb933148dd`.

The RecompLauncher beta 68 installer component fetched the ZIP
over loopback, verified its digest and discovered Easy Setup on a
fresh install in 50.58 seconds. Updating from v0.1.2 took 92.39
seconds. The installer verified all 10,717 files and preserved
four player fixtures. Both tests used isolated profiles on the
existing Windows account.

Fresh Easy Setup ran with Windows system tools on PATH and built
one shared native module from two USA revision 0 discs in 138.25
seconds. Repeat setup took 2.75 seconds. Play detected a
deliberately damaged test copy of the Disc 2 executable in 0.25
seconds. Repair took 14.31 seconds and preserved the original
module, player settings and memory-card fixture byte for byte.

After repair, the installed original renderer reached 126 Disc 1
framebuffers in Direct3D 11, 130 Disc 1 framebuffers in Vulkan,
and 130 Disc 2 framebuffers in OpenGL. Installed Play also selected
the saved preview mode and reached 186 Disc 2 framebuffers at
165.003 Hz offscreen. The boots ran at 486 MHz and shut down
normally with zero ordinary interpreter fallback.

### Ending and cleared-save restart on the updated stage

The exact `0.1.4-dev.d923f7e` package ran from the surviving
post-pursuit checkpoint at progress 347 through the ending and
credits. The score image matched its reference within a distance
of 1.02. Play wrote a new 24,640-byte cleared-game save after
1,394.29 guest seconds in 1,409.28 wall seconds. A fresh Disc 2
process loaded it and reached the difficulty screen with 0.928
text overlap. Both memory-card files retained their exact bytes
through restart. Both runs used the original 486 MHz guest clock
and shut down normally with zero ordinary interpreter fallback.

The ending compositor recorded 70,746 original and zero
supplemental submissions at a synthetic offscreen 165.003 Hz.
Two source intervals around 409 and 414 guest seconds after
restore took 6.08 and 6.62 wall seconds for one guest field each.
Corresponding submission intervals were 6.07 and 6.62 seconds.
The earlier stage replay from the same checkpoint had no gaps
above three seconds. Installer and module-build checks overlapped
part of the updated replay. Repeat the affected segment in
isolation before attributing the stalls to the runtime or the
competing work. This run used no host audio output. The final
encounter clear remains a separate check.

An isolated rerun of the first 435 guest seconds matched all
25,071 original guest timestamps against the earlier run. At the
two six-second stalls, source intervals were 17.06 and 16.81 ms.
The respective offscreen submission intervals were 12.26 and
18.12 ms. The earlier stalls overlapped a Disc 2 cache repair and
a separate Direct3D 11 boot. They did not recur in this replay.

Intervals over 100 ms that advanced at most two guest fields
fell from 11 to four. The longest remaining source interval was
647.08 ms at 2.82 guest seconds after restore. Its corresponding
compositor submission took 0.15 ms. The isolated replay preserved
the card and shut down normally with zero ordinary interpreter
fallback. This narrows the remaining investigation to the early
source delays and leaves performance under contention open.

A shorter diagnostic replay reproduced the 2.82-second hitch
as a 343.70 ms source interval. Vulkan pipeline creation occupied
327.05 ms of that interval, overlapping the FIFO decode and swap
wait. Reusing only the first run's Vulkan driver pipeline cache
reduced the matched interval to 21.21 ms, including 5.25 ms of
pipeline creation. The two runs matched 501 original guest
timestamps. Their first restore intervals remained 270.35 and
261.37 ms, respectively. The copied cache stayed in private QA
storage. The cold pipeline still needs to be identified before
changing startup compilation.

The slow pipeline uses the three-texture-coordinate generic
shader with early depth, back-face culling, and additive
source-alpha blending. The Vulkan preview now adds that exact
key to its existing startup warmup. A fresh-cache trace measured
333.48 ms of pipeline creation inside the matched source interval
in the control. With the new key, that pipeline compiled in
343.42 ms during startup and the matched interval fell from
349.41 to 19.87 ms. A build from the repository patch without
diagnostic overrides repeated the test at 16.08 ms and matched
502 original guest timestamps against the control. It preserved
the save and shut down normally with zero ordinary interpreter
fallback. The first restore interval still took 267.68 ms. The
checks used 1× Vulkan at 165.003 Hz offscreen with audio output
disabled.

A 100-guest-second replay found two later cold Vulkan fallback
misses at 71.17 and 84.85 seconds. The first used an additive
three-texture-coordinate variant with depth testing enabled
and depth writes disabled. The second used back-face culling with color
writes disabled, in zero- and five-coordinate variants. The
startup warmup now includes those three exact keys. The normal
shader lookup still requires a matching key.

The rebuilt producer with no diagnostic overrides reduced those
source intervals from 140.54 and 257.22 ms to 17.79 and 18.21 ms.
All four replays matched the same 5,538 original guest timestamps.
After the first restore interval, the longest gap spanning one or
two guest fields was 42.20 ms in the final run. The initial restore
still took 264.00 ms. The run used 1× Vulkan with a synthetic
165.003 Hz offscreen target and host audio disabled. It preserved
the card and exited normally with zero ordinary interpreter
fallback.

### Packaged ending warmup and pursuit regression

The private Windows stage `0.1.4-dev.3d53f14` passed the official
RecompLauncher manifest check and all 10,717 indexed file checks.
Its package index SHA-256 is
`00f5697d56c5cac688562adefaadda9cc1a26cd06d61f785d398121ea82d6bab`.
The original runner, worker, compositor and Play scripts matched
the prior stage. Normal Play selected the saved preview option
and reached 186 native Disc 2 framebuffers on the synthetic
165.003 Hz offscreen schedule.

The staged Vulkan preview replayed the final pursuit approach at
143.856 Hz and 165.003 Hz offscreen, with two workers at each rate.
Both ran at 99.09% of original game speed and matched the prior
stage across 1,321 original guest timestamps and 2,640 controller
observations. The runs delivered 126.40 and 141.97 offscreen
submissions/s, with 1,489 and 1,835 supplemental renders,
respectively. The earlier 165.003 Hz run measured 143.22
submissions/s over the matched interval. The current runs had
first-restore source gaps of 298.23 and 295.65 ms. After that
initial gap, their largest source intervals were 47.25 and
44.76 ms. Both preserved the card, reached the same health and
story progress, and shut down normally with zero ordinary
interpreter fallback at 486 MHz. Host audio was disabled. The
encounter clear and physical display validation remain open.

### Disc 2 Game Over and Continue

The exact `0.1.4-dev.3d53f14` package restored the same late
pursuit checkpoint on original Vulkan and on the 165.003 Hz
offscreen preview. The same controller sequence took health
from 19 to six. Both runs reached Game Over through normal play,
accepted Continue, and returned to the Escape Route at story
progress 338 with 100 health. The preview submitted 311 originals
and 509 supplemental renders beginning at the room return.

A fresh preview Play process loaded the checkpoint written after
Continue. It produced 283 original submissions and registered
286 full-left controller polls. Both Continue runs and the reload
kept the 486 MHz guest clock, preserved the memory-card fixture,
and exited normally with zero ordinary interpreter fallback.
Host audio was disabled. The test verifies recovery from Game
Over and leaves a final encounter clear unverified.

### Fixed-refresh VSync in preview Play

The preview compositor now reads the saved VSync choice in
`user/Config/GFX.ini`. On uses synchronized presents on fixed refresh.
Off uses interval zero without requesting tearing on fixed refresh.
A missing or invalid value retains synchronized fixed-refresh
presentation. Driver-approved variable refresh still uses the
existing DXGI tearing-permitted path. A driver rejection falls back
to synchronized presentation.

Two hidden Windows Play sessions used the real 165.003 Hz primary
output with fixed-refresh mode forced for this check. The saved
On and Off choices selected sync intervals one and zero and reached
185 and 186 Disc 2 native framebuffers, respectively. Both exited
normally at 486 MHz with zero ordinary interpreter fallback. This
checks the configuration and swap-chain path. Visible and
variable-refresh pacing need separate measurements.

### Fullscreen pursuit on the 165 Hz primary display

The Windows preview with the saved VSync change opened a
2,560 × 1,440 borderless client and swap target at 165.003 Hz
on the physical primary display. NVIDIA reported G-SYNC active
on 44 foreground surface probes in the first pursuit replay.
The run submitted 1,402 originals and 1,798 supplemental renders
and shut down normally with zero ordinary interpreter fallback.

A second run advanced 240 fields before the archived controller
sequence to let monitor capture start after the restore. Windows
Graphics Capture verified 1,805 of 1,832 submitted markers in
11.99 seconds. Independently timed crops changed 115.19 times/s
at 100.57% game speed, with 12.44 ms p95 and 27.98 ms maximum
intervals. DXGI counter correlation distinguished 393 picture
changes at different refreshes among 418 tied timestamps.
All 24 surface samples inside the capture window reported active
G-SYNC. Of 419 supplemental crops with both neighboring originals,
416 differed from both. The capture observes desktop output.
The run used 1× Vulkan, the 486 MHz guest clock and disabled host
audio. It exercised the approach to the final encounter.

A fixed-refresh repeat on the same monitor used synchronized
presents and the same controller sequence. It matched 1,555
original guest timestamps against the G-SYNC replay. The capture
verified 1,803 of 1,825 submitted markers at independent timestamps
over 11.98 seconds, with 150.10 crop changes/s at 100.55% game
speed. The p95 and maximum capture intervals were 8.37 and
36.51 ms. Of 1,062 comparable supplemental crops, 1,059 differed
from both neighbors. Both runs ended at progress 345 with 39 health
and shut down normally with zero ordinary interpreter fallback.
Visible 120 and 144 Hz checks and the final encounter clear
remain open for this build.

### Original-rendering fallback at fixed 60 Hz

At 59.951 Hz on the primary 2560 × 1440 display, the staged
Windows launcher detected the saved high-refresh selection and
started the standard Vulkan renderer. No preview compositor or
worker launched. The first ten guest seconds after loading the
pursuit checkpoint averaged 93.55% game speed. A fresh run with
eight guest seconds of warmup averaged 100.27% in the following
ten-second sample and produced 602 original framebuffers. Both
runs preserved the card fixture, shut down normally and restored
the desktop to 165 Hz. This checks fallback and gameplay timing
with audio enabled. It did not capture the monitor pictures or
measure audio continuity.

### Fullscreen pursuit at fixed 120 and 144 Hz

The updated Windows preview repeated both fixed modes on the primary
2560 × 1440 monitor and restored 165 Hz afterward. At 119.998 Hz it
measured 117.83 submissions/s at 100.028% game speed. At 144.006 Hz
it measured 140.00 submissions/s at 100.450%. The maximum capture
intervals were 33.70 and 41.60 ms, respectively. Windows Graphics
Capture assigned tied timestamps to some images. DXGI correlation
confirmed distinct refreshes with changed pictures for 530 of those
pairs at 120 Hz and 442 at 144 Hz.

The two runs shared 1,566 original-frame guest timestamps, ended at
the same health and progress, and shut down with zero ordinary
interpreter fallback. The replay started input after resuming, and
guest-tick controller polls differed between the runs. This verifies
the tested fixed-rate presentation windows. The stage index SHA-256
is `413952604548b964f8f7c80fdeecb698de5d1bf7676ddf320a216f07264ba2af`.

A separate 1× Vulkan pair armed the same 1,152-field controller
sequence while paused and resumed at the saved guest tick. The
120 and 144 Hz runs matched all 2,312 recorded input and gameplay
polls and 1,158 original-frame guest timestamps. The 1,157
common per-frame player and camera checksums also matched after
aligning them by guest tick. Both finished with 37 life, preserved
the card fixture and shut down with native
dispatch and zero ordinary interpreter fallback. The monitor returned
to 165 Hz after each run. Windows audio was disabled for this pair.

| Fixed refresh | Submissions/s | Original game speed | Distinct captured pictures/s | Longest capture gap |
| --- | ---: | ---: | ---: | ---: |
| 119.998 Hz | 119.90 | 100.040% | 74.04 | 25.17 ms |
| 144.006 Hz | 135.18 | 100.044% | 94.59 | 39.92 ms |

At 144 Hz, the longest capture gap also spanned 39.92 ms in the
corresponding DXGI media records. One intervening original was absent
from the capture but had its own DXGI refresh. The supplemental lanes
were held around the gap by the combat-state guard. This separates
capture loss from the remaining original-cadence stretches during
combat. The measured picture rates cover the roughly ten-second
capture windows, including those holds.

The producer logs show the first capture queue filling at eight pending
packets on both runs. At 144 Hz, recording retired at original 272 and
rearmed at 348. The writer took 1.097 seconds to drain the retired queue.
The 39.92 ms interval fell inside that recovery window. A 165 Hz trace
on the same input tape matched all 2,312 polls and confirmed that the
player and indexed world geometry were ready at the corresponding
frames. The supplemental stream was inactive during queue recovery.
The diagnostic stage index SHA-256 is
`ae15c61a7986bd12fd9e2a5a32553937077ec34efe9f044dbccb54fe232a7319`.

At 165 Hz, a private paired test kept sparse snapshot storage in both runs
and varied the pending queue limit from eight to 32. Both matched all 2,312
gameplay polls and finished with 37 life. The first stream filled each limit.
The longest command-ring slot wait rose from 951 to 1,063 ms, and the wide
queue added six supplemental submissions over the replay. The default
remains eight. The next pacing investigation is the startup wait for a replay
reader to release its command-ring slot.

Three additional 165 Hz runs varied renderer priority, the saved
specialized shader cache, or the worker shader mode. All three matched
the same 2,312 gameplay polls and finished with 37 life. Each filled the
eight-packet queue. Normal worker priority recovered in 88 originals
versus 85 for the control. The saved cache recovered in 136 originals
after the first stream published 18 of its 27 accepted packets.
Synchronous ubershaders recovered in 93 originals. The measurements
retain the default priority and shader mode.

A fourth replay suppressed supplemental output for commands already
120 ms old while still replaying those commands. It matched the same
polls and reached the same health. The startup queue still filled, and
the recovery lasted 81 originals. The trial added 13 supplemental
submissions across the full replay.

Two further packet traces matched all 2,312 controller polls. The
first command-ring wait lasted 1,771 ms and ended when the slower
worker retired its first post-bootstrap packet. In the repeat, the
wait lasted 1,271 ms and ended at retirement of the second packet.
The two workers spent 1,252 and 1,295 ms inside command dispatch for
that packet. Their measured EFB copy, XFB copy, flush and immediate
present stages together accounted for under 5 ms per worker. This
narrows the stall to work inside command dispatch outside those
measured framebuffer stages.

Batching the worker's timing service still produced a 1,467 ms slot
wait with matching gameplay polls. A rebuilt worker separately timed
graphics decode and timing service per command span. Both lanes
stalled in the same span of their first post-bootstrap packet.
Graphics decode took 1,043 and 1,253 ms, and timing service took
0.017 and 0.019 ms. The slower lane released the slot as the 1,243 ms
writer wait ended. All 2,312 gameplay polls matched the fixed 144 Hz
replay and the run exited normally. The stage index SHA-256 is
`7aab1357842be62aa1d5c4af424622d9a568600b91e3cb52192fae77b21fbc50`.

A per-command trace located the stall in the GX framebuffer copy
trigger. One replay took 1,208 and 1,400 ms in that register handler
across the two workers. A second trace attributed 1,322 and 1,267 ms
to work between the initial draw flush and the end-of-frame callback.
The measured copy-to-texture operations and the worker's own present
remained under 5 ms. The longest wait therefore occurred during the
framebuffer output path before the callback.

A subsequent trace identified the first successful worker-side keyed
mutex acquisition as the wait. It took 1,087 ms on the first lane and
1,348 ms on the second even though both calls requested a zero
timeout. Shared resource imports took 0.37 and 0.61 ms. The original
producer recovered its capture stream after 84 originals. The replay
matched all 2,312 controller polls, preserved the card, and shut down
normally with zero ordinary interpreter fallback. The diagnostic
package index SHA-256 is
`140ddb5e44c064611bfe6f49c69510986fa32b6b62e8d647b1bb80b100796be2`.

Acquiring all six output textures per worker before replay took 1.15
and 1.34 ms. The first shared copy then spent 1,110 and 1,114 ms
inside the Direct3D context flush, and the capture stream still
retired. The first submission of the rendered work accounted for
the delay in this trial.

A private 128-slot initial command ring kept the first stream active
in two replays at 165 Hz and 144 Hz. The 165 Hz replay had no recorded
slot wait of 100 μs or longer, compared with a 1,702 ms slot wait and
one retirement in the same executable at 16 slots. It published all
1,001 accepted packets. The slot payloads accounted for at least
61.6 MiB of committed memory, excluding the initial packet. All
2,312 common gameplay polls matched the reference in both tests.

At 144 Hz, the wider ring published all 981 accepted packets and
reached 131.47 submissions/s and 92.80 distinct captured pictures/s.
The longest capture gap was 47.43 ms, compared with 39.92 ms for the
earlier 16-slot replay. Game speed held at 100.025%. Audio output was
disabled in this comparison. The wider ring prevented queue retirement
in this fixture. Its memory cost and the capture results favor the
current 16-slot configuration. The private stage index SHA-256 is
`72e39e3ce0b16709b11f8ea58f14d41b3967b039f17538ed375765e0289a9d58`.

The same Windows preview ran two 119.998 Hz trials and one
144.006 Hz trial on the physical primary monitor at 2,560 ×
1,440. The replay used 1× Vulkan, synchronized presents and the
same controller sequence as the fixed 165 Hz trial. The 120 Hz
runs used the midpoint worker. The 144 Hz capture observed both
workers. Windows reported the requested mode throughout each
capture. The primary monitor returned to 165.003 Hz after testing.

| Mode | Submissions/s | Independently timed crop changes/s | Guest speed | Capture p95 | Capture max |
| --- | ---: | ---: | ---: | ---: | ---: |
| 120 Hz | 116.08 | 78.41 | 99.82% | 16.85 ms | 1,049.24 ms |
| 120 Hz repeat | 116.41 | 78.14 | 100.03% | 16.89 ms | 883.20 ms |
| 144 Hz | 130.50 | 95.12 | 100.54% | 16.98 ms | 41.58 ms |

During the longest 120 Hz capture gaps, the compositor logged
114 and 96 successful submissions, with 109 and 88 distinct
DXGI refresh counters, respectively. Windows Graphics Capture
left those intervals unresolved. The runs shared at least 1,555
original guest timestamps with the 165 Hz reference and ended at
the same health and story progress. The 144 Hz capture observed
253 comparable supplemental pictures that differed from both
neighbors. These tests used disabled host audio and ended with
zero ordinary interpreter fallback. The 120 Hz capture gaps and
the final encounter clear remain open.

A diagnostic repeat instrumented the monitor capture's window
checks at 119.998 Hz. The game lost foreground and center-pixel
ownership for all 126 capture frames in a 974.88 ms marker gap.
DXGI matched 108 submitted images to distinct refresh counters
during the gap, including 60 originals and 48 supplemental
renders. The longest uninterrupted foreground sample lasted
7.23 seconds. It verified 839 markers and averaged 116.96
submissions/s at 100.21% guest speed. Independent capture
timestamps measured 73.77 crop changes/s, with 17.03 ms p95
and 57.58 ms maximum intervals. The diagnostic restored the
primary monitor to 165.003 Hz. The one-second gap in this
repeat coincided with loss of foreground ownership.

### Windows audio during 165 Hz G-SYNC pursuit

The same staged preview ran the controller replay on the 2,560 ×
1,440 primary monitor at 165.003 Hz with 1× Vulkan, the original
486 MHz guest clock and Cubeb audio. Windows process loopback
recorded 1,999 consecutive 10 ms packets over 19.99 seconds with
no timing errors or discontinuity flags. The 19.97-second interior
window had zero DMA or stream shortages, empty-history reads or
over-limit samples across 4,997 DMA and 7,496 stream observations.

The compositor submitted 1,198 original and 2,003 supplemental
renders within the capture interval at 100.002% guest speed. All
40 surface probes in that interval reported active G-SYNC. The
replay matched 1,563 post-restore original guest timestamps against
the silent G-SYNC run. Both reached the same story progress and
39 health. The audio-enabled run exited normally with zero ordinary
interpreter fallback. This checks audio continuity and game speed
through the final encounter approach. Finish the encounter and verify
audio sync through the ending separately.

### Original-renderer fallback near 60 Hz

The same staged Windows package launched Disc 2 with high refresh
enabled on the 2,560 × 1,440 primary at 59.951 Hz. It selected
the original Vulkan renderer without starting replay workers.
The 1× pursuit trial reached 1,653 native framebuffers at the
486 MHz guest clock, matched the 165 Hz trial's final story
progress and 39 health, preserved the cards, and shut down
normally with zero ordinary interpreter fallback. It restored
the desktop to 165.003 Hz afterward.

Windows loopback recorded 1,999 consecutive 10 ms packets with
no discontinuity flags or timestamp errors during the repeated
approach. Controller command wall times implied 99.37% and 95.24%
speed in the first two trials. Those measurements include automation
latency. A third trial sampled guest ticks directly in the loopback
window. Across 99 status samples over 19.69 seconds, guest speed
was 99.92% and the renderer produced 59.89 original framebuffers/s.
All 1,999 loopback packets in that capture were continuous. The
stock package did not expose preview mixer counters. These runs
verify the fallback's native frame production and game speed
during the approach. Distinct monitor pictures were not measured.

A visible repeat sampled the actual primary desktop during the
same original-renderer route. Windows Graphics Capture delivered
719 changed crops in 11.965 seconds while the game owned the
foreground and the sampled window center for every delivered
frame. Of those changes, 507 had independent capture timestamps
(42.29/s). The p95 and maximum intervals between independent
timestamps were 40.06 and 40.07 ms. Guest speed was 100.16%
and the renderer produced 60.04 original framebuffers/s during
the capture. All 1,999 Windows audio packets in the longer
overlapping loopback capture were continuous. The monitor
returned to 165.003 Hz. The tied capture timestamps leave
individual display refresh intervals unresolved.

### Ending, credits and save restart with Windows audio

The staged 165.003 Hz preview ran offscreen at 1× Vulkan and
486 MHz from the post-encounter checkpoint at story progress 347.
It reached the score screen with an image distance of 1.02 against
the reference, wrote a 24,640-byte cleared-game save, and
recognized that save on a fresh Disc 2 launch. Both card files
were preserved through restart. The ending and restart submitted
70,735 and 3,424 original pictures, respectively. Both shut down
normally with zero ordinary interpreter fallback. The ending and
save took 1,394.12 guest seconds in 1,407.47 wall seconds.

With Cubeb enabled, overlapping process-loopback segments covered
from 75.01 seconds after playback started through shutdown. The
only timestamp gap in the 1,336.24-second span was a 12.09 ms
gap across shutdown, starting 4.09 ms before the stop request.
Both packets bordering it were beneath the signal threshold and
reported no discontinuity flags. An earlier, separate 11.99-second
spot capture also completed.

For a content comparison, the candidate DSP stereo dump and the
archived DSP reference used the same 32,028 Hz sample rate.
After local sample alignment, 78 of 89 sampled one-second
windows matched byte for byte. The first and last exact matches
were at 30 and 1,245 seconds of reference time. The observed
alignment offsets varied by 84.93 ms. These measurements establish
continuous Windows delivery during the covered portion and sampled
matches of the game audio. Frame-by-frame dialogue sync, the
unmatched waveform windows and the final encounter clear remain open.

### Replaying the escape route through both gates

The staged Windows package reconstructed controller holds from
the earlier escape playtest and ran them on the original Vulkan
renderer at 1× and 486 MHz. It started at the turret checkpoint
with 85 health and one ration. It reached the first gate with
11 health, used the ration through the normal inventory controls,
and reached the second gate with 55 health and no rations. The
run produced 8,363 original framebuffers and exited normally with
zero ordinary interpreter fallback. The memory-card fixture was
unchanged.

A second native run started from the archived out-of-garage
checkpoint with 60 health. It held fire throughout the first
gate segment and reached the second gate with the same 55 health.
The recovered route verifies both gates and normal ration use on
this build. Final pursuit remains a separate check.

### Ocelot victory on the physical 165 Hz primary

The staged preview ran the field-aligned Ocelot inputs at 1×
Vulkan, the original 486 MHz guest clock, and the 2,560 × 1,440
primary at 165.003 Hz. The scripted fight completed and entered
the victory cutscene on both runs. Both ran natively with zero
ordinary interpreter fallback. The first matched 1,555 post-restore
guest timestamps against the earlier offscreen preview and all
1,543 shared timestamps against the originals-only control.

Windows Graphics Capture verified 2,049 markers across 15.98
seconds in the first run. The sampled center belonged to the game
throughout capture, although the game did not own the foreground.
The compositor used fixed refresh. The first captured picture had
already been held for 1,123.81 ms. The verifier accepts a held
initial marker only when it matches the latest completed present.
It excludes that partial guest interval from the speed measurement.

The visible crop changed 127.50 times/s, with a 6.22 ms p95 capture
interval and 99.99% game speed between the timed originals.
Of 1,237 comparable supplemental pictures, 1,236 differed from
both neighbors. The longest interval between captured pictures
was 2,104.53 ms. The corresponding original guest interval was
2,102.10 ms and also occurred in the originals-only control.

The repeat recorded audio for the same guest interval. All 1,560
overlapping Windows packets were continuous, and neither mixer
queue needed correction. The recorder detected a 5.61 ms timing
error 1.30 seconds after the selected interval. An overlapping
window covered the game center in that repeat, so the visual and
audio measurements come from separate runs.

A separate stock Vulkan replay from the archived second-gate
checkpoint played the transition into the pursuit and reached
progress 345 with all 65 health. It wrote a private checkpoint
through the normal test harness. The run produced 1,306 original
framebuffers and shut down with zero ordinary interpreter
fallback.

Two stock Vulkan trials then started from that 65-health
checkpoint and aimed using private framebuffer samples and normal
controller input. Both remained at progress 345 and reached Game
Over around 451–452 seconds on the guest clock. They produced
8,687 and 8,631 original frames and shut down normally with zero
ordinary interpreter fallback. The playbacks establish that the
current stock renderer reaches and runs the encounter through
Game Over. A winning route from a surviving checkpoint is still
needed to verify the final encounter clear.

A late stock Vulkan control loaded the checkpoint written before
the archived finishing sequence. It started with 11 health and
used a narrower aiming sweep from the saved camera position.
The run reached Game Over at progress 345 after 1,537 original
submissions and shut down normally with zero ordinary interpreter
fallback. Both stock and preview have exhausted this checkpoint's
remaining health. The earlier 65-health checkpoint provides more
room to validate a new route.

### Disc 2 final encounter tracking

A new stock control tracked the pursuing vehicle's headlights
in the framebuffer and sampled with fire released. Review of the
earlier footage found that the warm-color tracker had sometimes
followed the player's muzzle flash. The headlight trial from
65 health survived to about 488 guest seconds, compared with
451 to 452 seconds in the earlier stock trials. It preserved a
later test checkpoint near 471.5 seconds. It reached Game Over
at progress 345 after 10,830 original submissions with normal
shutdown and zero ordinary interpreter fallback. The longer
survival provides another checkpoint for gameplay testing.
The final encounter remains uncleared on the current package.

The late checkpoint restored with four health. Fixed stick pulses
from that checkpoint and from the 65-health entry confirmed the
expected camera directions in first person. At entry, opposite
horizontal pulses of 0.65 for 14 fields placed the midpoint of
the headlights about 249 pixels apart in the sampled frame.
A continuous first-person trial lost the vehicle early and
reached Game Over near 453 guest seconds. A trial using the
measured steering response and bounded pitch reached Game Over
near 477 seconds, after 10,131 original submissions. It tracked
the vehicle longer than the continuous first-person trial.
Both ran the same stock Vulkan binary at the original guest
clock, kept the card fixture, and shut down normally with zero
ordinary interpreter fallback.

A third-person follow-up reached about 484 guest seconds before
Game Over at progress 345. It produced 10,513 original submissions,
preserved the card fixture, and shut down normally with zero
ordinary interpreter fallback. The final encounter clear remains
unverified.

A stock Vulkan replay saved two points in the chase near 386 and
398 guest seconds, with 47 and 45 health respectively. From the
second point, five input sequences each advanced the same 8.075
guest seconds. An initial lower-right aim retained 43 health.
Centered fire, lower-left aim, third-person fire and a horizontal
sweep each retained 41. All five stayed at story progress 345.
The session kept the card fixture and shut down normally with
zero ordinary interpreter fallback.

A longer field-timed sweep continued from the 43-health outcome.
After 78.21 more guest seconds it still showed three health at
progress 345. It saved a checkpoint near 471 guest seconds with
11 health, compared with four at a similar point in the earlier
headlight trial. The run stopped on request with two health after
4,779 originals, an intact card fixture and zero ordinary
interpreter fallback. The new route has yet to clear the encounter.

The rebuilt 165.003 Hz Vulkan preview replayed the same 12 input
batches. It reached the tenth boundary with ten health and then
the producer exited with a Windows access violation. The final
compositor summary recorded 4,035 originals and 6,222 supplemental
submissions. The failure interrupted gameplay. A repeat of the
segmented replay with a debugger attached passed the same point
and ended with two health, matching stock at the endpoint. It
submitted 4,782 originals and 7,602 supplemental frames and shut
down natively. The access violation remains unexplained.

A separate comparison submitted all 4,608 controller fields in
one command. Stock ended with 11 health and the preview with seven.
The measured guest durations were 76.941 and 76.958 seconds. The
preview submitted all 4,707 originals in order with no lost
original textures, plus 7,665 supplemental draws. Over the
roughly 76-second measured window it presented 159.89
offscreen submissions/s at 100.01% original game speed. Both
kept the memory-card fixture and shut down natively with zero
ordinary interpreter fallback. The different health totals
require field-aligned confirmation before timing equivalence
can be claimed for this route.

The next comparison held the rebuilt Vulkan producer and 165.003 Hz
output fixed and toggled supplemental recording. The first 2,304
controller fields ran as one tape. All 4,642 shared guest-tick
controller polls matched buttons, stick position, health, actor
checksum and camera checksum. The originals-only run logged two
additional polls at the end. Each ended at progress 345 with 31
health. They submitted 2,402 and 2,405 originals, respectively.
Recording supplied 3,608 additional draws. Both shut down natively
at 486 MHz with the card fixture intact and zero ordinary
interpreter fallback.

Over 35.24 matched guest seconds before the harness pause, the
control and recording runs submitted 59.94 and 161.71 frames/s.
Both ran at 100.00% original speed. The longest source publication
gaps in the interval were 72.82 and 24.10 ms. The control recorded
two DMA and one streaming shortage. The recording run recorded
none. These measurements use offscreen submissions and mixer
queue depth.

The same-binary comparison then ran all 4,608 controller fields.
All 9,252 recorded guest-tick polls matched, including health,
input, actor and camera checksums. The strict poll check verified
both polls in each of 4,400 consecutive fields. Both runs ended
with seven health at progress 345 and submitted 4,708 originals.
Recording added 7,653 supplemental submissions. A 73.44-second
common window before the harness pause measured 59.94 and 163.60
offscreen submissions/s. Both held 100.00% original speed with
zero recorded mixer shortages. The earlier eleven-versus-seven
health difference occurred between distinct runtime paths. In
the matched producer comparison, supplemental rendering did
not reproduce it. Both processes shut down normally with native
dispatch and zero ordinary interpreter fallback.

The first crash run and its debugger repeat also matched health
and player identity at all 7,861 shared polls. Their input first
differed at the start of a later input batch. Actor and camera
checksums diverged afterward. The traces do not identify the
cause of the access violation.

To isolate the crash location, the rebuilt Vulkan and Direct3D 11
previews restored the checkpoint saved 0.695 guest seconds before
the last poll in the faulting run. Both replayed the queued
controller tape, ran through the reported failure point, and
matched all 796 shared controller polls and state observations.
Each finished with five health at progress 345 and shut down
normally with zero ordinary interpreter fallback.

The first short retry began steering two fields early compared
with the historical run. Adding those two neutral fields to the
Vulkan tape matched all 84 shared input, health, actor and camera
observations from restore through the historical failure point.
That retry also finished natively at five health and produced
476 original submissions. It produced zero supplemental
submissions. The restore reproduces the guest state at the
failure point. It leaves the effect of the earlier live renderer
history unresolved.

A continuous Vulkan run then replayed the complete lead-up from
the earlier 43-health checkpoint. The tape reproduced the 3,950
guest fields recorded before the crash and continued for another
180 fields. All 7,900 overlapping polls matched the historical
buttons, stick positions, health, actor checksum and camera
checksum. During the last 429 shared originals the original run
submitted 664 supplemental renders and the repeat submitted 717.
The repeat produced 4,230 originals and 6,246 supplemental
submissions in all. It finished with eight health, preserved the
card fixture and shut down normally with zero ordinary
interpreter fallback. The access violation remains unexplained.

The stock Vulkan control resumed the closing stretch near 483
guest seconds with 11 health. Six field-timed routes covered the
same 12.09 guest seconds of play. Centered fire, two horizontal
offsets, a lower-right offset, third-person fire and a sweep all
ended with five health at progress 345. The test checkpoint now
extends to about 495 guest seconds. The session preserved the card
fixture and exited normally with zero ordinary interpreter
fallback. None of the six routes reached the ending transition.

A cross-release comparison restored the same earlier checkpoint
at about 471 guest seconds on v0.1.3 and the current packaged
stock Vulkan runtime. The four 720-field steering and firing
tapes reached the same guest endpoint and stayed at progress
345. The pair finished at 3, 3, 3 and 4 player health in the same
order. Both preserved the save and shut down with zero ordinary
interpreter fallback. This checks those input tapes on both
runtimes. The archived winning checkpoint is still missing.

The published decomp describes a separate opponent damage
counter used to advance this encounter. A read-only check of
the current game observed the same opponent health and counter
after all six 720-field trials, including no fire, third-person
fire and aimed first-person fire. These routes did not establish
progress against the opponent. Use the counter to distinguish a
route that lands hits from one that only survives longer.
[Decomp project scope and license](https://github.com/gminustwo/mgs-snakes/tree/main/decomp)

#### Final chase clear on the current preview producer

The packaged Direct3D 11 producer cleared the final chase at
the original 486 MHz guest clock. The replay started from the
surviving checkpoint at story progress 345 and 11 life. A read-only
probe used the turret orientation and opponent position to choose
normal first-person controller inputs. The first confirmed damage
reduced opponent life from eight to three. The game reached progress
347 at guest tick 238398109092 with two player life remaining.
The test saved a private checkpoint, preserved the card fixture
and shut down with zero ordinary interpreter fallback. This pass
used the preview producer with supplemental capture disabled.
[Reference for the chase and turret state](https://github.com/gminustwo/mgs-snakes/tree/main/decomp)

A second pass replayed the winning controller inputs in one
field-timed command on the same package with supplemental capture
enabled. All 2,275 recorded input and gameplay polls matched the
first pass, and the game again reached progress 347 with two life.
The compositor submitted 1,214 originals and produced no extras
in this late restore. The stage index SHA-256
is `0acf41cc26cb5913d2b4f05bd848d214d268f79ab7440175b147e0854e01ff3f`.

An earlier 19-life checkpoint produced a second Windows access
violation in the preview producer. It happened about 6.7 guest
seconds after restore with 482 originals and zero supplemental
submissions. A debugger-attached adaptive repeat took a different
aiming path and stopped normally after Game Over. Replaying the
recorded inputs through the failure point in one field-timed
command kept the producer alive. In a low-disk-space repeat the
producer shut down natively, while one worker reported an
allocation failure and the other exited before its first snapshot.
The diagnostic repeat recorded the access violation before the
supplemental recorder started or registered snapshot page tracking.
This keeps investigation of the native runtime and original-frame
path separate from the verified replay ring failure below.

Two Direct3D 11 repeats used the same checkpoint and converted the
failed run's 520 controller polls into one field-timed command.
The default Fastmem configuration and a private `Fastmem = False`
profile both matched all 520 input and state polls and continued
through 68 more polls. Both exited normally with zero ordinary
interpreter fallback. Replaying the 99 recorded automation commands
individually also completed under both configurations, but that
sequence diverged from the failed trace after 128 polls. These
checks reproduced the gameplay path through the failure point.
The access violation remains intermittent and the Fastmem default
is unchanged.

The same field-timed trace also ran with native and portable vertex
decoding on Direct3D 11. Both matched all 520 polls from the crash
trace and continued through 68 more. Both shut down normally with
zero ordinary interpreter fallback. Private executable maps contained
nine native vertex decoder entries in the first run and zero in the
portable run. This verifies the diagnostic control. The historical
fault had no matching executable map, so the decoder responsible for
the crash remains unknown.

The crash-observer build then restored and replayed the same inputs ten
times per vertex decoder within one process for each mode. All 20
restores matched the historical run's 520 input and state polls and
continued past the failure point. Both processes exited normally with
zero ordinary interpreter fallback and no captured access violation.
The native profile registered nine graphics decoder routines. The
portable profile registered none. A live snapshot contained a native
vertex decoder with a memory-read instruction at the same relative
offset as the historical fault. That offset is shared by multiple
executable allocations and does not identify the faulting routine.
The diagnostic retains both configurations for comparison.

The earlier 19-life checkpoint then cleared at progress 347 with
six life in both an adaptive run and a fixed controller replay. All
2,953 recorded polls matched, the card fixture was preserved, and
both runs shut down with zero ordinary interpreter fallback. The
fixed replay submitted 1,559 originals and zero supplemental frames.
Its capture queue retired after accepting 25 packets and publishing
16.

An instrumented repeat on the same stage again matched all 2,953
polls and cleared with six life. This time both replay workers
attached to the replacement ring after the initial capture queue
retired. The replacement captured and published all 1,170 accepted
packets before the ending cut. The offscreen compositor submitted
1,553 originals and 1,746 supplemental renders. Across 18.52 guest
seconds after recovery, it submitted 149.61 frames/s at 100.035%
guest speed. The longest submission gap was 18.83 ms and neither
mixer queue reported an empty sample. This confirms a clear with
supplemental rendering active through the final chase. Recovery
still varies between repeats, and the access violation remains open.

If the launcher cannot supervise a replacement replay stream, the
preview now keeps the game and original presentation running. It
retains existing mappings until shutdown, records the failure in the
session log, and reports a failed run to hidden validation. The
regression test checks visible play, validation, and preservation of
the native exit code when the producer also fails. A Windows fault
injection raised an error in the replay supervisor about three guest
seconds into the same chase. All 2,953 input and state polls matched
the fixed replay. The game wrote the chase clear checkpoint and
shut down natively with zero ordinary interpreter fallback. The
hidden launcher reported the injected fault after shutdown as intended.

#### Recovery after a replay worker fills the command queue

A Windows Direct3D 11 comparison held one worker until the retired
ring could no longer publish packets. The prior producer reported a
failed ring after 16 publications and presented zero supplemental
frames across the chase. The rebuilt producer closed the retired
ring at the 16 published packets, so both workers could finish that
prefix and attach to the replacement. The replacement published all
749 accepted packets before the ending cut. The rebuilt run cleared
with six life, matched all 2,953 input and state polls, and submitted
1,067 supplemental renders offscreen with normal native shutdown.

After recovery, a 10.84-guest-second window measured 148.86 submissions/s
at 100.005% guest speed, an 18.40 ms maximum submission gap, and no
mixer queue corrections. The wider window that includes renderer
warmup had one over-limit correction per mixer queue and no empty
samples. This validates the specific ring recovery with a worker that
later responds. The launcher also leaves originals active when no
workers remain, including when a pending ring has stale readiness
markers. The separate Windows access violation still needs diagnosis.
Private stage index SHA-256 is
`a2f9651299570f8c45f0192fb664d4109a33ad5f7f1169a4a42084c3c75eaf10`.

The integrated Windows stage combines that producer with both
launcher recovery changes. All 10,717 indexed files and the
RecompLauncher manifest passed verification. The fixed chase replay
matched all 2,953 input and state polls and cleared with six life.
The first queue retired and drained all 26 accepted packets. The
replacement published all 1,175 accepted packets before the ending
cut. The compositor delivered 1,558 originals and 1,759 supplemental
renders offscreen. After recovery, an 18.52-guest-second interval
averaged 149.88 submissions/s at 100.065% guest speed with an 18.45 ms
maximum submission gap and no mixer queue corrections. The credits
replay ran concurrently, so these figures describe that test load.
The integrated stage index SHA-256 is
`06916c13902b4ba995e0197bbcc9e12a32698b4a0a3a83f53d628723e0be78b6`.

The producer now caps a blocked packet wait at two seconds after
the ring is retired and a replacement has been requested. The active
ring retains its eight-second limit. With the same suspended-reader
probe, the published prefix became available after 2.39 seconds from
injection, compared with 8.24 previously. The replacement was armed
166 originals after retirement, compared with 518. Both workers
resumed and the replacement published all 1,139 accepted packets.
The game cleared with six life and matched all 2,953 input and state
polls. The offscreen compositor delivered 1,685 supplemental renders.

Without the injection, the retired ring drained all 26 packets in
1.05 seconds. The replacement published all 1,226 accepted packets
and the game again matched all 2,953 polls and cleared with six life.
That replay delivered 1,836 supplemental renders offscreen. Across
the matched 17.35-guest-second interval, forced-stall and normal runs
averaged 149.21 and 149.44 submissions/s at 99.995% and 99.997% game
speed, respectively. The normal run recorded one mixer stream
over-limit correction. Neither run reported an empty queue sample.
The private stage index SHA-256 is
`bf8f4bb3cc9cd777864880619ade7b92331ada4c3590932f3f5c5575135874b7`.

The same stage also cleared the chase in fullscreen on the physical
2560 × 1440, 165.003 Hz primary display. All 2,953 polls matched.
The fullscreen window, client and swapchain matched the monitor bounds.
The compositor delivered 1,849 supplemental renders in total. The
matched interval averaged 149.44 submissions/s at 99.996% guest speed
with an 18.98 ms maximum submission gap and no mixer queue corrections.
All 34 foreground VRR probes in the interval reported inactive VRR.
This run measured submissions and fullscreen geometry. Distinct panel
refreshes were not measured.

If one reader has joined the replacement and the other stays stuck,
the launcher now observes the retired ring and guest clock before
stopping the stalled worker. It waits for the worker's confirmed exit
before publishing the replacement for the survivor. A paused game,
or a replacement with neither reader ready, does not qualify.

Holding the first worker for 14 seconds delayed the prior build's
replacement until original 1,096. The updated launcher detected and
stopped the worker after 8.65 seconds from injection. The second
worker resumed on its own at original 772 and supplied all 663
supplemental renders. The game cleared with six life, matched all
2,953 input and state polls, and shut down natively. Hidden validation
reported the worker failure after shutdown. Across 11.18 guest seconds
after recovery, the survivor averaged 110.15 offscreen submissions/s
at 99.999% guest speed, with an 18.93 ms maximum gap and no mixer
queue corrections. The private stage index SHA-256 is
`6c159b450a3ee3fa1bbcb5447474c40f22d6ecc9e5a1e8c60b852106ed1a9122`.
A repeat without the injected stall matched all 2,953 polls, cleared
with six life, and submitted 1,848 extra renders across both lanes.
The launcher did not stop either worker.

#### Ending and cleared-save validation from the new chase checkpoint

The earlier `dock-control-aligned` stage resumed from the cleared
chase at story progress 347. It played the ending and credits to the
score screen, which matched the reference within 1.06 image-distance
units against the 5.5 limit. It wrote a new 24,640-byte cleared-game
save after 1,394.78 guest seconds in 1,407.31 wall seconds. A fresh
process loaded the cleared save, reached the difficulty selection, and
preserved both card files. Both processes shut down normally with zero
ordinary interpreter fallback at 486 MHz. The offscreen compositor
reported 70,509 original submissions during the ending and 3,430 on
restart. Both phases used original rendering. The main DSP dump showed
signal in 1,333 of 1,399 full one-second intervals. The Windows loopback
was empty, so audible output for this run remains unverified.

The integrated stage restored that score checkpoint at the same 1.06
image distance and wrote a new 24,640-byte save. Its next launch
loaded the cleared save and reached the difficulty selection with both
card files preserved. The two phases submitted 865 and 3,429 original
frames and exited normally with zero ordinary interpreter fallback.

The `handoff-recovery` stage repeated the full ending from the cleared
chase checkpoint. It reached the same score screen at distance 1.06,
wrote the 24,640-byte cleared save after 1,394.29 guest seconds in
1,395.00 wall seconds, and loaded it in a fresh process with both card
files preserved. Both phases used original rendering and shut down
natively with zero ordinary interpreter fallback at 486 MHz.

Overlapping 90-second Windows process loopback captures started 2.66 ms
after the game audio started. The combined trace spanned 1,399.74
seconds with no reported packet discontinuities. Its only gap over
2 ms was 7.22 ms across audio shutdown, starting 5.32 ms before the
stop call. All 89 sampled one-second guest DSP windows matched the
earlier full ending after sample alignment. This validates audio for
the tested credits route while leaving high-refresh real-time cutscene
delivery to its own checks.

### Cross-backend late pursuit timing

The `handoff-recovery` stage also completed the 4,608-field tape on
Direct3D 11 with and without supplemental recording. It matched all
9,250 guest-tick input and state polls across the two runs. Both ended
with 11 life, preserved the card fixture, and shut down normally with
zero ordinary interpreter fallback. The compositor submitted 7,623
extra renders over the recording run. Over the same 72.21 guest
seconds used for the Vulkan comparison, Direct3D 11 delivered 162.77
offscreen submissions/s at 100.001% game speed, with an 18.44 ms
maximum gap and no mixer queue corrections. The originals-only
control delivered 59.94 submissions/s at 100.001% game speed, with a
19.20 ms maximum gap and no mixer queue corrections. The original
cross-backend comparison started sending the tape on different guest
fields, so the different health totals cannot establish a difference
caused by the backend.

A shorter cross-backend retry armed the same 768-field controller
tape while paused and let the tape resume the game. All 1,544
recorded input and state polls matched, both runs finished with 37
life, and both shut down normally with zero ordinary interpreter
fallback. Direct3D 11 submitted 881 extra renders and Vulkan submitted
899. This verifies gameplay equivalence for the aligned short interval.

Extending the field-aligned tape to 4,608 fields produced 9,222
shared input and state polls, all identical, with two additional
Direct3D 11 polls. Both runs ended with 11 life and shut down normally
with zero ordinary interpreter fallback. They submitted 7,523 and
7,629 extra renders, respectively. Over 72.21 matched guest seconds,
Direct3D 11 averaged 161.29 submissions/s at 99.780% game speed and
Vulkan averaged 163.12 at 100.000%. This time Direct3D 11 hit a 123.93
ms submission gap and recorded six empty samples in each mixer queue.
Vulkan's longest gap was 18.43 ms, with no mixer queue corrections.
The Direct3D 11 run also captured a separate 10-second Windows loopback
sample starting 54 seconds after the gap. It contained 997 non-silent
packets out of 1,000, with no reported discontinuities. The pacing
results show a similar class of stall on both backends across runs.

The Direct3D 11 trace covered 121.52 ms of its longest 130.59 ms
source publication gap. A framebuffer copy to guest memory overlapped
119.71 ms of that gap. FIFO decoding and the CPU's video-thread wait
overlapped the same work, so their times should not be added. The
compositor's DXGI `Present` for original 498 also blocked for 117.79
ms and returned within 0.03 ms of the producer's framebuffer copy.
The Vulkan run's corresponding source stall overlapped only 0.07 ms
of compositor `Present` time. This distinguishes the observed wait
patterns on the two runs and leaves their root causes open.

Across the seven matched pursuit intervals, four contained no source
gap of 50 ms or longer. The other three contained six such gaps. The
Direct3D 11 stall above was followed by an 88.67 ms source gap with
no recorded producer scope longer than 2 ms overlapping it. The first
Vulkan Standard run had three consecutive long gaps. The Vulkan
per-submission run had one 74.50 ms gap, entirely overlapped by a
background command writer waiting for a packet slot. That overlap
alone cannot explain why the game producer slowed. These runs leave
the stalls intermittent across both APIs and both Vulkan wait settings.

The preview producer now has a separate `d3d-readback-map` scope for
blocking Direct3D 11 staging-texture maps. The scope is emitted only
with `TSOB_PRODUCER_SPANS` enabled. It lets the next long trace separate
the API wait from other operations in the guest-memory copy.

The rebuilt Windows diagnostic passed a short smoke test and the full
4,608-field tape. The long run matched all 9,224 input and state polls
from the earlier Direct3D 11 trace and exited normally with zero
ordinary interpreter fallback. In the matched interval it averaged
162.21 offscreen submissions/s at 100.000% game speed, with an 18.48 ms
maximum submission gap and no mixer queue corrections. The longest
recorded readback map took 78.12 ms before the first submission. The
largest observed map in the measured gameplay interval lasted 7.13 ms.
The trace buffer overflowed near the end of the full run, and the
earlier long gameplay stall did not recur. The diagnostic stage
index SHA-256 is
`31bbfb24b8c8bd0cdd4f287c0c5d50b1f8fa11f3c58804fbc13553c445a8144a`.

The enlarged trace buffer retained all 32,881 scopes in a second full
replay. The pacing checker accepted the complete trace. All 9,224
gameplay polls matched the previous run. The preview averaged 162.91
offscreen submissions/s at original game speed, with an 18.43 ms
maximum submission gap and zero mixer queue corrections.

The `handoff-recovery` stage completed the 4,608-field Vulkan pursuit
tape at 486 MHz both with and without supplemental recording. All
9,252 guest-tick input, player, health, actor and camera samples
matched. Both ended with seven life and shut down normally with zero
ordinary interpreter fallback. The compositor submitted 7,655 extra
renders with recording active. Over the measured offscreen interval,
the two runs averaged 162.71 and 59.94 submissions/s, respectively.
The recording run held 99.755% average game speed but had a 90.96 ms
presentation gap and seven empty samples in each mixer queue. The
control had a 72.17 ms gap and one empty sample in each queue. Both
failed the strict mixer check. The private harness also failed to
write its result JSON because a stage label was missing. These
measurements come from the preserved frame, input and mixer traces.

All seven empty samples per mixer queue clustered around originals
422–427. The peak 93.31 ms source gap included 55.53 ms covered by
recorded producer scopes, counting overlapping scopes once. Vulkan
counter and submission waits overlapped the gap by 22.15 and 20.13 ms
respectively. This interval precedes later recorded events in both
traces, but the full scope buffers overflowed. The observed overlap
does not establish a single cause for the stall.

The same tape with the experimental per-submission Vulkan readback
wait matched all 9,252 input and state samples and shut down normally
with zero ordinary interpreter fallback. Over the matched 72.21 guest
seconds, Standard measured 162.89 submissions/s, 99.754% guest speed
and a 90.96 ms maximum submission gap. Per submission measured
162.28 submissions/s, 100.001%, and 72.68 ms. Empty mixer samples
fell from seven per queue to two DMA and three stream samples. The
experimental setting still failed the strict mixer check.
A repeat with Standard then delivered 163.13 submissions/s at
100.001% guest speed with an 18.48 ms maximum gap and no mixer queue
corrections in the same interval. All 9,240 shared input and state
polls matched the first Standard run, which had 12 additional polls.
The repeat shut down normally. Standard remains the default because
the original stall did not recur under that setting either.

After correcting the harness label, the same stage also completed the
12-batch Vulkan route that had previously crashed in batch ten. It ran
78.21 guest seconds through the last batch, finished at story progress
345 with two life after input release, and shut down normally with zero
ordinary interpreter fallback. The compositor submitted 4,779 originals
and 7,543 supplemental renders. This is one clean run of the previously
failing route. It does not establish that the intermittent fault is fixed.

Two Vulkan runs and one Direct3D 11 run used the current staged
Windows preview and armed a 4,608-field tape at the checkpoint
before resuming. Each covered 76.91 measured guest seconds. All 9,224
controller and state polls and 4,613 original-frame guest timestamps
matched. Both ended at 11 life, kept the memory card bytes intact,
and exited normally with native dispatch and zero ordinary interpreter
fallback. The test used 1× internal resolution and fixed 165.003 Hz
fullscreen output at 2560 × 1440.

| Run | Game speed | Submissions/s | Longest original submission gap |
| --- | ---: | ---: | ---: |
| Vulkan | 100.128% | 159.12 | 18.80 ms |
| Vulkan repeat | 100.127% | 158.95 | 24.04 ms |
| Direct3D 11 | 100.106% | 159.19 | 36.42 ms |

Each recovered from one capture queue retirement. The Direct3D 11
run recorded one low-depth sample per mixer queue. Both Vulkan
runs recorded zero. Each run had two over-limit samples per queue.
The measurements cover submissions and mixer queue depth. The runs
had no monitor picture capture or Windows loopback
capture. The historical intermittent access violation did not recur.
The stage index SHA-256 is
`413952604548b964f8f7c80fdeecb698de5d1bf7676ddf320a216f07264ba2af`.

The Direct3D 11 preview ran the 2,304-field late chase tape at
165.003 Hz offscreen. Over 34.97 guest seconds before the harness
pause it delivered 161.92 submissions/s at 100.00% original speed,
with a longest source publication gap of 22.71 ms. Neither mixer
queue reported a shortage in the window. The corresponding Vulkan
preview interval delivered 161.69 submissions/s at 100.00% speed
with a 24.10 ms maximum source gap and no mixer shortages.

The first Direct3D 11 run delivered the first steering input one
guest field earlier than Vulkan. A retry included one neutral field
before steering. Host dispatch shifted as well, and the retry's
first steering poll landed one field later than Vulkan. The two
Direct3D 11 runs ended with 33 and 29 health respectively. Vulkan
ended with 31. Both Direct3D 11 runs preserved the card fixture and
shut down normally with zero ordinary interpreter fallback. A
cross-backend comparison therefore needed the first input aligned
to the guest clock.

The automation runner accepts `resume=1` on a `pad_sequence`
while paused. It attaches the field callback before resuming the
core, so the first completed guest field starts the sequence.
The parser fixture covered the opt-in, the existing replay
syntax, and invalid resume values. The 39-patch ModernGekko
stack applied to the pinned source in an isolated index.

With this command, both rebuilt previews began steering at the
same guest tick and matched all 4,642 controller polls, including
button and stick values, health, actor and camera checksums. The
strict checker verified two polls per field across 2,100 fields.
Both completed the 2,304-field tape with 33 health and progress
345 and preserved the card fixture. Both shut down natively
without ordinary interpreter fallback.

Across 34.97 guest seconds at 165.003 Hz offscreen, Vulkan
submitted 162.83 frames/s and Direct3D 11 submitted 162.54.
Both ran at 100.00% original speed. The largest source publication
gaps were 18.70 and 37.67 ms. Vulkan recorded no mixer shortages.
Direct3D 11 recorded two DMA shortages. The test measured mixer
queues and offscreen output. The encounter clear remains open.

### Direct3D 11 pursuit at fixed 165 Hz

The staged Direct3D 11 preview replayed the Disc 2 pursuit at
1× on the 2,560 × 1,440 primary at 165.003 Hz with the 486 MHz
guest clock. The first window lost the center of the display to
another window. For the repeat, the capture helper raised the
compositor temporarily without taking keyboard focus. This kept
the game center available to Windows Graphics Capture.

The 11.99-second capture verified 1,672 of 1,709 markers and
measured 138.04 picture changes/s at 99.96% game speed. Of 928
comparable supplemental crops, 912 differed from both neighboring
originals. The p95 capture interval was 18.18 ms and the maximum
was 133.33 ms. All 24 surface probes were in fixed-refresh mode.
The 1,200 overlapping Windows audio packets were continuous. Each
mixer queue recorded four shortages and three over-limit reads.

A repeat with producer spans enabled and desktop capture disabled
had a 24.33 ms maximum original interval and one shortage and one
over-limit read per queue. During the clustered late originals, FIFO
decode overlapped waits on the emulation thread. Two controls
disabled supplemental recording and kept the same compositor.
The first control had a 133.59 ms maximum original interval, 16 DMA
and 21 stream corrections, and a 30 ms loopback timestamp error.
The second had a 19.07 ms maximum original interval with no
corrections or loopback timing errors in the measured window.
The controls reproduced the corrections without supplemental
recording, with substantial variation between runs.

The runs matched at least 1,563 consecutive original guest
timestamps through the approach, ended at the same story progress
and 39 health, preserved the memory-card fixture, and shut down
with zero ordinary interpreter fallback. Direct3D 11 variable
refresh and the final encounter clear remain open.

### Matched fullscreen pursuit with audio at 165 Hz

The two Vulkan runs used the same checkpoint, inputs, temporary
window raise, capture tools and 1× internal resolution as the
Direct3D 11 capture. The fixed trial disabled variable refresh for
the compositor process only. The other Vulkan trial had 18
active and five inactive G-SYNC surface samples during capture.

| Producer and presentation | Picture changes/s | Guest speed | Capture p95 | Capture max | Shortages / over-limit per mixer queue |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct3D 11, fixed | 138.04 | 99.96% | 18.18 ms | 133.33 ms | 4 / 3 |
| Vulkan, fixed | 145.71 | 100.52% | 12.13 ms | 50.86 ms | 1 / 2 |
| Vulkan, variable-refresh request | 123.58 | 94.43% | 18.18 ms | 137.87 ms | 20 / 2 |

All three 12-second capture intervals had continuous Windows
audio packets. The Vulkan variable-refresh trial recorded a
20 ms packet timing error 3.15 seconds after its visual sample.
Both Vulkan runs matched 1,565 post-restore original guest
timestamps against the earlier Vulkan audio replay and shut
down normally with zero ordinary interpreter fallback. The
variable-refresh run fell below the 97% speed target under
combined capture and audio. The earlier Vulkan G-SYNC audio-only
test sustained 100.00% with no mixer corrections. More than one
factor differed across these runs, so the measurements do not
isolate a renderer or variable-refresh regression.

### Repeating the 165 Hz G-SYNC slowdown check

The staged 1× Vulkan package replayed the same route in two
opposite-order pairs, with and without desktop capture. All
four used Windows audio, producer tracing and the 486 MHz
guest clock. Speed and mixer checks used the same 11-second
window relative to the start of process loopback.

| Run order | Game speed | Longest original interval | DMA shortages / over-limit | Stream shortages / over-limit |
| --- | ---: | ---: | ---: | ---: |
| Desktop capture | 100.00% | 24.33 ms | 1 / 1 | 1 / 1 |
| Audio only | 100.02% | 24.35 ms | 0 / 0 | 1 / 1 |
| Audio only | 100.02% | 36.30 ms | 1 / 1 | 1 / 1 |
| Desktop capture | 100.42% | 24.36 ms | 0 / 1 | 0 / 2 |

All 1,101 overlapping Windows audio packets in each window
were continuous. The two desktop captures showed 135.35 and
141.53 picture changes/s, with active G-SYNC on all 24 probes
in each video window. Neither reproduced the earlier sustained
slowdown. The longest original interval across all four trials
occurred during the audio-only repeat. It overlapped 30.94 ms
inside the capture resolver and 11.16 ms in FIFO decode. The
trace measures elapsed time and does not establish CPU usage
within those scopes. All four runs finished the approach with
39 health and shut down with zero ordinary interpreter fallback.

### Timing replay packet publication

Producer tracing now reports the time spent waiting for a shared
packet slot, committing its memory and writing the packet. The
write measurement includes deferred reads when the writer resolves
them directly into the shared slot. These scopes overlap other
producer scopes and should be interpreted as elapsed time.

A rebuilt Windows Vulkan diagnostic producer loaded the pursuit
checkpoint with the packaged runtime resources beside the binary.
It matched 1,564 original guest timestamps against the staged
reference and exited normally with zero ordinary interpreter
fallback. In the 11-second analysis window it ran at 87.91% of
original speed. The longest interval was 672.72 ms, with 662.64 ms
outside the traced scopes. No slot wait reached the trace's
100 μs threshold. The longest packet write was 3.06 ms and the
one recorded memory commit took 0.21 ms. The new scopes establish
that none of these operations accounted for the longest gap in
this diagnostic run. They do not identify the cause of the gap.

### Comparing staged and rebuilt producers after a pursuit stall

Two opposite-order pairs ran the same Vulkan 1× checkpoint and
input sequence with Windows audio and no desktop recording.
Both binaries used the same staged compositor. G-SYNC surface
probes were inactive in all four 11-second samples. The
original always advanced by one 16.68 ms guest field across each
maximum interval in the table.

| Producer in run order | Game speed | Longest original submission interval | Time between the corresponding producer frames |
| --- | ---: | ---: | ---: |
| Rebuilt with packet timing | 88.87% | 230.50 ms | 230.17 ms |
| Staged | 87.21% | 163.84 ms | 161.28 ms |
| Staged | 89.23% | 200.11 ms | 199.17 ms |
| Rebuilt with packet timing | 100.82% | 23.96 ms | 22.17 ms |

A further pair forced fixed refresh for the compositor process.
The staged and rebuilt producers reached 99.85% and 100.57%
game speed, with maximum original submission intervals of
42.45 and 36.37 ms. Each sampled interval in both sets had
1,101 continuous loopback packets. The slower runs recorded
38–46 mixer shortages per queue. All runs ended at 39 health
with zero ordinary interpreter fallback.

The slowdown occurred on both binaries, and the long submission
gaps were already present at producer frame publication. The
fixed-refresh pair ran later, and one run in the earlier pair
was already near real time. These results leave the contribution
of presentation settings and host activity unresolved.

### Vulkan thread sampling during the final pursuit approach

The staged producer replayed the same pursuit input at 165.003 Hz
with audio, no desktop recording, and supplemental recording
alternately disabled and enabled. The profiler sampled the
Windows emulation and video threads without changing priorities.
G-SYNC was inactive during these samples.

| Scale and capture | Game speed | Longest original submission interval |
| --- | ---: | ---: |
| 1×, originals only | 100.06% | 30.31 ms |
| 1×, supplemental recording | 100.06% | 36.28 ms |
| 2×, supplemental recording | 100.00% | 30.52 ms |
| 2×, originals only | 100.08% | 18.68 ms |

The 2× preview's longest submission interval corresponded to a
35.74 ms gap between producer frames. Inside that source gap the
emulation thread was ready to run in all four snapshots. The
video thread was waiting in three. Packet resolution and graphics
decoding overlapped the gap. The snapshots do not quantify how
long the emulation thread waited for CPU time.

Each run had 1,101 continuous Windows audio packets in the
11-second evaluation window. Neither 2× run had a mixer shortage
there. All four ended with 39 health and zero ordinary interpreter
fallback. The earlier sustained slowdown did not recur during
thread sampling.

### Game speed between recording segments

The pacing verifier's capture report now measures original-frame
timing between validated recording ranges. It uses producer
timestamps and excludes the recorded endpoints, where retirement
or rearming may affect timing. The report clips the result to the
requested analysis window.

In two of the slow staged Vulkan runs, the first interval between
recordings held 61.89% and 72.25% game speed for 3.32 and 4.27 wall
seconds. A later interval from the first run recovered to 102.63%
over 1.51 seconds, clipped at the end of the analysis window.
The guard retired recording before those slow intervals. The
slowdown continued without new recording packets, while stream
cleanup and other host activity could still overlap those intervals.

### Replay worker CPU use between recordings

The staged 1× Vulkan pursuit replay sampled Windows process CPU
time before and after the first recording restarted. On three
default runs, the two Direct3D workers averaged a combined
8.01–8.25 logical cores during the early interval. They averaged
0.31–0.39 cores in steady pursuit. The early samples covered
about two to three seconds and began at original 300.

Limiting each worker's shader precompiler to two threads in its
private profile yielded 7.28 and 8.62 combined cores during the
early intervals. An additional per-thread sample attributed most
CPU time to unnamed threads. Threads named for the shader compiler
averaged 0.12 cores combined over originals 300–410. This sample
did not identify the modules responsible for the unnamed threads.

A private trial restricted each worker to two logical processors
during startup and restored its original process affinity after
18 seconds. The early interval used 3.88 combined worker cores
and ran at 99.94% game speed, compared with 98.18–102.62% in the
three default runs. Steady pursuit ran at 100.00% with continuous
Windows audio. Both workers reused their process for the next
stream. The affinity trial establishes a lower CPU budget during
the sampled interval. It is a single run and leaves the effect on
low-core CPUs and cold shader startup open.

### Startup affinity and supplemental frame recovery

Two opposite-order pairs compared the default workers with a
temporary two-logical-processor mask per worker. Two more runs
applied the same masks only after detecting sustained worker CPU
usage. The adaptive trial restored both inherited masks less than
eight seconds after applying them. These were private Windows
Vulkan replays at 1×, 165.003 Hz and the original guest clock.
The comparison aligns 180 original intervals after the restore.

| Worker run | Combined worker CPU in logical cores | Game speed | Supplemental submissions |
| --- | ---: | ---: | ---: |
| Mask from startup | 3.65 | 100.05% | 0 |
| Default | 7.81 | 100.72% | 110 |
| Default | 8.56 | 100.36% | 108 |
| Mask from startup | 3.75 | 100.11% | 0 |
| Mask after observed CPU burst | 3.87 | 100.06% | 68 |
| Mask after observed CPU burst | 3.88 | 99.88% | 0 |

The replacement recording began 136 originals after the first
recording in both default runs. The startup mask trials took 288
and 508 originals. The adaptive trials took 204 and 228 originals.
All runs reached the same story progress and 39 health and exited
natively with zero ordinary interpreter fallback. The lower CPU
use came with slower recovery of supplemental rendering, so the
affinity masks remain confined to the diagnostic trials.

### Replay worker priority during startup

Two opposite-order pairs used the same 1x Vulkan replay at
165.003 Hz and the original guest clock. The trial lowered the
two Direct3D workers from below-normal to idle priority after
two CPU samples above five combined logical cores. It restored
both inherited priorities within five seconds. The measurement
window covers the same 180 original intervals after restore.

| Pair | Worker priority during burst | Combined worker CPU in logical cores | Game speed | Supplemental submissions |
| --- | --- | ---: | ---: | ---: |
| First | Idle | 8.35 | 100.12% | 106 |
| First | Below normal | 8.20 | 102.81% | 0 |
| Second | Below normal | 7.06 | 100.96% | 51 |
| Second | Idle | 9.09 | 100.07% | 119 |

The idle-priority runs restarted capture 140 originals after
the first recording began. The paired defaults took 256 and
152 originals. The earlier default pair took 136 originals
and produced 108 to 110 supplemental submissions, comparable to
the idle-priority trials. All four runs ended at the same story
progress and 39 health with normal shutdown and zero ordinary
interpreter fallback. The shipped priority stays below normal
pending evidence of a repeatable gain under contention.
