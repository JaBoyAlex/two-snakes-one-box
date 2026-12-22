import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_preview_worker import build_objects, compiler_options, replay_inputs, runtime_link_inputs, windows_arguments


class WorkerBuildTests(unittest.TestCase):
    def test_keeps_abi_and_includes_but_isolates_outputs(self):
        flags = ["/TP", "/MD", "-ID:/source checkout", "/DUNICODE", "/FIconfig.h"]
        original = ["cl.exe", *flags, "/Yupch.h", "/FIpch.h", "/Fpprecompiled.pch",
                    "/showIncludes", "/Foexisting.obj", "/Fdcore.pdb", "-c", "old.cpp"]
        self.assertEqual(compiler_options(original), flags)

    def test_unknown_command_layout_fails_closed(self):
        for command in (["clang.exe", "/showIncludes"], ["cl.exe", "/Foexisting.obj"],
                        ["cl.exe", "@file", "/showIncludes"], ["cl.exe", "/Fdexisting", "/showIncludes"]):
            with self.assertRaises(ValueError):
                compiler_options(command)

    def test_link_uses_standard_runner_and_preserves_library_order(self):
        inputs = ["path with spaces/moderngekko_run.cpp.obj", "moderngekko_runtime.lib",
                  "core.lib", "-INCLUDE:enableCompatPatches", "videod3d.lib", "core.lib"]
        args = ["link.exe", "/nologo", *inputs, "/out:moderngekko-run.exe",
                "/implib:moderngekko-run.lib", "/MANIFEST:EMBED"]
        self.assertEqual(runtime_link_inputs(args), inputs)
        for extra in ("@unknown.rsp", "/out:other.exe", "/WHOLEARCHIVE:other.lib"):
            with self.assertRaises(ValueError):
                runtime_link_inputs([*args[:2], extra, *args[2:]])
        for missing in inputs[:2]:
            with self.assertRaises(ValueError):
                runtime_link_inputs([arg for arg in args if arg != missing])

    def test_stale_objects_cannot_override_rebuilt_decoder_or_transforms(self):
        self.assertEqual(replay_inputs(None), [])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for unit in ("FifoPlayer", "BPStructs", "XFStructs", "FifoRecorder", "OpcodeDecoding"):
                (root / (unit + ".cpp.obj")).touch()
            self.assertEqual(replay_inputs(root), [root / "FifoPlayer.cpp.obj", root / "BPStructs.cpp.obj"])

    def test_missing_replay_inputs_do_not_create_partial_worker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                build_objects(root, root, root / "output", root)
            self.assertFalse((root / "output").exists())

    @unittest.skipUnless(os.name == "nt", "Windows command line parsing")
    def test_windows_paths_and_quoted_definitions(self):
        args = [r"C:\Program Files\cl.exe", '-DDATA_DIR="C:/Program Files/App/"',
                r"-IC:\source tree\include", "/showIncludes"]
        self.assertEqual(windows_arguments(subprocess.list2cmdline(args)), args)
