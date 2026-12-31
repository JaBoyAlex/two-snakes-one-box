# Release gates

## Stable Windows releases

Qualify the exact Windows x64 ZIP at the original 486 MHz guest clock with both USA revision 0 discs. Record the archive hash, test machine, settings, checkpoint results, limitations and supported configurations in [STATUS.md](STATUS.md). Keep the public runtime free of game content and include the matching source, notices and checksums.

A release needs a working installation and update path, native execution, usable controls, save integrity, representative play on both discs, the story handoff and the ending checks below. Block on reproducible crashes, hangs, lost saves, broken controls or installation, material visual regressions, or sustained timing or audio failures on a supported configuration. Investigate failed tests and retain the results, including runs under resource contention.

For baseline timing, repeat Ocelot and Tower A at 1× with normal priority, standard CPU settings, audio enabled and no competing builds. Use the existing 97–103% speed check alongside frame gaps, audio continuity and observed gameplay. Evaluate each backend separately. Document slowdowns under heavy load and at higher render scales. Do not promise performance on untested hardware.

For unchanged components, cite the relevant previous regression tests and repeat the affected paths when dependencies or behavior change. Keep optional modes isolated until their own checks pass. Track broader hardware, controller and launcher coverage below even after a stable release.

| Order | Work | Exit evidence |
| --- | --- | --- |
| Stable | Verify the package using sections 1–3. | Published test record and supported configurations, with no unresolved core regression on those configurations. |
| Compatibility | Investigate reported slowdowns on GTX 1060 and GTX 1070 graphics cards and CPUs around the Core i7-7700. Compare scales, backends and threading. | Game speed, frame pacing and audio measured on representative older hardware before claiming support. |
| Display update | Finish monitor-native output and validate higher internal resolution. | Matching aspect ratio, HUD, movie and effect behavior across the supported display settings. |
| Frame-rate update | Unlock independent scene rendering for gameplay and real-time cutscenes. | Repeatable comparisons show original simulation, script and audio timing with new renders above the original cadence. |
| PC graphics follow-ups | Evaluate NVIDIA Reflex with On + Boost once presentation pacing is stable. Prepare shared temporal inputs for FSR 3.1 upscaling, then evaluate DLSS Super Resolution and DLAA. | Measured latency, GPU cost and image quality on supported hardware. |

## 1. Reproducible bring-up

- Pin the recompiler, runtime and build inputs.
- Build the runtime and validate both disc identities, revisions and content hashes locally.
- Translate and compile the original game executable.
- Reach the title screen through a loaded native module. Record native/fallback execution evidence.

## 2. Gameplay compatibility

- Verify movement, action buttons, analog input, menus, loading and room transitions. Check that keyboard fallback works without a gamepad.
- Verify port 1 assignment and saved mappings. Track physical reconnect, vibration and device-specific behavior separately for each controller family. Only claim hardware behavior that was tested.
- Verify codec conversations, movies, music and sound effects against the original timing.
- Verify memory-card creation, save/load, process restart and update persistence.
- Boot both discs and play representative checkpoints on each, including a boss encounter and a scripted transition.
- Start on Disc 1 at the story door, trigger the game's Disc 2 mount, resume gameplay and write a new memory-card save. Restart the package and resume movement from that save with Disc 2 mounted.
- Start from a late Disc 2 checkpoint, clear the final encounter and reach the score screen after the ending and credits. Write a cleared-game save and confirm the next launch recognizes it.
- Replay the known crash, slowdown and rendering regressions on the release profile. Record original game speed, pacing and audio in the affected checkpoints.
- Track a continuous two-disc playthrough as optional follow-up coverage.

## 3. Easy installation

- One portable executable for setup and play, with a standalone file picker.
- RecompLauncher named inputs for both discs, visible setup progress and useful failure messages.
- Test with a fresh player profile, isolated user directories and only Windows system tools on PATH, or on a clean Windows account without developer tools. Record which environment was used.
- Test cancellation, paths with spaces and non-ASCII characters, interrupted builds and retries.
- Validate the RecompLauncher manifest, installer component, setup and Play commands, settings, upgrade and repair. Check the desktop and Big Picture interfaces when those flows change. Record separate-account and full UI coverage separately from component tests.
- Publish only open-source tooling and runtime files, with required license/source notices.

