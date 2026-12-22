"""Compile the isolated high-refresh producer replacements against the pinned runtime."""

import argparse
from pathlib import Path

from build_preview_worker import RULES, build_objects


UNITS = (
    "Source/Core/AudioCommon/AudioCommon.cpp",
    "Source/Core/VideoCommon/XFStateManager.cpp",
    "Source/Core/Core/PowerPC/Jit64/Jit_Compile.cpp",
    "Source/Core/Core/HW/SI/SI_DeviceGCController.cpp",
    "Source/Core/VideoCommon/Fifo.cpp",
    "Source/Core/VideoCommon/VideoBackendBase.cpp",
    "Source/Core/VideoCommon/VideoState.cpp",
)
PATCHES = (
    "recompcore-headless-frame-timing.patch",
    "recompcore-xf-dirty-matrix-checks.patch",
    "recompcore-fallback-linking.patch",
    "recompcore-twin-snakes-controller-port.patch",
    "recompcore-twin-snakes-skip-intro.patch",
    "recompcore-savestate-fifo.patch",
    "recompcore-deterministic-fifo-read-pointer.patch",
    "recompcore-reduced-video-polling.patch",
    "recompcore-preview-producer.patch",
)


# Only use these explicitly named inputs from the private integration build.
# Never glob a directory containing stale copies of rebuilt runtime objects.
PRIVATE_OBJECTS = (
    "StaticRecompCore_Run.cpp.obj",
    "VulkanContext.cpp.obj",
    "CommandBufferManager.cpp.obj",
    "Present.cpp.obj",
    "TextureCacheBase.cpp.obj",
    "OpcodeDecoding.obj",
    "FifoRecorder.cpp.obj",
    "TextureSnapshotAvx2.obj",
    "XFStructs.cpp.obj",
    "BPStructs.cpp.obj",
)


def build_producer(dolphin, build, output, private=None):
    objects = []
    if private is not None:
        for name in PRIVATE_OBJECTS:
            path = private.resolve() / name
            if not path.is_file():
                raise FileNotFoundError(path)
            objects.append(path)
    build_objects(dolphin, build, output, units=UNITS, headers=(), patches=PATCHES,
                  rules=(*RULES, "CXX_COMPILER__audiocommon_unscanned_Release"),
                  name="moderngekko-run", link=private is not None, extra_objects=objects)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dolphin", type=Path, help="Pinned RecompCore Git checkout")
    parser.add_argument("build", type=Path, help="Trusted Release runtime Ninja build directory")
    parser.add_argument("output", type=Path, help="New private object directory")
    parser.add_argument("--private-objects", type=Path,
                        help="Link the test producer using matching private capture objects")
    args = parser.parse_args()
    build_producer(args.dolphin.resolve(), args.build.resolve(), args.output.resolve(),
                   args.private_objects)
