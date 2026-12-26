import os
import shutil
import struct
import subprocess
import sys
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_shader_seed import ReplayShaderCache, generate_worker_seed, stage_worker_seed


def cache(revision, keys):
    records = [struct.pack("<II4sII", 8, key, b"DXBC", key, index)
               for index, key in enumerate(keys, 1)]
    return b"DCAC\x04\x00\x01\x00" + revision + b"".join(records)


class ReplayShaderCacheTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.store = ReplayShaderCache(self.root / "local", b"a" * 40)
        self.folder = self.root / "worker"
        self.folder.mkdir()
        self.name = "D3D-sm40-specialized-ps-GGSEA4-24612340.cache"
        header = struct.pack("<4sHH", b"DCAC", 348, 1) + self.store.revision
        code = b"DXBC" + bytes(20) + struct.pack("<II", 32, 0)
        self.record = header + struct.pack("<I", len(code)) + bytes(348) + code + struct.pack("<I", 1)
        (self.folder / self.name).write_bytes(self.record)
        self.store.transfer(self.folder, save=True)

    def test_isolated_worker_copies_and_no_other_files(self):
        (self.store.directory / "extra").touch()
        for lane in ("one", "two"):
            copy = self.root / lane
            self.store.transfer(copy, save=False)
            self.assertEqual(list(copy.iterdir()), [copy / self.name])
            self.assertEqual((copy / self.name).read_bytes(), self.record)
            (copy / self.name).write_bytes(b"partial")
            self.store.transfer(copy, save=True)

    def test_incompatible_or_corrupt_cache_is_a_miss(self):
        copy = self.root / "next"
        ReplayShaderCache(self.store.directory, b"b" * 40).transfer(copy, save=False)
        self.assertFalse(copy.exists())
        stored = self.store.directory / "sm40-ps.bin"
        data = bytearray(stored.read_bytes())
        data[100] ^= 1
        stored.write_bytes(data)
        self.store.transfer(copy, save=False)
        self.assertFalse(copy.exists())

    def test_bounds_and_layout(self):
        self.assertFalse(self.store.valid(self.record, 84))
        for broken in (self.record[:-1], self.record + b"x", self.record[:48],
                       self.record.replace(b"DXBC", b"xxxx"), self.record[:-4] + bytes(4)):
            self.assertFalse(self.store.valid(broken, 348))
        self.store.limit = len(self.record) - 1
        self.assertFalse(self.store.valid(self.record, 348))

    def test_failed_replace_preserves_cache_and_removes_temporary(self):
        with patch.object(Path, "replace", side_effect=PermissionError):
            self.store.transfer(self.folder, save=True)
        self.assertEqual([p.name for p in self.store.directory.iterdir()], ["sm40-ps.bin"])
        copy = self.root / "next"
        self.store.transfer(copy, save=False)
        self.assertEqual((copy / self.name).read_bytes(), self.record)


class WorkerSeedTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.reference, self.worker, self.out = [
            Path(root.name) / n for n in ("package", "worker", "seed")]
        self.reference.mkdir()
        self.worker.mkdir()
        self.names = {f"D3D-sm40-{stage}-24612340.cache" for stage in ("gs", "uber-vs", "uber-ps")}
        for name in self.names:
            (self.reference / name).write_bytes(cache(b"a" * 40, [1, 2]))
            (self.worker / name).write_bytes(cache(b"b" * 40, [2, 1]))

    def stage(self):
        stage_worker_seed(self.reference, self.worker, self.out, b"b" * 40)

    def test_only_matching_generic_entries_with_worker_header(self):
        (self.worker / "D3D-sm40-specialized-ps-GGSEA4-24612340.cache").write_bytes(b"private")
        self.stage()
        self.assertEqual({p.name for p in self.out.iterdir()}, self.names)
        for name in self.names:
            self.assertEqual((self.out / name).read_bytes(), (self.worker / name).read_bytes())
        with self.assertRaises(FileExistsError):
            self.stage()

    def test_generate_in_isolated_profile_without_game(self):
        generator = self.reference / "generator.exe"
        generator.touch()
        profiles = []

        def generate(command, *, cwd, env, check, timeout):
            exe, mode, profile, level = command
            self.assertEqual((exe, mode, level), (generator, "--generate-d3d-shader-cache", "10.0"))
            self.assertEqual(cwd, generator.parent)
            self.assertFalse(profile.exists())
            self.assertNotIn("TSB_TEST_FIFO_PLAY", env)
            self.assertTrue(check)
            self.assertGreater(timeout, 0)
            profiles.append(profile)
            shutil.copytree(self.worker, profile / "Cache/Shaders")

        with patch.dict(os.environ, TSB_TEST_FIFO_PLAY="unused"), patch(
                "preview_shader_seed.subprocess.run", side_effect=generate):
            generate_worker_seed(self.reference, generator, self.out, b"b" * 40)
        self.assertEqual(len(profiles), 1)
        self.assertFalse(profiles[0].exists())
        self.assertEqual({p.name for p in self.out.iterdir()}, self.names)

    def test_generator_error_does_not_stage_a_seed(self):
        generator = self.reference / "generator.exe"
        generator.touch()
        error = subprocess.CalledProcessError(1, "generator")
        with patch("preview_shader_seed.subprocess.run", side_effect=error), self.assertRaises(
                subprocess.CalledProcessError):
            generate_worker_seed(self.reference, generator, self.out, b"b" * 40)
        self.assertFalse(self.out.exists())

    def test_reject_mismatches_before_writing(self):
        good = cache(b"b" * 40, [1, 2])
        for data in (good[:-1], good + b"x", good[:-4] + bytes(4),
                     good.replace(b"DXBC", b"ABCD"), good.replace(b"b" * 40, b"a" * 40),
                     good[:60] + bytes(4) + good[64:], cache(b"b" * 40, [1, 1]),
                     cache(b"b" * 40, [1]), cache(b"b" * 40, [1, 2, 3])):
            (self.worker / "D3D-sm40-uber-ps-24612340.cache").write_bytes(data)
            with self.assertRaises(ValueError):
                self.stage()
            self.assertFalse(self.out.exists())
