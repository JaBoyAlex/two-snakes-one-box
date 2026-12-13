"""Build the optional Vulkan FSR diagnostic from a configured native runtime build."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "patches/recompcore-vulkan-fsr-probe.patch"
REFLEX_PATCH = ROOT / "patches/recompcore-vulkan-reflex-trace.patch"
GPU_TIMING_PATCH = ROOT / "patches/recompcore-vulkan-gpu-frame-timestamps.patch"
OUTPUT_CAPTURE_PATCH = ROOT / "patches/recompcore-vulkan-backbuffer-capture.patch"
SDK_PATCH = ROOT / "patches/fidelityfx-vulkan-probe.patch"
HOOK = Path(__file__).with_name("fsr_probe.cmake")


def cmake_cache(path):
    entries = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(("//", "#")):
            continue
        variable, separator, value = line.partition("=")
        if separator and ":" in variable:
            entries[variable.split(":", 1)[0]] = value
    return entries


def verify_sdk(path, pin, name):
    for relative, expected in pin["sha256"].items():
        file = path / relative
        if not file.is_file():
            raise SystemExit(f"Missing pinned {name} SDK file: {file}")
        contents = file.read_bytes()
        digest = hashlib.sha256(contents).hexdigest()
        if digest != expected and file.suffix in {".h", ".txt"}:
            digest = hashlib.sha256(contents.replace(b"\r\n", b"\n")).hexdigest()
        if digest != expected:
            raise SystemExit(f"{name} SDK file does not match {pin['commit']}: {file}")


def build_provider(cmake, dolphin, sdk, build, vulkan_library, jobs, pin):
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=sdk, text=True).strip()
    if revision != pin["commit"]:
        raise SystemExit(f"FidelityFX SDK source does not match {pin['commit']}: {sdk}")
    verify_sdk(sdk, pin, "FidelityFX")
    patch = SDK_PATCH.read_bytes().replace(b"\r\n", b"\n")
    applied = subprocess.run(["git", "apply", "--reverse", "--check", "-"], cwd=sdk, input=patch,
                             capture_output=True).returncode == 0
    if not applied:
        subprocess.run(["git", "apply", "-"], cwd=sdk, input=patch, check=True)
    vulkan_headers = dolphin / "Externals/Vulkan-Headers/include"
    subprocess.run([cmake, "-S", str(sdk / "ffx-api"), "-B", str(build),
                    "-G", "Visual Studio 17 2022", "-A", "x64", "-DFFX_API_BACKEND=VK_X64",
                    f"-DVulkan_INCLUDE_DIR={vulkan_headers.as_posix()}",
                    f"-DVulkan_LIBRARY={vulkan_library.as_posix()}"], check=True)
    subprocess.run([cmake, "--build", str(build), "--config", "Release",
                    "--target", "amd_fidelityfx_vk", "--parallel", str(jobs)], check=True)


def prepare_overlay(dolphin, destination):
    patches = [path.read_bytes().replace(b"\r\n", b"\n")
               for path in (PATCH, REFLEX_PATCH, GPU_TIMING_PATCH, OUTPUT_CAPTURE_PATCH)]
    subprocess.run(["git", "init", "--quiet"], cwd=destination, check=True)
    for patch in patches:
        records = subprocess.check_output(
            ["git", "apply", "--numstat", "-z", "-"], cwd=destination, input=patch
        )
        for record in records.decode("utf-8").split("\0"):
            if not record:
                continue
            _, _, name = record.split("\t", 2)
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts:
                raise SystemExit(f"Invalid path in the Vulkan probe patch: {name}")
            source = dolphin / relative
            target = destination / relative
            if source.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))

        # Each patch can extend the preceding overlay. Ordinary runtime source is unchanged.
        subprocess.run(["git", "apply", "-"], cwd=destination, input=patch, check=True)


def stage_probe(build, dolphin, sdk, dlss_sdk, output):
    runners = list(build.rglob("moderngekko-fsr-probe.exe"))
    if len(runners) != 1:
        raise SystemExit(f"Expected one experimental runner, found {len(runners)}")
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runners[0], output / "moderngekko-fsr-probe.exe")
    for library in runners[0].parent.glob("*.dll"):
        if library.name not in ("tsb-dlss-probe.dll", "nvngx_dlss.dll"):
            shutil.copy2(library, output)
    shutil.copy2(sdk / "ffx-api/bin/amd_fidelityfx_vk.dll", output)
    shutil.copytree(dolphin / "Data/Sys", output / "Sys", dirs_exist_ok=True)
    notices = output / "licenses"
    notices.mkdir(exist_ok=True)
    shutil.copy2(sdk / "LICENSE.txt", notices / "FidelityFX-SDK-LICENSE.txt")
    if dlss_sdk:
        providers = list(build.rglob("tsb-dlss-probe.dll"))
        if len(providers) != 1:
            raise SystemExit(f"Expected one DLSS provider, found {len(providers)}")
        shutil.copy2(providers[0], output)
        shutil.copy2(dlss_sdk / "lib/Windows_x86_64/rel/nvngx_dlss.dll", output)
        shutil.copy2(dlss_sdk / "LICENSE.txt", notices / "NVIDIA-RTX-SDK-LICENSE.txt")
    for name in ("LICENSE", "THIRD_PARTY.md", "dependencies.lock.json"):
        shutil.copy2(ROOT / name, notices)


def build_probe(build, sdk, sdk_build, vulkan_library, dlss_sdk, output, jobs):
    cache = cmake_cache(build / "CMakeCache.txt")
    source = Path(cache["CMAKE_HOME_DIRECTORY"])
    dolphin = source / "vendor/dolphin"
    cmake = cache["CMAKE_COMMAND"]

    pins = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
    runtime_pin = pins["ModernGekko"]
    for directory, expected in ((source, runtime_pin["commit"]), (dolphin, runtime_pin["recompcore_commit"])):
        actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=directory, text=True).strip()
        if actual != expected:
            raise SystemExit(f"Runtime source does not match dependencies.lock.json: {directory}")

    if dlss_sdk:
        verify_sdk(dlss_sdk, pins["dlss_vulkan_probe"], "NVIDIA DLSS")
    build_provider(cmake, dolphin, sdk, sdk_build, vulkan_library, jobs, pins["fidelityfx_vulkan_probe"])

    configure = [cmake, "-S", str(source), "-B", str(build)]
    original_hook = cache.get("CMAKE_PROJECT_INCLUDE")
    own_hook = HOOK.as_posix()
    # A forcibly interrupted build can leave the experiment in CMake's cache.
    if original_hook and own_hook in original_hook.split(";"):
        original_hook = ";".join(path for path in original_hook.split(";") if path != own_hook) or None
    hook = ";".join(path for path in (original_hook, own_hook) if path)
    restore = configure.copy()
    restore.append("-UCMAKE_PROJECT_INCLUDE" if original_hook is None else
                   f"-DCMAKE_PROJECT_INCLUDE={original_hook}")
    restore.extend(("-UTSB_FSR_PROBE_ROOT", "-UTSB_FSR_PROBE_SDK", "-UTSB_DLSS_PROBE_SDK"))

    with tempfile.TemporaryDirectory(prefix="fsr-", dir=build) as scratch:
        overlay = Path(scratch)
        prepare_overlay(dolphin, overlay)
        experiment = [*configure, f"-DCMAKE_PROJECT_INCLUDE={hook}",
                      f"-DTSB_FSR_PROBE_ROOT={overlay.as_posix()}",
                      f"-DTSB_FSR_PROBE_SDK={sdk.as_posix()}"]
        experiment.append(f"-DTSB_DLSS_PROBE_SDK={dlss_sdk.as_posix()}" if dlss_sdk else "-UTSB_DLSS_PROBE_SDK")
        try:
            subprocess.run(experiment, check=True)
            subprocess.run([cmake, "--build", str(build), "--target", "moderngekko-run",
                            "--parallel", str(jobs)], check=True)

            stage_probe(build, dolphin, sdk, dlss_sdk, output)
        finally:
            subprocess.run(restore, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path, help="configured Windows native runtime build")
    parser.add_argument("--sdk", required=True, type=Path, help="dedicated checkout of the pinned FidelityFX SDK")
    parser.add_argument("--sdk-build", type=Path, default=ROOT / ".local/fx")
    parser.add_argument("--vulkan-lib", type=Path, help="x64 Vulkan loader import library")
    parser.add_argument("--dlss-sdk", type=Path, help="local NVIDIA SDK for the optional DLSS and DLAA provider")
    parser.add_argument("--output", type=Path, help="experimental runner output directory")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("the diagnostic targets Windows Vulkan")
    if args.jobs < 1:
        parser.error("--jobs must be at least one")
    if not (args.build / "CMakeCache.txt").is_file():
        parser.error("--build must contain a configured native runtime build")
    vulkan_library = args.vulkan_lib
    if vulkan_library is None and os.environ.get("VULKAN_SDK"):
        vulkan_library = Path(os.environ["VULKAN_SDK"]) / "Lib/vulkan-1.lib"
    if vulkan_library is None or not vulkan_library.is_file():
        parser.error("set VULKAN_SDK or pass the x64 loader import library with --vulkan-lib")
    dlss_sdk = args.dlss_sdk.resolve() if args.dlss_sdk else None
    output = args.output or ROOT / (".local/runtime-dlss-probe" if dlss_sdk else ".local/runtime-fsr-probe")
    build_probe(args.build.resolve(), args.sdk.resolve(), args.sdk_build.resolve(),
                vulkan_library.resolve(), dlss_sdk, output.resolve(), args.jobs)
    print(f"Experimental Vulkan runner staged at {output.resolve()}")


if __name__ == "__main__":
    main()
