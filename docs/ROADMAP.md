# Release gates

Work through the gates in order. Runtime fixes and installer tests can overlap once they can use the same pinned build. [STATUS.md](STATUS.md) tracks the latest evidence.

Test the exact Windows release package at original gameplay timing. Use verified checkpoints to cover the required routes and reproduce known faults. Record the build, profile, checkpoints and observed results in STATUS.md.

| Order | Work | Exit evidence |
| --- | --- | --- |
| Now | Stabilize the Windows runtime at original timing. Use the Ocelot introduction and Tower A to measure sustained CPU cost, then replay the affected gameplay and dialogue checkpoints with normal audio. Investigate intermittent long gaps and the earlier guest CPU fault. | Repeatable speed and pacing results on both discs, with crash and timing findings resolved for the release profile. |
| Now | Investigate reported slowdown on GTX 1060 and GTX 1070 graphics cards and CPUs around the Core i7-7700. Compare 1× and higher internal scales, graphics backends, and CPU/video threading at original cadence. | Reproduce and fix the slowdowns, then verify game speed, frame pacing and audio on representative older hardware. |
| Next | Validate the gameplay checkpoints and test the installer in RecompLauncher on a clean Windows account. | Representative gameplay on both discs, the in-game disc change and save restart, the ending and cleared-game save, controller reconnect, and install, update and repair inside RecompLauncher. |
| First stable release | Stage the verified build and check the portable package and release assets. | Completed gameplay and install gates, clean source and license audit, and recorded compatibility limits. |
| Display update | Finish monitor-native output and validate higher internal resolution. | Matching aspect ratio, HUD, movie and effect behavior across the supported display settings. |
| Frame-rate update | Unlock independent scene rendering for gameplay and real-time cutscenes. | Repeatable comparisons show original simulation, script and audio timing with new renders above the original cadence. |
| PC graphics follow-ups | Evaluate NVIDIA Reflex with On + Boost once presentation pacing is stable. Prepare shared temporal inputs for FSR 3.1 upscaling, then evaluate DLSS Super Resolution and DLAA. | Measured latency, GPU cost and image quality on supported hardware. |

## 1. Reproducible bring-up

- Pin the recompiler, runtime and build inputs.
- Build the runtime and validate both disc identities, revisions and content hashes locally.
- Translate and compile the original game executable.
- Reach the title screen through a loaded native module. Record native/fallback execution evidence.

## 2. Gameplay compatibility

- Verify controls, rumble, analog inputs, menus, loading and room transitions.
- Verify that a controller connected before startup works on port 1 without setup, and that disconnecting and reconnecting it after boot restores input.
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
- Test the packaged release on a clean Windows account without developer tools.
- Test cancellation, paths with spaces and non-ASCII characters, interrupted builds and retries.
- Validate installation and settings inside RecompLauncher, including Big Picture.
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

Linux/Steam Deck and macOS need native builds and hardware validation.

## 8. Older hardware compatibility

- Use GTX 1060 and GTX 1070 systems and a Core i7-7700-class CPU as the first hardware targets for slowdown reproduction. Run 1× and a higher scale with Vulkan, Direct3D 11 and OpenGL where available. Keep the scene, input and guest clock comparable. Record driver versions, cold and warm start, game speed, frame intervals and audio.
- Audit the instruction sets used by the Windows launcher, runtime, bundled setup tools and locally generated module. Test older x64 processors on both sides of any suspected instruction-set requirement. Test older graphics hardware and drivers against each backend's verified capabilities.
- Verify fresh Easy Setup, native boot on both discs, and representative gameplay with original timing on each configuration before claiming support. Publish the measured CPU and graphics requirements and note known backend limitations. Keep higher-refresh validation separate from baseline compatibility.
