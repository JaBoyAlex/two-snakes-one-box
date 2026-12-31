"""Local-disc setup and stable entry point for Twin Snakes Recomp."""
import argparse
from contextlib import ExitStack, contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from discs import DiscError, inspect_iso, validate_pair
import discord_presence
import dolphin_graphics_mod
import dolphin_input_texture_pack
import dolphin_texture_pack
import performance_report
from rel_image import link_rel_image

ROOT = Path(__file__).resolve().parents[1]
BUILD_FORMAT = 3
GRAPHICS_STARTUP_EXIT = 3
DEFAULT_PLAYER_CONFIG = ('resolution=640x528\nbackend=Auto\nshow_fps_in_title=true\n'
                         'fullscreen=auto\n')

WINDOWS_IMAGE_LOAD_ERRORS = {126, 127, 193, 216}  # GetLastError codes from CreateProcessW.
WINDOWS_IMAGE_LOAD_EXITS = {0xC000007B, 0xC0000135, 0xC0000138, 0xC0000139}  # NTSTATUS codes.


class SetupError(Exception):
    def __init__(self, message, code=21):
        super().__init__(message)
        self.code = code


class GraphicsStartupError(SetupError):
    pass


class TemporalSetupError(SetupError):
    pass


class RuntimeLoaderError(SetupError):
    pass


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sdk_digest(sdk):
    files = {path.relative_to(sdk).as_posix(): digest(path)
             for path in sdk.rglob('*') if path.is_file()}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode('utf-8')).hexdigest()


def file_matches(path, expected):
    return path.is_file() and digest(path) == expected


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def read_prepared_record(path):
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return None
    if not isinstance(record, dict) or not isinstance(record.get('identity', {}), dict):
        return None
    discs = record.get('discs')
    if not isinstance(discs, list) or not 1 <= len(discs) <= 2:
        return None
    for disc in discs:
        if not isinstance(disc, dict) or not all(
                isinstance(disc.get(key), str) and disc[key] and '\0' not in disc[key]
                for key in ('root', 'dol', 'module')):
            return None
        metadata = disc.get('metadata')
        if not isinstance(metadata, dict) or not isinstance(metadata.get('dol_sha256'), str):
            return None
    return record


