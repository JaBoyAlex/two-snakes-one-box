"""Compile and stage only open-source runtime files, never game-derived output."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
PREVIEW_RUNTIME_DLLS = {'amd_fidelityfx_vk.dll', 'nvngx_dlss.dll', 'tsb-dlss-probe.dll'}
WINDOWS_EXTERNAL_NOTICES = (
    'bzip2/bzip2/LICENSE',
    'cpp-optparse/cpp-optparse/LICENSE',
    'cubeb/cubeb/LICENSE',
    'curl/curl/COPYING',
    'enet/enet/LICENSE',
    'FatFs/LICENSE.txt',
    'fmt/fmt/LICENSE',
    'glslang/glslang/LICENSE.txt',
    'hidapi/hidapi-src/LICENSE.txt',
    'hidapi/hidapi-src/LICENSE-bsd.txt',
    'hidapi/hidapi-src/LICENSE-gpl3.txt',
    'hidapi/hidapi-src/LICENSE-orig.txt',
    'imgui/imgui/LICENSE.txt',
    'implot/implot/LICENSE',
    'liblzma/COPYING',
    'libspng/libspng/LICENSE',
    'libusb/libusb/COPYING',
    'lz4/lz4/LICENSE',
    'LZO/COPYING',
    'mbedtls/LICENSE',
    'minizip-ng/minizip-ng/LICENSE',
    'pugixml/pugixml/LICENSE.md',
    'SDL/SDL/LICENSE.txt',
    'SFML/SFML/license.md',
    'spirv_cross/SPIRV-Cross/LICENSE',
    'tinygltf/tinygltf/LICENSE',
    'Vulkan-Headers/LICENSE.md',
    'Vulkan-Headers/LICENSES/Apache-2.0.txt',
    'Vulkan-Headers/LICENSES/MIT.txt',
    'VulkanMemoryAllocator/LICENSE.txt',
    'xxhash/xxHash/LICENSE',
    'zlib-ng/zlib-ng/LICENSE.md',
    'zstd/zstd/COPYING',
    'zstd/zstd/LICENSE',
)
WINDOWS_INLINE_NOTICES = (
    'Bochs_disasm/dis_decode.cc',
    'FreeSurround/source/FreeSurroundDecoder.cpp',
    'FreeSurround/source/KissFFT.cpp',
)
PATCH_PREREQUISITES = {
    'moderngekko-title-render-fps.patch': ('moderngekko-title-game-speed.patch',),
    'moderngekko-windows-per-monitor-dpi.patch': ('moderngekko-windows-utf8-paths.patch',),
    'moderngekko-windows-long-paths.patch': ('moderngekko-windows-per-monitor-dpi.patch',),
    'moderngekko-skip-duplicate-game-inspection.patch': ('moderngekko-disc-pair.patch',),
    'moderngekko-cache-asset-relative-paths.patch': ('moderngekko-windows-asset-hash.patch',),
    'moderngekko-graphics-config-compatibility.patch': ('moderngekko-direct3d11-settings.patch',),
    'moderngekko-opengl-ubershader-setting.patch': ('moderngekko-twin-snakes-xfb-default.patch',),
    'moderngekko-automation-throttle-clock.patch': ('moderngekko-automation-guest-ticks.patch',),
    'moderngekko-automation-pad-sequence.patch': ('moderngekko-automation-pad-fields.patch',),
    'moderngekko-automation-live-input-status.patch': (
        'moderngekko-automation-pad-sequence.patch', 'moderngekko-automation-throttle-clock.patch'),
    'moderngekko-automation-paused-pad-sequence.patch': (
        'moderngekko-automation-live-input-status.patch',),
    'moderngekko-status-runner-cpu-time.patch': ('moderngekko-automation-graphics-status.patch',),
    'moderngekko-d3d-shader-seed-feature-level.patch': ('moderngekko-generate-d3d-shader-cache.patch',),
    'recompcore-bp-masked-write.patch': ('recompcore-bp-early-return.patch',),
    'recompcore-d3d-shader-seed-feature-level.patch': ('recompcore-d3d-default-adapter.patch',),
    'recompcore-d3d-driver-threading-setting.patch': ('recompcore-d3d-shader-seed-feature-level.patch',),
    'recompcore-gamepad-bindings.patch': ('recompcore-auto-gamepad.patch',),
    'recompcore-indexed-xf-direct-snapshot.patch': ('recompcore-indexed-xf-memory.patch',),
    'recompcore-headless-vulkan-frame-resources.patch': ('recompcore-headless-vulkan-submit.patch',),
    'recompcore-twin-snakes-codec-shortcut.patch': (
        'recompcore-gamepad-bindings.patch', 'recompcore-empty-gamepad-config.patch'),
    'recompcore-auto-gamepad-port-one.patch': ('recompcore-twin-snakes-codec-shortcut.patch',),
    'recompcore-win32-fullscreen.patch': ('recompcore-win32-window-teardown.patch',),
    'recompcore-twin-snakes-controller-port.patch': ('recompcore-win32-fullscreen.patch',),
    'recompcore-win32-focus-speed.patch': ('recompcore-twin-snakes-controller-port.patch',),
    'recompcore-win32-title-queue.patch': ('recompcore-win32-focus-speed.patch',),
    'recompcore-win32-monitor-position.patch': ('recompcore-win32-title-queue.patch',),
    'recompcore-win32-display-selection.patch': ('recompcore-win32-monitor-position.patch',),
    'recompcore-win32-fullscreen-recovery.patch': ('recompcore-win32-display-selection.patch',),
    'recompcore-fixed-range-linking.patch': ('recompcore-fallback-linking.patch',),
    'recompcore-fixed-dispatch-bounds.patch': ('recompcore-fixed-range-linking.patch',),
    'recompcore-trim-native-chunk-lookup.patch': ('recompcore-verified-virtual-code.patch',),
    'recompcore-profile-jit-routing.patch': (
        'recompcore-fixed-fallback-lookup.patch', 'recompcore-cache-batch-accounting.patch'),
    'recompcore-fixed-fallback-lookup.patch': ('recompcore-trim-native-chunk-lookup.patch',),
    'recompcore-mod-cold-dispatch.patch': ('recompcore-cache-dispatch.patch',),
    'recompcore-jit-register-transactions.patch': ('recompcore-jit-register-locations.patch',),
    'recompcore-cache-bat-translation.patch': ('recompcore-cache-instruction-hook.patch',),
    'recompcore-opengl-cache-batch-limit.patch': ('recompcore-twin-snakes-cache-batching.patch',),
    'recompcore-twin-snakes-xfb-compatibility.patch': ('recompcore-twin-snakes-idle.patch',),
    'recompcore-vulkan-resource-submit-wait.patch': ('recompcore-vulkan-present-gap.patch',),
    'recompcore-vulkan-surface-loss.patch': (
        'recompcore-vulkan-swapchain-recovery.patch', 'recompcore-vulkan-present-semaphore-lifetime.patch'),
    'recompcore-twin-snakes-fxaa-menu.patch': ('recompcore-twin-snakes-player-features.patch',),
    'recompcore-twin-snakes-codec-prompt.patch': ('recompcore-twin-snakes-live-prompts.patch',),
    'recompcore-twin-snakes-codec-remap-prompts.patch': ('recompcore-twin-snakes-codec-prompt.patch',),
    'recompcore-twin-snakes-dynamic-input-refresh.patch': ('recompcore-twin-snakes-codec-remap-prompts.patch',),
    'recompcore-twin-snakes-pause-map-prompt.patch': ('recompcore-twin-snakes-dynamic-input-refresh.patch',),
    'recompcore-twin-snakes-local-control-profile.patch': ('recompcore-twin-snakes-live-prompts.patch',),
    'recompcore-twin-snakes-xinput-fallback.patch': (
        'recompcore-twin-snakes-pause-map-prompt.patch', 'recompcore-twin-snakes-local-control-profile.patch'),
    'recompcore-twin-snakes-title-start-prompt.patch': ('recompcore-twin-snakes-xinput-fallback.patch',),
    'recompcore-twin-snakes-card-prompts.patch': ('recompcore-twin-snakes-title-start-prompt.patch',),
    'recompcore-twin-snakes-keyboard-fallback.patch': ('recompcore-twin-snakes-card-prompts.patch',),
    'recompcore-twin-snakes-keycap-prompts.patch': ('recompcore-twin-snakes-keyboard-fallback.patch',),
    'recompcore-twin-snakes-f3-pad-labels.patch': ('recompcore-twin-snakes-keycap-prompts.patch',),
    'recompcore-twin-snakes-auto-dialog-refresh.patch': ('recompcore-twin-snakes-f3-pad-labels.patch',),
    'recompcore-twin-snakes-boss-hud-aspect.patch': ('recompcore-twin-snakes-gameplay-hud-aspect.patch',),
    'recompcore-twin-snakes-weapon-hud-aspect.patch': ('recompcore-twin-snakes-boss-hud-aspect.patch',),
    'recompcore-twin-snakes-pursuit-timer-aspect.patch': ('recompcore-twin-snakes-weapon-hud-aspect.patch',),
    'recompcore-twin-snakes-boss-gauge-variants.patch': ('recompcore-twin-snakes-pursuit-timer-aspect.patch',),
    'recompcore-twin-snakes-keyboard-style.patch': ('recompcore-twin-snakes-auto-dialog-refresh.patch',),
    'recompcore-twin-snakes-nintendo-menu.patch': ('recompcore-twin-snakes-title-controls.patch',),
    'recompcore-twin-snakes-title-controls.patch': (
        'recompcore-twin-snakes-auto-dialog-refresh.patch',
        'recompcore-twin-snakes-boss-gauge-variants.patch',
    ),
    'recompcore-twin-snakes-movie-aspect.patch': ('recompcore-twin-snakes-briefing-aspect.patch',),
    'dolrecomp-windows-reproducible-link.patch': ('dolrecomp-windows-utf8-paths.patch',),
}


def read_patch(name):
    return (ROOT / 'patches' / name).read_bytes().replace(b'\r\n', b'\n')


def apply_patch(source, name):
    patch = read_patch(name)
    command = ['git', '-C', str(source), 'apply']
    if not subprocess.run([*command, '--reverse', '--check', '-'], input=patch,
                          capture_output=True).returncode:
        return
    for prerequisite in PATCH_PREREQUISITES.get(name, ()):
        apply_patch(source, prerequisite)
    subprocess.run([*command, '-'], input=patch, check=True)


def patch_dependencies(name):
    for prerequisite in PATCH_PREREQUISITES.get(name, ()):
        yield from patch_dependencies(prerequisite)
    yield name


def apply_patch_stack(source, names):
    git = ['git', '-C', str(source)]
    ordered = dict.fromkeys(patch for name in names for patch in patch_dependencies(name))
    patches = b'\n'.join(map(read_patch, ordered))
    # Build the net change from the pinned revision. Later patches can replace the
    # hunks needed to reverse an earlier patch, even when the whole stack is applied.
    with TemporaryDirectory() as temporary:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temporary) / 'index'))
        subprocess.run([*git, 'read-tree', 'HEAD'], env=env, check=True)
        subprocess.run([*git, 'apply', '--cached', '-'], input=patches, env=env, check=True)
        net_patch = subprocess.check_output(
            [*git, 'diff', '--cached', '--binary', '--no-renames', '--no-ext-diff', '--no-textconv',
             '--src-prefix=a/', '--dst-prefix=b/', 'HEAD'], env=env)

    if not net_patch:
        return
    command = [*git, 'apply']
    if not subprocess.run([*command, '--reverse', '--check', '-'], input=net_patch,
                          capture_output=True).returncode:
        return
    if not subprocess.run([*command, '-'], input=net_patch, capture_output=True).returncode:
        return
    for name in names:
        apply_patch(source, name)


def stage_windows_external_notices(externals, output):
    for name in WINDOWS_EXTERNAL_NOTICES:
        notice = output / name
        notice.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(externals / name, notice)
    for name in WINDOWS_INLINE_NOTICES:
        notice = output / Path(name).with_suffix('.copyright.txt')
        notice.parent.mkdir(parents=True, exist_ok=True)
        text = (externals / name).read_text(encoding='utf-8').split('#include', 1)[0]
        notice.write_text(text.rstrip() + '\n', encoding='utf-8')


def stage_runtime_dependencies(binary_directory, output):
    for dependency in binary_directory.glob('*.dll'):
        if dependency.name.casefold() not in PREVIEW_RUNTIME_DLLS:
            shutil.copy2(dependency, output / dependency.name)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=ROOT / '.local/sources/ModernGekko')
    parser.add_argument('--build', type=Path, default=ROOT / '.local/build/runtime')
    parser.add_argument('--output', type=Path, default=ROOT / '.local/runtime')
    parser.add_argument('--jobs', type=int, default=min(8, os.cpu_count() or 2))
    args = parser.parse_args()
    source, build, output = (p.resolve() for p in (args.source, args.build, args.output))
    lock = json.loads((ROOT / 'dependencies.lock.json').read_text())['ModernGekko']
    for directory, expected in [(source, lock['commit']), (source / 'vendor/dolphin', lock['recompcore_commit']), (source / 'vendor/dolphin/DolRecomp', lock['dolrecomp_commit'])]:
        revision = subprocess.check_output(['git', '-C', str(directory), 'rev-parse', 'HEAD'], text=True).strip()
        if revision != expected:
            raise SystemExit(f'Source revision does not match dependencies.lock.json: {directory.name}')
    stacks = (
        (source, (
            'moderngekko-auto-gamepad.patch',
            'moderngekko-no-empty-mod-hooks.patch',
            'moderngekko-skip-duplicate-game-inspection.patch',
            'moderngekko-automatic-display.patch',
            'moderngekko-direct3d11-settings.patch',
            'moderngekko-graphics-config-compatibility.patch',
            'moderngekko-title-render-fps.patch',
            'moderngekko-windows-per-monitor-dpi.patch',
            'moderngekko-windows-long-paths.patch',
            'moderngekko-create-shader-cache.patch',
            'moderngekko-cache-asset-relative-paths.patch',
            'moderngekko-automation-load-result.patch',
            'moderngekko-automation-present-count.patch',
            'moderngekko-automation-pad-sequence.patch',
            'moderngekko-twin-snakes-threading-default.patch',
            'moderngekko-twin-snakes-xfb-default.patch',
            'moderngekko-opengl-ubershader-setting.patch',
            'moderngekko-automation-throttle-clock.patch',
            'moderngekko-automation-live-input-status.patch',
            'moderngekko-automation-atomic-status.patch',
            'moderngekko-automation-screenshot-present.patch',
            'moderngekko-windows-headless-opengl.patch',
            'moderngekko-automation-graphics-status.patch',
            'moderngekko-status-runner-cpu-time.patch',
            'moderngekko-report-async-boot-failure.patch',
            'moderngekko-d3d-shader-seed-feature-level.patch',
            'moderngekko-automation-restore-clock.patch',
            'moderngekko-automation-state-generation.patch',
            'moderngekko-player-settings.patch',
            'moderngekko-automation-new-xfb-count.patch',
            'moderngekko-graphics-startup-result.patch',
            'moderngekko-automation-paused-pad-sequence.patch',
        )),
        (source / 'vendor/dolphin', (
            'recompcore-mixer-empty-queue.patch',
            'recompcore-cubeb-failed-init-cleanup.patch',
            'recompcore-twin-snakes-codec-shortcut.patch',
            'recompcore-auto-gamepad-port-one.patch',
            'recompcore-count-new-render-fps.patch',
            'recompcore-graphics-startup-result.patch',
            'recompcore-win32-fullscreen-recovery.patch',
            'recompcore-win32-local-rtc.patch',
            'recompcore-win32-precision-timer.patch',
            'recompcore-vulkan-win32-client-extent.patch',
            'recompcore-win32-fullscreen-diagnostics.patch',
            'recompcore-twin-snakes-controller-chord.patch',
            'recompcore-twin-snakes-skip-intro.patch',
            'recompcore-twin-snakes-cutscene-framing.patch',
            'recompcore-twin-snakes-crt-gamma.patch',
            'recompcore-throttle-clock.patch',
            'recompcore-standard-timing-advance.patch',
            'recompcore-f64-classification.patch',
            'recompcore-paired-single-sse2.patch',
            'recompcore-fallback-fastmem.patch',
            'recompcore-fixed-dispatch-bounds.patch',
            'recompcore-fixed-fallback-lookup.patch',
            'recompcore-smc-fallback-diagnostic.patch',
            'recompcore-jit-analysis-ranges.patch',
            'recompcore-cache-dispatch.patch',
            'recompcore-mod-cold-dispatch.patch',
            'recompcore-jit-move-ranges.patch',
            'recompcore-jit-register-transactions.patch',
            'recompcore-jit-reuse-code-range-nodes.patch',
            'recompcore-cache-bat-translation.patch',
            'recompcore-opengl-cache-batch-limit.patch',
            'recompcore-cache-batch-accounting.patch',
            'recompcore-profile-jit-routing.patch',
            'recompcore-opengl-program-lifetime.patch',
            'recompcore-opengl-duplicate-program-retirement.patch',
            'recompcore-opengl-staging-fence-recovery.patch',
            'recompcore-opengl-staging-allocation.patch',
            'recompcore-opengl-staging-upload-rect.patch',
            'recompcore-opengl-worker-program-binding.patch',
            'recompcore-imgui-font-upload-recovery.patch',
            'recompcore-efb-copy-allocation-recovery.patch',
            'recompcore-xfb-allocation-recovery.patch',
            'recompcore-presented-xfb-view.patch',
            'recompcore-register-sync.patch',
            'recompcore-x64-condition-register.patch',
            'recompcore-headless-shader-progress.patch',
            'recompcore-pipeline-uid-cache-tail-recovery.patch',
            'recompcore-shader-cache-reload.patch',
            'recompcore-shader-worker-queue.patch',
            'recompcore-hybrid-shader-frame-refresh.patch',
            'recompcore-unused-tev-constants.patch',
            'recompcore-headless-frame-timing.patch',
            'recompcore-savestate-speed-history.patch',
            'recompcore-windows-headless-opengl.patch',
            'recompcore-d3d-shader-cache-model.patch',
            'recompcore-d3d-shader-failure-report.patch',
            'recompcore-d3d-shader-seed.patch',
            'recompcore-d3d-shader-seed-feature-level.patch',
            'recompcore-d3d-driver-threading-setting.patch',
            'recompcore-d3d-stale-shader-seed.patch',
            'recompcore-d3d-incomplete-shader-cache.patch',
            'recompcore-d3d-lazy-occlusion-queries.patch',
            'recompcore-d3d-backbuffer-recovery.patch',
            'recompcore-d3d-staging-subresource-rects.patch',
            'recompcore-d3d-texel-upload-compatibility.patch',
            'recompcore-d3d-geometry-stream-recovery.patch',
            'recompcore-d3d-input-layout-recovery.patch',
            'recompcore-d3d-pipeline-binding.patch',
            'recompcore-d3d-game-constant-recovery.patch',
            'recompcore-d3d-utility-constant-recovery.patch',
            'recompcore-d3d-constant-buffer-resize.patch',
            'recompcore-efb-readback-recovery.patch',
            'recompcore-xfb-overlapping-copy-hashes.patch',
            'recompcore-vulkan-device-api-version.patch',
            'recompcore-headless-vulkan-frame-resources.patch',
            'recompcore-vulkan-resource-submit-wait.patch',
            'recompcore-vulkan-surface-loss.patch',
            'recompcore-vulkan-empty-viewport.patch',
            'recompcore-vulkan-win32-surface-instance.patch',
            'recompcore-disc-mount-log.patch',
            'recompcore-disc-fst-capacity.patch',
            'recompcore-dolphin-tool-long-paths.patch',
            'recompcore-savestate-disc-check.patch',
            'recompcore-savestate-load-result.patch',
            'recompcore-savestate-fifo.patch',
            'recompcore-savestate-generation.patch',
            'recompcore-async-request-empty-check.patch',
            'recompcore-memcard-savestate-transfer.patch',
            'recompcore-deterministic-fifo-read-pointer.patch',
            'recompcore-fifo-unmapped-exram.patch',
            'recompcore-fifo-shadow-payload.patch',
            'recompcore-reduced-video-polling.patch',
            'recompcore-reduced-fifo-writes.patch',
            'recompcore-bp-early-return.patch',
            'recompcore-bp-masked-write.patch',
            'recompcore-xf-dirty-matrix-checks.patch',
            'recompcore-indexed-xf-memory.patch',
            'recompcore-indexed-xf-direct-snapshot.patch',
            'recompcore-display-list-range.patch',
            'recompcore-fifo-write-pointer.patch',
            'recompcore-cpu-resume-address.patch',
            'recompcore-windows-fst-rename-retry.patch',
            'recompcore-windows-system-entropy.patch',
            'recompcore-twin-snakes-xfb-compatibility.patch',
            'recompcore-llvm-region-check.patch',
            'recompcore-twin-snakes-player-features.patch',
            'recompcore-twin-snakes-fxaa-menu.patch',
            'recompcore-twin-snakes-2d-aspect.patch',
            'recompcore-twin-snakes-radar-aspect.patch',
            'recompcore-twin-snakes-title-aspect.patch',
            'recompcore-twin-snakes-cutscene-overlay-aspect.patch',
            'recompcore-twin-snakes-subtitle-aspect.patch',
            'recompcore-twin-snakes-briefing-aspect.patch',
            'recompcore-twin-snakes-live-prompts.patch',
            'recompcore-twin-snakes-codec-prompt.patch',
            'recompcore-twin-snakes-codec-remap-prompts.patch',
            'recompcore-twin-snakes-dynamic-input-refresh.patch',
            'recompcore-twin-snakes-pause-map-prompt.patch',
            'recompcore-twin-snakes-local-control-profile.patch',
            'recompcore-twin-snakes-xinput-fallback.patch',
            'recompcore-twin-snakes-title-start-prompt.patch',
            'recompcore-twin-snakes-card-prompts.patch',
            'recompcore-twin-snakes-keyboard-fallback.patch',
            'recompcore-twin-snakes-keycap-prompts.patch',
            'recompcore-twin-snakes-f3-pad-labels.patch',
            'recompcore-twin-snakes-auto-dialog-refresh.patch',
            'recompcore-twin-snakes-movie-aspect.patch',
            'recompcore-twin-snakes-gameplay-hud-aspect.patch',
            'recompcore-twin-snakes-boss-hud-aspect.patch',
            'recompcore-twin-snakes-weapon-hud-aspect.patch',
            'recompcore-twin-snakes-pursuit-timer-aspect.patch',
            'recompcore-twin-snakes-boss-gauge-variants.patch',
            'recompcore-twin-snakes-title-controls.patch',
            'recompcore-twin-snakes-keyboard-style.patch',
            'recompcore-twin-snakes-nintendo-menu.patch',
            'recompcore-vulkan-win32-deferred-resize.patch',
        )),
        (source / 'vendor/dolphin/DolRecomp', (
            'dolrecomp-win64-llvm-returns.patch',
            'dolrecomp-windows-reproducible-link.patch',
        )),
        (source / 'vendor/dolphin/Externals/zlib-ng/zlib-ng', (
            'zlib-ng-x86-os-register-state.patch',
        )),
    )
    for directory, names in stacks:
        apply_patch_stack(directory, names)
    subprocess.run(['cmake', '-S', str(source), '-B', str(build), '-G', 'Ninja',
                    '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_TESTING=OFF',
                    f'-DPython3_EXECUTABLE={os.sys.executable}',
                    '-DDOLRECOMP_ENABLE_LLVM=OFF', '-DMODERNGEKKO_ENABLE_DISC_TOOL=ON',
                    '-DMODERNGEKKO_GAMECUBE_CONTROLLERS=ON',
                    '-DMODERNGEKKO_DEFAULT_WINDOW_TITLE=Twin Snakes Recomp',
                    '-DMODERNGEKKO_LOG_FILENAME=TwinSnakes.log'], check=True)
    targets = ['moderngekko-run', 'dolrecomp', 'dolphin-tool']
    subprocess.run(['cmake', '--build', str(build), '--target', *targets, '-j', str(args.jobs)], check=True)
    output.mkdir(parents=True, exist_ok=True)
    extension = '.exe' if os.name == 'nt' else ''
    for target in targets:
        binary_name = 'DolphinTool' if os.name == 'nt' and target == 'dolphin-tool' else target
        matches = list(build.rglob(binary_name + extension))
        if not matches and os.name == 'nt' and target == 'dolphin-tool':
            matches = list((source / 'Binary').rglob(binary_name + extension))
        if len(matches) != 1:
            raise SystemExit(f'Expected exactly one built {target}, found {len(matches)}')
        shutil.copy2(matches[0], output / (target + extension))
        stage_runtime_dependencies(matches[0].parent, output)
    dolphin = source / 'vendor/dolphin'
    shutil.copytree(dolphin / 'Data/Sys', output / 'Sys', dirs_exist_ok=True)
    # Only these source directories participate in per-game module compilation.
    # In particular, module-template/generated contains upstream example game data
    # and is deliberately excluded from staging.
    for relative in ['module-template', 'GXRuntime/include', 'GXRuntime/src/core', 'Source/Core/Core/PowerPC/StaticRecomp']:
        shutil.copytree(dolphin / relative, output / 'sdk' / relative,
                        dirs_exist_ok=True, ignore=shutil.ignore_patterns('generated', 'build', '.git', '__pycache__'))
    licenses = output / 'licenses'
    licenses.mkdir(exist_ok=True)
    for directory, name in [(source, 'ModernGekko'), (dolphin, 'RecompCore'), (dolphin / 'DolRecomp', 'DolRecomp')]:
        if (directory / 'LICENSES').is_dir():
            shutil.copytree(directory / 'LICENSES', licenses / name, dirs_exist_ok=True)
        for license_path in directory.glob('COPYING*'):
            shutil.copy2(license_path, licenses / f'{name}-{license_path.name}')
        for license_path in directory.glob('LICENSE*'):
            if license_path.is_file():
                shutil.copy2(license_path, licenses / f'{name}-{license_path.name}')
    codehandler = (dolphin / 'docs/codehandler.s').read_text(encoding='utf-8')
    notice, marker, _ = codehandler.partition('\n.text')
    if not marker:
        raise SystemExit('Could not locate the bundled Gecko code handler notice')
    (licenses / 'Gecko-codehandler-MIT.txt').write_text(
        '\n'.join(line.removeprefix('#') for line in notice.splitlines()).rstrip() + '\n',
        encoding='utf-8')
    if os.name == 'nt':
        stage_windows_external_notices(dolphin / 'Externals', licenses / 'RecompCore/Externals')
    shutil.copy2(ROOT / 'dependencies.lock.json', output / 'dependencies.lock.json')
    print(f'Runtime staged at {output}')


if __name__ == '__main__':
    main()
