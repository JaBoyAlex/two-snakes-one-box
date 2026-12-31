# Two Snakes, One Box

![Two snakes draped across a striped cardboard box with a high oval peephole](docs/assets/two-snakes-one-box-cover.webp)

A work-in-progress native recompilation project for **Metal Gear Solid: The Twin Snakes** on GameCube, with local-disc setup and RecompLauncher integration.

- Available now — Windows release, Easy Setup, controller remapping, mod and texture-pack controls, fullscreen options and experimental widescreen presets.
- Still being tested — Broader hardware performance, controller coverage, widescreen visuals and a continuous playthrough. Existing validation includes both-disc checkpoints, disc switching, saves and the ending.
- Planned / in development — Further display improvements, unlocked rendering that preserves gameplay timing, Linux/macOS packages and graphics features such as Reflex, FSR, DLSS and DLAA.


<a href="https://recomplauncher.com/game/two-snakes-one-box"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

## Windows setup

You’ll need both **USA revision 0** discs matching `supported-builds.json`. The project distributes its source and runtime tooling. Setup builds the game from your discs locally.

1. Install from the [RecompLauncher listing](https://recomplauncher.com/game/two-snakes-one-box) or extract the Windows x64 ZIP from the [stable Windows release](https://github.com/JaBoyAlex/two-snakes-one-box/releases/tag/v0.1.3).
2. Open **Easy Setup** in RecompLauncher, or run `TwinSnakes.exe` from the extracted folder. Select **Disc 1** and **Disc 2** in order. RVZ, GCZ, ISO and GCM files are accepted.
3. Wait for setup to validate the discs and compile the game locally.
4. Press **Play** in RecompLauncher or reopen `TwinSnakes.exe`. Keep the data folder to retain your settings and saves.

Check the game's **Updates** tab for **v0.1.3**. If RecompLauncher still shows the previous version, use the Windows ZIP above and keep your existing data folder.

To import an existing local build in RecompLauncher beta 68, open Settings and choose **Bring Your Games**, **Pick a Folder**, **Go Through Them**, then **Add Without Updates**.

## Fullscreen and controls

In RecompLauncher, open **Video** and set **Display mode** to **Borderless fullscreen**. If you still see side bars, choose **Screen fit → Fill display (stretched)** to stretch the original picture. To see more of the 3D scene, try the experimental wide projection matching your monitor. Menus, movies and effects can look different in those modes.

Press **F3** while playing to change controller bindings, even in fullscreen. Select the GameCube input you want to change, choose **Detect input**, press the new button and select **Save**.


**[Windows v0.1.3 stable](https://github.com/JaBoyAlex/two-snakes-one-box/releases/tag/v0.1.3)** adds Confirm and Back hints on the title menu, individual mod and texture pack switches, and exact 2560x1080 and 3440x1440 projection presets. Start at 1x internal resolution with separate CPU and video threads. [Test results and limitations](docs/STATUS.md#windows-v013-release-decision)

The GitHub repository dates to November 23, 2026. The same day, the project [documented Windows gameplay](https://github.com/JaBoyAlex/two-snakes-one-box/blob/de536bf88ef011991535e214ee790a4ab5424762/docs/STATUS.md). The [gminustwo/mgs-snakes repository](https://github.com/gminustwo/mgs-snakes) was created five days later.

## Approach

[DolRecomp](https://github.com/ExpansionPak/DolRecomp) translates the PowerPC executable to C. A normal host compiler builds the native game module. [ModernGekko](https://github.com/ExpansionPak/ModernGekko) provides the Dolphin-derived graphics, audio, input and hardware runtime. Exact dependency commits are in `dependencies.lock.json`.

This is a recompilation with a hardware compatibility runtime. Native code generation alone does not establish gameplay compatibility, increased performance or accurate timing. Interpreter fallback, if used during diagnosis, must be reported separately from native execution.

## Development

We are Open to feedback and actively check pull requests! All contributors are welcome!

[Share feedback or report a bug](https://github.com/JaBoyAlex/two-snakes-one-box/issues) · [Open a pull request](https://github.com/JaBoyAlex/two-snakes-one-box/pulls)

See [BUILDING.md](docs/BUILDING.md) for the source workflow, [STATUS.md](docs/STATUS.md) for measured results and [ROADMAP.md](docs/ROADMAP.md) for release gates.

Standalone and RecompLauncher launches use the same controller setup. The Windows build automatically maps the first recognized SDL gamepad to port 1 when that port has no saved mapping. The keyboard is the fallback when no gamepad is available. Custom bindings are read from `user/Config/GCPadNew.ini` in the game's data folder. Physical XInput buttons and automatic reassignment after reconnect have been verified on Windows. Other controller types still need hardware testing.

On Windows, open **File → Controls** while playing or press **F3**, including in fullscreen. Choose a device and layout, select a GameCube input, then assign an input from the list or use **Detect input**. **Save** applies the new bindings immediately. The standalone **TwinSnakes.exe --settings** command opens the same remapper without booting the game. [Controller presets, mods, widescreen and Discord setup](docs/BUILDING.md#player-settings)

Psycho Mantis reads your inputs from controller port 1 to dodge your attacks. When he starts dodging, press **F2** to move your controller to virtual port 4. You can also press both stick buttons together (**L3 + R3**) on a compatible gamepad. Use the same shortcut again after the fight to switch back. On Windows, **File → Controller Port 1 / 4** also works. The shortcut needs a standard emulated GameCube controller on port 1 and an available port 4. Each new session starts with the configured port assignments.

Windows x64 is the first supported target. Steam Deck and native Linux are the next platform targets. Android ARM64 and macOS also require platform builds and device validation. See the [platform roadmap](docs/ROADMAP.md#7-other-platforms-and-extras).

## Resolution and frame rate

In RecompLauncher, open **Game Settings → Video → Monitor** to choose where the game opens. **Default display** uses the Windows primary display. Your selection applies on the next launch. [Display settings guide](docs/BUILDING.md)

Fresh game profiles on Windows default to **Separate threads** for CPU and video. Use this setting if the game runs in slow motion on **Shared thread**. Shared can use less CPU in sections that still hold original game speed. Existing profiles keep their saved setting. To compare both, open **Game Settings → Show Advanced Options → CPU and video threading**, restart the game, and replay the same section. [Threading measurements](docs/PERFORMANCE.md#dev285-threading-on-direct3d-11-and-opengl)

The development build offers higher internal render scales and borderless fullscreen at the monitor's desktop resolution. The display tests still need broader monitor, DPI, HUD and effects coverage. Uncapped rendering follows baseline stability and must preserve movement speed, animation, physics, audio and cutscene timing. NVIDIA Reflex, DLSS and DLAA follow the renderer work. [Performance measurements and tool comparisons](docs/PERFORMANCE.md)

### Reporting a slowdown

Include the build version, CPU, GPU and graphics driver, graphics backend, internal resolution, and the disc and scene where the slowdown starts. In windowed mode, the title bar shows render FPS and game speed. Report both and mention whether audio stutters.

For a shareable summary, enable **Game Settings → Show Advanced Options → Save a performance report**, replay the slow section, then quit while that section is still recent. The launcher writes `logs/performance-report.json` inside the game's data folder. It includes up to about one minute of game speed and frame counts, the requested graphics settings, the active graphics backend and internal resolution when available, and basic CPU and OS information. It also records explicitly configured CPU and video threading, GPU synchronization, and experimental CPU-saving settings. It samples every half second and tracks pauses separately for game time, new framebuffer submissions, and presentation callbacks. The `render_counter` field identifies the older frame counter when the runtime lacks the new framebuffer count. On Windows it includes the game's average CPU use in logical cores and CPU time per second of game progress, plus installed GPU models and driver versions when available. For fullscreen issues, the report includes the requested display mode and available monitor, window, DPI and Vulkan swapchain measurements. Include the scene alongside the report. If your PC has multiple GPUs, mention which one ran the game if you know.

If you can replay the same scene, use **Game Settings → Video → Internal resolution** to compare your current scale with **1×** on the same backend. Then compare Vulkan and Direct3D 11 at **1×** if both run on your PC. Restart after changing the backend and report which combinations you tested. Keep disc files, saves and raw logs local. [Report a slowdown](https://github.com/JaBoyAlex/two-snakes-one-box/issues)

## Files and saves

`--data PATH` moves all generated content, saves, settings and logs together. RecompLauncher's `RECOMPLAUNCHER_DATA` is honored. Standalone installs with `portable.txt` use `recompdata` beside the program; otherwise the normal per-user application-data directory is used. Never upload that data directory when reporting an issue.

This is an unofficial project, unaffiliated with Konami, Silicon Knights or Nintendo. Names identify the original game. See [THIRD_PARTY.md](THIRD_PARTY.md) for dependency licensing.
