"""Compile and stage only open-source runtime files, never game-derived output."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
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
    'moderngekko-skip-duplicate-game-inspection.patch': ('moderngekko-disc-pair.patch',),
    'moderngekko-cache-asset-relative-paths.patch': ('moderngekko-windows-asset-hash.patch',),
    'moderngekko-graphics-config-compatibility.patch': ('moderngekko-direct3d11-settings.patch',),
    'moderngekko-opengl-ubershader-setting.patch': ('moderngekko-twin-snakes-xfb-default.patch',),
    'moderngekko-automation-throttle-clock.patch': ('moderngekko-automation-guest-ticks.patch',),
    'moderngekko-automation-pad-sequence.patch': ('moderngekko-automation-pad-fields.patch',),
    'moderngekko-automation-live-input-status.patch': (
        'moderngekko-automation-pad-sequence.patch', 'moderngekko-automation-throttle-clock.patch'),
    'moderngekko-status-runner-cpu-time.patch': ('moderngekko-automation-graphics-status.patch',),
    'moderngekko-d3d-shader-seed-feature-level.patch': ('moderngekko-generate-d3d-shader-cache.patch',),
    'recompcore-d3d-shader-seed-feature-level.patch': ('recompcore-d3d-default-adapter.patch',),
    'recompcore-gamepad-bindings.patch': ('recompcore-auto-gamepad.patch',),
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
    'recompcore-fixed-fallback-lookup.patch': ('recompcore-trim-native-chunk-lookup.patch',),
    'recompcore-jit-register-transactions.patch': ('recompcore-jit-register-locations.patch',),
    'recompcore-cache-bat-translation.patch': ('recompcore-cache-instruction-hook.patch',),
    'recompcore-opengl-cache-batch-limit.patch': ('recompcore-twin-snakes-cache-batching.patch',),
    'recompcore-twin-snakes-xfb-compatibility.patch': ('recompcore-twin-snakes-idle.patch',),
    'recompcore-vulkan-resource-submit-wait.patch': ('recompcore-vulkan-present-gap.patch',),
    'recompcore-vulkan-surface-loss.patch': (
        'recompcore-vulkan-swapchain-recovery.patch', 'recompcore-vulkan-present-semaphore-lifetime.patch'),
    'dolrecomp-windows-reproducible-link.patch': ('dolrecomp-windows-utf8-paths.patch',),
}


def apply_patch(source, name):
    patch = ROOT / 'patches' / name
    command = ['git', '-C', str(source), 'apply']
    if not subprocess.run([*command, '--reverse', '--check', str(patch)], capture_output=True).returncode:
        return
    for prerequisite in PATCH_PREREQUISITES.get(name, ()):
        apply_patch(source, prerequisite)
    subprocess.run([*command, '--check', str(patch)], check=True)
    subprocess.run([*command, str(patch)], check=True)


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
    apply_patch(source, 'moderngekko-auto-gamepad.patch')
    apply_patch(source, 'moderngekko-no-empty-mod-hooks.patch')
    apply_patch(source, 'moderngekko-skip-duplicate-game-inspection.patch')
    apply_patch(source, 'moderngekko-automatic-display.patch')
    apply_patch(source, 'moderngekko-direct3d11-settings.patch')
    apply_patch(source, 'moderngekko-graphics-config-compatibility.patch')
    apply_patch(source, 'moderngekko-title-render-fps.patch')
    apply_patch(source, 'moderngekko-windows-per-monitor-dpi.patch')
    apply_patch(source, 'moderngekko-create-shader-cache.patch')
    apply_patch(source, 'moderngekko-cache-asset-relative-paths.patch')
    apply_patch(source, 'moderngekko-automation-load-result.patch')
    apply_patch(source, 'moderngekko-automation-present-count.patch')
    apply_patch(source, 'moderngekko-automation-pad-sequence.patch')
    apply_patch(source, 'moderngekko-twin-snakes-threading-default.patch')
    apply_patch(source, 'moderngekko-twin-snakes-xfb-default.patch')
    apply_patch(source, 'moderngekko-opengl-ubershader-setting.patch')
    apply_patch(source, 'moderngekko-automation-throttle-clock.patch')
    apply_patch(source, 'moderngekko-automation-live-input-status.patch')
    apply_patch(source, 'moderngekko-automation-atomic-status.patch')
    apply_patch(source, 'moderngekko-automation-screenshot-present.patch')
    apply_patch(source, 'moderngekko-windows-headless-opengl.patch')
    apply_patch(source, 'moderngekko-automation-graphics-status.patch')
    apply_patch(source, 'moderngekko-status-runner-cpu-time.patch')
    apply_patch(source, 'moderngekko-report-async-boot-failure.patch')
    apply_patch(source, 'moderngekko-d3d-shader-seed-feature-level.patch')
    apply_patch(source, 'moderngekko-automation-restore-clock.patch')
    apply_patch(source, 'moderngekko-automation-state-generation.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-codec-shortcut.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-auto-gamepad-port-one.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-count-new-render-fps.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-win32-fullscreen-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-win32-local-rtc.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-win32-precision-timer.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-vulkan-win32-client-extent.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-win32-fullscreen-diagnostics.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-controller-chord.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-skip-intro.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-cutscene-framing.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-crt-gamma.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-throttle-clock.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-standard-timing-advance.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-f64-classification.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-paired-single-sse2.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-fallback-fastmem.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-fixed-dispatch-bounds.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-fixed-fallback-lookup.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-jit-analysis-ranges.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-cache-dispatch.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-jit-move-ranges.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-jit-register-transactions.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-jit-reuse-code-range-nodes.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-cache-bat-translation.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-opengl-cache-batch-limit.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-opengl-staging-fence-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-opengl-staging-allocation.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-imgui-font-upload-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-efb-copy-allocation-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-xfb-allocation-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-register-sync.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-x64-condition-register.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-headless-shader-progress.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-unused-tev-constants.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-headless-frame-timing.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-windows-headless-opengl.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-shader-cache-model.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-shader-failure-report.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-shader-seed.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-shader-seed-feature-level.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-lazy-occlusion-queries.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-backbuffer-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-staging-subresource-rects.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-texel-upload-compatibility.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-geometry-stream-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-game-constant-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-d3d-utility-constant-recovery.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-xfb-overlapping-copy-hashes.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-vulkan-device-api-version.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-headless-vulkan-frame-resources.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-vulkan-resource-submit-wait.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-vulkan-surface-loss.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-disc-mount-log.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-disc-fst-capacity.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-savestate-disc-check.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-savestate-load-result.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-savestate-fifo.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-savestate-generation.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-async-request-empty-check.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-memcard-savestate-transfer.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-deterministic-fifo-read-pointer.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-reduced-video-polling.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-reduced-fifo-writes.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-fifo-write-pointer.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-cpu-resume-address.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-windows-fst-rename-retry.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-twin-snakes-xfb-compatibility.patch')
    apply_patch(source / 'vendor/dolphin', 'recompcore-llvm-region-check.patch')
    apply_patch(source / 'vendor/dolphin/DolRecomp', 'dolrecomp-win64-llvm-returns.patch')
    apply_patch(source / 'vendor/dolphin/DolRecomp', 'dolrecomp-windows-reproducible-link.patch')
    apply_patch(source / 'vendor/dolphin/Externals/zlib-ng/zlib-ng', 'zlib-ng-x86-os-register-state.patch')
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
        for dependency in matches[0].parent.glob('*.dll'):
            shutil.copy2(dependency, output / dependency.name)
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