def user_data_directory():
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData/Local')) / 'TwinSnakesRecomp'
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/TwinSnakesRecomp'
    return Path(os.environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'TwinSnakesRecomp'


def default_data():
    if os.environ.get('RECOMPLAUNCHER_DATA'):
        return Path(os.environ['RECOMPLAUNCHER_DATA'])
    if (ROOT / 'portable.txt').exists():
        return ROOT / 'recompdata'
    return user_data_directory()


def progress(fraction, message):
    print(f'progress {fraction:.3f} {message}', flush=True)


def pick_file(title, file_filter):
    import ctypes
    from ctypes import wintypes

    class OpenFileName(ctypes.Structure):
        _fields_ = [('lStructSize', wintypes.DWORD), ('hwndOwner', wintypes.HWND),
                    ('hInstance', wintypes.HINSTANCE), ('lpstrFilter', wintypes.LPCWSTR),
                    ('lpstrCustomFilter', wintypes.LPWSTR), ('nMaxCustFilter', wintypes.DWORD),
                    ('nFilterIndex', wintypes.DWORD), ('lpstrFile', wintypes.LPWSTR),
                    ('nMaxFile', wintypes.DWORD), ('lpstrFileTitle', wintypes.LPWSTR),
                    ('nMaxFileTitle', wintypes.DWORD), ('lpstrInitialDir', wintypes.LPCWSTR),
                    ('lpstrTitle', wintypes.LPCWSTR), ('Flags', wintypes.DWORD),
                    ('nFileOffset', wintypes.WORD), ('nFileExtension', wintypes.WORD),
                    ('lpstrDefExt', wintypes.LPCWSTR), ('lCustData', ctypes.c_ssize_t),
                    ('lpfnHook', ctypes.c_void_p), ('lpTemplateName', wintypes.LPCWSTR),
                    ('pvReserved', ctypes.c_void_p), ('dwReserved', wintypes.DWORD),
                    ('FlagsEx', wintypes.DWORD)]

    filename = ctypes.create_unicode_buffer(32768)
    dialog = OpenFileName()
    dialog.lStructSize = ctypes.sizeof(dialog)
    dialog.lpstrFilter = file_filter
    dialog.lpstrFile = ctypes.cast(filename, wintypes.LPWSTR)
    dialog.nMaxFile = len(filename)
    dialog.lpstrTitle = title
    dialog.Flags = 0x1000 | 0x800 | 0x8  # File/path must exist; preserve cwd.
    if not ctypes.windll.comdlg32.GetOpenFileNameW(ctypes.byref(dialog)):
        raise SetupError('File selection cancelled.', 26)
    return Path(filename.value)


MOD_KINDS = {'texture': 'texture pack', 'input': 'input texture pack', 'graphics': 'graphics mod'}


def pick_mod_zip(action):
    kind = MOD_KINDS[action]
    if os.name != 'nt':
        raise SetupError(f"Pass a folder or ZIP path to --import-{kind.replace(' ', '-')}.")
    try:
        return pick_file(f'Select a Dolphin {kind}', f'Dolphin {kind} ZIPs\0*.zip\0\0')
    except SetupError as exc:
        if exc.code == 26:
            return None
        raise


def install_mod(action, pack, user, family=None):
    if action == 'graphics':
        name, destination = dolphin_graphics_mod.install(pack, user, atomic_json)
        setting = 'Dolphin graphics mods'
    elif action == 'input':
        name, destination = dolphin_input_texture_pack.install(pack, user)
        setting = 'Dolphin texture packs'
    elif action == 'texture':
        name, destination = dolphin_texture_pack.install(pack, user, prompt_family=family)
        setting = 'Dolphin texture packs'
    else:
        raise ValueError('Unknown mod type')
    return f'Imported {name} into {destination}.', setting


def pick_disc(number):
    return pick_file(f'Select Twin Snakes — Disc {number}',
                     'GameCube disc images\0*.iso;*.gcm;*.rvz;*.gcz\0\0')


@contextmanager
def file_lock(path, busy_message):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SetupError(busy_message, 24) from exc
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def runtime_failure_reason(log, start):
    runtime_errors = {'invalid config.ini', 'initialization failed', 'runtime failed', 'invalid game'}
    try:
        with open(log.name, 'rb') as stream:
            end = stream.seek(0, os.SEEK_END)
            tail = max(start, end - 16 * 1024)
            stream.seek(tail)
            data = stream.read(end - tail)
    except OSError:
        return None
    lines = data.decode('utf-8', errors='replace').splitlines()
    for line in reversed(lines if tail == start else lines[1:]):
        kind, _, reason = line.partition(': ')
        if kind in runtime_errors:
            reason = ''.join(character for character in reason if character.isprintable()).strip()
            if reason:
                suffix = '…' if len(reason) > 240 else ''
                return f'{kind.capitalize()}. {reason[:240]}{suffix}'
    return None


def windows_path_length(path):
    return len(str(path).encode('utf-16-le', 'surrogatepass')) // 2


def windows_long_executable(executable):
    return executable.is_absolute() and windows_path_length(executable) >= 260


def run(command, log, *, env=None, code=22, on_line=None, runtime_diagnostics=False,
        presence_id=None, supervise=None):
    # Always an argument vector. Disc paths never become shell expressions.
    arguments = [str(p) for p in command]
    log.write('\n' + json.dumps(arguments) + '\n')
    log.flush()
    output_start = log.tell() if runtime_diagnostics else None
    application = None
    if os.name == 'nt':
        executable = Path(arguments[0])
        # CreateProcessW limits the executable in the command line to MAX_PATH.
        windows_path = str(executable)
        if windows_long_executable(executable):
            # Pass the application separately so CreateProcessW can use its full path.
            application = windows_path
            if not application.startswith(('\\\\?\\', '\\\\.\\')):
                application = ('\\\\?\\UNC\\' + application[2:] if application.startswith('\\\\')
                               else '\\\\?\\' + application)
    try:
        process = subprocess.Popen(arguments, executable=application, stdout=subprocess.PIPE if on_line else log,
                                   stderr=subprocess.STDOUT, env=env,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except OSError as exc:
        if runtime_diagnostics and os.name == 'nt' and getattr(exc, 'winerror', None) in WINDOWS_IMAGE_LOAD_ERRORS:
            raise RuntimeLoaderError(f'{Path(command[0]).name} could not load. {exc}', code) from exc
        raise
    try:
        with discord_presence.session(presence_id, process.pid) as presence_notes:
            if on_line:
                with process.stdout:
                    for raw_line in process.stdout:
                        line = raw_line.decode('utf-8', errors='replace').rstrip('\r\n')
                        log.write(line + '\n')
                        log.flush()
                        on_line(line)
            result = supervise(process) if supervise else process.wait()
    except BaseException:
        if process.poll() is None:
            process.terminate()
        process.wait()
        raise
    if presence_notes:
        log.writelines(f'[discord] {note}\n' for note in tuple(presence_notes.values()))
        log.flush()
    if result:
        message = f'{Path(command[0]).name} stopped with code {result}.'
        if output_start is not None:
            reason = runtime_failure_reason(log, output_start)
            if reason:
                message += f' {reason.rstrip(".")}.'
            message += f' See {Path(log.name).name} in the local logs folder.'
        else:
            message += ' See the local log.'
        error = SetupError
        if runtime_diagnostics:
            if result == GRAPHICS_STARTUP_EXIT:
                error = GraphicsStartupError
            elif os.name == 'nt' and (result & 0xFFFFFFFF) in WINDOWS_IMAGE_LOAD_EXITS:
                error = RuntimeLoaderError
        raise error(message, code)


@contextmanager
def player_launch_path(command, log):
    executable = Path(command[0])
    if os.name != 'nt' or not windows_long_executable(executable):
        yield command
        return

    # Some graphics drivers still expect a short executable path. Redirect the
    # runtime directory so adjacent DLLs and resources resolve through the alias.
    with ExitStack() as cleanup:
        try:
            from _winapi import CreateJunction

            temporary = cleanup.enter_context(tempfile.TemporaryDirectory(
                prefix='tsob-', ignore_cleanup_errors=True))
            junction = Path(temporary) / 'r'
            short_executable = junction / executable.name
            if windows_long_executable(short_executable):
                raise OSError('the temporary folder is also too deep')
            CreateJunction(str(executable.parent), str(junction))
            if not short_executable.samefile(executable):
                raise OSError('the short path does not identify the installed runner')
        except (OSError, ImportError) as exc:
            log.write(f'Could not shorten the Windows runtime path. {exc}\n')
        else:
            command = [short_executable, *command[1:]]
            log.write('Starting the Windows runner through a short runtime path.\n')
        yield command


def run_player(command, log, *, automatic_graphics, **options):
    with player_launch_path(command, log) as launch:
        if not automatic_graphics:
            run(launch, log, **options)
            return

        # Each attempt owns a fresh native process and the same prepared game data.
        for backend in ('Vulkan', 'D3D', 'OGL'):
            try:
                run([*launch, '--graphics', backend], log, **options)
                return
            except GraphicsStartupError as exc:
                if backend == 'OGL':
                    raise SetupError(f'Automatic graphics could not start Vulkan, Direct3D 11 or OpenGL. {exc}',
                                     exc.code) from exc


def tool(runtime, name):
    result = runtime / (name + ('.exe' if os.name == 'nt' else ''))
    if not result.is_file():
        raise SetupError(f'Missing {name}. Build/stage the runtime first; see docs/BUILDING.md.')
    return result


def normalize_disc(path, cache, runtime, log):
    path = path.resolve(strict=True)
    extension = path.suffix.lower()
    if path.name.lower().endswith(('.nkit.iso', '.nkit.gcz')):
        raise DiscError('Choose a full ISO, GCM, RVZ or GCZ dump. NKit is not supported.')
    if extension in ('.iso', '.gcm'):
        return path
    if extension not in ('.rvz', '.gcz'):
        raise DiscError('Choose ISO, GCM, RVZ or GCZ. NKit and CISO are not supported yet.')
    progress(0.04, f'Checking {path.name}')
    key = digest(path)
    output = cache / 'normalized' / (key + '.iso')
    if not output.is_file():
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix('.partial.iso')
        if temporary.exists():
            temporary.unlink()
        run([tool(runtime, 'dolphin-tool'), 'convert', '-i', path, '-o', temporary, '-f', 'iso'], log, code=20)
        inspect_iso(temporary)
        temporary.replace(output)
    return output


def compiler_environment(runtime):
    env = os.environ.copy()
    tools = runtime.parent / 'tools'
    paths = [p for p in [tools / 'llvm-mingw/bin', tools / 'cmake/bin', tools / 'ninja'] if p.is_dir()]
    env['PATH'] = os.pathsep.join([*(str(p) for p in paths), env.get('PATH', '')])
    env['CMAKE_NINJA_FORCE_RESPONSE_FILE'] = '1'
    env['NINJA_STATUS'] = '[%f/%t] '
    cmake = shutil.which('cmake', path=env['PATH'])
    if not cmake or not shutil.which('ninja', path=env['PATH']):
        raise SetupError('CMake and Ninja are required for local recompilation.')
    compiler = next((shutil.which(name, path=env['PATH']) for name in ['clang', 'gcc', 'cl'] if shutil.which(name, path=env['PATH'])), None)
    if not compiler:
        raise SetupError('A C compiler is required for local recompilation.')
    return env, cmake, compiler


def supported_profile(game_id, revision):
    builds = json.loads((ROOT / 'supported-builds.json').read_text(encoding='utf-8'))['builds']
    return next((build for build in builds if (build['game_id'], build['revision']) == (game_id, revision)), None)


def verify_extraction(extracted, dol_sha256, rel_layout):
    dol = extracted / 'sys/main.dol'
    if not file_matches(dol, dol_sha256):
        raise DiscError('Extracted executable does not match the selected disc.')
    if rel_layout:
        rel = extracted / rel_layout['path']
        if not file_matches(rel, rel_layout['sha256']):
            raise DiscError('Extracted game module does not match the verified revision.')


def extraction_ready(extracted, dol_sha256, rel_layout):
    try:
        verify_extraction(extracted, dol_sha256, rel_layout)
    except (FileNotFoundError, DiscError):
        return False
    return True


def extract_disc(iso, disc, build, runtime, log, rel_layout, *, cached_extraction=None):
    if cached_extraction is not None and extraction_ready(cached_extraction, disc.dol_sha256, rel_layout):
        return cached_extraction
    extracted = build / f'disc{disc.number + 1}'
    if extraction_ready(extracted, disc.dol_sha256, rel_layout):
        return extracted
    build.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f'{extracted.name}-', dir=build) as temp_dir:
        staging = Path(temp_dir) / 'fresh'
        staging.mkdir()
        run([tool(runtime, 'dolrecomp'), 'extract', iso, staging], log, code=20)
        verify_extraction(staging, disc.dol_sha256, rel_layout)
        previous = Path(temp_dir) / 'previous'
        if extracted.exists():
            extracted.rename(previous)
        try:
            staging.rename(extracted)
        except OSError:
            if previous.exists():
                previous.rename(extracted)
            raise
    return extracted


def native_module_ready(module, *, allow_legacy=False):
    if not module.is_file() or module.stat().st_size == 0:
        return False
    try:
        marker = module.with_name('link.complete').read_text(encoding='utf-8')
        if allow_legacy and not marker:
            return True
        expected = json.loads(marker)
    except (FileNotFoundError, ValueError):
        return False
    return isinstance(expected, str) and digest(module) == expected


@contextmanager
def compilation_workspace(module_build, generated_parent):
    # Reserve room for CMake's nested compiler probe and Ninja's .obj.rsp paths.
    if os.name != 'nt':
        yield module_build, generated_parent
        return
    max_build_path = 150
    configured_temp = Path(tempfile.gettempdir())
    if all(windows_path_length(path) <= max_build_path
           for path in (module_build, generated_parent, configured_temp)):
        yield module_build, generated_parent
        return

    # RecompLauncher puts TEMP inside the installation during setup. Keep using it
    # when it fits, and use the user's Windows temp folder for deep libraries.
    user_temp = user_data_directory().parent / 'Temp'
    with ExitStack() as cleanup:
        for root in dict.fromkeys((configured_temp, user_temp)):
            if windows_path_length(root / 'tsb-xxxxxxxx' / 'source') > max_build_path:
                continue
            try:
                directory = cleanup.enter_context(tempfile.TemporaryDirectory(prefix='tsb-', dir=root))
            except OSError:
                continue
            scratch = Path(directory)
            yield scratch / 'build', scratch / 'source'
            return

    raise SetupError('No writable temporary folder with a short enough path is available for the native build. '
                     'Move the game to a shorter library path or free space in your Windows temp folder.', 22)


def build_disc(iso, disc, build, runtime, env, cmake, compiler, log, *, rel_layout=None,
               experimental_rel=False, cached_extraction=None):
    extracted = extract_disc(iso, disc, build, runtime, log, rel_layout,
                             cached_extraction=cached_extraction)
    dol = extracted / 'sys/main.dol'
    module_build = build / 'modules' / disc.dol_sha256[:16]
    suffix = '.dll' if os.name == 'nt' else ('.dylib' if sys.platform == 'darwin' else '.so')
    module = module_build / f'g{disc.game_id}_recomp{suffix}'
    module_ready = module_build / 'link.complete'
    if native_module_ready(module):
        return extracted, module
    # Clear any stale completion record before regenerating the module.
    module_ready.unlink(missing_ok=True)
    module.unlink(missing_ok=True)
    with compilation_workspace(module_build, build / 'generated' / disc.dol_sha256[:16]) as (build_dir, source_dir):
        output = build_dir / module.name
        build_env = env
        if build_dir != module_build:
            scratch = str(build_dir.parent)
            build_env = {**env, 'TMPDIR': scratch, 'TEMP': scratch, 'TMP': scratch}
        compile_module(dol, output, source_dir, disc, runtime, build_env, cmake, compiler, log,
                       rel_layout=rel_layout if experimental_rel else None)
        if output != module:
            # The temporary directory and the cache can be on different volumes.
            module_build.mkdir(parents=True, exist_ok=True)
            partial = module.with_suffix('.partial')
            try:
                shutil.copyfile(output, partial)
                partial.replace(module)
            finally:
                partial.unlink(missing_ok=True)
    atomic_json(module_ready, digest(module))
    return extracted, module


def compile_module(dol, module, generated_parent, disc, runtime, env, cmake, compiler, log, *, rel_layout):
    compiler_input = dol
    recompiler_options = ['--gamecube']
    if rel_layout is not None:
        compiler_input = generated_parent / 'linked.dol'
        compiler_input.parent.mkdir(parents=True, exist_ok=True)
        compiler_input.write_bytes(link_rel_image(
            dol.read_bytes(), (dol.parents[1] / rel_layout['path']).read_bytes(),
            load_address=int(rel_layout['load_address'], 16),
            bss_address=int(rel_layout['bss_address'], 16)))
        recompiler_options += ['--cpu', 'gekko']
    run([tool(runtime, 'dolrecomp'), *recompiler_options, compiler_input, generated_parent], log, env=env)
    generated = generated_parent / 'generated'
    shutil.copy2(compiler_input, generated / 'main.dol')
    smc = generated / 'generated_smc.txt'
    if not smc.exists():
        smc.touch()
    sdk = runtime / 'sdk'
    module_build = module.parent
    run([cmake, '-S', sdk / 'module-template', '-B', module_build, '-G', 'Ninja',
         '-DCMAKE_BUILD_TYPE=Release', f'-DCMAKE_C_COMPILER={compiler}',
         f'-DPython3_EXECUTABLE={sys.executable}', f'-DGAME_ID={disc.game_id}',
         f'-DGENERATED_DIR={generated}', f'-DGXRUNTIME_DIR={sdk / "GXRuntime"}',
         f'-DCHASSIS_ABI_DIR={sdk / "Source/Core/Core/PowerPC/StaticRecomp"}'], log, env=env)

    compiler_crashed = False
    reported_progress = 0.22 + disc.number * 0.36

    def report_compilation(line):
        nonlocal compiler_crashed, reported_progress
        if re.match(r'^clang(?:-\d+)?(?:\.exe)?: error: clang frontend command failed due to signal\b', line):
            compiler_crashed = True
        match = re.match(r'^\[(\d+)/([1-9]\d*)\] (?:Building C object|Linking C shared)', line)
        if match:
            finished, total = (int(value) for value in match.groups())
            reported_progress = max(reported_progress, 0.22 + disc.number * 0.36 + 0.28 * finished / total)
            progress(reported_progress,
                     f'Compiling native module ({finished}/{total} steps)')

    build_command = [cmake, '--build', module_build, '-j']
    try:
        run([*build_command, str(min(8, os.cpu_count() or 2))], log, env=env, on_line=report_compilation)
    except SetupError:
        if not compiler_crashed:
            raise
        # Ninja can reuse the completed objects after a transient Clang crash.
        log.write('Clang crashed during compilation. Retrying the remaining build with one job.\n')
        progress(reported_progress, 'Retrying native compilation after a compiler crash')
        run([*build_command, '1'], log, env=env, on_line=report_compilation)
    if not module.is_file() or module.stat().st_size == 0:
        raise SetupError('The compiler did not produce the expected native module.', 22)


def reusable_disc_roots(data, record, identity):
    try:
        previous = record['identity']
        discs = record['discs']
        if len(discs) != 2 or any(previous[key] != identity[key] for key in ('format', 'recompiler', 'discs')):
            return {}
    except (KeyError, TypeError):
        return {}

    builds = data / 'cache' / 'builds'
    roots = {}
    for index, (entry, expected) in enumerate(zip(discs, identity['discs'])):
        try:
            root = (data / entry['root']).resolve()
            if (entry['iso_sha256'] == expected and root.parent.parent == builds
                    and root.name == f'disc{index + 1}'):
                roots[index] = root
        except (KeyError, TypeError, OSError, ValueError):
            continue
    return roots


def prepared_build_ready(data, record, identity, discs, rel_layout):
    if not record:
        return False
    # Older format 3 records contain a runner hash. The module is built from
    # the SDK (including the ABI), the recompiler and the other pinned inputs.
    cached_identity = {key: value for key, value in record.get('identity', {}).items()
                       if key != 'runner'}
    if cached_identity != identity:
        return False
    roots = reusable_disc_roots(data, record, identity)
    if len(roots) != len(discs):
        return False
    modules = set()
    for index, (entry, disc) in enumerate(zip(record['discs'], discs)):
        if (data / entry['dol'] != data / entry['root'] / 'sys/main.dol'
                or entry['metadata']['dol_sha256'] != disc.dol_sha256
                or not extraction_ready(roots[index], disc.dol_sha256, rel_layout)):
            return False
        module = (data / entry['module']).resolve()
        if not module.is_relative_to(data / 'cache' / 'builds'):
            return False
        modules.add(module)
    return all(native_module_ready(module) for module in modules)


def create_content_folders(user, *, log=None):
    directories = ('Load/Textures/GGSEA4', 'Load/DynamicInputTextures/GGSEA4',
                   'Load/GraphicMods/GGSEA4', 'GameSettings', 'Mods',
                   *(f'Load/ControllerPrompts/{family}/GGSEA4'
                     for family in dolphin_texture_pack.PROMPT_FAMILIES))
    for directory in directories:
        try:
            (user / directory).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            if log is None:
                raise
            log.write(f'Could not create local content folder {directory}. {exc}\n')


def prepare(args, runtime, data, log):
    if not args.disc1 or not args.disc2:
        raise DiscError('Both --disc1 and --disc2 are required for setup.')
    cache = data / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    iso1 = normalize_disc(args.disc1, cache, runtime, log)
    iso2 = normalize_disc(args.disc2, cache, runtime, log)
    first, second = inspect_iso(iso1), inspect_iso(iso2)
    validate_pair(first, second)
    progress(0.12, 'Validated matching Disc 1 and Disc 2 headers')
    if args.inspect:
        print(json.dumps({'disc1': first.record(), 'disc2': second.record()}, indent=2))
        return
    env, cmake, compiler = compiler_environment(runtime)
    # Hash full content, not only main.dol: two images with different assets
    # must never share a prepared extraction or a completed-build marker.
    disc_hashes = [digest(iso1), digest(iso2)]
    profile = supported_profile(first.game_id, first.revision)
    if not profile:
        raise DiscError('This development build currently supports only the reference USA revision 0 pair.')
    if any(disc.dol_sha256 != profile['dol_sha256'] for disc in [first, second]):
        raise DiscError('The executable differs from the supported USA revision 0 build.')
    if disc_hashes != [entry['sha256'] for entry in profile['discs']]:
        raise DiscError('A disc differs from the supported reference dump. See supported-builds.json.')
    create_content_folders(data / 'user', log=log)
    rel_layout = profile['rel']
    codegen = {'DOLRECOMP_C_CHUNK_INSTRUCTIONS': '4096' if args.experimental_rel else '1024',
               'DOLRECOMP_DISPATCH_LOOKUP': 'linear'}
    env.update(codegen)
    identity = {'format': BUILD_FORMAT, 'discs': disc_hashes,
                'runtime': digest(runtime / 'dependencies.lock.json'),
                'sdk': sdk_digest(runtime / 'sdk'),
                'recompiler': digest(tool(runtime, 'dolrecomp')),
                'host': platform.machine(), 'compiler': compiler, 'codegen': codegen}
    if args.experimental_rel:
        identity['rel'] = rel_layout
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:32]
    build = cache / 'builds' / key
    completed = build / 'prepared.json'
    selected = data / 'prepared.json'
    record = read_prepared_record(completed)
    previous = read_prepared_record(selected)
    for candidate in (record, previous):
        if prepared_build_ready(data, candidate, identity, (first, second), rel_layout):
            if candidate is previous and candidate != record:
                atomic_json(completed, candidate)
            atomic_json(selected, candidate)
            progress(1, 'Already built')
            return
    # An SDK or compiler update may require a new DLL. Extracted disc data
    # can still be shared when the disc and extractor identities match.
    cached_roots = reusable_disc_roots(data, record or previous, identity)
    results = []
    for index, (iso, disc) in enumerate([(iso1, first), (iso2, second)]):
        progress(0.18 + index * 0.36, f'Extracting and compiling Disc {index + 1}')
        extracted, module = build_disc(iso, disc, build, runtime, env, cmake, compiler, log,
                                       rel_layout=rel_layout, experimental_rel=args.experimental_rel,
                                       cached_extraction=cached_roots.get(index))
        results.append({'root': extracted.relative_to(data).as_posix(),
                        'dol': (extracted / 'sys/main.dol').relative_to(data).as_posix(),
                        'module': module.relative_to(data).as_posix(),
                        'metadata': disc.record(), 'iso_sha256': disc_hashes[index]})
    record = {'identity': identity, 'discs': results}
    atomic_json(completed, record)
    # The previously working build remains selected until both discs succeed.
    atomic_json(selected, record)
    progress(1, 'Native modules built; gameplay compatibility still needs testing')


