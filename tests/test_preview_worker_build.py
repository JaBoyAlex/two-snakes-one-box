import os
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_preview_worker import compiler_options, windows_arguments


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

    @unittest.skipUnless(os.name == "nt", "Windows command line parsing")
    def test_windows_paths_and_quoted_definitions(self):
        args = [r"C:\Program Files\cl.exe", '-DDATA_DIR="C:/Program Files/App/"',
                r"-IC:\source tree\include", "/showIncludes"]
        self.assertEqual(windows_arguments(subprocess.list2cmdline(args)), args)
