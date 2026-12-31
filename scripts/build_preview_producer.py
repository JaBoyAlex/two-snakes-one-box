"""Compile the isolated high-refresh producer replacements against the pinned runtime."""

import argparse
from pathlib import Path

from build_preview_worker import RULES, build_objects


UNITS = (
    "Source/Core/Core/State.cpp",
    "Source/Core/Core/FifoPlayer/FifoRecorder.cpp",
    "Source/Core/VideoCommon/BPStructs.cpp",
    "Source/Core/VideoCommon/VertexManagerBase.cpp",
    "Source/Core/VideoCommon/OpcodeDecoding.cpp",
    "Source/Core/VideoCommon/XFStructs.cpp",
    "Source/Core/VideoCommon/TextureCacheBase.cpp",
    "Source/Core/VideoCommon/Present.cpp",
    "Source/Core/VideoCommon/ShaderCache.cpp",
    "Source/Core/Core/PowerPC/StaticRecomp/StaticRecompCore_Run.cpp",
    "Source/Core/VideoBackends/Vulkan/VulkanContext.cpp",
    "Source/Core/VideoBackends/Vulkan/VKPipeline.cpp",
    "Source/Core/VideoBackends/Vulkan/CommandBufferManager.cpp",
    "Source/Core/VideoBackends/D3D/DXTexture.cpp",
    "Source/Core/AudioCommon/AudioCommon.cpp",
    "Source/Core/AudioCommon/Mixer.cpp",
    "Source/Core/VideoCommon/XFStateManager.cpp",
    "Source/Core/Core/PowerPC/Jit64/Jit_Compile.cpp",
    "Source/Core/Core/PowerPC/Jit64/RegCache/JitRegCache.cpp",
    "Source/Core/Core/HW/SI/SI.cpp",
    "Source/Core/Core/HW/SI/SI_DeviceGCController.cpp",
    "Source/Core/VideoCommon/Fifo.cpp",
    "Source/Core/VideoCommon/VideoBackendBase.cpp",
    "Source/Core/VideoCommon/VideoState.cpp",
)
HEADERS = (
    "Source/Core/Core/FifoPlayer/FifoRecorder.h",
    "Source/Core/VideoCommon/Fifo.h",
)
PATCHES = (
    "recompcore-fifo-unmapped-exram.patch",
    "recompcore-fifo-shadow-payload.patch",
    "recompcore-preview-recorder.patch",
    "recompcore-bp-early-return.patch",
    "recompcore-bp-masked-write.patch",
    "recompcore-preview-original.patch",
    "recompcore-indexed-xf-memory.patch",
    "recompcore-indexed-xf-direct-snapshot.patch",
    "recompcore-display-list-range.patch",
    "recompcore-preview-capture.patch",
    "recompcore-efb-copy-allocation-recovery.patch",
    "recompcore-xfb-allocation-recovery.patch",
    "recompcore-presented-xfb-view.patch",
    "recompcore-hybrid-shader-frame-refresh.patch",
    "recompcore-d3d-game-constant-recovery.patch",
    "recompcore-d3d-utility-constant-recovery.patch",
    "recompcore-xfb-overlapping-copy-hashes.patch",
    "recompcore-headless-vulkan-submit.patch",
    "recompcore-headless-vulkan-frame-resources.patch",
    "recompcore-efb-readback-recovery.patch",
    "recompcore-twin-snakes-player-features.patch",
    "recompcore-twin-snakes-2d-aspect.patch",
    "recompcore-twin-snakes-title-aspect.patch",
    "recompcore-twin-snakes-live-prompts.patch",
    "recompcore-twin-snakes-codec-prompt.patch",
    "recompcore-twin-snakes-radar-aspect.patch",
    "recompcore-twin-snakes-cutscene-overlay-aspect.patch",
    "recompcore-twin-snakes-subtitle-aspect.patch",
    "recompcore-twin-snakes-briefing-aspect.patch",
    "recompcore-twin-snakes-movie-aspect.patch",
    "recompcore-twin-snakes-gameplay-hud-aspect.patch",
    "recompcore-twin-snakes-boss-hud-aspect.patch",
    "recompcore-twin-snakes-weapon-hud-aspect.patch",
    "recompcore-twin-snakes-pursuit-timer-aspect.patch",
    "recompcore-twin-snakes-boss-gauge-variants.patch",
    "recompcore-twin-snakes-title-controls.patch",
    "recompcore-preview-presentation.patch",
    "recompcore-verified-virtual-code.patch",
    "recompcore-fixed-fallback-lookup.patch",
    "recompcore-vulkan-device-api-version.patch",
    "recompcore-vulkan-present-semaphore-lifetime.patch",
    "recompcore-vulkan-present-gap.patch",
    "recompcore-vulkan-resource-submit-wait.patch",
    "recompcore-profile-jit-routing.patch",
    "recompcore-headless-shader-progress.patch",
    "recompcore-pipeline-uid-cache-tail-recovery.patch",
    "recompcore-shader-cache-reload.patch",
    "recompcore-unused-tev-constants.patch",
    "recompcore-d3d-shader-seed.patch",
    "recompcore-d3d-stale-shader-seed.patch",
    "recompcore-preview-submit.patch",
    "recompcore-d3d-staging-subresource-rects.patch",
    "recompcore-headless-frame-timing.patch",
    "recompcore-xf-dirty-matrix-checks.patch",
    "recompcore-fallback-linking.patch",
    "recompcore-jit-register-locations.patch",
    "recompcore-jit-register-transactions.patch",
    "recompcore-preview-register-flush.patch",
    "recompcore-twin-snakes-controller-port.patch",
    "recompcore-twin-snakes-controller-chord.patch",
    "recompcore-twin-snakes-skip-intro.patch",
    "recompcore-savestate-disc-check.patch",
    "recompcore-savestate-load-result.patch",
    "recompcore-savestate-fifo.patch",
    "recompcore-savestate-generation.patch",
    "recompcore-deterministic-fifo-read-pointer.patch",
    "recompcore-reduced-video-polling.patch",
    "recompcore-mixer-empty-queue.patch",
    "recompcore-preview-producer.patch",
)