def mark_setup_for_repair(prepared):
    # RecompLauncher uses this marker to reopen Easy Setup on the next Play.
    prepared.replace(prepared.with_name('prepared.needs-repair.json'))
    raise SetupError('Cached Twin Snakes files are missing or damaged. Run setup again to repair them.', 27)


def read_player_settings(text):
    settings = {}
    for line in text.splitlines():
        key, separator, value = line.partition('=')
        if separator and not key.lstrip().startswith(('#', ';')):
            name = key.strip().lower()
            settings['backend' if name == 'graphics_backend' else name] = value.strip()
    return settings


def read_prompt_style(data):
    config = data / 'user/config.ini'
    if not config.is_file():
        return 'auto'
    return read_player_settings(config.read_text(encoding='utf-8-sig', errors='replace')).get(
        'prompt_style', 'auto').lower()


def configure_presence(config, *, client_id, enabled):
    if client_id is not None and not discord_presence.valid_application_id(client_id):
        raise SetupError('Use the numeric Application ID from the Discord Developer Portal.')
    config.parent.mkdir(parents=True, exist_ok=True)
    previous = config.read_text(encoding='utf-8-sig') if config.is_file() else DEFAULT_PLAYER_CONFIG
    changes = {}
    if client_id is not None:
        changes['discord_application_id'] = client_id
    if enabled is not None:
        if enabled and not discord_presence.configured_application_id(
                read_player_settings(previous) | changes):
            raise SetupError('Set a Discord Application ID with --discord-application-id first.')
        changes['discord_presence'] = 'true' if enabled else 'false'
    retained = [line for line in previous.splitlines()
                if line.partition('=')[0].strip().lower() not in changes]
    updated = '\n'.join([*retained, *(f'{key}={value}' for key, value in changes.items())]) + '\n'
    with tempfile.TemporaryDirectory(dir=config.parent) as directory:
        temporary = Path(directory) / config.name
        temporary.write_text(updated, encoding='utf-8', newline='\n')
        temporary.replace(config)


