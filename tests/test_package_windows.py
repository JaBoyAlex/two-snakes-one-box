import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from bootstrap import prepare_windows_tools
import build_runtime
import package_windows
from package_windows import check_package_tree, copy_game_runtime, copy_setup_tools, generate_d3d_shader_seed


class PackageWindowsTests(unittest.TestCase):
    def test_preview_never_enters_standard_package_or_runtime(self):
        for path, runtime in [('runtime/preview/moderngekko-run.exe', False),
                              ('Preview/moderngekko-run.exe', True),
                              ('runtime/tsob-compositor.exe', False),
                              ('worker.exe', True), ('scripts/preview_session.py', False)]:
            with self.subTest(path=path), TemporaryDirectory() as tmp:
                file = Path(tmp) / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
                with self.assertRaisesRegex(SystemExit, 'High-refresh component'):
                    check_package_tree(Path(tmp), runtime=runtime)
        for options in ([], ['--seed-d3d-shaders'], ['--stage-only'],
                        ['--stage-only', '--seed-d3d-shaders', '--local-temporal-runtime', 'temp']):
            args = ['package_windows.py', '--tools', 'tools', '--local-high-refresh-runtime', 'local']
            with patch.object(sys, 'argv', args + options), patch('sys.stderr'), self.assertRaises(SystemExit) as error:
                package_windows.main()
            self.assertEqual(error.exception.code, 2)

    def test_local_refresh_stage_only_copies_validated_inputs(self):
        with TemporaryDirectory() as tmp:
            source, stage = Path(tmp) / 'source', Path(tmp) / 'stage'
            runtime = stage / 'runtime'
            target = runtime / 'preview'
            (runtime / 'Sys').mkdir(parents=True)
            manifest = stage / 'recomplauncher.json'
            manifest.write_bytes((package_windows.ROOT / manifest.name).read_bytes())
            (runtime / 'Sys/system.ini').write_bytes(b'clean')
            for name in package_windows.VC_FILES:
                (runtime / name).write_bytes(b'clean')
            for name in package_windows.PREVIEW_COMPONENTS:
                (source / name).parent.mkdir(exist_ok=True, parents=True)
                (source / name).write_bytes(b'local')
            (source / 'player.sav').touch()
            (source / 'msvcp140.dll').write_bytes(b'untrusted')
            seed = source / 'worker-shaders'
            ref = runtime / 'd3d-shader-seed'
            seed.mkdir()
            ref.mkdir()
            (seed / 'specialized.cache').touch()
            untrusted = source / 'd3d-shader-seed'
            untrusted.mkdir()
            (untrusted / 'D3D-gs-2461FF40.cache').write_bytes(b'untrusted')
            (ref / 'D3D-specialized-ps-GGSEA4-2461FF40.cache').write_bytes(b'specialized')
            data = b'DCAC' + bytes([4, 0, 1, 0]) + b'a' * 40 + struct.pack('<II4sI', 4, 0, b'DXBC', 1)
            for shader in ('gs', 'uber-vs', 'uber-ps'):
                name = f'D3D-sm40-{shader}-24612340.cache'
                (ref / name).write_bytes(data)
                (seed / name).write_bytes(data)
            trusted = {cache.name: data for cache in ref.glob('D3D-sm40-*.cache')}
            for model, host_config in (('', '2461FF40'), ('sm41-', '24612340')):
                for shader in ('gs', 'uber-vs', 'uber-ps'):
                    cache_name = f'D3D-{model}{shader}-{host_config}.cache'
                    shader_data = data[:48] + struct.pack('<II4sI', 4, 1 if model else 2, b'DXBC', 1)
                    (ref / cache_name).write_bytes(shader_data)
                    trusted[cache_name] = shader_data
            (seed / name).write_bytes(data.replace(b'a', b'b'))
            with self.assertRaisesRegex(SystemExit, 'shader seed'):
                package_windows.stage_local_high_refresh(source, stage)
            self.assertFalse(target.exists())
            (seed / name).write_bytes(data)
            package_windows.stage_local_high_refresh(source, stage)
            check_package_tree(stage, local_high_refresh=True)
            config = json.loads(manifest.read_bytes())
            setting, = [item for item in config['settings'] if item['id'] == 'high_refresh_preview']
            self.assertEqual(setting['defaults'], {'high_refresh_preview': 'off'})
            self.assertEqual([choice['set'] for choice in setting['choices']],
                             [{'high_refresh_preview': 'off'}, {'high_refresh_preview': 'on'}])
            self.assertEqual((target / 'msvcp140.dll').read_bytes(), b'clean')
            self.assertEqual((target / 'Sys/system.ini').read_bytes(), b'clean')
            self.assertFalse((target / 'player.sav').exists())
            self.assertEqual(len(list((target / 'worker-shaders').iterdir())), 3)
            self.assertEqual({cache.name: cache.read_bytes()
                              for cache in (target / 'd3d-shader-seed').iterdir()}, trusted)
            for name in package_windows.PREVIEW_HELPERS:
                self.assertTrue((stage / 'scripts' / name).is_file())
            # Import from the staged tree alone so checkout modules cannot
            # accidentally supply a dependency omitted from the package.
            subprocess.run([sys.executable, '-I', '-B', '-c',
                            "import sys; sys.path.insert(0, 'scripts'); "
                            "from pathlib import Path; import preview_session; "
                            "preview_session.check_installed_seed(Path('runtime/preview/worker-shaders'))"],
                           cwd=stage, check=True)
            for name in package_windows.PREVIEW_COMPONENTS:
                self.assertTrue((target / name).is_file())
            with self.assertRaisesRegex(SystemExit, 'High-refresh component'):
                check_package_tree(stage)
            standard = Path(tmp) / 'standard'
            standard.mkdir()
            (standard / manifest.name).write_bytes(manifest.read_bytes())
            with self.assertRaisesRegex(SystemExit, 'Standard packages'):
                check_package_tree(standard)
            setting['defaults']['high_refresh_preview'] = 'on'
            manifest.write_text(json.dumps(config), encoding='utf-8')
            with self.assertRaisesRegex(SystemExit, 'Launcher high-refresh choices'):
                check_package_tree(stage, local_high_refresh=True)

    def test_standard_runtime_skips_leftover_temporal_provider_libraries(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            binaries, runtime = root / 'binaries', root / 'runtime'
            binaries.mkdir()
            runtime.mkdir()
            names = ('SDL3.dll', 'amd_fidelityfx_vk.dll', 'nvngx_dlss.dll', 'TSB-DLSS-PROBE.dll')
            for name in names:
                (binaries / name).write_bytes(name.encode('ascii'))

            build_runtime.stage_runtime_dependencies(binaries, runtime)

            self.assertEqual({path.name for path in runtime.iterdir()}, {'SDL3.dll'})
            self.assertEqual((runtime / 'SDL3.dll').read_bytes(), b'SDL3.dll')
            self.assertEqual({path.name for path in binaries.iterdir()}, set(names))

    def test_long_windows_smoke_test_names_the_application(self):
        short = PureWindowsPath('C:/package/TwinSnakes.exe')
        folders = ('a' * 110, 'b' * 110 + '🎮' * 10, 'TwinSnakes.exe')
        local = str(PureWindowsPath('C:/package', *folders))
        network = str(PureWindowsPath('//server/share', *folders))
        device = '\\\\?\\' + local
        with patch.object(package_windows.os, 'name', 'nt'), patch('package_windows.subprocess.run') as run:
            package_windows.check_entry_point(short)
            run.assert_called_once_with([str(short), '--help'], check=True, timeout=60)
            for path, application in ((local, device), (network, '\\\\?\\UNC\\' + network[2:]), (device, device)):
                with self.subTest(path=path):
                    run.reset_mock()
                    package_windows.check_entry_point(path)
                    run.assert_called_once_with([path, '--help'], executable=application, check=True, timeout=60)

    def test_entry_point_timeout_identifies_the_stalled_executable(self):
        runner = Path('runtime/moderngekko-run.exe')
        command = [str(runner), '--help']
        with patch('package_windows.subprocess.run', side_effect=subprocess.TimeoutExpired(command, 60)):
            with self.assertRaisesRegex(SystemExit, r'moderngekko-run\.exe --help timed out after 60 seconds'):
                package_windows.check_entry_point(runner)

    def test_setup_tools_keep_windows_compiler_and_notices(self):
        keep = {
            'python/python.exe', 'python/LICENSE.txt',
            'cmake/bin/cmake.exe', 'cmake/bin/ctest.exe', 'cmake/doc/cmake/LICENSE.rst',
            'cmake/share/cmake/Help/index.rst', 'ninja/ninja.exe', 'ninja/COPYING',
            'llvm-mingw/LICENSE.TXT', 'llvm-mingw/bin/clang.exe', 'llvm-mingw/bin/ld.lld.exe',
            'llvm-mingw/lib/clang/23/lib/windows/libclang_rt.builtins-x86_64.a',
            'llvm-mingw/x86_64-w64-mingw32/lib/crt2.o',
        }
        omit = {
            'cmake/bin/cmake-gui.exe', 'cmake/doc/cmake/CMake.qch', 'cmake/doc/cmake/html/index.html',
            'llvm-mingw/bin/lldb.exe', 'llvm-mingw/bin/lldb-server.exe', 'llvm-mingw/bin/liblldb.dll',
            'llvm-mingw/bin/libpython3.14.dll', 'llvm-mingw/python/bin/python.exe',
            'llvm-mingw/lib/clang/23/lib/linux/libclang_rt.builtins-x86_64.a',
            'llvm-mingw/aarch64-w64-mingw32/lib/crt2.o',
        }
        with TemporaryDirectory() as directory:
            root = Path(directory)
            tools, stage = root / 'inputs', root / 'install'
            for name in keep | omit:
                file = tools / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(name, encoding='ascii')

            copy_setup_tools(tools, stage)

            self.assertEqual({path.relative_to(stage).as_posix() for path in stage.rglob('*')
                              if path.is_file()},
                             {name if name.startswith('python/') else f'tools/{name}' for name in keep})
            for name in keep:
                dest = stage / name if name.startswith('python/') else stage / 'tools' / name
                self.assertEqual(dest.read_text(encoding='ascii'), name)

    def test_discord_application_id_is_bundled_and_can_be_overridden(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            runtime = root / 'runtime'
            tools = root / 'tools'
            crt = root / 'crt'
            stages = root / 'stages'
            launcher = root / 'TwinSnakes.exe'
            inputs = [launcher, *(runtime / name for name in
                                  ('moderngekko-run.exe', 'dolrecomp.exe', 'dolphin-tool.exe')),
                      *(crt / name for name in package_windows.VC_FILES),
                      *(tools / name for name in
                        ('python/python.exe', 'python/LICENSE.txt', 'cmake/bin/cmake.exe',
                         'cmake/doc/cmake/LICENSE.rst', 'ninja/ninja.exe', 'ninja/COPYING',
                         'llvm-mingw/bin/clang.exe', 'llvm-mingw/LICENSE.TXT'))]
            for file in inputs:
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()

            args = ['package_windows.py', '--runtime', str(runtime), '--launcher', str(launcher),
                    '--tools', str(tools), '--vc-runtime-dir', str(crt), '--staging-root', str(stages),
                    '--stage-only']
            relative = 'app/discord-application-id.txt'
            registered = (package_windows.ROOT / relative).read_text(encoding='ascii').strip()
            self.assertRegex(registered, r'^[1-9][0-9]{16,19}$')
            override = '123456789012345678'
            builds = [('1.0.0', [], registered), ('1.0.1', ['--discord-application-id', override], override)]
            for version, options, expected in builds:
                with patch.object(sys, 'argv', args + ['--version', version] + options), \
                     patch('package_windows.subprocess.run'):
                    package_windows.main()
                stage = stages / version
                manifest = json.loads((stage / 'package-files.json').read_text(encoding='utf-8'))
                data = (stage / relative).read_bytes()
                self.assertEqual(data, expected.encode('ascii') + b'\n')
                self.assertEqual(manifest[relative], hashlib.sha256(data).hexdigest())

    def test_shader_seed_keeps_only_generic_cache_files(self):
        models = {'11.0': '', '10.1': 'sm41-', '10.0': 'sm40-'}
        for highest_level, requested in [('11.0', ['10.1', '10.0']), ('10.1', ['10.0']), ('10.0', [])]:
            with self.subTest(highest_level=highest_level), TemporaryDirectory() as directory:
                runtime = Path(directory)
                shader_stages = ('uber-vs', 'uber-ps', 'gs')

                def mock_runner(command, **options):
                    self.assertEqual(command[:2], [runtime / 'moderngekko-run.exe', '--generate-d3d-shader-cache'])
                    self.assertEqual(options['cwd'], runtime)
                    profile = command[2]
                    self.assertFalse(profile.exists())
                    cache = profile / 'Cache' / 'Shaders'
                    cache.mkdir(parents=True)
                    level = command[3] if len(command) == 4 else highest_level
                    for shader in shader_stages:
                        (cache / f'D3D-{models[level]}{shader}-2461FF40.cache').write_bytes(b'DCAC' + bytes(60))
                    (cache / 'D3D-specialized-ps-GGSEA4-2461FF40.cache').write_bytes(b'DCAC' + bytes(60))
                    (cache / 'Vulkan-uber-ps-2461FF40.cache').write_bytes(b'DCAC' + bytes(60))
                    (cache / 'D3D-uber-ps-000000.cache').write_bytes(b'wrong format' + bytes(60))

                with patch('package_windows.subprocess.run', side_effect=mock_runner) as run:
                    generate_d3d_shader_seed(runtime)
                self.assertEqual([call.args[0][3:] for call in run.call_args_list],
                                 [[], *([level] for level in requested)])
                self.assertEqual({path.name for path in (runtime / 'd3d-shader-seed').iterdir()},
                                 {f'D3D-{models[level]}{shader}-2461FF40.cache'
                                  for level in [highest_level, *requested] for shader in shader_stages})

    def test_packages_settings_for_supported_builds_and_keeps_shared_assets(self):
        keep = {'Sys/GameSettings/G.ini', 'Sys/GameSettings/GGS.ini',
                'Sys/GameSettings/GGSEA4.ini', 'Sys/GameSettings/GGSEA4r0.ini',
                'Sys/Resources/OSD_Font.ttf', 'Sys/GC/font-licenses.txt', 'Sys/wiitdb-en.txt',
                'Sys/Load/GraphicMods/Common/config.json', 'Sys/Shaders/FXAA.glsl',
                'sdk/totaldb.dsy'}
        omit = {'Sys/GameSettings/GGSPA4.ini', 'Sys/GameSettings/GGSEA4r1.ini',
                'Sys/Themes/example/icon.png', 'Sys/totaldb.dsy'}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source'
            for name in keep | omit:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name, encoding='ascii')

            destination = root / 'package'
            copy_game_runtime(source, destination, [{'game_id': 'GGSEA4', 'revision': 0}])
            self.assertEqual({path.relative_to(destination).as_posix()
                              for path in destination.rglob('*') if path.is_file()}, keep)
            for name in keep:
                self.assertEqual((destination / name).read_text(encoding='ascii'), name)

    def test_runtime_patch_stack_can_be_reapplied(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            patch_dir = root / 'patches'
            patch_dir.mkdir()
            source = root / 'upstream'
            source.mkdir()
            target = source / 'source.txt'
            target.write_bytes(b'original\n')
            for name, before, after in [('base', 'original', 'base'),
                                        ('middle', 'base', 'middle'),
                                        ('top', 'middle', 'top')]:
                contents = (
                    f'diff --git a/source.txt b/source.txt\n--- a/source.txt\n+++ b/source.txt\n'
                    f'@@ -1 +1 @@\n-{before}\n+{after}\n')
                (patch_dir / name).write_bytes(contents.replace('\n', '\r\n').encode())

            prerequisites = {'middle': ('base',), 'top': ('middle',)}
            with (patch.dict(os.environ, {'GIT_CONFIG_COUNT': '0'}),
                  patch.object(build_runtime, 'ROOT', root),
                  patch.object(build_runtime, 'PATCH_PREREQUISITES', prerequisites)):
                git = ['git', '-C', str(source), '-c', 'core.autocrlf=false']
                subprocess.run([*git, 'init', '-q'], check=True)
                subprocess.run([*git, 'add', target.name], check=True)
                subprocess.run([*git, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.com',
                                '-c', 'commit.gpgsign=false', 'commit', '-qm', 'Pinned source'], check=True)
                scratch = source / 'user.txt'
                scratch.write_bytes(b'user change\n')
                subprocess.run([*git, 'add', scratch.name], check=True)

                for initial in (b'original\n', b'middle\n'):
                    target.write_bytes(initial)
                    for _ in range(2):
                        build_runtime.apply_patch_stack(source, ('middle', 'top'))
                        self.assertEqual(target.read_text(encoding='ascii'), 'top\n')
                        self.assertEqual(subprocess.check_output([*git, 'diff', '--cached', '--name-only']),
                                         b'user.txt\n')

    def test_prepares_pinned_archive_and_license_together(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / 'tool.zip'
            with ZipFile(archive, 'w') as bundle:
                bundle.writestr('ninja-test/ninja.exe', 'tool content')
            license_file = root / 'license.txt'
            license_file.write_bytes(b'upstream license')
            copy = {'url': license_file.as_uri(), 'sha256': '0' * 64}
            lock = {'ninja': {'url': archive.as_uri(),
                              'sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
                              'root': 'ninja-test', 'copying': copy}}
            target = root / 'tools'
            with self.assertRaisesRegex(SystemExit, 'Download hash mismatch'):
                prepare_windows_tools(target, lock)
            self.assertFalse(target.exists())

            copy['sha256'] = hashlib.sha256(license_file.read_bytes()).hexdigest()
            prepare_windows_tools(target, lock)
            self.assertEqual((target / 'ninja/ninja.exe').read_bytes(), b'tool content')
            self.assertEqual((target / 'ninja/COPYING').read_bytes(), b'upstream license')

    def test_rejects_private_runtime_inputs(self):
        for relative in ('sdk/module-template/generated/translated.c', 'recompdata/prepared.json',
                         'game.GGSEA4_Recomp.DLL', 'latest.LOG', 'run.profraw', 'dock.dtm', 'door.sav.DTM',
                         'ModernGekko-FSR-Probe.exe', 'amd_fidelityfx_vk.dll', 'tsb-dlss-probe.dll',
                         'NVNGX_DLSS.DLL'):
            with self.subTest(path=relative), TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                with self.assertRaisesRegex(SystemExit, 'Private'):
                    check_package_tree(root, runtime=True)

    def test_temporal_preview_only_adds_available_provider_choices_to_local_stages(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'local-probe'
            stage = root / 'stage'
            (source / 'licenses').mkdir(parents=True)
            stage.mkdir()
            project_manifest = Path(package_windows.ROOT / 'recomplauncher.json')
            manifest = stage / project_manifest.name
            manifest.write_bytes(project_manifest.read_bytes())
            for name in package_windows.LOCAL_FSR_FILES:
                (source / name).write_text(name, encoding='ascii')
            files = package_windows.local_temporal_files(source)
            package_windows.stage_local_temporal_preview(source, stage, files)
            settings = json.loads(manifest.read_text(encoding='utf-8'))['settings']
            preview, = [setting for setting in settings if setting['id'] == 'temporal_mode']
            self.assertEqual(preview['defaults'], {'temporal_mode': 'native'})
            self.assertEqual([choice['set']['temporal_mode'] for choice in preview['choices']], ['native', 'fsr'])
            check_package_tree(stage, local_temporal_files=files)
            with self.assertRaisesRegex(SystemExit, 'Private file in package input'):
                check_package_tree(stage)

            (source / 'tsb-dlss-probe.dll').touch()
            with self.assertRaisesRegex(SystemExit, 'Missing local temporal preview input'):
                package_windows.local_temporal_files(source)
            for name in package_windows.LOCAL_DLSS_FILES:
                (source / name).write_text(name, encoding='ascii')
            manifest.write_bytes(project_manifest.read_bytes())
            files = package_windows.local_temporal_files(source)
            package_windows.stage_local_temporal_preview(source, stage, files)
            preview, = [setting for setting in json.loads(manifest.read_text(encoding='utf-8'))['settings']
                        if setting['id'] == 'temporal_mode']
            self.assertEqual([choice['set']['temporal_mode'] for choice in preview['choices']],
                             ['native', 'fsr', 'dlss', 'dlaa'])
            for name in files:
                self.assertEqual((stage / 'runtime' / name).read_text(encoding='ascii'), name)
            self.assertNotIn('temporal_mode', project_manifest.read_text(encoding='utf-8'))

        with patch.object(sys, 'argv', ['package_windows.py', '--tools', 'tools',
                                        '--local-temporal-runtime', 'probe']), \
             self.assertRaises(SystemExit) as error, patch('sys.stderr'):
            package_windows.main()
        self.assertEqual(error.exception.code, 2)

    def test_rejects_preview_manifest_drift_and_missing_staged_provider_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'probe'
            (source / 'licenses').mkdir(parents=True)
            files = package_windows.LOCAL_FSR_FILES + package_windows.LOCAL_DLSS_FILES
            for name in files:
                (source / name).write_text(name, encoding='ascii')
            stage = root / 'stage'
            stage.mkdir()
            manifest = stage / 'recomplauncher.json'
            original = (package_windows.ROOT / manifest.name).read_bytes()
            manifest.write_bytes(original)
            check_package_tree(stage)
            package_windows.stage_local_temporal_preview(source, stage, files)
            check_package_tree(stage, local_temporal_files=files)
            valid = manifest.read_bytes()
            for case in ('missing', 'duplicate', 'default', 'choice'):
                config = json.loads(valid)
                settings = config['settings']
                preview, = [item for item in settings if item['id'] == 'temporal_mode']
                if case == 'missing':
                    settings.remove(preview)
                elif case == 'duplicate':
                    settings.append(preview)
                elif case == 'default':
                    preview['defaults']['temporal_mode'] = 'fsr'
                else:
                    preview['choices'].pop()
                manifest.write_text(json.dumps(config), encoding='utf-8')
                with self.subTest(case=case), self.assertRaisesRegex(SystemExit, 'Launcher temporal choices'):
                    check_package_tree(stage, local_temporal_files=files)
            manifest.write_bytes(valid)
            (stage / 'runtime' / 'nvngx_dlss.dll').unlink()
            with self.assertRaisesRegex(SystemExit, 'nvngx_dlss.dll'):
                check_package_tree(stage, local_temporal_files=files)
            standard = root / 'standard'
            standard.mkdir()
            (standard / manifest.name).write_bytes(valid)
            with self.assertRaisesRegex(SystemExit, 'Standard packages'):
                check_package_tree(standard)

    def test_checks_runtime_paths_again_in_the_package(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'runtime/sdk/core').mkdir(parents=True)
            (root / 'runtime/sdk/core/cpu.c').touch()
            (root / 'tools/cmake/share/cache').mkdir(parents=True)
            check_package_tree(root)
            (root / 'runtime/USER').mkdir()
            with self.assertRaisesRegex(SystemExit, 'runtime/USER'):
                check_package_tree(root)
