import struct
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from preview_shader_seed import stage_worker_seed


def cache(revision, keys):
    records = [struct.pack("<II4sII", 8, key, b"DXBC", key, index)
               for index, key in enumerate(keys, 1)]
    return b"DCAC\x04\x00\x01\x00" + revision + b"".join(records)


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