def temporal_environment(data, runtime, preview, env):
    if not (runtime / 'amd_fidelityfx_vk.dll').is_file():
        raise TemporalSetupError('The temporal runtime is missing its FidelityFX Vulkan provider. '
                                 'Build the preview as described in docs/BUILDING.md.')
    output = data / 'logs/temporal-preview'
    try:
        output.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise TemporalSetupError(f'Cannot create the temporal preview directory. {exc}') from exc
    return env | {'TWIN_SNAKES_FSR_PROBE_DIR': str(output), 'TWIN_SNAKES_FSR_PROBE_LIVE': '1',
                  'TWIN_SNAKES_TEMPORAL_MODE': preview}


def play(args, runtime, data, log):
    prepared = data / 'prepared.json'
    if not prepared.is_file():
        raise DiscError('Setup is required. Select both discs with --prepare first.')
    record = read_prepared_record(prepared)
    if record is None or args.boot_disc > len(record['discs']):
        mark_setup_for_repair(prepared)
    discs = record['discs']
    entry = discs[args.boot_disc - 1]
    metadata = entry['metadata']
    profile = supported_profile(metadata.get('game_id'), metadata.get('revision'))
    rel_layout = profile['rel'] if profile else None
    # Check the executable and gameplay module on both discs before launching.
    boot_files_ready = all(data / disc['dol'] == data / disc['root'] / 'sys/main.dol'
                           and extraction_ready(data / disc['root'], disc['metadata']['dol_sha256'], rel_layout)
                           for disc in discs)
    modules_ready = args.allow_interpreter or all(native_module_ready(module, allow_legacy=True)
                                                  for module in {data / disc['module'] for disc in discs})
    if not (boot_files_ready and modules_ready):
        mark_setup_for_repair(prepared)
    user = data / 'user'
    user.mkdir(exist_ok=True)
    create_content_folders(user, log=log)
    config = user / 'config.ini'
    if not config.exists():
        config.write_text(DEFAULT_PLAYER_CONFIG, encoding='utf-8')
    config_text = config.read_text(encoding='utf-8-sig', errors='replace')
    player_settings = read_player_settings(config_text)
    preview_script = ROOT / 'scripts' / 'preview_session.py'
    high_refresh = getattr(args, 'high_refresh_preview', False) or (
        player_settings.get('high_refresh_preview') == 'on' and sys.platform == 'win32'
        and not args.allow_interpreter and (not args.headless or args.automation_dir)
        and preview_script.is_file() and (runtime / 'preview').is_dir())
    if (sys.platform == 'win32' and not args.automation_dir and not args.headless
            and player_settings.get('mods_menu', '').lower() in {'true', '1', 'on'}):
        import mods_menu
        if not mods_menu.show(user, pick_mod_zip, install_mod, atomic_json,
                              player_settings.get('prompt_style', 'auto').lower()):
            return
    explicit_preview = getattr(args, 'temporal_preview', None)
    preview = explicit_preview
    temporal_report = {}
    default_backend = read_player_settings(DEFAULT_PLAYER_CONFIG)['backend'].lower()
    backend = player_settings.get('backend', default_backend).lower()
    automatic_graphics = sys.platform == 'win32' and backend == 'auto'
    if preview is None and sys.platform == 'win32':
        requested = player_settings.get('temporal_mode', '').lower()
        if requested in {'fsr', 'dlss', 'dlaa'}:
            temporal_report['requested_temporal_preview'] = requested
            required = ['moderngekko-fsr-probe.exe', 'amd_fidelityfx_vk.dll']
            if requested in {'dlss', 'dlaa'}:
                required += ['tsb-dlss-probe.dll', 'nvngx_dlss.dll']
            if backend not in {'auto', 'vulkan'}:
                temporal_report['temporal_startup_fallback'] = 'unsupported_backend'
                log.write(f'Temporal preview {requested} requires Vulkan. Using original rendering.\n')
            elif all((runtime / name).is_file() for name in required):
                preview = requested
            else:
                temporal_report['temporal_startup_fallback'] = 'missing_provider'
                log.write(f'Temporal preview {requested} is unavailable in this installation. '
                          'Using original rendering.\n')
    command = ['--game', data / entry['root'],
               '--module', data / entry['module'], '--user-dir', user,
               '--title', 'Twin Snakes Recomp']
    if player_settings.get('native_mods', '').lower() in {'0', 'false', 'off'}:
        command.append('--no-mods')
    if args.allow_interpreter:
        command.append('--allow-interpreter')
    if args.headless:
        command.append('--headless')
    if args.automation_dir:
        command += ['--automation-dir', args.automation_dir.resolve()]
    env = os.environ.copy()
    env['TWIN_SNAKES_PROMPT_STYLE'] = player_settings.get('prompt_style', 'auto').lower()
    vulkan_readback_wait = player_settings.get('vulkan_resource_submit_wait', '').lower()
    if vulkan_readback_wait in {'true', 'false'}:
        env['TWIN_SNAKES_VULKAN_RESOURCE_SUBMIT_WAIT'] = '1' if vulkan_readback_wait == 'true' else '0'
    env.pop('MODERNGEKKO_ALTERNATE_DISC', None)
    env.pop('STATICRECOMP_PROFILE_FALLBACK_RANGES', None)
    if (profile and metadata['dol_sha256'] == profile['dol_sha256']
            and not args.allow_interpreter and 'rel' not in record.get('identity', {})):
        jit_ranges = []
        if args.experimental_vector_routing:
            jit_ranges.extend(profile.get('jit_vector_math_ranges', ()))
        if args.experimental_cache_loops:
            jit_ranges.extend(profile.get('jit_cache_loop_ranges', ()))
        if jit_ranges:
            env['STATICRECOMP_PROFILE_FALLBACK_RANGES'] = ','.join(jit_ranges)
    if len(discs) == 2:
        env['MODERNGEKKO_ALTERNATE_DISC'] = str(data / discs[2 - args.boot_disc]['dol'])

    def launch(*, presence_id=None, status_dir=None):
        arguments = [*command, '--status-dir', status_dir] if status_dir else command
        options = dict(code=25, runtime_diagnostics=True, presence_id=presence_id)
        if high_refresh:
            # RecompLauncher stores the legacy 720p preset for the 2x framebuffer.
            resolution = player_settings.get('resolution', '640x528')
            scale = {'640x528': 1, '1280x720': 2, '1280x1056': 2}.get(resolution)
            launch_high_refresh = (backend in {'auto', 'vulkan', 'd3d'} and not preview
                                   and profile and metadata.get('game_id') == 'GGSEA4'
                                   and metadata.get('revision') == 0 and len(discs) == 2
                                   and all(d['metadata'].get(k) == profile[k] for d in discs
                                           for k in ('game_id', 'revision', 'dol_sha256'))
                                   and scale is not None)
            if launch_high_refresh:
                show_fps = player_settings.get('show_fps_in_title', 'true').lower() not in {
                    'false', '0', 'off', 'no'
                }
                with ExitStack() as resources:
                    try:
                        scripts = str(preview_script.parent)
                        if scripts not in sys.path:
                            sys.path.insert(0, scripts)
                        from preview_session import PreviewDisplayStartupError, PreviewSession
                        session = resources.enter_context(PreviewSession(
                            runtime / 'preview', data / entry['root'], metadata['game_id'], env, log,
                            neutral_input=getattr(args, 'neutral_preview_input', False),
                            scale=scale, shader_cache=user / 'Cache' / 'PreviewShaders',
                            control=(args.automation_dir.resolve() if args.automation_dir else
                                     Path(status_dir) if status_dir else None), hidden=args.headless,
                            monitor_config=user / 'Config' / 'Dolphin.ini',
                            graphics_config=user / 'Config' / 'GFX.ini',
                            show_fps=show_fps,
                            fullscreen=player_settings.get('fullscreen', 'auto')))
                    except (ImportError, OSError, ValueError, subprocess.SubprocessError) as exc:
                        if getattr(args, 'neutral_preview_input', False):
                            raise SetupError(f'Neutral preview unavailable. {exc}') from exc
                        log.write(f'High refresh unavailable. {exc} Using original rendering.\n')
                    else:
                        rendering = list(command)
                        if not args.headless:
                            rendering.append('--headless')
                        if not args.automation_dir:
                            rendering.extend(['--automation-dir', session.control])
                        preview_backend = 'D3D' if backend == 'd3d' else 'Vulkan'
                        try:
                            run_player([session.producer, *rendering, '--graphics', preview_backend], log,
                                       env=session.env, automatic_graphics=False,
                                       supervise=session.wait, **options)
                        except (GraphicsStartupError, RuntimeLoaderError, PreviewDisplayStartupError) as exc:
                            if getattr(args, 'neutral_preview_input', False):
                                raise
                            log.write(f'High-refresh renderer could not start. {exc} Using original rendering.\n')
                            log.flush()
                        else:
                            return
            else:
                log.write('High refresh requires the USA rev 0 pair, 1x or 2x, Vulkan or Direct3D 11, and no temporal preview.\n')
            if getattr(args, 'neutral_preview_input', False):
                raise SetupError('Neutral input requires a working high-refresh preview session.')
        if preview:
            try:
                preview_env = temporal_environment(data, runtime, preview, env)
                run_player([tool(runtime, 'moderngekko-fsr-probe'), *arguments, '--graphics', 'Vulkan'],
                           log, env=preview_env, automatic_graphics=False, **options)
                return
            except (GraphicsStartupError, RuntimeLoaderError, TemporalSetupError) as exc:
                if explicit_preview:
                    raise
                # Report only fixed categories. Setup exceptions can include private paths.
                temporal_report['temporal_startup_fallback'] = (
                    'preview_setup' if isinstance(exc, TemporalSetupError) else
                    'runtime_loader' if isinstance(exc, RuntimeLoaderError) else 'graphics_startup')
                log.write(f'Temporal preview {preview} could not start. {exc} Trying original rendering.\n')
                log.flush()
        run_player([tool(runtime, 'moderngekko-run'), *arguments], log, env=env,
                   automatic_graphics=automatic_graphics, **options)

    # Distinct package folders have distinct data locks and can share this desktop.
    player_lock = nullcontext() if args.headless else file_lock(
        user_data_directory() / 'player.lock', 'Twin Snakes is already running.')
    with player_lock:
        if args.automation_dir or args.headless:
            launch()
            return

        presence_id = discord_presence.application_id(player_settings)
        if presence_id is None and discord_presence.enabled(player_settings):
            log.write('[discord] Rich Presence needs a registered Discord Application ID. '
                      'Set it with --discord-application-id.\n')
            log.flush()
        settings = performance_report.report_settings(config_text, default_backend=default_backend)
        if not settings.pop('enabled'):
            launch(presence_id=presence_id)
            return
        if explicit_preview:
            settings['requested_backend'] = 'Vulkan'
            temporal_report['requested_temporal_preview'] = explicit_preview

        graphics_settings = performance_report.requested_graphics_settings(user / 'Config/GFX.ini')
        if graphics_settings:
            settings['requested_graphics_settings'] = graphics_settings

        core_settings = performance_report.requested_core_settings(user / 'Config/Dolphin.ini')
        if core_settings:
            settings['requested_core_settings'] = core_settings

        with tempfile.TemporaryDirectory(prefix='two-snakes-performance-') as directory:
            stop = Event()
            samples = performance_report.new_sample_buffer()
            output_start = log.tell()
            collector = Thread(target=performance_report.collect,
                               args=(Path(directory) / 'status.txt', samples, stop))
            collector.start()
            completed = False
            try:
                launch(presence_id=presence_id, status_dir=directory)
                completed = True
            finally:
                stop.set()
                collector.join()
                try:
                    events = performance_report.display_events(log, output_start)
                    if events:
                        settings['display_events'] = events
                    atomic_json(data / 'logs/performance-report.json', {
                        'format': 1, 'boot_disc': args.boot_disc, 'exited_normally': completed,
                        **settings, **temporal_report, **performance_report.host_info(),
                        **performance_report.summarize(samples),
                    })
                except OSError as exc:
                    log.write(f'Could not write performance report: {exc}\n')


