import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from discs import DiscError
import twin_snakes


class PrepareTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.build = self.root / 'build'
        self.disc = SimpleNamespace(number=0, game_id='GGSEA4',
                                    dol_sha256=hashlib.sha256(b'test DOL').hexdigest())
        tool_patch = patch.object(twin_snakes, 'tool', side_effect=lambda _, name: self.root / name)
        tool_patch.start()
        self.addCleanup(tool_patch.stop)

    @staticmethod
    def write_extraction(folder):
        (folder / 'sys').mkdir(parents=True)
        (folder / 'sys/main.dol').write_bytes(b'test DOL')

    def test_extract_retry_does_not_reuse_an_incomplete_folder(self):
        def interrupted(command, *_args, **_kwargs):
            self.write_extraction(command[-1])
            raise twin_snakes.SetupError('Interrupted extraction', 20)

        with patch.object(twin_snakes, 'run', side_effect=interrupted):
            with self.assertRaises(twin_snakes.SetupError):
                twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, None)
        self.assertEqual(list(self.build.iterdir()), [])

        def complete(command, *_args, **_kwargs):
            self.write_extraction(command[-1])
            (command[-1] / 'asset.dat').touch()

        with patch.object(twin_snakes, 'run', side_effect=complete) as run:
            extracted = twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, None)
            self.assertEqual(extracted, self.build / 'disc1')
            self.assertTrue((extracted / 'asset.dat').is_file())
            self.assertEqual(twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, None),
                             extracted)
            run.assert_called_once()

    def test_rejects_wrong_rel_before_publishing_extraction(self):
        rel_layout = {'path': 'game.rel', 'sha256': hashlib.sha256(b'expected bytes').hexdigest()}

        def extract_wrong_rel(command, *_args, **_kwargs):
            self.write_extraction(command[-1])
            (command[-1] / rel_layout['path']).write_bytes(b'wrong bytes')

        with patch.object(twin_snakes, 'run', side_effect=extract_wrong_rel):
            with self.assertRaisesRegex(DiscError, 'does not match the verified revision'):
                twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, rel_layout)
        self.assertFalse((self.build / 'disc1').exists())

    def test_repair_replaces_corrupt_extraction_after_verifying_new_copy(self):
        extracted = self.build / 'disc1'
        self.write_extraction(extracted)
        dol = extracted / 'sys/main.dol'
        dol.write_bytes(b'damaged DOL')

        def extract_again(command, *_args, **_kwargs):
            self.assertEqual(dol.read_bytes(), b'damaged DOL')
            self.write_extraction(command[-1])

        def failed_repair(command, *_args, **_kwargs):
            (command[-1] / 'sys').mkdir()

        with patch.object(twin_snakes, 'run', side_effect=failed_repair):
            with self.assertRaisesRegex(DiscError, 'Extracted executable does not match'):
                twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, None)
        self.assertEqual(dol.read_bytes(), b'damaged DOL')

        with patch.object(twin_snakes, 'run', side_effect=extract_again) as run:
            self.assertEqual(twin_snakes.extract_disc(None, self.disc, self.build, self.root, None, None),
                             extracted)
            run.assert_called_once()
        self.assertEqual(dol.read_bytes(), b'test DOL')
        self.assertEqual(list(self.build.iterdir()), [extracted])

    def test_setup_reuses_matching_disc_data_across_runner_builds(self):
        previous = self.root / 'cache' / 'builds' / 'old'
        first = previous / 'disc1'
        self.write_extraction(first)
        current = self.root / 'cache' / 'builds' / 'new'
        record = {
            'identity': {'format': twin_snakes.BUILD_FORMAT, 'recompiler': 'same',
                         'discs': ['first iso', 'second iso'], 'runner': 'old'},
            'discs': [
                {'iso_sha256': 'first iso', 'root': 'cache/builds/old/disc1'},
                {'iso_sha256': 'second iso', 'root': '../outside/disc2'},
            ],
        }
        identity = {**record['identity'], 'runner': 'new'}
        roots = twin_snakes.reusable_disc_roots(self.root.resolve(), record, identity)
        self.assertEqual(roots, {0: first.resolve()})
        self.assertEqual(twin_snakes.reusable_disc_roots(
            self.root, record, {**identity, 'recompiler': 'new'}), {})
        self.assertEqual(twin_snakes.reusable_disc_roots(
            self.root, record, {**identity, 'discs': ['different iso', 'second iso']}), {})

        with patch.object(twin_snakes, 'run') as run:
            reused = twin_snakes.extract_disc(None, self.disc, current, self.root, None, None,
                                              cached_extraction=roots[0])
            self.assertEqual(reused, first.resolve())
            run.assert_not_called()
        self.assertFalse(current.exists())

        (first / 'sys/main.dol').write_bytes(b'damaged previous extraction')
        with patch.object(twin_snakes, 'run', side_effect=lambda command, *_args, **_kw:
                          self.write_extraction(command[-1])) as run:
            repaired = twin_snakes.extract_disc(None, self.disc, current, self.root, None, None,
                                                cached_extraction=roots[0])
            run.assert_called_once()
        self.assertEqual(repaired, current / 'disc1')
        self.assertEqual((repaired / 'sys/main.dol').read_bytes(), b'test DOL')

    def test_prepare_records_codegen_and_sdk_in_the_cache_identity(self):
        inputs = [self.root / name for name in ('disc1.iso', 'disc2.iso')]
        for disc in inputs:
            disc.write_bytes(disc.name.encode())
        for name in ('dependencies.lock.json', 'dolrecomp', 'moderngekko-run'):
            (self.root / name).write_bytes(name.encode())
        header = self.root / 'sdk' / 'GXRuntime' / 'include' / 'core' / 'cpu.h'
        header.parent.mkdir(parents=True)
        self.disc.revision = 0
        self.disc.record = lambda: {'dol_sha256': self.disc.dol_sha256}
        profile = {'dol_sha256': self.disc.dol_sha256, 'rel': {'format': 1},
                   'discs': [{'sha256': twin_snakes.digest(disc)} for disc in inputs]}
        chunk = 'DOLRECOMP_C_CHUNK_INSTRUCTIONS'
        lookup = 'DOLRECOMP_DISPATCH_LOOKUP'
        builds = []
        for experimental, size, contents in ((False, '1024', b'old'), (True, '4096', b'old'),
                                             (False, '1024', b'new')):
            with self.subTest(experimental=experimental, sdk=contents):
                header.write_bytes(contents)
                args = SimpleNamespace(disc1=inputs[0], disc2=inputs[1], inspect=False,
                                       experimental_rel=experimental)
                env = {chunk: '128', lookup: 'indexed'}
                with (patch.object(twin_snakes, 'normalize_disc', side_effect=inputs),
                      patch.object(twin_snakes, 'inspect_iso', return_value=self.disc),
                      patch.object(twin_snakes, 'validate_pair'),
                      patch.object(twin_snakes, 'progress'),
                      patch.object(twin_snakes, 'compiler_environment', return_value=(env, 'cmake', 'clang')),
                      patch.object(twin_snakes, 'supported_profile', return_value=profile),
                      patch.object(twin_snakes, 'build_disc',
                                   return_value=(self.root / 'extracted', self.root / 'native.dll')) as build):
                    twin_snakes.prepare(args, self.root, self.root, None)
                expected = {chunk: size, lookup: 'linear'}
                self.assertEqual(build.call_args.args[4], expected)
                record = twin_snakes.read_prepared_record(self.root / 'prepared.json')
                self.assertEqual(record['identity']['codegen'], expected)
                builds.append((build.call_args.args[2], record['identity']['sdk']))
        self.assertEqual(len({key for key, _ in builds}), 3)
        self.assertEqual(builds[0][1], builds[1][1])
        self.assertNotEqual(builds[0][1], builds[2][1])

    def test_cached_setup_creates_content_folders_without_overwriting_settings(self):
        user = self.root / 'user'
        settings = user / 'GameSettings/GGSEA4.ini'
        settings.parent.mkdir(parents=True)
        settings.write_bytes(b'[Core]\nEnableCheats = True\n')
        prepared = self.root / 'prepared.json'
        cached_disc = {'root': 'disc', 'dol': 'disc/sys/main.dol', 'module': 'native.dll',
                       'metadata': {'dol_sha256': self.disc.dol_sha256}}
        cached_record = {'identity': {}, 'discs': [cached_disc, cached_disc]}
        twin_snakes.atomic_json(prepared, cached_record)
        self.disc.revision = 0
        profile = {'dol_sha256': self.disc.dol_sha256, 'rel': {},
                   'discs': [{'sha256': 'disc1'}, {'sha256': 'disc2'}]}
        args = SimpleNamespace(disc1='disc1', disc2='disc2', inspect=False, experimental_rel=False)
        with (patch.object(twin_snakes, 'normalize_disc', side_effect=['disc1', 'disc2']),
              patch.object(twin_snakes, 'inspect_iso', return_value=self.disc),
              patch.object(twin_snakes, 'validate_pair'),
              patch.object(twin_snakes, 'progress'),
              patch.object(twin_snakes, 'compiler_environment', return_value=({}, 'cmake', 'clang')),
              patch.object(twin_snakes, 'digest', side_effect=lambda path: str(path)),
              patch.object(twin_snakes, 'sdk_digest', return_value='SDK'),
              patch.object(twin_snakes, 'supported_profile', return_value=profile),
              patch.object(twin_snakes, 'prepared_build_ready',
                           side_effect=lambda _data, candidate, *_args: bool(candidate)),
              patch.object(twin_snakes, 'build_disc') as build):
            twin_snakes.prepare(args, self.root, self.root, io.StringIO())
            build.assert_not_called()

        for directory in ('Mods', 'Load/Textures/GGSEA4', 'Load/DynamicInputTextures/GGSEA4',
                          'Load/GraphicMods/GGSEA4', 'Load/ControllerPrompts/xbox/GGSEA4',
                          'Load/ControllerPrompts/playstation/GGSEA4'):
            self.assertTrue((user / directory).is_dir(), directory)
        self.assertEqual(settings.read_bytes(), b'[Core]\nEnableCheats = True\n')
        self.assertEqual(twin_snakes.read_prepared_record(prepared), cached_record)

    def test_content_folder_conflict_leaves_other_folders_available(self):
        user = self.root / 'user'
        user.mkdir()
        conflict = user / 'Mods'
        conflict.write_bytes(b'Existing local file')
        log = io.StringIO()
        twin_snakes.create_content_folders(user, log=log)
        self.assertEqual(conflict.read_bytes(), b'Existing local file')
        self.assertTrue((user / 'Load/ControllerPrompts/playstation/GGSEA4').is_dir())
        self.assertIn('Could not create local content folder Mods.', log.getvalue())

    def test_reuses_legacy_native_module_only_with_matching_inputs_and_valid_files(self):
        build = self.root / 'cache/builds/legacy'
        module = build / 'modules/native.dll'
        module.parent.mkdir(parents=True)
        module.write_bytes(b'linked module')
        twin_snakes.atomic_json(module.with_name('link.complete'), twin_snakes.digest(module))
        identity = {'format': twin_snakes.BUILD_FORMAT, 'sdk': 'old SDK', 'recompiler': 'same',
                    'discs': ['first ISO', 'second ISO']}
        rel_layout = {'path': 'game.rel', 'sha256': hashlib.sha256(b'game REL').hexdigest()}
        entries = []
        for index, disc_hash in enumerate(identity['discs'], 1):
            extracted = build / f'disc{index}'
            self.write_extraction(extracted)
            (extracted / rel_layout['path']).write_bytes(b'game REL')
            entries.append({'root': extracted.relative_to(self.root).as_posix(),
                            'dol': (extracted / 'sys/main.dol').relative_to(self.root).as_posix(),
                            'module': module.relative_to(self.root).as_posix(),
                            'iso_sha256': disc_hash, 'metadata': {'dol_sha256': self.disc.dol_sha256}})
        record = {'identity': {**identity, 'runner': 'previous runner'}, 'discs': entries}
        discs = (self.disc, self.disc)
        ready = twin_snakes.prepared_build_ready
        self.assertTrue(ready(self.root.resolve(), record, identity, discs, rel_layout))
        self.assertFalse(ready(self.root.resolve(), record, {**identity, 'sdk': 'changed SDK'},
                               discs, rel_layout))
        (build / 'disc2/game.rel').write_bytes(b'damaged REL')
        self.assertFalse(ready(self.root.resolve(), record, identity, discs, rel_layout))
        (build / 'disc2/game.rel').write_bytes(b'game REL')
        module.write_bytes(b'damaged module')
        self.assertFalse(ready(self.root.resolve(), record, identity, discs, rel_layout))

    def test_clang_frontend_crash_retries_remaining_build_once(self):
        extracted = self.build / 'disc1'
        self.write_extraction(extracted)
        log = io.StringIO()

        for retry_succeeds in (False, True):
            with self.subTest(retry_succeeds=retry_succeeds):
                build_commands = []

                def simulate(command, *_args, on_line=None, **_kwargs):
                    if command[1] == '--gamecube':
                        (command[-1] / 'generated').mkdir(parents=True, exist_ok=True)
                    elif command[1] == '--build':
                        build_commands.append(command)
                        if len(build_commands) == 1 or not retry_succeeds:
                            on_line('clang-23: error: clang frontend command failed due to signal (use -v to see invocation)')
                            raise twin_snakes.SetupError('Compiler failed', 22)
                        module.write_bytes(b'linked output')

                module = self.build / 'test-module.dll'
                args = (extracted / 'sys/main.dol', module, self.build, self.disc,
                        self.root, {}, 'cmake', 'clang', log)
                with patch.object(twin_snakes, 'run', side_effect=simulate):
                    if retry_succeeds:
                        twin_snakes.compile_module(*args, rel_layout=None)
                        self.assertEqual(module.read_bytes(), b'linked output')
                    else:
                        with self.assertRaisesRegex(twin_snakes.SetupError, 'Compiler failed'):
                            twin_snakes.compile_module(*args, rel_layout=None)
                        self.assertFalse(module.exists())
                self.assertEqual(len(build_commands), 2)
                self.assertEqual(build_commands[1], ['cmake', '--build', module.parent, '-j', '1'])

    def test_link_retry_does_not_reuse_partial_native_output(self):
        extracted = self.build / 'disc1'
        self.write_extraction(extracted)
        rel_bytes = b'test REL'
        rel_layout = {'path': 'game.rel', 'sha256': hashlib.sha256(rel_bytes).hexdigest()}
        (extracted / rel_layout['path']).write_bytes(rel_bytes)
        attempts = 0

        def compile_module(command, *_args, **_kwargs):
            nonlocal attempts
            if command[1] == '--gamecube':
                self.assertEqual(command[2], extracted / 'sys/main.dol')
                (command[-1] / 'generated').mkdir(parents=True, exist_ok=True)
            elif command[1] == '--build':
                attempts += 1
                directory = command[2]
                suffix = '.dll' if sys.platform == 'win32' else ('.dylib' if sys.platform == 'darwin' else '.so')
                module = directory / ('gGGSEA4_recomp' + suffix)
                self.assertFalse(module.is_file())
                self.assertFalse((directory / 'link.complete').exists())
                directory.mkdir(parents=True, exist_ok=True)
                module.write_bytes(b'partial output' if attempts == 1 else b'linked output')
                if attempts == 1:
                    raise twin_snakes.SetupError('Interrupted link', 22)

        args = (None, self.disc, self.build, self.root, {}, 'cmake', 'cc', None)
        with patch.object(twin_snakes, 'run', side_effect=compile_module):
            with self.assertRaises(twin_snakes.SetupError):
                twin_snakes.build_disc(*args, rel_layout=rel_layout)
            _, module = twin_snakes.build_disc(*args, rel_layout=rel_layout)
            self.assertEqual(module.read_bytes(), b'linked output')
            self.assertEqual(twin_snakes.build_disc(*args, rel_layout=rel_layout)[1], module)
        self.assertEqual(attempts, 2)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows compiler path limits')
    def test_deep_windows_install_builds_in_scratch_and_keeps_the_cache_layout(self):
        build = self.root / ('nested' * 18) / 'build'
        self.write_extraction(build / 'disc1')
        module_build = build / 'modules' / self.disc.dol_sha256[:16]
        launcher_temp = build / '.recomplauncher-tmp'
        launcher_temp.mkdir()
        local_data = self.root / 'local'
        user_temp = local_data / 'Temp'
        user_temp.mkdir(parents=True)
        launch_env = dict.fromkeys(('TMPDIR', 'TEMP', 'TMP'), str(launcher_temp))
        scratch_builds = []

        def compile_module(command, *_args, env, **_kwargs):
            self.assertTrue(all(Path(env[key]).parent == user_temp for key in launch_env))
            if command[1] == '--gamecube':
                self.assertEqual(command[2], build / 'disc1/sys/main.dol')
                self.assertEqual(command[-1].parent, Path(env['TEMP']))
                (command[-1] / 'generated').mkdir(parents=True)
            elif command[1] == '--build':
                scratch = command[2]
                self.assertEqual(scratch.parent, Path(env['TEMP']))
                scratch_builds.append(scratch)
                scratch.mkdir()
                (scratch / 'gGGSEA4_recomp.dll').write_bytes(b'native module')
                if len(scratch_builds) == 1:
                    raise twin_snakes.SetupError('Interrupted link', 22)

        args = (None, self.disc, build, self.root, launch_env, 'cmake', 'cc', None)
        with (patch.object(twin_snakes, 'run', side_effect=compile_module),
              patch.object(tempfile, 'gettempdir', return_value=str(launcher_temp)),
              patch.dict(os.environ, {'LOCALAPPDATA': str(local_data)})):
            with self.assertRaises(twin_snakes.SetupError):
                twin_snakes.build_disc(*args)
            self.assertFalse(module_build.exists())
            self.assertFalse(scratch_builds[0].exists())
            _, module = twin_snakes.build_disc(*args)
            self.assertEqual(module.parent, module_build)
            self.assertTrue(twin_snakes.native_module_ready(module))
            self.assertFalse(scratch_builds[1].exists())
            self.assertEqual(twin_snakes.build_disc(*args)[1], module)
            self.assertEqual(len(scratch_builds), 2)
        self.assertEqual(list(user_temp.iterdir()), [])
        self.assertEqual(launch_env, dict.fromkeys(('TMPDIR', 'TEMP', 'TMP'), str(launcher_temp)))

    def test_rebuild_replaces_empty_module_with_stale_completion_record(self):
        self.write_extraction(self.build / 'disc1')
        directory = self.build / 'modules' / self.disc.dol_sha256[:16]
        directory.mkdir(parents=True)
        suffix = '.dll' if sys.platform == 'win32' else ('.dylib' if sys.platform == 'darwin' else '.so')
        module = directory / ('gGGSEA4_recomp' + suffix)
        marker = directory / 'link.complete'
        module.touch()
        marker.touch()

        def compile_module(command, *_args, **_kwargs):
            if command[1] == '--gamecube':
                (command[-1] / 'generated').mkdir(parents=True)
            elif command[1] == '--build':
                self.assertFalse(marker.exists())
                module.write_bytes(b'linked output')

        with patch.object(twin_snakes, 'run', side_effect=compile_module):
            _, result = twin_snakes.build_disc(None, self.disc, self.build, self.root, {}, 'cmake', 'cc', None)
        self.assertEqual(result.read_bytes(), b'linked output')
        self.assertTrue(marker.is_file())

    def test_repair_rebuilds_a_corrupted_nonempty_module(self):
        self.write_extraction(self.build / 'disc1')

        def compile_module(command, *_args, **_kwargs):
            if command[1] == '--gamecube':
                (command[-1] / 'generated').mkdir(parents=True, exist_ok=True)
            elif command[1] == '--build':
                suffix = '.dll' if sys.platform == 'win32' else ('.dylib' if sys.platform == 'darwin' else '.so')
                command[2].mkdir(parents=True, exist_ok=True)
                (command[2] / ('gGGSEA4_recomp' + suffix)).write_bytes(b'linked output')

        args = (None, self.disc, self.build, self.root, {}, 'cmake', 'cc', None)
        with patch.object(twin_snakes, 'run', side_effect=compile_module):
            _, module = twin_snakes.build_disc(*args)
            module.write_bytes(b'broken bytes!')
            self.assertEqual(len(module.read_bytes()), len(b'linked output'))
            twin_snakes.build_disc(*args)
        self.assertEqual(module.read_bytes(), b'linked output')

    def test_recomplauncher_setup_writes_utf8_on_both_pipes(self):
        filename = 'Disc \u00e9 \u6e2c\u8a66.rvz'

        def prepare(*_args):
            twin_snakes.progress(0.04, f'Checking {filename}')
            raise twin_snakes.SetupError(f'Cannot read {filename}', 22)

        with (
            io.TextIOWrapper(io.BytesIO(), encoding='cp1252') as stdout,
            io.TextIOWrapper(io.BytesIO(), encoding='cp1252') as stderr,
            patch('sys.stdout', stdout),
            patch('sys.stderr', stderr),
            patch.dict('os.environ', {'RECOMPLAUNCHER': '1'}),
            patch('sys.argv', ['TwinSnakes.exe', '--prepare', '--data', str(self.root)]),
            patch.object(twin_snakes, 'prepare', side_effect=prepare),
        ):
            self.assertEqual(twin_snakes.main(), 22)
            stdout.flush()
            stderr.flush()
            self.assertIn(f'progress 0.040 Checking {filename}', stdout.buffer.getvalue().decode('utf-8'))
            self.assertIn(f'Error: Cannot read {filename}', stderr.buffer.getvalue().decode('utf-8'))

    def test_play_reports_the_runner_diagnostic(self):
        output = b"invalid config.ini: unsupported graphics backend 'Direct3D 9'\n"
        command = [sys.executable, '-c', f'import sys; sys.stderr.buffer.write({output!r}); sys.exit(1)']
        path = self.root / 'session-test.log'
        with path.open('w', encoding='utf-8') as log:
            with self.assertRaisesRegex(twin_snakes.SetupError, "unsupported graphics backend 'Direct3D 9'") as failed:
                twin_snakes.run(command, log, code=25, runtime_diagnostics=True)
        self.assertEqual(failed.exception.code, 25)
        self.assertIn(path.name, str(failed.exception))

    def test_play_ignores_diagnostics_from_previous_commands(self):
        command = [sys.executable, '-c', 'import sys; sys.exit(7)']
        path = self.root / 'session-test.log'
        with path.open('w', encoding='utf-8') as log:
            log.write('runtime failed: previous command\n')
            with self.assertRaisesRegex(twin_snakes.SetupError, 'stopped with code 7') as failed:
                twin_snakes.run(command, log, code=25, runtime_diagnostics=True)
        self.assertNotIn('previous command', str(failed.exception))
        self.assertIn(path.name, str(failed.exception))

    def test_runner_classifies_graphics_startup_by_exit_status(self):
        path = self.root / 'session-test.log'
        for exit_code, error_type in ((3, twin_snakes.GraphicsStartupError), (1, twin_snakes.SetupError)):
            with self.subTest(exit_code=exit_code):
                command = [sys.executable, '-c',
                           f'import sys; print("runtime failed: graphics startup"); sys.exit({exit_code})']
                with path.open('w', encoding='utf-8') as log:
                    with self.assertRaisesRegex(error_type, 'graphics startup') as failed:
                        twin_snakes.run(command, log, code=25, runtime_diagnostics=True)
                self.assertIs(type(failed.exception), error_type)
                self.assertEqual(failed.exception.code, 25)

    @unittest.skipUnless(os.name == 'nt', 'Windows loader errors')
    def test_runner_distinguishes_loader_failures_from_native_crashes(self):
        invalid_runner = self.root / 'invalid.exe'
        invalid_runner.write_bytes(b'invalid executable')
        path = self.root / 'session-test.log'
        with path.open('w', encoding='utf-8') as log:
            with self.assertRaises(twin_snakes.RuntimeLoaderError):
                twin_snakes.run([invalid_runner], log, code=25, runtime_diagnostics=True)
        for status, expected in ((0xC0000135, twin_snakes.RuntimeLoaderError),
                                 (0xC0000005, twin_snakes.SetupError)):
            with self.subTest(status=status), path.open('w', encoding='utf-8') as log:
                command = [sys.executable, '-c',
                           f'import ctypes; ctypes.windll.kernel32.ExitProcess({status})']
                with self.assertRaises(expected) as failed:
                    twin_snakes.run(command, log, code=25, runtime_diagnostics=True)
                self.assertIs(type(failed.exception), expected)

    def test_automatic_graphics_retries_only_backend_startup_failures(self):
        command = ['moderngekko-run', '--game', 'example']
        graphics_failure = twin_snakes.GraphicsStartupError('graphics startup', 25)
        non_graphics_failure = twin_snakes.SetupError('game startup', 25)
        for automatic, outcomes, backends, failure in (
            (True, [None], ['Vulkan'], None),
            (True, [graphics_failure, None], ['Vulkan', 'D3D'], None),
            (True, [graphics_failure, graphics_failure, None], ['Vulkan', 'D3D', 'OGL'], None),
            (True, [graphics_failure] * 3, ['Vulkan', 'D3D', 'OGL'], 'Automatic graphics could not start'),
            (True, [non_graphics_failure], ['Vulkan'], 'game startup'),
            (False, [graphics_failure], [], 'graphics startup'),
        ):
            with self.subTest(automatic=automatic, backends=backends, failure=failure):
                with patch.object(twin_snakes, 'run', side_effect=outcomes) as run:
                    if failure:
                        with self.assertRaisesRegex(twin_snakes.SetupError, failure):
                            twin_snakes.run_player(command, None, automatic_graphics=automatic)
                    else:
                        twin_snakes.run_player(command, None, automatic_graphics=automatic)
                expected = [command + ['--graphics', backend] for backend in backends] if automatic else [command]
                self.assertEqual([call.args[0] for call in run.call_args_list], expected)

    @unittest.skipUnless(os.name == 'nt', 'Windows runtime paths')
    def test_play_shortens_deep_runtime_path_for_all_graphics_attempts(self):
        runtime = self.root / ('installed-' * 14) / ('runtime-' * 14)
        runtime.mkdir(parents=True)
        executable = runtime / 'moderngekko-run.exe'
        executable.write_bytes(b'installed runner')
        resource = runtime / 'resource.bin'
        resource.write_bytes(b'adjacent runtime data')
        self.assertTrue(twin_snakes.windows_long_executable(executable))

        command = [executable, '--game', self.root / 'fixture', '--user-dir', self.root / 'user']
        attempts = []

        def launch(arguments, _log, **options):
            path = arguments[0]
            self.assertNotEqual(path, executable)
            self.assertFalse(twin_snakes.windows_long_executable(path))
            self.assertTrue(path.samefile(executable))
            self.assertTrue((path.parent / resource.name).samefile(resource))
            self.assertEqual(arguments[1:-2], command[1:])
            attempts.append((path, arguments[-1]))
            if len(attempts) == 1:
                raise twin_snakes.GraphicsStartupError('graphics startup', 25)

        with patch.object(twin_snakes, 'run', side_effect=launch):
            twin_snakes.run_player(command, io.StringIO(), automatic_graphics=True)
        self.assertEqual([backend for _, backend in attempts], ['Vulkan', 'D3D'])
        alias = attempts[0][0]
        self.assertEqual(attempts[1][0], alias)
        self.assertFalse(alias.parent.exists())
        self.assertEqual(executable.read_bytes(), b'installed runner')
        self.assertEqual(resource.read_bytes(), b'adjacent runtime data')

    @unittest.skipUnless(os.name == 'nt', 'Windows runtime paths')
    def test_play_uses_installed_runner_when_runtime_junction_fails(self):
        executable = self.root / ('installed-' * 14) / ('runtime-' * 14) / 'moderngekko-run.exe'
        self.assertTrue(twin_snakes.windows_long_executable(executable))
        command = [executable, '--game', self.root / 'fixture']
        log = io.StringIO()
        with (patch('_winapi.CreateJunction', side_effect=OSError('junction unavailable')),
              patch.object(twin_snakes, 'run') as run):
            twin_snakes.run_player(command, log, automatic_graphics=False)
        run.assert_called_once_with(command, log)
        self.assertIn('junction unavailable', log.getvalue())

    def test_play_uses_opted_in_ranges_only_for_the_verified_boot_module(self):
        self.write_extraction(self.root / 'disc1')
        (self.root / 'disc1.dll').write_bytes(b'linked output')
        (self.root / 'link.complete').touch()
        entry = {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
                 'metadata': {'game_id': 'GGSEA4', 'revision': 0, 'dol_sha256': self.disc.dol_sha256}}
        key = 'STATICRECOMP_PROFILE_FALLBACK_RANGES'
        for identity, verified_hash, interpreter, vector, cache, expected in (
            ({}, self.disc.dol_sha256, False, False, False, None),
            ({}, self.disc.dol_sha256, False, True, False, '80000010-80000018'),
            ({}, self.disc.dol_sha256, False, False, True, '80000000-80000008'),
            ({}, self.disc.dol_sha256, False, True, True, '80000010-80000018,80000000-80000008'),
            ({'rel': {}}, self.disc.dol_sha256, False, True, True, None),
            ({}, 'different', False, True, True, None),
            ({}, self.disc.dol_sha256, True, True, True, None),
        ):
            with self.subTest(identity=identity, checksum=verified_hash, interpreter=interpreter,
                              vector=vector, cache=cache):
                twin_snakes.atomic_json(self.root / 'prepared.json',
                                        {'identity': identity, 'discs': [entry]})
                profile = {'dol_sha256': verified_hash, 'rel': None,
                           'jit_vector_math_ranges': ['80000010-80000018'],
                           'jit_cache_loop_ranges': ['80000000-80000008']}
                args = SimpleNamespace(boot_disc=1, allow_interpreter=interpreter,
                                       experimental_cache_loops=cache, experimental_vector_routing=vector,
                                       headless=True, automation_dir=None)
                with (patch.dict('os.environ', {key: 'stale'}),
                      patch.object(twin_snakes, 'supported_profile', return_value=profile),
                      patch.object(twin_snakes, 'run') as run):
                    twin_snakes.play(args, self.root, self.root, None)
                self.assertEqual(run.call_args.kwargs['env'].get(key), expected)

    def test_visible_play_rejects_a_second_install_and_releases_the_lock(self):
        first = self.root / 'first'
        second = self.root / 'second'
        entry = {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
                 'metadata': {'dol_sha256': self.disc.dol_sha256}}
        for data in (first, second):
            self.write_extraction(data / 'disc1')
            (data / entry['module']).write_bytes(b'linked output')
            (data / 'link.complete').touch()
            twin_snakes.atomic_json(data / 'prepared.json', {'discs': [entry]})
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=False,
                               automation_dir=None)

        def try_second_launch(*_args, **_kwargs):
            with self.assertRaisesRegex(twin_snakes.SetupError, 'already running') as busy:
                twin_snakes.play(args, self.root, second, None)
            self.assertEqual(busy.exception.code, 24)

        with patch.object(twin_snakes, 'user_data_directory', return_value=self.root / 'profile'):
            with patch.object(twin_snakes, 'run', side_effect=try_second_launch) as run:
                twin_snakes.play(args, self.root, first, None)
                run.assert_called_once()
            with patch.object(twin_snakes, 'run') as run:
                twin_snakes.play(args, self.root, second, None)
                run.assert_called_once()

    def test_play_forces_vulkan_for_an_explicit_temporal_preview(self):
        data = self.root
        self.write_extraction(data / 'disc1')
        (data / 'disc1.dll').write_bytes(b'linked output')
        (data / 'link.complete').touch()
        twin_snakes.atomic_json(data / 'prepared.json', {'discs': [
            {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
             'metadata': {'dol_sha256': self.disc.dol_sha256}},
        ]})
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True,
                               automation_dir=None, temporal_preview=None)
        config = data / 'user/config.ini'
        config.parent.mkdir()
        config.write_text('backend=OpenGL\n', encoding='ascii')
        with patch.object(twin_snakes, 'run') as run:
            twin_snakes.play(args, data, data, io.StringIO())
            self.assertEqual(run.call_args.args[0][0].name, 'moderngekko-run')
            self.assertNotIn('--graphics', run.call_args.args[0])
            self.assertFalse((data / 'logs/temporal-preview').exists())

            args.temporal_preview = 'fsr'
            with self.assertRaisesRegex(twin_snakes.SetupError, 'missing its FidelityFX Vulkan provider'):
                twin_snakes.play(args, data, data, io.StringIO())
            run.assert_called_once()

            (data / 'amd_fidelityfx_vk.dll').touch()
            for mode in ('fsr', 'dlss', 'dlaa'):
                with self.subTest(mode=mode):
                    args.temporal_preview = mode
                    twin_snakes.play(args, data, data, io.StringIO())
                    command = run.call_args.args[0]
                    environment = run.call_args.kwargs['env']
                    self.assertEqual(command[0].name, 'moderngekko-fsr-probe')
                    self.assertEqual(command[command.index('--graphics') + 1], 'Vulkan')
                    self.assertEqual(environment['TWIN_SNAKES_TEMPORAL_MODE'], mode)
                    self.assertEqual(environment['TWIN_SNAKES_FSR_PROBE_LIVE'], '1')
                    self.assertTrue(Path(environment['TWIN_SNAKES_FSR_PROBE_DIR']).is_dir())

    def test_mods_menu_only_opens_before_interactive_play_when_enabled(self):
        data = self.root
        self.write_extraction(data / 'disc1')
        (data / 'disc1.dll').write_bytes(b'module')
        (data / 'link.complete').touch()
        twin_snakes.atomic_json(data / 'prepared.json', {'discs': [
            {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
             'metadata': {'dol_sha256': self.disc.dol_sha256}},
        ]})
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True, automation_dir=None)
        manifest = json.loads((twin_snakes.ROOT / 'recomplauncher.json').read_text(encoding='utf-8'))
        option, = [s for s in manifest['settings'] if s['id'] == 'mods_menu']
        self.assertEqual(option['in'], 'main')
        self.assertEqual(option['defaults'], {'mods_menu': 'false'})
        config = data / 'user/config.ini'
        config.parent.mkdir(exist_ok=True)
        with (patch.object(sys, 'platform', 'win32'), patch('mods_menu.show', return_value=False) as show,
              patch.object(twin_snakes, 'user_data_directory', return_value=data / 'profile'),
              patch.object(twin_snakes, 'run') as run):
            for value, headless, automation, visible in (
                ('false', False, None, False), ('true', True, None, False),
                ('true', False, data / 'automation', False), ('true', False, None, True),
            ):
                args.headless, args.automation_dir = headless, automation
                config.write_text(f'mods_menu={value}\nbackend=Vulkan\n', encoding='utf-8')
                show.reset_mock()
                run.reset_mock()
                twin_snakes.play(args, data, data, io.StringIO())
                self.assertEqual(show.called, visible)
                self.assertEqual(run.called, not visible)
            show.assert_called_once_with(config.parent, twin_snakes.pick_mod_zip, twin_snakes.install_mod,
                                         twin_snakes.atomic_json, 'auto')
            config.write_text('mods_menu=true\nprompt_style=PlayStation\n', encoding='utf-8')
            show.return_value = True
            twin_snakes.play(args, data, data, io.StringIO())
            self.assertEqual(show.call_args.args[-1], 'playstation')
            run.assert_called_once()

    def test_play_applies_the_vulkan_readback_wait_choice(self):
        data = self.root
        self.write_extraction(data / 'disc1')
        (data / 'disc1.dll').write_bytes(b'module')
        (data / 'link.complete').touch()
        twin_snakes.atomic_json(data / 'prepared.json', {'discs': [
            {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
             'metadata': {'dol_sha256': self.disc.dol_sha256}},
        ]})
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True, automation_dir=None)
        manifest = json.loads((twin_snakes.ROOT / 'recomplauncher.json').read_text(encoding='utf-8'))
        option = next(setting for setting in manifest['settings'] if setting['id'] == 'vulkan_readback_wait')
        self.assertEqual(option['in'], 'main')
        self.assertEqual(option['defaults'], {'vulkan_resource_submit_wait': 'false'})
        variable = 'TWIN_SNAKES_VULKAN_RESOURCE_SUBMIT_WAIT'

        with (patch.dict(os.environ), patch.object(twin_snakes, 'run') as run):
            os.environ.pop(variable, None)
            twin_snakes.play(args, data, data, io.StringIO())
            self.assertNotIn(variable, run.call_args.kwargs['env'])

            os.environ[variable] = '1'
            twin_snakes.play(args, data, data, io.StringIO())
            self.assertEqual(run.call_args.kwargs['env'][variable], '1')

            config = data / 'user/config.ini'
            for choice, expected in zip(option['choices'], ('0', '1'), strict=True):
                with self.subTest(choice=choice['label']):
                    settings = ''.join(f'{key}={value}\n' for key, value in choice['set'].items())
                    config.write_text(settings, encoding='utf-8')
                    os.environ[variable] = '0' if expected == '1' else '1'
                    twin_snakes.play(args, data, data, io.StringIO())
                    self.assertEqual(run.call_args.kwargs['env'][variable], expected)

    def test_vsync_uses_only_the_backend_hardware_switch(self):
        manifest = json.loads((twin_snakes.ROOT / 'recomplauncher.json').read_text(encoding='utf-8'))
        setting, = [item for item in manifest['settings'] if item['id'] == 'vsync']
        self.assertEqual((setting['group'], setting['in']), ('Video', 'graphics'))
        self.assertEqual(setting['defaults'], {'Hardware/VSync': 'False'})
        path = self.root / 'GFX.ini'
        read = twin_snakes.performance_report.requested_graphics_settings
        for choice, expected in zip(setting['choices'], (False, True), strict=True):
            self.assertEqual(choice['label'], 'On' if expected else 'Off')
            self.assertEqual(choice['set'], {'Hardware/VSync': str(expected)})
            path.write_text('[Hardware]\nVSync = ' + choice['set']['Hardware/VSync'], encoding='utf-8')
            self.assertEqual(read(path), {'vsync': expected})
        path.write_text('[Hardware]\nVSync = unknown\n[Settings]\nVSync = True', encoding='utf-8')
        self.assertEqual(read(path), {})

    def test_ultrawide_resolution_choices_match_panel_proportions(self):
        manifest = json.loads((twin_snakes.ROOT / 'recomplauncher.json').read_text(encoding='utf-8'))
        fit, = [setting for setting in manifest['settings'] if setting['id'] == 'screen_fit']
        for width, height in ((2560, 1080), (3440, 1440)):
            choice, = [c for c in fit['choices'] if f'{width}x{height}' in c['label']]
            values = choice['set']
            self.assertEqual(values['Settings/AspectRatio'], '5')
            self.assertEqual(values['Settings/wideScreenHack'], 'True')
            self.assertEqual(int(values['Settings/CustomAspectRatioWidth']) * height,
                             int(values['Settings/CustomAspectRatioHeight']) * width)

    def test_graphics_report_recognizes_launcher_choices_and_never_exports_custom_strings(self):
        read = twin_snakes.performance_report.requested_graphics_settings
        path = self.root / 'GFX.ini'
        self.assertEqual(read(path), {})
        manifest = json.loads((twin_snakes.ROOT / 'recomplauncher.json').read_text(encoding='utf-8'))
        choices = {item['id']: item['choices'] for item in manifest['settings'] if item.get('in') == 'graphics'}
        ratios = ('preserve', 'stretch', '16:9', '21:9', '32:9', '64:27', '43:18')
        for choice, expected in zip(choices['screen_fit'], ratios, strict=True):
            lines = [key.split('/')[1] + '=' + value for key, value in choice['set'].items()]
            path.write_text('[Settings]\n' + '\n'.join(lines) + '\n[Enhancements]\nPostProcessingShader=\n',
                            encoding='utf-8-sig')
            self.assertEqual(read(path), {'screen_fit': expected, 'anti_aliasing': 'off'})
        path.write_text('[Settings]\nAspectRatio=5\nwideScreenHack=True\nCustomAspectRatioWidth=private\n'
                        'CustomAspectRatioHeight=9\nEnableMods=True\nTwinSnakesCRTGammaCorrection=FALSE\n'
                        '[Enhancements]\nPostProcessingShader=private/shader\n', encoding='utf-8')
        self.assertEqual(read(path), {'graphics_mods': True, 'crt_gamma_correction': False})
        for invalid in (b'no section', b'\xff'):
            path.write_bytes(invalid)
            self.assertEqual(read(path), {})

    def test_performance_report_is_opt_in_and_excludes_raw_status(self):
        data = self.root
        self.write_extraction(data / 'disc1')
        (data / 'disc1.dll').write_bytes(b'module')
        (data / 'link.complete').touch()
        twin_snakes.atomic_json(data / 'prepared.json', {'discs': [
            {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
             'metadata': {'dol_sha256': self.disc.dol_sha256}},
        ]})
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=False,
                               automation_dir=None)
        report_module = twin_snakes.performance_report
        output = data / 'logs/performance-report.json'

        def collect(path, samples, stop):
            status = ('state=running\nbooted=1\nframe_count=60\npresent_count=120\n'
                      'guest_ticks=486000000\nthrottle_clock_hz=486000000\nspeed=1\nfps=60\n'
                      'active_graphics_backend=Vulkan\nefb_width=1280\nefb_height=1056\n'
                      f'last_error={data / "private"}\n')
            path.write_text(status, encoding='utf-8')
            with patch.object(report_module.time, 'monotonic', return_value=1.0):
                samples.append(report_module.read_sample(path))
            path.write_text(status.replace('speed=1', 'speed=0.8'), encoding='utf-8')
            with patch.object(report_module.time, 'monotonic', return_value=2.0):
                samples.append(report_module.read_sample(path))

        with (patch.object(twin_snakes, 'user_data_directory', return_value=data / 'profile'),
              patch.object(twin_snakes, 'run') as run,
              patch.object(report_module, 'collect', side_effect=collect)):
            twin_snakes.play(args, data, data, io.StringIO())
            self.assertFalse(output.exists())
            self.assertNotIn('--status-dir', run.call_args.args[0])
            self.assertNotIn('--automation-dir', run.call_args.args[0])
            (data / 'user/config.ini').write_text(
                'performance_report=true\nbackend=Direct3D 11\nresolution=640x528\nfullscreen=true\n',
                encoding='utf-8')
            core_settings = data / 'user/Config/Dolphin.ini'
            core_settings.parent.mkdir()
            (core_settings.parent / 'GFX.ini').write_text(
                '[Settings]\nAspectRatio=5\nWideScreenHack=True\nCustomAspectRatioWidth=32\n'
                'CustomAspectRatioHeight=9\nTwinSnakesFullHeightCutscenes=True\nHiresTextures=false\n'
                f'EnableMods={data / "private"}\n[Enhancements]\nPostProcessingShader=FXAA\n', encoding='utf-8')
            core_settings.write_text('[Core]\nCPUThread = True\nSyncGPU = false\n'
                                     'TwinSnakesCacheBatching = TRUE\n'
                                     'TwinSnakesReducedVideoPolling = False\n'
                                     f'TwinSnakesReducedFifoWrites = {data / "private"}\n'
                                     'GPUDeterminismMode = fake-completion\n'
                                     f'DefaultISO = {data / "private"}\n'
                                     '[Other]\nTwinSnakesReducedFifoWrites = True\n',
                                     encoding='utf-8-sig')
            def runtime_output(command, log, **kwargs):
                log.write('[display] borderless monitor=-1600,602 1600x900 client=1600x900 dpi=144 result=0\n')
                log.write(f'[runtime] private path {data / "private"}\n' * 4000)
                swapchain = ('[display] Vulkan client=1600x900 surface=4294967295x4294967295 '
                             'min=1x1 max=8192x8192 swapchain=1366x768 dpi=144')
                log.write(f'{swapchain}\n{swapchain}\n{swapchain} {data / "private"}\n')

            run.side_effect = runtime_output
            with (data / 'session.log').open('w', encoding='utf-8') as log:
                log.write('[display] borderless monitor=0,0 640x480 client=640x480 dpi=96 result=5\n')
                twin_snakes.play(args, data, data, log)
            self.assertIn('--status-dir', run.call_args.args[0])
            self.assertNotIn('--automation-dir', run.call_args.args[0])
            self.assertFalse(Path(run.call_args.args[0][-1]).exists())
        payload = output.read_text(encoding='utf-8')
        parsed = json.loads(payload)
        self.assertEqual(parsed['requested_backend'], 'Direct3D 11')
        self.assertEqual(parsed['requested_resolution'], '640x528')
        self.assertEqual(parsed['requested_display_mode'], 'borderless')
        self.assertEqual(parsed['display_events'], [
            {'type': 'borderless', 'monitor_size': '1600x900', 'client_size': '1600x900',
             'dpi': 144, 'win32_result': 0},
            {'type': 'vulkan_swapchain', 'client_size': '1600x900', 'surface_size': 'application-selected',
             'min_surface_size': '1x1', 'max_surface_size': '8192x8192', 'swapchain_size': '1366x768', 'dpi': 144},
        ])
        self.assertEqual(parsed['requested_graphics_settings'], {
            'screen_fit': '32:9', 'anti_aliasing': 'FXAA', 'full_height_cutscenes': True, 'custom_textures': False,
        })
        self.assertEqual(parsed['requested_core_settings'], {
            'separate_cpu_and_video_threads': True,
            'synchronize_gpu': False,
            'cpu_cache_batching': True,
            'reduced_video_polling': False,
            'gpu_determinism_mode': 'fake-completion',
        })
        self.assertEqual(parsed['active_graphics_backend'], 'Vulkan')
        self.assertEqual(parsed['active_internal_resolution'], '1280x1056')
        self.assertEqual(parsed['samples_below_95_percent'], 1)
        self.assertEqual(parsed['longest_guest_pause_seconds'], 1)
        self.assertEqual(parsed['longest_render_pause_seconds'], 1)
        self.assertEqual(parsed['longest_present_pause_seconds'], 1)
        self.assertNotIn('private', payload)

    def test_performance_sampling_starts_a_new_window_after_pause(self):
        report = twin_snakes.performance_report
        active = report.Sample(1.0, 486_000_000, 30, 60, 486_000_000, 1.0, 30)
        resumed = active._replace(host_time=2.0, guest_ticks=730_000_000, frames=45, presents=90)
        samples = report.new_sample_buffer()
        stop = Mock()
        stop.wait.side_effect = [False, False, False, True]
        with patch.object(report, 'read_sample', side_effect=[active, report.PAUSED, resumed]):
            report.collect(None, samples, stop)
        self.assertEqual(list(samples), [resumed])

    def test_performance_sampling_starts_a_new_window_after_resolution_change(self):
        report = twin_snakes.performance_report
        active = report.Sample(1.0, 486_000_000, 30, 60, 486_000_000, 1.0, 30, 'OpenGL', '640x528')
        resized = active._replace(host_time=1.5, efb_resolution='1280x1056')
        samples = report.new_sample_buffer()
        stop = Mock()
        stop.wait.side_effect = [False, False, True]
        with patch.object(report, 'read_sample', side_effect=[active, resized]):
            report.collect(None, samples, stop)
        self.assertEqual(list(samples), [resized])
        self.assertEqual(report.summarize(samples)['active_internal_resolution'], '1280x1056')

    def test_performance_sampling_starts_a_new_window_after_state_load(self):
        report = twin_snakes.performance_report
        status = self.root / 'status.txt'
        base = ('state=running\nbooted=1\nframe_count=60\npresent_count=120\n'
                'throttle_clock_hz=486000000\nspeed=1\nfps=30\n')

        def status_sample(time, ticks, generation):
            status.write_text(base + f'guest_ticks={ticks}\n{generation}', encoding='utf-8')
            with patch.object(report.time, 'monotonic', return_value=time):
                return report.read_sample(status)

        for generation in ('state_load_generation=2\n', '', 'state_load_generation=invalid\n'):
            first = status_sample(1.0, 486_000_000, generation)
            for ticks in (486_000_000, 1_215_000_000):
                for updated in (generation, 'state_load_generation=4\n'):
                    with self.subTest(generation=generation, ticks=ticks, updated=updated):
                        next_sample = status_sample(1.5, ticks, updated)
                        samples = report.new_sample_buffer()
                        stop = Mock()
                        stop.wait.side_effect = [False, False, True]
                        with patch.object(report, 'read_sample', side_effect=[first, next_sample]):
                            report.collect(status, samples, stop)
                        expected = [first, next_sample] if updated == generation else [next_sample]
                        self.assertEqual(list(samples), expected)
                        self.assertNotIn('state_load_generation', report.summarize(samples))

    def test_performance_report_reads_only_gpu_models_and_driver_versions(self):
        report = twin_snakes.performance_report
        values = [
            {'Name': 'NVIDIA GeForce GTX 1060', 'DriverVersion': '31.0.15.5176',
             'PNPDeviceID': 'PCI\\private-device-id'},
            {'Name': 'Intel(R) HD Graphics 630', 'DriverVersion': None},
            {'Name': 'C:\\private\\device', 'DriverVersion': '1.0'},
        ]
        result = SimpleNamespace(stdout=json.dumps(values))
        with (patch.dict(report.os.environ, {'SystemRoot': 'C:\\Windows'}),
              patch.object(report.subprocess, 'CREATE_NO_WINDOW', 0, create=True),
              patch.object(report.subprocess, 'run', return_value=result) as run):
            self.assertEqual(report.windows_graphics_adapters(), [
                {'model': 'NVIDIA GeForce GTX 1060', 'driver_version': '31.0.15.5176'},
                {'model': 'Intel(R) HD Graphics 630'},
            ])
            self.assertEqual(run.call_args.kwargs['timeout'], 4)
            run.side_effect = report.subprocess.TimeoutExpired('powershell', 4)
            self.assertEqual(report.windows_graphics_adapters(), [])

    def test_performance_report_distinguishes_frozen_images_from_stopped_game_time(self):
        report = twin_snakes.performance_report
        old_image = report.Sample(1.0, 486_000_000, 30, 60, 486_000_000, 1.0, 30)
        samples = [old_image,
                   old_image._replace(host_time=1.5, guest_ticks=729_000_000, presents=90),
                   old_image._replace(host_time=2.0, guest_ticks=972_000_000, presents=120),
                   old_image._replace(host_time=2.5, guest_ticks=1_215_000_000, frames=45, presents=150)]
        summary = report.summarize(samples)
        self.assertEqual(summary['longest_render_pause_seconds'], 1)
        self.assertEqual(summary['longest_guest_pause_seconds'], 0)
        self.assertEqual(summary['longest_present_pause_seconds'], 0)

    def test_performance_report_uses_new_framebuffer_counts(self):
        report = twin_snakes.performance_report
        status = self.root / 'status.txt'
        base = 'state=running\nbooted=1\nthrottle_clock_hz=486000000\nspeed=1\nfps=60\n'

        def sample(seconds, new_xfb):
            frames = 60 * seconds
            status.write_text(base + f'guest_ticks={486_000_000 * seconds}\n'
                              f'frame_count={frames}\npresent_count={frames}\n'
                              + new_xfb, encoding='utf-8')
            with patch.object(report.time, 'monotonic', return_value=seconds):
                return report.read_sample(status)

        first = sample(1, 'new_xfb_count=0\n')
        paused = sample(2, 'new_xfb_count=0\n')
        last = sample(3, 'new_xfb_count=40\n')
        summary = report.summarize([first, paused, last])
        self.assertEqual(summary['render_counter'], 'new_xfb_count')
        self.assertEqual(summary['rendered_frames_per_second'], 20)
        self.assertEqual(summary['presents_per_second'], 60)
        self.assertEqual(summary['longest_render_pause_seconds'], 1)
        self.assertEqual(summary['longest_present_pause_seconds'], 0)
        self.assertNotIn('new_xfb_count', summary)

        for unavailable in ('', 'new_xfb_count=bad\n', 'new_xfb_count=181\n'):
            with self.subTest(unavailable=unavailable):
                summary = report.summarize([first, paused, sample(3, unavailable)])
                self.assertEqual(summary['render_counter'], 'frame_count')
                self.assertEqual(summary['rendered_frames_per_second'], 60)

    def test_performance_report_measures_runner_cpu_without_exporting_counters(self):
        report = twin_snakes.performance_report
        status = self.root / 'status.txt'
        base = ('state=running\nbooted=1\nframe_count=60\npresent_count=120\n'
                'throttle_clock_hz=486000000\nspeed=0.5\nfps=30\n')
        status.write_text(base + 'guest_ticks=486000000\nrunner_cpu_time_100ns=25000000\n',
                          encoding='utf-8')
        with patch.object(report.time, 'monotonic', return_value=1.0):
            first = report.read_sample(status)
        status.write_text(base + 'guest_ticks=850500000\nrunner_cpu_time_100ns=40000000\n',
                          encoding='utf-8')
        with patch.object(report.time, 'monotonic', return_value=2.5):
            last = report.read_sample(status)
        summary = report.summarize([first, last])
        self.assertEqual(summary['runner_average_cpu_cores'], 1.0)
        self.assertEqual(summary['runner_cpu_ms_per_guest_second'], 2000.0)
        self.assertNotIn('runner_cpu_time_100ns', summary)
        stalled = report.summarize([first, last._replace(guest_ticks=first.guest_ticks)])
        self.assertEqual(stalled['runner_average_cpu_cores'], 1.0)
        self.assertNotIn('runner_cpu_ms_per_guest_second', stalled)

        for optional in ('', 'runner_cpu_time_100ns=invalid\n', 'runner_cpu_time_100ns=24999999\n'):
            with self.subTest(optional=optional):
                status.write_text(base + 'guest_ticks=850500000\n' + optional, encoding='utf-8')
                with patch.object(report.time, 'monotonic', return_value=2.5):
                    summary = report.summarize([first, report.read_sample(status)])
                self.assertNotIn('runner_average_cpu_cores', summary)
                self.assertNotIn('runner_cpu_ms_per_guest_second', summary)

    def test_play_offers_setup_again_after_cache_damage(self):
        rel_bytes = b'test REL'
        rel_layout = {'path': 'game.rel', 'sha256': hashlib.sha256(rel_bytes).hexdigest()}
        metadata = {'dol_sha256': self.disc.dol_sha256, 'game_id': 'GGSEA4', 'revision': 0}
        entries = []
        for number in (1, 2):
            extracted = self.root / f'disc{number}'
            self.write_extraction(extracted)
            (extracted / rel_layout['path']).write_bytes(rel_bytes)
            entries.append({'root': f'disc{number}', 'dol': f'disc{number}/sys/main.dol',
                            'module': 'shared.dll', 'metadata': metadata})
        module = self.root / 'shared.dll'
        good_module = b'linked output'
        module.write_bytes(good_module)
        twin_snakes.atomic_json(self.root / 'link.complete', twin_snakes.digest(module))
        active = self.root / 'prepared.json'
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True, automation_dir=None)
        for damaged, original, modified in [(self.root / entries[1]['dol'], b'test DOL', b'bad! DOL'),
                                            (self.root / 'disc1/game.rel', rel_bytes, b'bad! REL'),
                                            (self.root / 'disc2/game.rel', rel_bytes, b'bad! REL'),
                                            (module, good_module, b'broken bytes!')]:
            with self.subTest(file=damaged.relative_to(self.root)):
                twin_snakes.atomic_json(active, {'discs': entries})
                original_record = active.read_bytes()
                damaged.write_bytes(modified)
                with (patch.object(twin_snakes, 'run') as run,
                      patch.object(twin_snakes, 'supported_profile', return_value={'rel': rel_layout})):
                    with self.assertRaisesRegex(twin_snakes.SetupError, 'Run setup again') as error:
                        twin_snakes.play(args, self.root, self.root, None)
                    self.assertEqual(error.exception.code, 27)
                    run.assert_not_called()
                self.assertFalse(active.exists())
                self.assertEqual((self.root / 'prepared.needs-repair.json').read_bytes(), original_record)
                damaged.write_bytes(original)

    def prepare_preview_profile(self):
        data = self.root
        self.write_extraction(data / 'disc1')
        (data / 'disc1.dll').write_bytes(b'linked output')
        (data / 'link.complete').touch()
        twin_snakes.atomic_json(data / 'prepared.json', {'discs': [
            {'root': 'disc1', 'dol': 'disc1/sys/main.dol', 'module': 'disc1.dll',
             'metadata': {'dol_sha256': self.disc.dol_sha256}},
        ]})
        return data

    def test_local_high_refresh_startup_and_fallback(self):
        data = self.prepare_preview_profile()
        profile = dict(game_id='GGSEA4', revision=0, dol_sha256=self.disc.dol_sha256, rel=None)
        record = twin_snakes.read_prepared_record(data / 'prepared.json')
        first = record['discs'][0]
        first['metadata'] = profile.copy()
        record['discs'].append(dict(first, metadata=profile.copy()))
        twin_snakes.atomic_json(data / 'prepared.json', record)
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True,
                               automation_dir=data / 'control', high_refresh_preview=True,
                               experimental_vector_routing=False, experimental_cache_loops=False)
        config = data / 'user/config.ini'
        config.parent.mkdir()
        saved = 'resolution=640x528\nbackend=Vulkan\n'
        config.write_text(saved, encoding='ascii')
        preview = Mock()
        preview.PreviewDisplayStartupError = type('PreviewDisplayStartupError', (OSError,), {})
        session = preview.PreviewSession.return_value.__enter__ = Mock(return_value=Mock(producer=data / 'producer.exe'))
        preview.PreviewSession.return_value.__exit__ = Mock(return_value=False)
        with patch.dict(sys.modules, preview_session=preview), patch.object(
                twin_snakes, 'supported_profile', return_value=profile), patch.object(twin_snakes, 'run') as run:
            def launch():
                run.reset_mock()
                twin_snakes.play(args, data, data, io.StringIO())
                run.assert_called_once()
                return run.call_args.args[0]

            command = launch()
            self.assertEqual(preview.PreviewSession.call_args.kwargs["fullscreen"], "auto")
            self.assertEqual(preview.PreviewSession.call_args.kwargs["monitor_config"],
                             data / "user" / "Config" / "Dolphin.ini")
            self.assertEqual(preview.PreviewSession.call_args.kwargs["graphics_config"],
                             data / "user" / "Config" / "GFX.ini")
            self.assertEqual(preview.PreviewSession.call_args.kwargs["scale"], 1)
            self.assertIs(command[0], session.return_value.producer)
            self.assertEqual(command.count('--headless'), 1)
            self.assertEqual(command.count('--automation-dir'), 1)
            self.assertEqual(command[-2:], ['--graphics', 'Vulkan'])
            self.assertIs(run.call_args.kwargs['supervise'], session.return_value.wait)
            self.assertTrue(preview.PreviewSession.call_args.kwargs["show_fps"])
            config.write_text(saved + 'show_fps_in_title=false\n', encoding='ascii')
            launch()
            self.assertFalse(preview.PreviewSession.call_args.kwargs["show_fps"])
            args.high_refresh_preview = False
            config.write_text(saved + 'high_refresh_preview=on\n', encoding='ascii')
            with patch.object(twin_snakes.sys, 'platform', 'win32'):
                self.assertEqual(launch()[0].name, 'moderngekko-run')
                (data / 'preview').mkdir()
                self.assertIs(launch()[0], session.return_value.producer)
                config.write_text(saved + 'high_refresh_preview=off\n', encoding='ascii')
                self.assertEqual(launch()[0].name, 'moderngekko-run')
            args.high_refresh_preview = True
            for backend, graphics in (('Auto', 'Vulkan'), ('D3D', 'D3D')):
                with self.subTest(backend=backend):
                    requested = saved.replace('backend=Vulkan', f'backend={backend}')
                    config.write_text(requested, encoding='ascii')
                    self.assertEqual(launch()[-2:], ['--graphics', graphics])
                    self.assertEqual(config.read_text(encoding='ascii'), requested)
            config.write_text(saved.replace('backend=Vulkan', 'backend=OGL'), encoding='ascii')
            preview.PreviewSession.reset_mock()
            self.assertEqual(launch()[0].name, 'moderngekko-run')
            preview.PreviewSession.assert_not_called()
            for value in ("1280x720", "1280x1056"):
                config.write_text(saved.replace("640x528", value), encoding="ascii")
                self.assertIs(launch()[0], session.return_value.producer)
                self.assertEqual(preview.PreviewSession.call_args.kwargs["scale"], 2)
            args.neutral_preview_input = True
            self.assertIs(launch()[0], session.return_value.producer)
            self.assertTrue(preview.PreviewSession.call_args.kwargs["neutral_input"])
            with patch.dict(sys.modules, preview_session=None):
                with self.assertRaisesRegex(twin_snakes.SetupError, "Neutral preview unavailable"):
                    launch()
                run.assert_not_called()
            config.write_text(saved.replace("640x528", "1920x1080"), encoding="ascii")
            with self.assertRaisesRegex(twin_snakes.SetupError, "Neutral input requires"):
                launch()
            run.assert_not_called()
            args.neutral_preview_input = False
            self.assertEqual(launch()[0].name, "moderngekko-run")
            self.assertNotIn("supervise", run.call_args.kwargs)
            saved += "fullscreen=true\n"
            config.write_text(saved, encoding="ascii")
            self.assertIs(launch()[0], session.return_value.producer)
            self.assertEqual(preview.PreviewSession.call_args.kwargs["fullscreen"], "true")
            run.side_effect = OSError('after startup')
            with self.assertRaisesRegex(OSError, 'after startup'):
                launch()
            run.assert_called_once()
            for failure_type in (twin_snakes.GraphicsStartupError, twin_snakes.RuntimeLoaderError,
                                 preview.PreviewDisplayStartupError):
                with self.subTest(failure=failure_type.__name__):
                    failure = failure_type('preview startup failed')
                    preview.PreviewSession.return_value.__exit__.reset_mock()
                    run.reset_mock()

                    def first_launch_fails(command, log, **options):
                        if command[0] == session.return_value.producer:
                            raise failure
                        preview.PreviewSession.return_value.__exit__.assert_called_once()
                        self.assertNotIn('supervise', options)

                    run.side_effect = first_launch_fails
                    log = io.StringIO()
                    twin_snakes.play(args, data, data, log)
                    self.assertEqual(run.call_count, 2)
                    self.assertEqual(run.call_args.args[0][0].name, 'moderngekko-run')
                    self.assertNotIn('--graphics', run.call_args.args[0])
                    self.assertIn('Using original rendering.', log.getvalue())
                    self.assertEqual(config.read_text(encoding='ascii'), saved)

                    args.neutral_preview_input = True
                    with self.assertRaises(failure_type):
                        launch()
                    run.assert_called_once()
                    args.neutral_preview_input = False
            run.side_effect = None
            with patch.dict(sys.modules, preview_session=None):
                self.assertEqual(launch()[0].name, 'moderngekko-run')
                self.assertNotIn('supervise', run.call_args.kwargs)
                self.assertEqual(config.read_text(encoding='ascii'), saved)
            session.side_effect = FileNotFoundError('missing compositor')
            self.assertEqual(launch()[0].name, 'moderngekko-run')
            self.assertNotIn('supervise', run.call_args.kwargs)
            session.reset_mock()
            record['discs'][1]['metadata']['revision'] = 1
            twin_snakes.atomic_json(data / 'prepared.json', record)
            self.assertEqual(launch()[0].name, 'moderngekko-run')
            session.assert_not_called()
            self.assertEqual(config.read_text(encoding='ascii'), saved)

    def test_play_preserves_files_and_native_play_when_preview_directory_is_blocked(self):
        data = self.prepare_preview_profile()
        for name in ('moderngekko-fsr-probe.exe', 'amd_fidelityfx_vk.dll',
                     'tsb-dlss-probe.dll', 'nvngx_dlss.dll'):
            (data / name).touch()
        blocked = data / 'logs/temporal-preview'
        blocked.parent.mkdir()
        blocked.write_bytes(b'keep this file')
        config = data / 'user/config.ini'
        config.parent.mkdir()
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True,
                               automation_dir=None, temporal_preview=None)
        with patch.object(twin_snakes.sys, 'platform', 'win32'), patch.object(twin_snakes, 'run') as run:
            for mode in ('fsr', 'dlss', 'dlaa'):
                for backend in ('Auto', 'Vulkan'):
                    with self.subTest(mode=mode, backend=backend):
                        saved = f'backend={backend}\ntemporal_mode={mode}\nanti_aliasing=fxaa\n'
                        config.write_text(saved, encoding='ascii')
                        run.reset_mock()
                        log = io.StringIO()
                        twin_snakes.play(args, data, data, log)
                        run.assert_called_once()
                        command = run.call_args.args[0]
                        self.assertEqual(command[0].name, 'moderngekko-run')
                        self.assertEqual('--graphics' in command, backend == 'Auto')
                        self.assertIn('Trying original rendering', log.getvalue())
                        self.assertEqual(config.read_text(encoding='ascii'), saved)
                        self.assertEqual(blocked.read_bytes(), b'keep this file')
            run.reset_mock()
            args.temporal_preview = 'fsr'
            with self.assertRaisesRegex(twin_snakes.SetupError, 'temporal preview directory'):
                twin_snakes.play(args, data, data, io.StringIO())
            run.assert_not_called()

    def test_temporal_report_only_records_requested_modes_and_safe_startup_categories(self):
        data = self.prepare_preview_profile()
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=False,
                               automation_dir=None, temporal_preview=None)
        config = data / 'user/config.ini'
        config.parent.mkdir()
        output = data / 'logs/performance-report.json'
        output.parent.mkdir()
        with (patch.object(twin_snakes, 'user_data_directory', return_value=data / 'profile'),
              patch.object(twin_snakes.sys, 'platform', 'win32'),
              patch.object(twin_snakes.performance_report, 'collect'),
              patch.object(twin_snakes.performance_report, 'host_info', return_value={}),
              patch.object(twin_snakes, 'run') as run):
            for mode, backend, failure, reason in (
                    ('private-value', 'Auto', None, None),
                    ('dlss', 'D3D', None, 'unsupported_backend'),
                    ('dlaa', 'Auto', None, 'missing_provider'),
                    ('fsr', 'Auto', twin_snakes.RuntimeLoaderError, 'runtime_loader'),
                    ('fsr', 'Auto', twin_snakes.GraphicsStartupError, 'graphics_startup'),
                    ('fsr', 'Vulkan', None, None),
                    ('fsr', 'Auto', None, 'preview_setup')):
                with self.subTest(mode=mode, reason=reason):
                    config.write_text(f'performance_report=true\nbackend={backend}\ntemporal_mode={mode}\n')
                    if mode == 'fsr':
                        (data / 'moderngekko-fsr-probe.exe').touch()
                        (data / 'amd_fidelityfx_vk.dll').touch()
                    if reason == 'preview_setup':
                        blocked = output.parent / 'temporal-preview'
                        if blocked.is_dir():
                            blocked.rmdir()
                        blocked.touch()
                    run.side_effect = [failure('private-value'), None] if failure else None
                    twin_snakes.play(args, data, data, io.StringIO())
                    payload = output.read_text(encoding='utf-8')
                    report = json.loads(payload)
                    self.assertEqual(report.get('temporal_startup_fallback'), reason)
                    self.assertEqual(report.get('requested_temporal_preview'), None if mode == 'private-value' else mode)
                    self.assertNotIn('private-value', payload)
                    self.assertNotIn(data.name, payload)

    def test_play_applies_saved_temporal_mode_or_falls_back(self):
        data = self.prepare_preview_profile()
        args = SimpleNamespace(boot_disc=1, allow_interpreter=False, headless=True,
                               automation_dir=None, temporal_preview=None)
        with (patch.object(twin_snakes, 'run') as run,
              patch.object(twin_snakes.sys, 'platform', 'win32'),
              patch.object(twin_snakes, 'DEFAULT_PLAYER_CONFIG', 'backend=Auto\n')):
            config = data / 'user/config.ini'
            config.parent.mkdir()
            config.write_text('backend=Vulkan\ntemporal_mode=dlss\n', encoding='ascii')
            log = io.StringIO()
            twin_snakes.play(args, data, data, log)
            self.assertEqual(run.call_args.args[0][0].name, 'moderngekko-run')
            self.assertIn('unavailable in this installation', log.getvalue())

            for name in ('moderngekko-fsr-probe.exe', 'amd_fidelityfx_vk.dll',
                         'tsb-dlss-probe.dll', 'nvngx_dlss.dll'):
                (data / name).touch()
            for mode in ('fsr', 'dlss', 'dlaa'):
                config.write_text(f'backend=Vulkan\ntemporal_mode={mode}\n', encoding='ascii')
                twin_snakes.play(args, data, data, io.StringIO())
                self.assertEqual(run.call_args.args[0][0].name, 'moderngekko-fsr-probe')
                self.assertEqual(run.call_args.kwargs['env']['TWIN_SNAKES_TEMPORAL_MODE'], mode)

            config.write_text('backend=D3D\ntemporal_mode=fsr\n', encoding='ascii')
            twin_snakes.play(args, data, data, log)
            self.assertEqual(run.call_args.args[0][0].name, 'moderngekko-run')
            self.assertNotIn('--graphics', run.call_args.args[0])
            self.assertIn('requires Vulkan', log.getvalue())

            for mode in ('fsr', 'dlss', 'dlaa'):
                config.write_text(f'backend=Auto\ntemporal_mode={mode}\n', encoding='ascii')
                run.reset_mock()
                twin_snakes.play(args, data, data, io.StringIO())
                run.assert_called_once()
                command = run.call_args.args[0]
                self.assertEqual(command[0].name, 'moderngekko-fsr-probe')
                self.assertEqual(command[-2:], ['--graphics', 'Vulkan'])
                self.assertEqual(run.call_args.kwargs['env']['TWIN_SNAKES_TEMPORAL_MODE'], mode)

            graphics_failure = twin_snakes.GraphicsStartupError('graphics startup', 25)
            loader_failure = twin_snakes.RuntimeLoaderError('invalid executable', 25)
            native_failure = twin_snakes.SetupError('native execution failed', 25)
            for backend, preview_failure, native_attempts, explicit in (
                ('Auto', graphics_failure, ['Vulkan', 'D3D'], False),
                (None, graphics_failure, ['Vulkan', 'D3D'], False),
                ('Auto', loader_failure, ['Vulkan'], False),
                ('Vulkan', graphics_failure, [None], False),
                ('Auto', native_failure, [], False),
                ('Auto', graphics_failure, [], True),
            ):
                with self.subTest(backend=backend, failure=preview_failure, explicit=explicit):
                    settings = 'temporal_mode=fsr\nprompt_style=playstation\n'
                    if backend is not None:
                        settings = f'backend={backend}\n' + settings
                    config.write_text(settings, encoding='ascii')
                    args.temporal_preview = 'fsr' if explicit else None
                    run.reset_mock()
                    run.side_effect = [preview_failure] + [graphics_failure] * (len(native_attempts) - 1) + [None]
                    log = io.StringIO()
                    if native_attempts:
                        twin_snakes.play(args, data, data, log)
                        self.assertIn('Trying original rendering', log.getvalue())
                    else:
                        with self.assertRaisesRegex(twin_snakes.SetupError, str(preview_failure)):
                            twin_snakes.play(args, data, data, log)
                        self.assertNotIn('Trying original rendering', log.getvalue())
                    preview_call, *native_calls = run.call_args_list
                    self.assertEqual(preview_call.args[0][0].name, 'moderngekko-fsr-probe')
                    self.assertEqual(len(native_calls), len(native_attempts))
                    self.assertEqual(config.read_text(encoding='ascii'), settings)
                    for attempt, call in zip(native_attempts, native_calls, strict=True):
                        command = call.args[0]
                        expected = [self.root / 'moderngekko-run', *preview_call.args[0][1:-2]]
                        self.assertEqual(command, expected + (['--graphics', attempt] if attempt else []))
                        self.assertEqual(call.kwargs['env']['TWIN_SNAKES_PROMPT_STYLE'], 'playstation')
                        self.assertEqual(call.kwargs['env'].get('TWIN_SNAKES_TEMPORAL_MODE'),
                                         os.environ.get('TWIN_SNAKES_TEMPORAL_MODE'))

    def test_damaged_prepared_record_reopens_setup(self):
        prepared = self.root / 'prepared.json'
        repair = self.root / 'prepared.needs-repair.json'
        args = SimpleNamespace(boot_disc=1)
        for contents in (b'{"discs": [', b'\xff', b'null', b'{"discs":[]}', b'{"discs":[{}]}'):
            with self.subTest(contents=contents):
                prepared.write_bytes(contents)
                self.assertIsNone(twin_snakes.read_prepared_record(prepared))
                with patch.object(twin_snakes, 'run') as run:
                    with self.assertRaisesRegex(twin_snakes.SetupError, 'Run setup again') as error:
                        twin_snakes.play(args, self.root, self.root, None)
                    self.assertEqual(error.exception.code, 27)
                    run.assert_not_called()
                self.assertFalse(prepared.exists())
                self.assertEqual(repair.read_bytes(), contents)


if __name__ == '__main__':
    unittest.main()
