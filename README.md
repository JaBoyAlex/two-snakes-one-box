# Two Snakes, One Box

A work-in-progress native recompilation project for **Metal Gear Solid: The Twin Snakes** on GameCube, with local-disc setup and RecompLauncher integration.

The GitHub repository dates to November 23, 2026. The same day, the project [documented Windows gameplay](https://github.com/JaBoyAlex/two-snakes-one-box/blob/de536bf88ef011991535e214ee790a4ab5424762/docs/STATUS.md). The [gminustwo/mgs-snakes repository](https://github.com/gminustwo/mgs-snakes) was created five days later.

**Windows release status.** Dev.73 is available as a Windows x64 development prerelease. It passed fresh setup, native boot on both discs, cache repair and a RecompLauncher beta 68 managed update. A separate clean Windows account reached Ready to Play and launched the opening sequence through RecompLauncher. The public catalog listing is pending. [Download dev.73](https://github.com/JaBoyAlex/two-snakes-one-box/releases/tag/v0.1.0-dev.73-codec) · [Validation details](docs/STATUS.md#december-1-windows-prerelease)

Players will provide both **USA revision 0** discs matching `supported-builds.json`. Commercial game data and generated game code are never included in this repository or release downloads.

<a href="https://recomplauncher.com"><picture><source media="(prefers-color-scheme: dark)" srcset="https://recomplauncher.com/assets/press/launcher/badge-light.svg"><img alt="Get it on RecompLauncher" src="https://recomplauncher.com/assets/press/launcher/badge-dark.svg" height="48"></picture></a>

## Windows setup

1. Extract the Windows x64 ZIP from the [dev.73 release](https://github.com/JaBoyAlex/two-snakes-one-box/releases/tag/v0.1.0-dev.73-codec), or install from RecompLauncher once its public listing is live.
2. Open **Easy Setup** in RecompLauncher, or run `TwinSnakes.exe` from the extracted folder. Select **Disc 1** and **Disc 2** in order. RVZ, GCZ, ISO and GCM files are accepted.
3. Wait for setup to validate the discs and compile the game locally.
4. Press **Play** in RecompLauncher or reopen `TwinSnakes.exe`. Keep the data folder to retain your settings and saves.

To import an existing local build in RecompLauncher beta 68, open Settings and choose **Bring Your Games**, **Pick a Folder**, **Go Through Them**, then **Add Without Updates**.

## Approach

[DolRecomp](https://github.com/ExpansionPak/DolRecomp) translates the PowerPC executable to C. A normal host compiler builds the native game module. [ModernGekko](https://github.com/ExpansionPak/ModernGekko) provides the Dolphin-derived graphics, audio, input and hardware runtime. Exact dependency commits are in `dependencies.lock.json`.

This is a recompilation with a hardware compatibility runtime. Native code generation alone does not establish gameplay compatibility, increased performance or accurate timing. Interpreter fallback, if used during diagnosis, must be reported separately from native execution.

## Development

See [BUILDING.md](docs/BUILDING.md) for the source workflow, [STATUS.md](docs/STATUS.md) for measured results and [ROADMAP.md](docs/ROADMAP.md) for release gates.

Standalone and RecompLauncher launches use the same controller setup. The Windows runtime automatically maps the first recognized SDL gamepad to port 1, uses a saved GameCube controller profile if one exists, and falls back to the keyboard when no gamepad is available. Physical XInput buttons and automatic reassignment after reconnect have been verified on Windows. Other controller types still need hardware testing.

On Windows dev.34 and later, press **F2** or choose **File → Controller Port 1 / 4** to move the current mapping between ports during play. The shortcut needs a standard emulated GameCube controller on port 1 and an available port 4. Each new session starts with the configured port assignments.

Windows x64 is the first target. Linux and macOS packaging will follow verified builds on those platforms.

## Resolution and frame rate

In RecompLauncher, open **Game Settings → Video → Monitor** to choose where the game opens. **Default display** uses the Windows primary display. Your selection applies on the next launch. [Display settings guide](docs/BUILDING.md)

Fresh game profiles on Windows default to **Separate threads** for CPU and video. This improved Ocelot's pacing and increased CPU usage. Existing profiles keep their saved setting. To choose **Shared thread**, open **Game Settings → Show Advanced Options → CPU and video threading** and restart the game. [Threading measurements](docs/PERFORMANCE.md#november-30-stability-replays)

The development build offers higher internal render scales and borderless fullscreen at the monitor's desktop resolution. The display tests still need broader monitor, DPI, HUD and effects coverage. Uncapped rendering follows baseline stability and must preserve movement speed, animation, physics, audio and cutscene timing. NVIDIA Reflex, DLSS and DLAA follow the renderer work. [Performance measurements and tool comparisons](docs/PERFORMANCE.md)

## Files and saves

`--data PATH` moves all generated content, saves, settings and logs together. RecompLauncher's `RECOMPLAUNCHER_DATA` is honored. Standalone installs with `portable.txt` use `recompdata` beside the program; otherwise the normal per-user application-data directory is used. Never upload that data directory when reporting an issue.

This is an unofficial project, unaffiliated with Konami, Silicon Knights or Nintendo. Names identify the original game. See [THIRD_PARTY.md](THIRD_PARTY.md) for dependency licensing.
