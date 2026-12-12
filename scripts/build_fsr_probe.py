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


def verify_sdk(path, pin):
    for relative, expected in pin["sha256"].items():
        file = path / relative
        if not file.is_file():
            raise SystemExit(f"Missing pinned FidelityFX SDK file: {file}")
        with file.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != expected:
            raise SystemExit(f"FidelityFX SDK file does not match {pin['commit']}: {file}")


def prepare_overlay(dolphin, destination):
    patch = PATCH.read_bytes().replace(b"\r\n", b"\n")
    subprocess.run(["git", "init", "--quiet"], cwd=destination, check=True)
    records = subprocess.check_output(
        ["git", "apply", "--numstat", "-z", "-"], cwd=destination, input=patch
    )
    for record in records.decode("utf-8").split("\0"):
        if not record:
            continue
        _, _, name = record.split("\t", 2)
        relative = Path(name)
        if relative.is_absolute() or ".." in relative.parts:
            raise SystemExit(f"Invalid path in the Vulkan FSR patch: {name}")
        source = dolphin / relative
        if source.is_file():
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes().replace(b"\r\n", b"\n"))

    # Apply against copies of the normal runtime source, which already carries
    # the standard RecompCore patches.
    subprocess.run(["git", "apply", "-"], cwd=destination, input=patch, check=True)


def stage_probe(build, dolphin, sdk, output):
    runners = list(build.rglob("moderngekko-fsr-probe.exe"))
    if len(runners) != 1:
        raise SystemExit(f"Expected one experimental runner, found {len(runners)}")
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(runners[0], output / "moderngekko-fsr-probe.exe")
    for library in runners[0].parent.glob("*.dll"):
        shutil.copy2(library, output)
    shutil.copy2(sdk / "PrebuiltSignedDLL/amd_fidelityfx_vk.dll", output)
    shutil.copytree(dolphin / "Data/Sys", output / "Sys", dirs_exist_ok=True)
    notices = output / "licenses"
    notices.mkdir(exist_ok=True)
    shutil.copy2(sdk / "LICENSE.txt", notices / "FidelityFX-SDK-LICENSE.txt")
    for name in ("LICENSE", "THIRD_PARTY.md", "dependencies.lock.json"):
        shutil.copy2(ROOT / name, notices)


def build_probe(build, sdk, output, jobs):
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

    verify_sdk(sdk, pins["fidelityfx_vulkan_probe"])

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
    restore.extend(("-UTSB_FSR_PROBE_ROOT", "-UTSB_FSR_PROBE_SDK"))

    with tempfile.TemporaryDirectory(prefix="fsr-", dir=build) as scratch:
        overlay = Path(scratch)
        prepare_overlay(dolphin, overlay)
        experiment = [*configure, f"-DCMAKE_PROJECT_INCLUDE={hook}",
                      f"-DTSB_FSR_PROBE_ROOT={overlay.as_posix()}",
                      f"-DTSB_FSR_PROBE_SDK={sdk.as_posix()}"]
        try:
            subprocess.run(experiment, check=True)
            subprocess.run([cmake, "--build", str(build), "--target", "moderngekko-run",
                            "--parallel", str(jobs)], check=True)

            stage_probe(build, dolphin, sdk, output)
        finally:
            subprocess.run(restore, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", required=True, type=Path, help="configured Windows native runtime build")
    parser.add_argument("--sdk", required=True, type=Path, help="root of the pinned FidelityFX SDK")
    parser.add_argument("--output", type=Path, default=ROOT / ".local/runtime-fsr-probe")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("the diagnostic targets Windows Vulkan")
    if args.jobs < 1:
        parser.error("--jobs must be at least one")
    if not (args.build / "CMakeCache.txt").is_file():
        parser.error("--build must contain a configured native runtime build")
    build_probe(args.build.resolve(), args.sdk.resolve(), args.output.resolve(), args.jobs)
    print(f"Experimental Vulkan runner staged at {args.output.resolve()}")


if __name__ == "__main__":
    main()