SILENT_MIXER_TRIAL = "recompcore-preview-silent-mixer.patch"


def build_producer(dolphin, build, output, *, link=False, silent_mixer_trial=False):
    patches = PATCHES + (SILENT_MIXER_TRIAL,) if silent_mixer_trial else PATCHES
    build_objects(dolphin, build, output, units=UNITS, headers=HEADERS, patches=patches,
                  rules=(*RULES, "CXX_COMPILER__audiocommon_unscanned_Release",
                         "CXX_COMPILER__videovulkan_unscanned_Release"),
                  unit_includes={"Source/Core/VideoCommon/BPStructs.cpp": (
                      dolphin / "Externals/Vulkan-Headers/include",
                      dolphin / "Externals/VulkanMemoryAllocator/include",
                  )},
                  local_units=(("texture_snapshot_avx2.cpp", ("/arch:AVX2",)),),
                  name="moderngekko-run", link=link)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dolphin", type=Path, help="Pinned RecompCore Git checkout")
    parser.add_argument("build", type=Path, help="Trusted Release runtime Ninja build directory")
    parser.add_argument("output", type=Path, help="New private object directory")
    parser.add_argument("--link", action="store_true",
                        help="Link the preview producer against the configured runtime")
    parser.add_argument("--silent-mixer-trial", action="store_true",
                        help="Test silent buffer resampling bypass in a private producer build")
    args = parser.parse_args()
    build_producer(args.dolphin.resolve(), args.build.resolve(), args.output.resolve(),
                   link=args.link, silent_mixer_trial=args.silent_mixer_trial)