## 4. Display improvements

- Fullscreen output follows the selected monitor's desktop resolution.
- Add widescreen and ultrawide support. Validate 16:9, 21:9 and 32:9 in gameplay, codec calls, menus and cutscenes. Check camera framing, HUD placement and effects. Keep the original display mode available.
- Add an optional full-screen framing mode for real-time cutscenes. Verify camera cuts, subtitles and fades at each supported aspect ratio. Keep original framing available and preserve prerecorded movies at their source aspect ratio.
- Expose the validated aspect ratio choices in RecompLauncher Game Settings.
- Higher internal resolution preserves aspect ratio, HUD placement, movies and effects.
- Measure GPU cost and test more than one graphics backend.

## 5. Frame-rate work

Read-only timing traces can run alongside baseline testing. The private prototype renders independent poses in the Dock and player-controlled Heliport while keeping the original simulation schedule. The Heliport preview has a full 40-second windowed measurement on the 165 Hz monitor. The Disc 2 pursuit preview restores input and extra renders after a cutscene, reuses its command slots, and runs until the window closes. The previews still use route-specific transition rules. Extend those paths across longer gameplay and more room loads, and use matched checkpoints and inputs to validate fullscreen, variable refresh, real-time cutscenes and more hardware. Before exposing the mode, verify the gameplay compatibility and display gates above. [Heliport display measurements](PERFORMANCE.md#forty-second-live-heliport-checkpoint) and [continuous pursuit measurements](PURSUIT-PLAYTEST.md#continuous-pursuit-playtest)

- Trace gameplay updates, animation, physics, camera transforms, input sampling and decoder frame timing using replays at the original game speed.
- Prototype direct rendering from camera and animation evaluated at the presentation cadence. Compare gameplay state, script timing, and audio against the original run.
- Verify that additional draws leave authoritative gameplay state unchanged and produce a new scene render. Compare matched guest simulation ticks and report repeated presentations separately.
- Include real-time cutscenes. Compare camera cuts, animation cues and dialogue timing with the original. Preserve source cadence and audio sync for prerecorded footage before evaluating optional smoothing.
- Keep the original frame-rate mode available.
- Test fixed 60/120/144/165 Hz and variable refresh at monitor-native output without changing game speed or audio timing. The 120 Hz profile uses one midpoint render, and the 165 Hz profile schedules one-third and two-thirds poses independently. Measure distinct monitor pictures and submission gaps for each profile.
- Expose an unlocked option in RecompLauncher only after those tests pass.
- When the stable unlocked-framerate build is public, update the GitHub repository's About description to advertise it. Use “Native PC recompilation of Metal Gear Solid: The Twin Snakes with unlocked framerates.” Verify the description on the public repository page.
- Validate that world simulation, game timers, DSP/audio mixing, dialogue and movies advance at the same rate with the cap removed. Report simulation ticks, scene renders, repeated presents and video playback cadence separately.

## 6. Optional PC graphics features

The [graphics integration audit](GRAPHICS-INTEGRATION.md) records the capture points, missing frame inputs and timing evidence for this work.

- After presentation pacing is stable, evaluate NVIDIA Reflex Low Latency and expose **Off**, **On** and **On + Boost** on supported GPU, driver and renderer combinations. Use **Off** by default and check that the baseline presentation path works on unsupported systems. [NVIDIA Reflex integration guide](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideReflex.md)
- Compare the three Reflex modes at original game timing in CPU-bound and GPU-bound scenes. Record input, simulation, submission and present markers. Measure input-to-present latency, frame pacing, GPU clocks and power to document the trade-off of **On + Boost**. Check fullscreen and variable refresh before exposing the setting. [NVIDIA Reflex verification checklist](https://developer.nvidia.com/rtx/streamline/get-started)
- After monitor-native output is validated, build shared temporal inputs for both upscalers. Capture scene color before compositing the HUD, expose depth and motion vectors for the camera and moving objects, and track jitter and history resets across camera cuts and room loads. Keep native scaling and FXAA available on the baseline graphics path. [AMD FSR 3.1 upscaler guide](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-upscaler/) and [NVIDIA DLSS integration guide](https://github.com/NVIDIA-RTX/Streamline/blob/main/docs/ProgrammingGuideDLSS.md)
- Prototype FSR 3.1 upscaling first, then use the same renderer inputs to evaluate DLSS Super Resolution and DLAA. Compare GPU frame time and image quality against native output with FXAA. Check characters, effects, camera cuts, the HUD, and prerecorded movies at each supported aspect ratio.
- Evaluate optional FSR 3.1 Frame Generation after baseline presentation and the independent native high-refresh mode are validated. Measure its effect on latency and pacing, and verify that generated frames preserve HUD placement and original gameplay timing. [AMD FSR 3.1 frame generation guide](https://gpuopen.com/manuals/fidelityfx_sdk/techniques/super-resolution-interpolation/)

## 7. Other platforms and extras

- Verify the Discord Rich Presence toggle against the desktop client using the project’s registered Application ID.
- Check Xbox, PlayStation, Nintendo and GameCube prompts on physical controllers, including reconnects and saved bindings. Built-in replacements cover four standalone face-button prompts. The title, idle Codec, pause-map and memory-card hints follow supported Xbox, PlayStation and keyboard bindings. Check the remaining prompts embedded in larger textures.
- Add a RecompLauncher option to skip the intro movie. Verify that the game reaches the intended menu and plays the subsequent story sequences normally.

- Add RecompLauncher achievement support after the core release work, once gameplay events are reliable. Verify that unlocks appear in RecompLauncher and that reloading a save or replaying an event does not award them twice. [Recomp Achievements integration guide](https://github.com/elripalda/RecompLauncher/blob/main/docs/DEVELOPERS.md#achievements)

- Resume platform ports after the Windows unlocked-framerate release. Prioritize Steam Deck within the Linux work. Check the Windows package under Proton for a practical first path, including disc setup, controller-only launch in Gaming Mode, fullscreen at 1280×800, audio, saves and disc handoff. [Valve's Steam Deck compatibility criteria](https://partner.steamgames.com/doc/steamhardware/compat)
- Bring up the pinned native Linux runtime and locally compiled game module. Validate Vulkan, Wayland and X11, Deck controls and suspend/resume on physical hardware. Package for a SteamOS library without changing the immutable OS image. Verify original timing before extending unlocked rendering to this platform.
- Add an Android ARM64 build. Verify native recompilation, Vulkan presentation, scoped disc import and save storage, physical gamepad input, and pause/resume on a device. Measure baseline audio, pacing, heat and sustained performance before offering unlocked rendering. Keep generated game data on the player's device. [Android NDK native APIs](https://developer.android.com/ndk/guides/stable_apis)
- macOS remains a separate native build and hardware validation target.

## 8. Older hardware compatibility

- Use GTX 1060 and GTX 1070 systems and a Core i7-7700-class CPU as the first hardware targets for slowdown reproduction. Run 1× and a higher scale with Vulkan, Direct3D 11 and OpenGL where available. Keep the scene, input and guest clock comparable. Record driver versions, cold and warm start, game speed, frame intervals and audio.
- Audit the instruction sets used by the Windows launcher, runtime, bundled setup tools and locally generated module. Test older x64 processors on both sides of any suspected instruction-set requirement. Test older graphics hardware and drivers against each backend's verified capabilities.
- Verify fresh Easy Setup, native boot on both discs, and representative gameplay with original timing on each configuration before claiming support. Publish the measured CPU and graphics requirements and note known backend limitations. Keep higher-refresh validation separate from baseline compatibility.
