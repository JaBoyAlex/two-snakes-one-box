"""Check empty queues and compare mixer loops using synthetic stereo samples."""

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from build_preview_producer import SILENT_MIXER_TRIAL

ROOT = Path(__file__).resolve().parents[1]
UNIT = "Source/Core/AudioCommon/Mixer.cpp"


def between(text, start, end):
    begin = text.index(start)
    return text[begin:text.index(end, begin)]


def mix_loop(text, name):
    signature = "void Mixer::MixerFifo::Mix("
    return between(text, signature, "std::size_t Mixer::Mix(").replace(
        signature, f"MOCK_NOINLINE void {name}(", 1)


def check(repository, compiler):
    lock = json.loads((ROOT / "dependencies.lock.json").read_text(encoding="utf-8"))
    revision = lock["ModernGekko"]["recompcore_commit"]

    def source(path):
        return subprocess.check_output(
            ["git", "-C", repository, "show", f"{revision}:{path}"]).decode("utf-8")

    with tempfile.TemporaryDirectory(prefix="preview-mixer-") as directory:
        work = Path(directory)
        unit = work / UNIT
        unit.parent.mkdir(parents=True)
        original = source(UNIT)
        unit.write_bytes(original.encode())
        subprocess.run(["git", "apply", "--no-index", "--include=" + UNIT,
                        ROOT / "patches/recompcore-mixer-empty-queue.patch"], cwd=work, check=True)
        pinned_with_fix = unit.read_text(encoding="utf-8")
        signature = "bool Mixer::MixerFifo::Dequeue("
        dequeue = between(pinned_with_fix, signature, "\n}") + "\n}"
        dequeue = dequeue.replace(signature, "bool Dequeue(", 1)
        subprocess.run(["git", "apply", "--no-index", "--include=" + UNIT,
                        ROOT / "patches/recompcore-preview-producer.patch"], cwd=work, check=True)
        subprocess.run(["git", "apply", "--no-index", "--include=" + UNIT,
                        ROOT / "patches" / SILENT_MIXER_TRIAL], cwd=work, check=True)
        current = unit.read_text(encoding="utf-8")
        if "silent_prefix" not in mix_loop(current, "Preview"):
            raise ValueError("Silent mixer trial missing from patched loop")
        header = source(UNIT.replace(".cpp", ".h"))
        types = between(header, "    struct StereoPair final", "  public:")
        for name, content in (("types", types), ("baseline", mix_loop(original, "Baseline")),
                              ("preview", mix_loop(current, "Preview")), ("dequeue", dequeue)):
            (work / f"{name}.inc").write_bytes(content.encode())
        fixture = ROOT / "tests/preview_mixer_fixture.cpp"
        exe = work / "compare.exe"
        if Path(compiler).stem.lower() == "cl":
            command = [compiler, "/nologo", "/O2", "/std:c++20", "/EHsc", "/I.", fixture, "/Fe:compare.exe"]
        else:
            command = [compiler, "-O2", "-std=c++20", "-I.", fixture, "-o", exe]
        subprocess.run(command, cwd=work, check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path, help="Local pinned RecompCore repository")
    parser.add_argument("--compiler", default="cl")
    args = parser.parse_args()
    check(args.repository.resolve(), args.compiler)
