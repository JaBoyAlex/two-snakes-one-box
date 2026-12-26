"""Check generic D3D shader caches for the local FL10 preview worker."""

import argparse
import hashlib
import os
import struct
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from pathlib import Path


WORKER_CACHES = tuple(f"D3D-sm40-{stage}-24612340.cache" for stage in ("gs", "uber-vs", "uber-ps"))


def _entries(data):
    # LinearDiskCache with four-byte keys and byte values. Each record
    # ends with its one-based index. Compilation order may differ.
    if data[:8] != b"DCAC\x04\x00\x01\x00" or len(data) <= 48:
        raise ValueError("invalid shader cache header")
    offset = 48
    entries = {}
    while offset < len(data):
        if len(data) - offset < 12:
            raise ValueError("truncated shader record")
        size, key = struct.unpack_from("<II", data, offset)
        offset += 8
        end = offset + size
        if size < 4 or end + 4 > len(data) or data[offset:offset + 4] != b"DXBC":
            raise ValueError("invalid shader payload")
        index, = struct.unpack_from("<I", data, end)
        if index != len(entries) + 1 or key in entries:
            raise ValueError("invalid shader index or duplicate key")
        entries[key] = data[offset:end]
        offset = end + 4
    return entries


def check_installed_seed(seed: Path):
    """Catch incomplete installs before starting the display or the game."""
    revision = None
    for name in WORKER_CACHES:
        data = (seed / name).read_bytes()
        _entries(data)
        if revision is None:
            revision = data[8:48]
        if not revision.strip(b"\0") or data[8:48] != revision:
            raise ValueError(f"inconsistent worker shader cache revision in {name}")
    return revision


class ReplayShaderCache:
    """Private specialized D3D bytecode. Workers always write separate copies."""

    # LinearDiskCache key sizes for the pinned D3D SM4 worker. Incompatible
    # layouts are cache misses. Only the three generic caches ship.
    stages = {"ps": 348, "vs": 84}
    limit = 16 * 1024 * 1024

    def __init__(self, directory, revision):
        self.directory = directory
        self.revision = revision

    def valid(self, data, key_size):
        if not 48 < len(data) <= self.limit or data[:8] != struct.pack("<4sHH", b"DCAC", key_size, 1):
            return False
        if data[8:48] != self.revision:
            return False
        offset = 48
        index = 1
        while offset < len(data):
            code = offset + 4 + key_size
            if code + 32 > len(data):
                return False
            size, = struct.unpack_from("<I", data, offset)
            end = code + size
            if (size < 32 or end + 4 > len(data) or data[code:code + 4] != b"DXBC"
                    or struct.unpack_from("<I", data, code + 24)[0] != size
                    or struct.unpack_from("<I", data, end)[0] != index):
                return False
            index += 1
            offset = end + 4
        return True

    def transfer(self, shaders, *, save):
        for stage, key_size in self.stages.items():
            local = shaders / f"D3D-sm40-specialized-{stage}-GGSEA4-24612340.cache"
            stored = self.directory / f"sm40-{stage}.bin"
            source, target = (local, stored) if save else (stored, local)
            try:
                with source.open("rb") as stream:
                    data = stream.read(self.limit + 33)
                if not save:
                    digest, data = data[:32], data[32:]
                    if digest != hashlib.sha256(data).digest():
                        continue
                if not self.valid(data, key_size):
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = None
                try:
                    with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
                        temporary = Path(stream.name)
                        if save:
                            stream.write(hashlib.sha256(data).digest())
                        stream.write(data)
                    temporary.replace(target)
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
            except OSError:
                # Missing, locked or unwritable caches must never block play.
                continue


def stage_worker_seed(reference: Path, generated: Path, destination: Path, revision: bytes):
    """Stage only verified, worker-generated generic shaders into a new directory.

    The reference is the trusted Windows package seed. Never retag an
    incompatible cache or copy a user's whole shader directory.
    """
    if len(revision) != 40 or not revision.strip(b"\0"):
        raise ValueError("expected a 40-byte worker cache revision")
    checked = {}
    for name in WORKER_CACHES:
        expected = _entries((reference / name).read_bytes())
        data = (generated / name).read_bytes()
        if data[8:48] != revision or _entries(data) != expected:
            raise ValueError(f"worker cache revision or shader mismatch in {name}")
        checked[name] = data
    destination.mkdir(parents=True)
    for name, data in checked.items():
        with (destination / name).open("xb") as output:
            output.write(data)


def generate_worker_seed(reference: Path, generator: Path, destination: Path, revision: bytes):
    """Build the generic worker seed without opening a prepared game or user profile."""
    generator = generator.resolve(strict=True)
    if destination.exists():
        raise FileExistsError(destination)
    # Do not inherit recording, live replay or runtime override switches.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(("TSB_", "TSOB_", "MODERNGEKKO_", "STATICRECOMP_"))}
    with TemporaryDirectory(prefix="tsob-worker-shaders-") as folder:
        profile = Path(folder) / "profile"
        subprocess.run([generator, "--generate-d3d-shader-cache", profile, "10.0"],
                       cwd=generator.parent, env=env, check=True, timeout=300)
        stage_worker_seed(reference, profile / "Cache/Shaders", destination, revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path, help="Trusted Windows runtime/d3d-shader-seed")
    parser.add_argument("generated", type=Path, nargs="?", help="Shader directory generated by the worker build")
    parser.add_argument("--generator", type=Path, help="Worker-linked D3D shader generator")
    parser.add_argument("destination", type=Path, help="New local seed directory")
    parser.add_argument("--revision", required=True, help="Expected worker cache revision from the build")
    args = parser.parse_args()
    if (args.generator is None) == (args.generated is None):
        parser.error("choose either --generator or an existing generated shader directory")
    try:
        revision = args.revision.encode("ascii").ljust(40, b"\0")
        if args.generator:
            generate_worker_seed(args.reference, args.generator, args.destination, revision)
        else:
            stage_worker_seed(args.reference, args.generated, args.destination, revision)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
