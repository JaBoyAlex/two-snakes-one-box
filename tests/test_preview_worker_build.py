import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_preview_producer import PRIVATE_OBJECTS, build_producer
from build_preview_worker import build_objects, compiler_options, runtime_link_inputs, windows_arguments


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

    @patch("build_preview_producer.build_objects")
    def test_producer_link_uses_only_remaining_inputs(self, compile_objects):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in PRIVATE_OBJECTS:
                (root / name).touch()
            (root / "BPStructs.cpp.obj").touch()
            (root / "OpcodeDecoding.obj").touch()
            (root / "XFStructs.cpp.obj").touch()
            (root / "Fifo.cpp.obj").touch()
            (root / "VideoBackendBase.cpp.obj").touch()
            build_producer(root, root, root / "output", root)
            options = compile_objects.call_args.kwargs
            rebuilt = {Path(unit).name + ".obj" for unit in options["units"]}
            linked = {path.name for path in options["extra_objects"]}
            self.assertFalse(rebuilt & linked)
            self.assertTrue({"VulkanContext.cpp.obj", "CommandBufferManager.cpp.obj",
                             "StaticRecompCore_Run.cpp.obj", "Present.cpp.obj",
                             "TextureCacheBase.cpp.obj"} <= rebuilt)
            self.assertTrue({"OpcodeDecoding.cpp.obj", "XFStructs.cpp.obj"} <= rebuilt)
            self.assertNotIn("OpcodeDecoding.obj", linked)
            self.assertIn("BPStructs.cpp.obj", rebuilt)
            self.assertEqual(options["unit_includes"], {
                "Source/Core/VideoCommon/BPStructs.cpp": (
                    root / "Externals/Vulkan-Headers/include",
                    root / "Externals/VulkanMemoryAllocator/include",
                ),
            })
            self.assertIn("Source/Core/Core/FifoPlayer/FifoRecorder.h", options["headers"])
            patches = options["patches"]
            self.assertLess(patches.index("recompcore-bp-early-return.patch"),
                            patches.index("recompcore-preview-original.patch"))
            for prerequisite in ("recompcore-indexed-xf-memory.patch",
                                 "recompcore-display-list-range.patch"):
                self.assertLess(patches.index(prerequisite),
                                patches.index("recompcore-preview-capture.patch"))
            self.assertNotIn("TextureSnapshotAvx2.obj", linked)
            self.assertEqual(options["local_units"], (("texture_snapshot_avx2.cpp", ("/arch:AVX2",)),))
            self.assertEqual(linked, set(PRIVATE_OBJECTS))
            self.assertIn("recompcore-headless-frame-timing.patch", options["patches"])
            self.assertEqual(options["name"], "moderngekko-run")
            self.assertTrue(options["link"])

    @patch("build_preview_producer.build_objects")
    def test_missing_producer_input_stops_before_compile(self, compile_objects):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                build_producer(root, root, root / "output", root)
            compile_objects.assert_not_called()
            build_producer(root, root, root / "output")
            self.assertFalse(compile_objects.call_args.kwargs["link"])

    def test_existing_worker_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            worker = root / "worker.exe"
            worker.write_bytes(b"previous")
            with self.assertRaises(FileExistsError):
                build_objects(root, root, root, link=True)
            self.assertEqual(worker.read_bytes(), b"previous")

    @patch("build_preview_worker.subprocess.check_output", return_value=b"[]")
    @patch("build_preview_worker.subprocess.run")
    def test_missing_compile_rule_cannot_link_stale_objects(self, run, query):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "FifoPlayer.cpp.obj").touch()
            with self.assertRaisesRegex(ValueError, "Expected one Release compile command"):
                build_objects(root, root, root / "output", link=True)
            self.assertFalse((root / "output").exists())
            self.assertTrue(all(call.args[0][0] == "git" for call in run.call_args_list))

    @unittest.skipUnless(os.name == "nt", "Windows command line parsing")
    def test_windows_paths_and_quoted_definitions(self):
        args = [r"C:\Program Files\cl.exe", '-DDATA_DIR="C:/Program Files/App/"',
                r"-IC:\source tree\include", "/showIncludes"]
        self.assertEqual(windows_arguments(subprocess.list2cmdline(args)), args)
