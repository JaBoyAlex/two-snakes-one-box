import ast
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_preview_producer
import build_preview_worker
from build_runtime import patch_dependencies
from build_preview_producer import build_producer
from build_preview_worker import build_objects, compiler_options, runtime_link_inputs, windows_arguments


class WorkerBuildTests(unittest.TestCase):
    def test_preview_keeps_release_patches_for_each_rebuilt_file(self):
        # An overlay replaces an entire translation unit in the runtime library.
        # Omitting a runtime patch here silently removes that fix from the preview.
        root = Path(__file__).resolve().parents[1]
        tree = ast.parse((root / "scripts/build_runtime.py").read_bytes())
        stacks = [node.elts[1] for node in ast.walk(tree)
                  if isinstance(node, ast.Tuple) and len(node.elts) == 2
                  and isinstance(node.elts[1], ast.Tuple)
                  and isinstance(node.elts[0], ast.BinOp)
                  and getattr(node.elts[0].right, "value", None) == "vendor/dolphin"]
        self.assertEqual(len(stacks), 1)
        names = ast.literal_eval(stacks[0])
        patches = {name: (root / "patches" / name).read_bytes()
                   for entry in names for name in patch_dependencies(entry)}
        for target in (build_preview_producer, build_preview_worker):
            self.assertIn("Source/Core/VideoCommon/Fifo.h", target.HEADERS)
            self.assertLess(target.PATCHES.index("recompcore-indexed-xf-memory.patch"),
                            target.PATCHES.index("recompcore-indexed-xf-direct-snapshot.patch"))
            for path in (*target.UNITS, *target.HEADERS):
                marker = ("--- a/" + path).encode()
                expected = {name for name, data in patches.items() if marker in data}
                self.assertFalse(expected.difference(target.PATCHES), (target.__name__, path))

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
    def test_producer_link_rebuilds_capture_from_source(self, compile_objects):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_producer(root, root, root / "output", link=True)
            options = compile_objects.call_args.kwargs
            rebuilt = {Path(unit).name + ".obj" for unit in options["units"]}
            self.assertNotIn("extra_objects", options)
            self.assertEqual(len(rebuilt), len(options["units"]))
            self.assertIn("FifoRecorder.cpp.obj", rebuilt)
            self.assertTrue({"VulkanContext.cpp.obj", "CommandBufferManager.cpp.obj",
                             "StaticRecompCore_Run.cpp.obj", "Present.cpp.obj",
                             "VKPipeline.cpp.obj", "ShaderCache.cpp.obj",
                             "TextureCacheBase.cpp.obj", "VertexManagerBase.cpp.obj",
                             "Mixer.cpp.obj"} <= rebuilt)
            self.assertTrue({"OpcodeDecoding.cpp.obj", "XFStructs.cpp.obj"} <= rebuilt)
            self.assertIn("JitRegCache.cpp.obj", rebuilt)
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
                            patches.index("recompcore-bp-masked-write.patch"))
            self.assertLess(patches.index("recompcore-bp-masked-write.patch"),
                            patches.index("recompcore-preview-original.patch"))
            for prerequisite in ("recompcore-fifo-unmapped-exram.patch",
                                 "recompcore-fifo-shadow-payload.patch"):
                self.assertLess(patches.index(prerequisite),
                                patches.index("recompcore-preview-recorder.patch"))
            for prerequisite in ("recompcore-indexed-xf-memory.patch",
                                 "recompcore-display-list-range.patch"):
                self.assertLess(patches.index(prerequisite),
                                patches.index("recompcore-preview-capture.patch"))
            self.assertEqual(options["local_units"], (("texture_snapshot_avx2.cpp", ("/arch:AVX2",)),))
            self.assertIn("recompcore-headless-frame-timing.patch", options["patches"])
            self.assertLess(patches.index("recompcore-jit-register-transactions.patch"),
                            patches.index("recompcore-preview-register-flush.patch"))
            self.assertEqual(options["name"], "moderngekko-run")
            self.assertTrue(options["link"])

    @patch("build_preview_producer.build_objects")
    def test_producer_compiles_without_linking_by_default(self, compile_objects):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_producer(root, root, root / "output")
            self.assertFalse(compile_objects.call_args.kwargs["link"])
            baseline = compile_objects.call_args.kwargs["patches"]
            trial = build_preview_producer.SILENT_MIXER_TRIAL
            self.assertNotIn(trial, baseline)
            build_producer(root, root, root / "trial", silent_mixer_trial=True)
            self.assertEqual(compile_objects.call_args.kwargs["patches"], baseline + (trial,))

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
