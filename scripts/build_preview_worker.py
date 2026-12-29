"""Build isolated replay worker objects from pinned RecompCore and an MSVC Ninja build."""

import argparse
import ctypes
import json
import shutil
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
UNITS = (
    "Source/Core/Core/FifoPlayer/FifoPlayer.cpp",
    "Source/Core/Core/Boot/BootParameters.cpp",
    "Source/Core/Core/FifoPlayer/FifoDataFile.cpp",
    "Source/Core/Core/FifoPlayer/FifoPlayerCPUCore.cpp",
    "Source/Core/Core/HW/Memmap.cpp",
    "Source/Core/VideoBackends/D3D/D3DBase.cpp",
    "Source/Core/VideoBackends/D3D/D3DMain.cpp",
    "Source/Core/VideoCommon/OpcodeDecoding.cpp",
    "Source/Core/VideoCommon/XFStructs.cpp",
    "Source/Core/VideoCommon/BPStructs.cpp",
)
HEADERS = (
    "Source/Core/Core/FifoPlayer/FifoPlayer.h",
    "Source/Core/Core/HW/Memmap.h",
    "Source/Core/VideoBackends/D3D/D3DBase.h",
    "Source/Core/VideoBackends/D3D/VideoBackend.h",
    "Source/Core/VideoCommon/Fifo.h",
)
# Use the configured runtime's VideoConfig layout and shared backend.
# Recording stays on the game producer. The worker only decodes replay commands.
PATCHES = (
    "recompcore-d3d-shader-cache-model.patch",
    "recompcore-d3d-default-adapter.patch",
    "recompcore-d3d-shader-seed-feature-level.patch",
    "recompcore-d3d-driver-threading-setting.patch",
    "recompcore-fifo-unmapped-exram.patch",
    "recompcore-bp-early-return.patch",
    "recompcore-bp-masked-write.patch",
    "recompcore-savestate-fifo.patch",
    "recompcore-indexed-xf-memory.patch",
    "recompcore-indexed-xf-direct-snapshot.patch",
    "recompcore-display-list-range.patch",
    "recompcore-preview-worker-replay.patch",
    "recompcore-preview-worker-boot.patch",
    "recompcore-preview-worker-graphics.patch",
    "recompcore-preview-worker-geometry.patch",
    "recompcore-preview-worker-output.patch",
)
RULES = tuple(f"CXX_COMPILER__{target}_unscanned_Release"
              for target in ("core", "videod3d", "videocommon"))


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


LINK_RULE = "CXX_EXECUTABLE_LINKER__moderngekko-run_Release"


def runtime_link_inputs(arguments):
    # Consume only the expanded input list. Never execute Ninja's command
    # wrapper or forward its output switches into the private link.
    start = arguments.index("/nologo") + 1
    end = arguments.index("/out:moderngekko-run.exe", start)
    inputs = arguments[start:end]
    if (not any(Path(arg).name == "moderngekko_run.cpp.obj" for arg in inputs)
            or "moderngekko_runtime.lib" not in inputs
            or any(arg.startswith(("@", "/", "-")) or not arg.endswith((".obj", ".lib"))
                   for arg in inputs if arg != "-INCLUDE:enableCompatPatches")):
        raise ValueError("Expected expanded Windows runtime object and library inputs")
    return inputs


def link_preview(build, work, objects, name):
    rows = json.loads(subprocess.check_output(["ninja", "-C", build, "-t", "compdb", "-x", LINK_RULE]))
    if len(rows) != 1:
        raise ValueError("Expected one Release runtime link command")
    # Strip the outer CMake shell wrapper before parsing Windows quoting.
    _, separator, tail = rows[0]["command"].partition(" -- ")
    if not separator:
        raise ValueError("Missing CMake linker separator")
    arguments = windows_arguments(tail.split(" && ", 1)[0])
    if Path(arguments[0]).name.lower() != "link.exe":
        raise ValueError("Expected an MSVC linker")
    inputs = runtime_link_inputs(arguments)
    manifest = next(arg for arg in arguments if arg.startswith("/MANIFESTINPUT:"))
    binary = work / (name + ".exe")
    subprocess.run([arguments[0], "/nologo", *objects, *inputs, "d3d11.lib", "dxgi.lib",
                    "/machine:x64", "/INCREMENTAL:NO", "/subsystem:console", "/MANIFEST:EMBED",
                    manifest, "/out:" + str(binary), "/implib:" + str(work / (name + ".lib"))],
                   cwd=build, check=True)
    return binary


def build_objects(dolphin, build, output, *, link=False, units=UNITS, headers=HEADERS,
                  patches=PATCHES, rules=RULES, name="worker", local_units=(),
                  unit_includes=None):
    if output.exists():
        raise FileExistsError(output)
    revision = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))[
        "ModernGekko"]["recompcore_commit"]
    db = json.loads(subprocess.check_output([
        "ninja", "-C", build, "-t", "compdb", *rules]))
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        for unit in (*units, *headers):
            path = work / unit
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(subprocess.check_output(["git", "-C", dolphin, "show", f"{revision}:{unit}"]))
        includes = ["--include=" + path for path in (*units, *headers)]
        for patch in patches:
            subprocess.run(["git", "apply", "--no-index", "--whitespace=error", *includes,
                            ROOT / "patches" / patch], cwd=work, check=True)
        objects = []
        compiler = None
        for unit in units:
            matches = [row for row in db if Path(row["file"]).as_posix().endswith("/" + unit)]
            if len(matches) != 1:
                raise ValueError(f"Expected one Release compile command for {unit}")
            command = windows_arguments(matches[0]["command"])
            if compiler is None:
                compiler = command[0]
            elif compiler != command[0]:
                raise ValueError("Preview units must use the same compiler")
            flags = compiler_options(command)
            flags.extend("/I" + str(path) for path in (unit_includes or {}).get(unit, ()))
            obj = work / (Path(unit).name + ".obj")
            objects.append(obj)
            subprocess.run([compiler, "/ISource/Core", *flags, "/I" + str(ROOT / "src"), "/I" + str(ROOT / "src/preview"),
                            "/Fo" + obj.name, "/c", unit], cwd=work, check=True)
        # Keep architecture-specific optimizations out of the runtime units.
        # These standalone helpers have no dependency on RecompCore headers.
        if local_units and not compiler:
            raise ValueError("Local helpers require a runtime compile command")
        for filename, options in local_units:
            obj = work / (filename + ".obj")
            subprocess.run([compiler, "/nologo", "/O2", "/MD", "/std:c++20", *options,
                            "/Fo" + obj.name, "/c", ROOT / "src" / filename], cwd=work, check=True)
            objects.append(obj)
        if link:
            objects.append(link_preview(build, work, objects, name))
        output.mkdir(parents=True, exist_ok=False)
        for obj in objects:
            shutil.copyfile(obj, output / obj.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dolphin", type=Path, help="Pinned RecompCore Git checkout")
    parser.add_argument("build", type=Path, help="Trusted Release runtime Ninja build directory")
    parser.add_argument("output", type=Path, help="New private object directory")
    parser.add_argument("--link", action="store_true", help="Link a separate preview worker")
    args = parser.parse_args()
    build_objects(args.dolphin.resolve(), args.build.resolve(), args.output.resolve(), link=args.link)
