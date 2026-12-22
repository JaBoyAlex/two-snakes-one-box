"""Build isolated replay worker objects from pinned RecompCore and an MSVC Ninja build."""

import argparse
import ctypes
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
UNITS = (
    "Source/Core/Core/Boot/BootParameters.cpp",
    "Source/Core/Core/FifoPlayer/FifoDataFile.cpp",
    "Source/Core/Core/FifoPlayer/FifoPlayerCPUCore.cpp",
    "Source/Core/VideoBackends/D3D/D3DBase.cpp",
    "Source/Core/VideoBackends/D3D/D3DMain.cpp",
)
HEADERS = (
    "Source/Core/VideoBackends/D3D/D3DBase.h",
    "Source/Core/VideoBackends/D3D/VideoBackend.h",
)
# Use the configured runtime's VideoConfig layout and shared backend.
# Only the worker's D3D device and boot code need replacement objects.
PATCHES = (
    "recompcore-preview-worker-boot.patch",
    "recompcore-d3d-default-adapter.patch",
    "recompcore-d3d-shader-cache-model.patch",
    "recompcore-d3d-shader-seed-feature-level.patch",
    "recompcore-preview-worker-graphics.patch",
)
RULES = tuple(f"CXX_COMPILER__{target}_unscanned_Release"
              for target in ("core", "videod3d"))


def windows_arguments(command):
    count = ctypes.c_int()
    parse = ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    parse.restype = ctypes.POINTER(ctypes.c_wchar_p)
    arguments = parse(command, ctypes.byref(count))
    if not arguments:
        raise ctypes.WinError()
    try:
        return arguments[:count.value]
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(arguments, ctypes.c_void_p))


def compiler_options(arguments):
    # Use the core target's ABI, include paths and defines, but never use
    # its PCH or write to its dependency, object or debug databases.
    if not arguments or Path(arguments[0]).name.lower() != "cl.exe" or "/showIncludes" not in arguments:
        raise ValueError("Expected a Windows MSVC Ninja compile command")
    flags = arguments[1:arguments.index("/showIncludes")]
    if any(arg.startswith(("/Fo", "/Fd", "@", "-Fo", "-Fd")) for arg in flags):
        raise ValueError("Unexpected output or response file in compiler options")
    return [arg for arg in flags if not arg.startswith(("/Yu", "/Fp")) and arg != "/FIpch.h"]


def build_objects(dolphin, build, output):
    if output.exists():
        raise FileExistsError(output)
    revision = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))[
        "ModernGekko"]["recompcore_commit"]
    db = json.loads(subprocess.check_output([
        "ninja", "-C", build, "-t", "compdb", *RULES]))
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        for unit in (*UNITS, *HEADERS):
            path = work / unit
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(subprocess.check_output(["git", "-C", dolphin, "show", f"{revision}:{unit}"]))
        includes = ["--include=" + path for path in (*UNITS, *HEADERS)]
        for name in PATCHES:
            subprocess.run(["git", "apply", "--no-index", "--whitespace=error", *includes,
                            ROOT / "patches" / name], cwd=work, check=True)
        objects = []
        for unit in UNITS:
            matches = [row for row in db if Path(row["file"]).as_posix().endswith("/" + unit)]
            if len(matches) != 1:
                raise ValueError(f"Expected one Release compile command for {unit}")
            command = windows_arguments(matches[0]["command"])
            flags = compiler_options(command)
            obj = work / (Path(unit).name + ".obj")
            objects.append(obj)
            subprocess.run([command[0], "/ISource/Core", *flags, "/I" + str(ROOT / "src/preview"),
                            "/Fo" + obj.name, "/c", unit], cwd=work, check=True)
        output.mkdir(parents=True, exist_ok=False)
        for obj in objects:
            (output / obj.name).write_bytes(obj.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dolphin", type=Path, help="Pinned RecompCore Git checkout")
    parser.add_argument("build", type=Path, help="Trusted Release runtime Ninja build directory")
    parser.add_argument("output", type=Path, help="New private object directory")
    args = parser.parse_args()
    build_objects(args.dolphin.resolve(), args.build.resolve(), args.output.resolve())
