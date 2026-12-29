"""Stage a development package from explicit, local toolchain inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ENTRY_POINT_TIMEOUT_SECONDS = 60
VC_FILES = ['msvcp140.dll', 'msvcp140_atomic_wait.dll', 'vcruntime140.dll', 'vcruntime140_1.dll']
PRIVATE_DIRECTORIES = {'.local', 'recompdata', 'statesaves'}
PRIVATE_RUNTIME_DIRECTORIES = PRIVATE_DIRECTORIES | {'cache', 'dump', 'generated', 'logs', 'saves', 'user'}
PRIVATE_SUFFIXES = {
    '.iso', '.gcm', '.rvz', '.gcz', '.dol', '.rel', '.gci', '.raw', '.sav', '.dtm',
    '.log', '.dmp', '.trace', '.profraw', '.profdata',
}
EXPERIMENTAL_RUNTIME_FILES = {
    'moderngekko-fsr-probe.exe', 'amd_fidelityfx_vk.dll', 'tsb-dlss-probe.dll', 'nvngx_dlss.dll',
}
LOCAL_FSR_FILES = (
    'moderngekko-fsr-probe.exe', 'amd_fidelityfx_vk.dll', 'licenses/FidelityFX-SDK-LICENSE.txt',
)
LOCAL_DLSS_FILES = ('tsb-dlss-probe.dll', 'nvngx_dlss.dll', 'licenses/NVIDIA-RTX-SDK-LICENSE.txt')
D3D_GENERIC_SHADER = re.compile(r'D3D-(?:(sm4[01])-)?(uber-vs|uber-ps|gs)-[0-9A-F]{6,8}\.cache')


PREVIEW_HELPERS = ('preview_session.py', 'preview_worker.py', 'preview_worker_budget.py',
                   'preview_streams.py', 'preview_worker_exit.py', 'preview_shader_seed.py')
PREVIEW_COMPONENTS = ('moderngekko-run.exe', 'worker.exe', 'tsob-compositor.exe',
                      'licenses/NVAPI.txt', 'licenses/xxHash.txt')
HIGH_REFRESH_TEST_SETTING = {
    'id': 'high_refresh_preview',
    'label': 'High-refresh preview',
    'group': 'Video',
    'help': 'Try independent high-refresh rendering on a supported display. Play uses original '
            'rendering when the preview cannot start. Restart Play to apply.',
    'defaults': {'high_refresh_preview': 'off'},
    'choices': [
        {'label': 'Off', 'set': {'high_refresh_preview': 'off'}},
        {'label': 'Experimental', 'set': {'high_refresh_preview': 'on'}},
    ],
}


def check_package_tree(root, *, runtime=False, local_temporal_files=(), local_high_refresh=False):
    local_runtime_paths = {('runtime/' + name).casefold() for name in local_temporal_files}
    for path in root.rglob('*'):
        relative = path.relative_to(root)
        in_runtime = runtime or relative.parts[0].casefold() == 'runtime'
        runtime_path = relative if runtime else Path(*relative.parts[1:])
        if not local_high_refresh and (
                (in_runtime and runtime_path.parts and runtime_path.parts[0].casefold() == 'preview')
                or path.name.casefold() in ('tsob-compositor.exe', 'worker.exe', *PREVIEW_HELPERS)):
            raise SystemExit(f'High-refresh component outside local staging: {relative.as_posix()}')
        private_directories = PRIVATE_RUNTIME_DIRECTORIES if in_runtime else PRIVATE_DIRECTORIES
        if any(part.casefold() in private_directories for part in relative.parts):
            raise SystemExit(f'Private path in package input: {relative.as_posix()}')
        if path.is_file() and (path.suffix.casefold() in PRIVATE_SUFFIXES
                               or path.name.casefold().endswith('_recomp.dll')
                               or (path.name.casefold() in EXPERIMENTAL_RUNTIME_FILES
                                   and relative.as_posix().casefold() not in local_runtime_paths)):
            raise SystemExit(f'Private file in package input: {relative.as_posix()}')

    manifest = root / 'recomplauncher.json'
    if not runtime and (local_temporal_files or local_high_refresh or manifest.is_file()):
        if not manifest.is_file():
            raise SystemExit('Missing launcher manifest for the staged preview.')
        settings = json.loads(manifest.read_text(encoding='utf-8'))['settings']
        check_temporal_settings(root, local_temporal_files, settings)
        high_refresh = [item for item in settings if item['id'] == HIGH_REFRESH_TEST_SETTING['id']]
        if local_high_refresh and high_refresh != [HIGH_REFRESH_TEST_SETTING]:
            raise SystemExit('Launcher high-refresh choices or original default do not match the staged preview.')
        if not local_high_refresh and high_refresh:
            raise SystemExit('Standard packages must not advertise the high-refresh preview.')


def check_temporal_settings(stage, files, settings):
    preview = [item for item in settings if item['id'] == 'temporal_mode']
    if not files:
        if preview:
            raise SystemExit('Standard packages must not advertise temporal previews.')
        return
    installed = local_temporal_files(stage / 'runtime')
    if set(files) != set(installed):
        raise SystemExit('Staged temporal files differ from the requested providers.')
    modes = ['native', 'fsr']
    if 'tsb-dlss-probe.dll' in installed:
        modes.extend(['dlss', 'dlaa'])
    if (len(preview) != 1 or preview[0].get('defaults') != {'temporal_mode': 'native'}
            or [choice.get('set') for choice in preview[0].get('choices', [])]
            != [{'temporal_mode': mode} for mode in modes]):
        raise SystemExit('Launcher temporal choices or native default do not match the staged providers.')


def local_temporal_files(source):
    files = LOCAL_FSR_FILES
    if any((source / name).exists() for name in LOCAL_DLSS_FILES):
        files += LOCAL_DLSS_FILES
    for name in files:
        if not (source / name).is_file():
            raise SystemExit(f'Missing local temporal preview input: {name}')
    return files


def add_local_setting(stage, setting, after):
    manifest = stage / 'recomplauncher.json'
    config = json.loads(manifest.read_text(encoding='utf-8'))
    index = next(index for index, item in enumerate(config['settings']) if item['id'] == after)
    config['settings'].insert(index + 1, setting)
    manifest.write_text(json.dumps(config, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def stage_local_temporal_preview(source, stage, files):
    for name in files:
        destination = stage / 'runtime' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, destination)
    modes = {'native': 'Native', 'fsr': 'FSR 3.1'}
    if 'tsb-dlss-probe.dll' in files:
        modes.update(dlss='DLSS Super Resolution', dlaa='DLAA')
    setting = {
        'id': 'temporal_mode',
        'label': 'Temporal rendering preview',
        'group': 'Video',
        'help': 'Automatic graphics tries the Vulkan preview first. Other frames use normal rendering '
                'and the selected anti-aliasing. Restart Play to apply.',
        'defaults': {'temporal_mode': 'native'},
        'choices': [{'label': label, 'set': {'temporal_mode': mode}} for mode, label in modes.items()],
    }
    add_local_setting(stage, setting, 'anti_aliasing')


def stage_local_high_refresh(source, stage):
    """Assemble a private preview from explicit components and the clean staged runtime."""
    if __package__:
        from .preview_shader_seed import stage_worker_seed
    else:
        from preview_shader_seed import stage_worker_seed

    runtime = stage / 'runtime'
    target = runtime / 'preview'
    for name in PREVIEW_COMPONENTS:
        if not (source / name).is_file() or not (source / name).stat().st_size:
            raise SystemExit(f'Missing high-refresh input: {name}')
    # The worker and the supported Windows runtime use the same cache revision.
    # Compare every shader record even when the on-disk order differs.
    reference = runtime / 'd3d-shader-seed'
    revision = (reference / 'D3D-sm40-gs-24612340.cache').read_bytes()[8:48]
    try:
        stage_worker_seed(reference, source / 'worker-shaders', target / 'worker-shaders', revision)
    except (ValueError, OSError) as error:
        raise SystemExit(f'Invalid high-refresh shader seed: {error}') from error
    for name in PREVIEW_COMPONENTS:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, destination)
    # The producer can negotiate a different feature level than the worker.
    # Seed every generic shader model generated for the trusted runtime.
    producer_seed = target / 'd3d-shader-seed'
    producer_seed.mkdir()
    for cache in reference.iterdir():
        if cache.is_file() and D3D_GENERIC_SHADER.fullmatch(cache.name):
            shutil.copy2(cache, producer_seed / cache.name)
    # Never import Sys, DLLs or a user profile from the development folder.
    shutil.copytree(runtime / 'Sys', target / 'Sys')
    for name in VC_FILES:
        shutil.copy2(runtime / name, target / name)
    (stage / 'scripts').mkdir(exist_ok=True)
    for name in PREVIEW_HELPERS:
        shutil.copy2(ROOT / 'scripts' / name, stage / 'scripts' / name)
    add_local_setting(stage, HIGH_REFRESH_TEST_SETTING, 'vsync')


def copy_game_runtime(runtime, destination, builds):
    game_settings = set()
    for build in builds:
        game_id = build['game_id'].casefold()
        revision = build['revision']
        # The runtime loads system, region-independent, game and revision settings.
        game_settings.update((f'{game_id[0]}.ini', f'{game_id[:3]}.ini',
                              f'{game_id}.ini', f'{game_id}r{revision}.ini'))

    def omit_unused_resources(folder, entries):
        relative = Path(folder).relative_to(runtime).as_posix().casefold()
        if relative == 'sys':
            return [name for name in entries if name.casefold() in {'themes', 'totaldb.dsy'}]
        if relative == 'sys/gamesettings':
            return [name for name in entries if name.casefold() not in game_settings]
        return ()

    shutil.copytree(runtime, destination, ignore=omit_unused_resources)


def copy_setup_tools(tools, stage):
    omitted = {
        'cmake/bin': ('cmake-gui.exe',),
        # CMake's CLI help lives under share. Keep the notices in doc/cmake.
        'cmake/doc/cmake': ('html', 'CMake.qch'),
        'llvm-mingw': ('aarch64-w64-mingw32', 'armv7-w64-mingw32', 'i686-w64-mingw32', 'python'),
    }

    def omit_unused_tool_files(folder, entries):
        relative = Path(folder).relative_to(tools)
        if relative.as_posix() == 'llvm-mingw/bin':
            # The compiler driver and linker do not use the bundled debugger or its Python.
            return [name for name in entries if name.startswith('lldb-') or name in
                    {'lldb.exe', 'liblldb.dll'} or re.fullmatch(r'libpython[\d.]+\.dll', name)]
        if (relative.parts[:3] == ('llvm-mingw', 'lib', 'clang') and len(relative.parts) == 5
                and relative.name == 'lib'):
            return ('linux',)
        return omitted.get(relative.as_posix(), ())

    shutil.copytree(tools / 'python', stage / 'python')
    for name in ('cmake', 'ninja', 'llvm-mingw'):
        shutil.copytree(tools / name, stage / 'tools' / name, ignore=omit_unused_tool_files)


def generate_d3d_shader_profile(runtime, profile, feature_level=None):
    command = [runtime / 'moderngekko-run.exe', '--generate-d3d-shader-cache', profile]
    if feature_level is not None:
        command.append(feature_level)
    subprocess.run(command, cwd=runtime, check=True, timeout=300)
    models = set()
    stages = set()
    qualifying = []
    for path in (profile / 'Cache/Shaders').glob('D3D-*.cache'):
        match = D3D_GENERIC_SHADER.fullmatch(path.name)
        if not match or not path.is_file() or path.stat().st_size <= 48:
            continue
        with path.open('rb') as stream:
            if stream.read(4) == b'DCAC':
                models.add(match.group(1) or 'sm50')
                stages.add(match.group(2))
                qualifying.append(path)
    if len(models) != 1 or not {'uber-vs', 'uber-ps'} <= stages:
        raise SystemExit('Direct3D 11 did not generate generic vertex and pixel caches for one shader model.')
    return models.pop(), qualifying


def generate_d3d_shader_seed(runtime):
    with TemporaryDirectory(prefix='tsb-shaders-') as directory:
        profiles = Path(directory)
        highest_model, qualifying = generate_d3d_shader_profile(runtime, profiles / 'default')
        # Only request levels below the highest one that the build adapter negotiated.
        for model, feature_level in [('sm41', '10.1'), ('sm40', '10.0')]:
            if model >= highest_model:
                continue
            actual_model, files = generate_d3d_shader_profile(runtime, profiles / model, feature_level)
            if actual_model != model:
                raise SystemExit(f'Direct3D 11 feature level {feature_level} produced {actual_model} caches.')
            qualifying.extend(files)
        output = runtime / 'd3d-shader-seed'
        output.mkdir()
        for path in qualifying:
            shutil.copy2(path, output / path.name)


def check_entry_point(executable):
    path = str(executable)
    options = {}
    if os.name == 'nt' and len(path.encode('utf-16-le', 'surrogatepass')) // 2 >= 260:
        # CreateProcessW needs a separate application name for an overlong argv[0].
        if path.startswith(('\\\\?\\', '\\\\.\\')):
            options['executable'] = path
        elif path.startswith('\\\\'):
            options['executable'] = '\\\\?\\UNC\\' + path[2:]
        else:
            options['executable'] = '\\\\?\\' + path
    try:
        subprocess.run([path, '--help'], check=True, timeout=ENTRY_POINT_TIMEOUT_SECONDS, **options)
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f'Package entry point {path} --help timed out after {error.timeout} seconds.') from error


def main():
    parser = argparse.ArgumentParser()
    discord_id_file = Path('app/discord-application-id.txt')
    parser.add_argument('--runtime', type=Path, default=ROOT / '.local/runtime')
    parser.add_argument('--launcher', type=Path, default=ROOT / '.local/build/launcher/TwinSnakes.exe')
    parser.add_argument('--tools', type=Path, required=True, help='Directory holding python, cmake, ninja and llvm-mingw')
    parser.add_argument('--vc-runtime-dir', type=Path, help='Visual Studio x64 Microsoft.VC143.CRT directory')
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--staging-root', type=Path, default=ROOT / '.local/packages',
                        help='Directory where the versioned build folder is staged')
    parser.add_argument('--version', default='0.1.0-dev')
    parser.add_argument('--discord-application-id', metavar='ID',
                        help="Override the game's bundled public Discord Application ID")
    parser.add_argument('--stage-only', action='store_true',
                        help='Prepare a local RecompLauncher build folder without creating an archive')
    parser.add_argument('--local-temporal-runtime', type=Path,
                        help='Add an already built Vulkan temporal preview to a stage-only build')
    parser.add_argument('--local-high-refresh-runtime', type=Path,
                        help='Stage private high-refresh components with the generated D3D shader seed')
    parser.add_argument('--seed-d3d-shaders', action='store_true',
                        help='Generate generic Direct3D 11 shaders on this Windows build machine')
    args = parser.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?', args.version):
        parser.error('--version must be a version such as 0.1.0-dev')
    discord_application_id = args.discord_application_id
    if discord_application_id is None:
        discord_application_id = (ROOT / discord_id_file).read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[1-9][0-9]{16,19}', discord_application_id):
        parser.error('--discord-application-id must be the numeric ID from the Discord Developer Portal')
    high_refresh = args.local_high_refresh_runtime is not None
    if high_refresh:
        if not args.stage_only or not args.seed_d3d_shaders:
            parser.error('--local-high-refresh-runtime requires --stage-only and --seed-d3d-shaders')
        if args.local_temporal_runtime is not None:
            parser.error('Stage high-refresh and temporal previews separately')
    temporal_files = ()
    if args.local_temporal_runtime is not None:
        if not args.stage_only:
            parser.error('--local-temporal-runtime requires --stage-only')
        temporal_files = local_temporal_files(args.local_temporal_runtime)
    vc_runtime = args.vc_runtime_dir
    if vc_runtime is None and os.environ.get('VCToolsRedistDir'):
        vc_runtime = Path(os.environ['VCToolsRedistDir']) / 'x64/Microsoft.VC143.CRT'
    if vc_runtime is None or any(not (vc_runtime / name).is_file() for name in VC_FILES):
        parser.error('Supply the x64 Microsoft.VC143.CRT redistributable directory with --vc-runtime-dir')
    for required in [args.launcher, args.runtime / 'moderngekko-run.exe', args.runtime / 'dolrecomp.exe',
                     args.runtime / 'dolphin-tool.exe', args.tools / 'python/python.exe',
                     args.tools / 'cmake/bin/cmake.exe', args.tools / 'ninja/ninja.exe',
                     args.tools / 'llvm-mingw/bin/clang.exe', args.tools / 'python/LICENSE.txt',
                     args.tools / 'cmake/doc/cmake/LICENSE.rst', args.tools / 'ninja/COPYING',
                     args.tools / 'llvm-mingw/LICENSE.TXT']:
        if not required.is_file():
            raise SystemExit(f'Missing package input: {required}')
    check_package_tree(args.runtime, runtime=True)
    if (args.runtime / 'd3d-shader-seed').exists():
        parser.error('The package generates its own shader seed. Supply a runtime without a seed directory.')
    stage = args.staging_root.resolve() / args.version
    if stage.exists():
        raise SystemExit('Use a new package version or remove the old staging directory after reviewing it.')
    stage.mkdir(parents=True)
    for name in ['README.md', 'LICENSE', 'THIRD_PARTY.md', 'recomplauncher.json',
                 'dependencies.lock.json', 'supported-builds.json', 'app/discs.py', 'app/discord_presence.py',
                 'app/dolphin_graphics_mod.py', 'app/dolphin_input_texture_pack.py', 'app/dolphin_texture_pack.py',
                 'app/mods_menu.py', 'app/performance_report.py',
                 'app/rel_image.py', 'app/twin_snakes.py']:
        destination = stage / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    (stage / discord_id_file).write_text(discord_application_id + '\n', encoding='ascii', newline='\n')
    shutil.copytree(ROOT / 'docs', stage / 'docs')
    shutil.copy2(args.launcher, stage / 'TwinSnakes.exe')
    builds = json.loads((ROOT / 'supported-builds.json').read_text(encoding='utf-8'))['builds']
    copy_game_runtime(args.runtime, stage / 'runtime', builds)
    for name in VC_FILES:
        shutil.copy2(vc_runtime / name, stage / 'runtime' / name)
    if temporal_files:
        stage_local_temporal_preview(args.local_temporal_runtime, stage, temporal_files)
    if args.seed_d3d_shaders:
        generate_d3d_shader_seed(stage / 'runtime')
    if high_refresh:
        stage_local_high_refresh(args.local_high_refresh_runtime, stage)
    copy_setup_tools(args.tools, stage)
    (stage / 'portable.txt').touch()
    # Run the entry points before recording the files in the assembled package.
    check_entry_point(stage / 'TwinSnakes.exe')
    check_entry_point(stage / 'runtime/moderngekko-run.exe')
    if temporal_files:
        check_entry_point(stage / 'runtime/moderngekko-fsr-probe.exe')
    if high_refresh:
        for name in ('moderngekko-run.exe', 'worker.exe'):
            check_entry_point(stage / 'runtime/preview' / name)
    check_package_tree(stage, local_temporal_files=temporal_files, local_high_refresh=high_refresh)
    manifest = {}
    for path in sorted(stage.rglob('*')):
        if path.is_file():
            with path.open('rb') as stream:
                manifest[path.relative_to(stage).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
    (stage / 'package-files.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    if args.stage_only:
        print(f'Local RecompLauncher build folder: {stage}')
        return
    args.output.mkdir(parents=True, exist_ok=True)
    archive = args.output / f'Two-Snakes-One-Box-v{args.version}-Windows-x64.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as bundle:
        for path in sorted(stage.rglob('*')):
            if path.is_file():
                bundle.write(path, path.relative_to(stage).as_posix())
    with archive.open('rb') as stream:
        checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
    archive.with_suffix('.zip.sha256').write_text(f'{checksum}  {archive.name}\n', encoding='ascii')
    print(f'Packaged development tooling: {archive}')
    print('Do not publish until runtime notices/source availability and the clean-install/gameplay checks have been reviewed.')


if __name__ == '__main__':
    main()