@contextmanager
def session_log(logs):
    logs.mkdir(exist_ok=True)
    previous = sorted(logs.glob('session-*.log'))
    stamp = time.time_ns()
    # Multiple launches can share a Windows clock tick. Keep numeric names in order.
    for old in reversed(previous):
        suffix = old.stem.removeprefix('session-')
        if suffix.isdecimal() and len(suffix) == len(str(stamp)):
            stamp = max(stamp, int(suffix) + 1)
            break
    path = logs / f'session-{stamp}.log'
    log = path.open('x', encoding='utf-8')
    try:
        with log:
            yield log
    finally:
        # Leaving the Mods menu without playing must not displace gameplay logs.
        if path.stat().st_size == 0:
            path.unlink()
        else:
            for old in previous[:-4]:
                old.unlink(missing_ok=True)


def main():
    if os.environ.get('RECOMPLAUNCHER') == '1':
        # RecompLauncher reads the setup pipes as UTF-8, including filenames in progress messages.
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.reconfigure(encoding='utf-8', errors='backslashreplace')

    parser = argparse.ArgumentParser(description='Twin Snakes Recomp development setup and player')
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--experimental-rel', action='store_true',
                        help='Compile the gameplay module along with the boot executable')
    parser.add_argument('--experimental-cache-loops', action='store_true',
                        help='Test JIT routing for the verified boot module cache loops when playing')
    parser.add_argument('--experimental-vector-routing', action='store_true',
                        help='Test JIT routing for the verified boot module vector routines when playing')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--inspect', action='store_true')
    action.add_argument('--settings', action='store_true',
                        help='Open the Windows controller remapping menu')
    action.add_argument('--user-content', action='store_true',
                        help='Open the Windows folder for local textures, mods and game settings')
    action.add_argument('--import-texture-pack', nargs='?', const='', metavar='PATH',
                        help='Import a Dolphin texture folder or ZIP for the selected installation')
    parser.add_argument('--prompt-family', choices=dolphin_texture_pack.PROMPT_FAMILIES,
                        help='Install the imported texture pack for one controller prompt family')
    action.add_argument('--import-input-texture-pack', nargs='?', const='', metavar='PATH',
                        help='Import a Dolphin Dynamic Input Textures folder or ZIP for the selected installation')
    action.add_argument('--import-graphics-mod', nargs='?', const='', metavar='PATH',
                        help='Import a Dolphin graphics mod folder or ZIP for the selected installation')
    parser.add_argument('--discord-application-id', metavar='ID')
    parser.add_argument('--discord-presence', choices=['on', 'off'])
    parser.add_argument('--disc1', type=Path)
    parser.add_argument('--disc2', type=Path)
    parser.add_argument('--data', type=Path)
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--temporal-preview', choices=['fsr', 'dlss', 'dlaa'],
                        help='Play with a locally built Windows Vulkan temporal runtime')
    local_preview = ROOT / 'scripts/preview_session.py'
    if local_preview.is_file():
        parser.add_argument('--neutral-preview-input', action='store_true',
                            help='Hold the first controller neutral during headless preview timing checks')
        parser.add_argument('--high-refresh-preview', action='store_true',
                            help='Use locally staged high-refresh components for this session')
    parser.add_argument('--boot-disc', type=int, choices=[1, 2], default=1)
    parser.add_argument('--allow-interpreter', action='store_true', help='Diagnostic fallback; not proof of native execution')
    parser.add_argument('--headless', action='store_true')
    parser.add_argument('--automation-dir', type=Path)
    parser.add_argument('--gui', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if getattr(args, 'neutral_preview_input', False) and not (
            args.high_refresh_preview and args.headless and args.automation_dir):
        parser.error('--neutral-preview-input requires --high-refresh-preview --headless --automation-dir')
    if args.prompt_family and args.import_texture_pack is None:
        parser.error('--prompt-family requires --import-texture-pack')
    configuring_presence = args.discord_application_id is not None or args.discord_presence is not None
    imports = (('graphics', args.import_graphics_mod), ('input', args.import_input_texture_pack),
               ('texture', args.import_texture_pack))
    import_kind, content = next(((key, value) for key, value in imports if value is not None), (None, None))
    player_action = args.settings or args.user_content or content is not None
    if (configuring_presence or player_action) and (args.prepare or args.inspect):
        parser.error('Use player settings separately from disc setup and inspection')
    if configuring_presence and player_action:
        parser.error('Use Discord setup separately from other player settings')
    if getattr(args, 'high_refresh_preview', False):
        if (os.name != 'nt' or args.prepare or args.inspect or args.temporal_preview or args.allow_interpreter
                or player_action or configuring_presence or (args.headless and not args.automation_dir)):
            parser.error('Use --high-refresh-preview for Windows native play or supervised headless testing')
    if args.temporal_preview and (os.name != 'nt' or args.prepare or args.inspect
                                 or player_action or configuring_presence):
        parser.error('--temporal-preview is available when playing on Windows')
    if args.experimental_rel and not args.prepare:
        parser.error('--experimental-rel requires --prepare')
    data = (args.data or default_data()).resolve()
    runtime = (args.runtime or (ROOT / 'runtime' if (ROOT / 'runtime').is_dir() else ROOT / '.local/runtime')).resolve()
    try:
        with file_lock(data / 'session.lock', 'This installation is already building or running.'):
            if configuring_presence:
                configure_presence(data / 'user/config.ini', client_id=args.discord_application_id,
                                   enabled=None if args.discord_presence is None else args.discord_presence == 'on')
                return 0
            if content is not None:
                pack = Path(content).resolve() if content else pick_mod_zip(import_kind)
                if pack is None:
                    return 26
                try:
                    message, setting = install_mod(import_kind, pack, data / 'user', args.prompt_family)
                except (OSError, ValueError) as exc:
                    raise SetupError(str(exc)) from exc
                print(message, flush=True)
                if not content:
                    import mods_menu
                    mods_menu.imported(message, setting)
                return 0
            if args.user_content:
                if os.name != 'nt':
                    raise SetupError('Open the user directory in your file manager.')
                user = data / 'user'
                create_content_folders(user)
                os.startfile(user)
                return 0
            with session_log(data / 'logs') as log:
                if args.settings:
                    if os.name != 'nt':
                        raise SetupError('The controls menu is available on Windows.')
                    run([tool(runtime, 'moderngekko-run'), '--player-settings',
                         '--user-dir', data / 'user'], log,
                        env={**os.environ, 'TWIN_SNAKES_PROMPT_STYLE': read_prompt_style(data)})
                    return 0
                if args.prepare or args.inspect:
                    prepare(args, runtime, data, log)
                elif args.gui and not (data / 'prepared.json').is_file():
                    if os.name != 'nt':
                        raise SetupError('Use --prepare with both disc paths on this platform.')
                    args.disc1, args.disc2 = pick_disc(1), pick_disc(2)
                    prepare(args, runtime, data, log)
                if not args.prepare and not args.inspect:
                    play(args, runtime, data, log)
        return 0
    except (DiscError, FileNotFoundError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        if args.gui and os.name == 'nt':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), 'Twin Snakes Recomp', 0x10)
        return 20
    except SetupError as exc:
        print(f'Error: {exc}', file=sys.stderr)
        if (args.gui or content == '') and os.name == 'nt' and exc.code != 26:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), 'Twin Snakes Recomp', 0x10)
        return exc.code
    except (OSError, ValueError, KeyError) as exc:
        print(f'Setup error: {exc}', file=sys.stderr)
        return 21


if __name__ == '__main__':
    raise SystemExit(main())
