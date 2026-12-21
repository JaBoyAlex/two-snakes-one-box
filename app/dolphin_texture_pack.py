"""Import Dolphin texture packs into the profile's existing texture loader."""
from contextlib import contextmanager
from copy import copy
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile, ZipInfo


GAME_ID = 'GGSEA4'
REGION_FREE_ID = GAME_ID[:3]
PROMPT_FAMILIES = ('xbox', 'playstation', 'nintendo', 'gamecube', 'keyboard')
MANIFEST_LIMIT = 1024 * 1024
TEXTURE_SUFFIXES = {'.png', '.dds'}
GAME_DIRECTORY_NAME = re.compile(r'GGS(?:[A-Z0-9]{3})?')
TEXTURE_NAME = re.compile(
    r'tex1_[1-9][0-9]*x[1-9][0-9]*(?:_m)?_(?:[a-f0-9]{16}|\$)'
    r'(?:_(?:[a-f0-9]{16}|\$))?_[0-9]+(?:_arb)?(?:_mip[0-9]+)?'
)


class TexturePackError(ValueError):
    pass


def pack_files(root):
    def raise_access_error(error):
        raise error

    for directory, subfolders, files in os.walk(root, onerror=raise_access_error):
        subfolders.sort(key=str.casefold)
        parent = Path(directory)
        relative = parent.relative_to(root).parts
        for name in subfolders + sorted(files, key=str.casefold):
            item = parent / name
            info = item.lstat()
            junction = getattr(info, 'st_reparse_tag', None) == getattr(stat, 'IO_REPARSE_TAG_MOUNT_POINT', -1)
            if stat.S_ISLNK(info.st_mode) or junction:
                raise TexturePackError('The Dolphin pack folder contains a symbolic link or junction.')
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise TexturePackError('The Dolphin pack folder contains a non-regular file.')
            yield item, relative, info


class FolderPack:
    """Read a loose pack through the same member interface as a ZIP."""

    def __init__(self, path):
        self.root = path.resolve(strict=True)
        self.files = {}

        for item, relative, info in pack_files(self.root):
            entry = ZipInfo('/'.join((*relative, item.name)))
            entry.file_size = info.st_size
            self.files[entry] = item

        game_folder = GAME_DIRECTORY_NAME.fullmatch(path.name.upper())
        export_folder = path.name.casefold() in {'textures', 'graphicmods', 'dynamicinputtextures'}
        has_manifest = any(entry.orig_filename == 'manifest.json' for entry in self.files)
        if game_folder and has_manifest:
            # The directory name supplies the region for loose textures.
            # A Resource Pack in a directory with that name still uses its manifest.
            try:
                read_manifest(self, ())
            except TexturePackError:
                has_manifest = False
            else:
                has_manifest = any(entry.orig_filename.startswith('textures/') for entry in self.files)
        if (game_folder or export_folder) and not has_manifest:
            prefixed = {}
            for entry, item in self.files.items():
                member = ZipInfo(f'{path.name}/{entry.orig_filename}')
                member.file_size = entry.file_size
                prefixed[member] = item
            self.files = prefixed

    def infolist(self):
        return list(self.files)

    def open(self, entry):
        path = self.files[entry].resolve(strict=True)
        if not path.is_relative_to(self.root):
            raise TexturePackError('A file in the Dolphin pack folder resolves outside the folder.')
        return path.open('rb')


class WindowsZipPack:
    """Expose slash-separated paths but keep the original ZIP entries for reading."""

    def __init__(self, archive):
        self.archive = archive
        self.entries = []
        self.originals = {}
        for entry in archive.infolist():
            if '\\' in entry.orig_filename:
                member = copy(entry)
                member.orig_filename = entry.orig_filename.replace('\\', '/')
                member.filename = member.orig_filename
                self.originals[member] = entry
                entry = member
            self.entries.append(entry)

    def infolist(self):
        return self.entries

    def open(self, entry):
        # ZipFile checks the local header against the exact central directory name.
        return self.archive.open(self.originals.get(entry, entry))


@contextmanager
def open_pack(path):
    if path.is_dir():
        yield FolderPack(path)
    else:
        with ZipFile(path) as archive:
            if any('\\' in entry.orig_filename for entry in archive.infolist()):
                yield WindowsZipPack(archive)
            else:
                yield archive


def pack_name(path, default):
    return (path.name if path.is_dir() else path.stem).strip(' .') or default


def resource_pack_root(archive):
    entries = archive.infolist()
    manifests = {tuple(entry.orig_filename.split('/')[:-1]) for entry in entries
                 if entry.orig_filename.rsplit('/', 1)[-1] == 'manifest.json'}
    if not manifests:
        return None

    # A loose pack can carry its own metadata beside an explicit Dolphin
    # registration, including at the root of an archive or folder.
    registrations = registered_roots(archive, allow_direct_markers=True)
    candidates = set()
    for root in manifests:
        folded = tuple(part.casefold() for part in root)
        if (not any(GAME_DIRECTORY_NAME.fullmatch(part.upper()) for part in root)
                and not any(folded[:depth] in registrations for depth in range(len(root) + 1))):
            candidates.add(root)
    textures = [tuple(entry.orig_filename.split('/')) for entry in entries
                if not entry.is_dir() and Path(entry.orig_filename).suffix.lower() in TEXTURE_SUFFIXES]
    roots = set()
    for parts in textures:
        for index, component in enumerate(parts[:-2]):
            if component == 'textures' and parts[:index] in candidates:
                roots.add(parts[:index])
    if len(roots) > 1:
        raise TexturePackError('The selected files contain several Dolphin Resource Packs. '
                               'Import each pack separately.')
    root = next(iter(roots), None)
    if root is None and () in candidates:
        # Diagnose an incomplete root pack when no texture layout identifies a pack.
        return ()
    if root is not None:
        prefix = (*root, 'textures')
        for parts in textures:
            if not parts[-1].startswith('tex1_') or parts[:len(prefix)] == prefix:
                continue
            if parts[:len(root)] != root or loose_texture_location(parts, {}) is not None:
                raise TexturePackError('The selected files contain a Dolphin Resource Pack and separate textures. '
                                       'Import them separately.')
    return root


def read_manifest(archive, resource_root):
    path = (*resource_root, 'manifest.json')
    manifest_name = '/'.join(path)
    manifests = [entry for entry in archive.infolist() if entry.orig_filename == manifest_name]
    if len(manifests) != 1 or manifests[0].file_size > MANIFEST_LIMIT:
        raise TexturePackError('The pack needs one Dolphin Resource Pack manifest.json.')
    validate_member(manifests[0], path)
    with archive.open(manifests[0]) as stream:
        try:
            manifest = json.load(stream)
        except (UnicodeError, ValueError) as exc:
            raise TexturePackError('The texture pack manifest is not valid JSON.') from exc
    if not isinstance(manifest, dict) or any(
            not isinstance(manifest.get(key), str) or not manifest[key].strip()
            for key in ('name', 'id', 'version')):
        raise TexturePackError('The texture pack manifest needs a name, ID and version.')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', manifest['id']):
        raise TexturePackError('The texture pack ID must use letters, numbers, underscores or hyphens.')
    if not isinstance(manifest.get('compressed', False), bool):
        raise TexturePackError('The texture pack compressed flag must be true or false.')
    return manifest


def validate_member(entry, parts):
    is_reserved = getattr(ntpath, 'isreserved', lambda name: PureWindowsPath(name).is_reserved())
    if any(not part or part in {'.', '..'} or part.endswith(('.', ' ')) or
           re.search(r'[<>:"\\|?*\x00-\x1f]', part) or is_reserved(part) for part in parts):
        raise TexturePackError('A file in the texture pack has an invalid file path.')
    if stat.S_ISLNK(entry.external_attr >> 16):
        raise TexturePackError('The texture pack contains a symbolic link.')


def registered_roots(archive, *, allow_direct_markers=False, parent=()):
    roots = {}
    for entry in archive.infolist():
        parts = entry.orig_filename.split('/')
        if entry.is_dir():
            continue
        marker = re.fullmatch(r'([A-Z0-9]{3}|[A-Z0-9]{6})\.TXT', parts[-1].upper())
        if marker is None:
            continue
        identifier = marker[1]
        if len(parts) >= 2 and parts[-2].casefold() == 'gameids':
            parents = parts[:-2]
        elif allow_direct_markers and (identifier == 'ALL' or identifier.startswith(REGION_FREE_ID)):
            parents = parts[:-1]
        else:
            continue
        root = tuple(part.casefold() for part in parents)
        if parent and (root[:len(parent)] != parent or len(root) <= len(parent)):
            continue
        region = REGION_FREE_ID if identifier == 'ALL' else identifier
        if region in {GAME_ID, REGION_FREE_ID}:
            validate_member(entry, parts)
        if roots.get(root) not in {GAME_ID, REGION_FREE_ID} or region == GAME_ID:
            roots[root] = region
    return roots


def loose_texture_location(parts, registrations):
    for index in range(len(parts) - 2, -1, -1):
        region = parts[index].upper()
        if GAME_DIRECTORY_NAME.fullmatch(region):
            if region not in {GAME_ID, REGION_FREE_ID}:
                return None
            root = tuple(part.casefold() for part in parts[:index])
            return ('region', root), region, parts[index + 1:]
    return registered_texture_location(parts, registrations)


def registered_texture_location(parts, registrations):
    if not registrations:
        return None
    folded = tuple(part.casefold() for part in parts)
    for length in range(len(parts) - 1, -1, -1):
        root = folded[:length]
        if root in registrations:
            # A separately registered child pack owns its own files.
            region = registrations[root]
            if region in {GAME_ID, REGION_FREE_ID} and folded[length] != 'gameids':
                return ('registration', root), region, parts[length:]
            return None
    return None


def loose_export_root(texture_entries, registrations):
    roots = set()
    compatible = set()
    for _, parts in texture_entries:
        parents = tuple(part.casefold() for part in parts[:-1])
        location = loose_texture_location(parts, registrations)
        # A subdirectory named Textures inside a game or registered pack is its artwork.
        scope = parents[:len(location[0][1])] if location else parents
        index = next((index + 1 for index in range(len(scope) - 1, 0, -1)
                      if scope[index - 1:index + 1] == ('load', 'textures')), None)
        if index is None and 'textures' in scope:
            index = scope.index('textures') + 1
        if index is not None:
            root = scope[:index]
            roots.add(root)
            if location:
                compatible.add(root)
    roots = compatible or roots
    if len(roots) > 1:
        raise TexturePackError('The selected pack contains several Dolphin Textures exports. '
                               'Import each export separately.')
    return next(iter(roots), ())


def texture_members(archive, *, resource_root, compressed):
    regions = {GAME_ID: {}, REGION_FREE_ID: {}}
    registered = {}
    export_registrations = set()
    prefix = (*resource_root, 'textures') if resource_root is not None else ()
    registrations = registered_roots(archive, allow_direct_markers=True,
                                     parent=tuple(part.casefold() for part in prefix))
    texture_entries = [(entry, entry.orig_filename.split('/')) for entry in archive.infolist()
                       if not entry.is_dir() and Path(entry.orig_filename).suffix.lower() in TEXTURE_SUFFIXES]
    export = ()
    flat = False
    if not prefix:
        texture_entries = [(entry, parts) for entry, parts in texture_entries
                           if parts[-1].startswith('tex1_')]
        export = loose_export_root(texture_entries, registrations)
        if texture_entries and not registrations:
            # Loose releases can wrap the files users place inside their game folder.
            enclosure = texture_entries[0][1][:-1]
            flat = (
                all(not GAME_DIRECTORY_NAME.fullmatch(part.upper())
                    and part.casefold() not in {'controllerprompts', 'dynamicinputtextures', 'graphicmods'}
                    for part in enclosure)
                and all(parts[:-1] == enclosure and TEXTURE_NAME.fullmatch(Path(parts[-1]).stem)
                        for _, parts in texture_entries)
            )
    source_root = None
    for entry, parts in texture_entries:
        if prefix:
            relative_parts = parts[len(prefix):]
            if tuple(parts[:len(prefix)]) != prefix or len(relative_parts) < 2:
                continue
            region = relative_parts[0].upper()
            if region in regions:
                files, relative = regions[region], relative_parts[1:]
            elif registered_texture_location(parts, registrations):
                files, relative = registered, relative_parts
            else:
                continue
        else:
            if export and tuple(part.casefold() for part in parts[:len(export)]) != export:
                continue
            if flat:
                files, relative = regions[GAME_ID], parts[-1:]
            else:
                location = loose_texture_location(parts, registrations)
                if location is None:
                    continue
                root, region, relative = location
                if export and root[0] == 'registration':
                    files, relative = registered, parts[len(export):]
                    export_registrations.add(root[1])
                else:
                    if source_root is not None and root != source_root:
                        raise TexturePackError('The selected pack has multiple Twin Snakes texture folders. '
                                               'Import the folder for the version you want separately.')
                    source_root = root
                    files = regions[region]

        validate_member(entry, parts)
        if not compressed and entry.compress_type != ZIP_STORED:
            raise TexturePackError('Compressed textures require the compressed flag in manifest.json.')

        key = tuple(part.casefold() for part in relative)
        if key in files:
            raise TexturePackError('The texture pack contains duplicate texture files.')
        files[key] = (entry, relative)

    region = GAME_ID if regions[GAME_ID] else REGION_FREE_ID
    members = regions[region]
    if not members and not registered:
        raise TexturePackError('Choose a folder or ZIP with Dolphin-named PNG or DDS textures together, '
                               'in a GGSEA4 or GGS folder, or in a folder registered by a gameids marker.')
    if not registered:
        return members.values()
    if not members and len(export_registrations) == 1:
        root, = export_registrations
        return [(entry, entry.orig_filename.split('/')[len(root):]) for entry, _ in registered.values()]
    # Keep the region folder when mixing layouts so named folders stay independent.
    combined = [(entry, (region, *relative)) for entry, relative in members.values()]
    combined.extend(registered.values())
    return combined


def checked_path(root, *parts):
    path = root
    for part in parts:
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_reparse_tag', 0) == getattr(
                stat, 'IO_REPARSE_TAG_MOUNT_POINT', -1):
            raise TexturePackError(f'Cannot manage packs through a link or junction: {path}')
    return path


def pack_root(user, family, enabled):
    base = 'Load' if enabled else 'DisabledPacks'
    if family is None:
        return checked_path(user, base, 'Textures')
    if family == 'dynamic':
        return checked_path(user, base, 'DynamicInputTextures')
    if family not in PROMPT_FAMILIES:
        raise TexturePackError(f'Unknown controller prompt family: {family}')
    return checked_path(user, base, 'ControllerPrompts', family)


def has_name(root, name):
    return root.is_dir() and any(p.name.casefold() == name.casefold() for p in root.iterdir())


def installed_packs(user):
    """Only manage importer folders with a Twin Snakes registration marker."""
    packs = {}
    for family in (None, 'dynamic', *PROMPT_FAMILIES):
        for enabled in (True, False):
            root = pack_root(user, family, enabled)
            if not root.is_dir():
                continue
            for item in root.iterdir():
                if not item.name.startswith('Dolphin - '):
                    continue
                if not checked_path(root, item.name).is_dir():
                    continue
                if not checked_path(item, 'gameids', f'{GAME_ID}.txt').is_file():
                    continue
                if (family, item.name) in packs:
                    raise TexturePackError(f'Both enabled and disabled copies exist for {item.name}.')
                packs[family, item.name] = enabled
    return packs


def toggle_pack(user, key, enabled):
    if not isinstance(enabled, bool) or installed_packs(user).get(key) is not enabled:
        raise TexturePackError('The texture pack list changed. Reopen it and try again.')
    family, name = key
    moves = []

    def prepare_move(kind, folder, *, optional=False):
        source = checked_path(pack_root(user, kind, enabled), folder)
        target = pack_root(user, kind, not enabled)
        if has_name(target, folder):
            raise TexturePackError(f'Another pack already exists at {target / folder}.')
        if optional and not source.exists():
            return
        if not source.is_dir():
            raise TexturePackError(f'Expected a texture folder at {source}.')
        # Reject nested links before returning any files to the renderer.
        for _ in pack_files(source):
            pass
        target.mkdir(parents=True, exist_ok=True)
        moves.append((source, target / folder))

    if family == 'dynamic':
        # The importer reserves this sibling output folder. It only exists after
        # generation. Never use an arbitrary path from a pack's JSON here.
        prepare_move(None, generated_name(name.removeprefix('Dolphin - ')), optional=True)
    prepare_move(family, name)
    completed = []
    try:
        for source, target in moves:
            source.rename(target)
            completed.append((source, target))
    except OSError:
        for source, target in reversed(completed):
            target.rename(source)
        raise


def generated_name(identifier):
    return f'#Generated DIT - {identifier}'


def install(pack_path, user_directory, *, prompt_family=None):
    if prompt_family is not None and prompt_family not in PROMPT_FAMILIES:
        raise TexturePackError(f'Unknown controller prompt family: {prompt_family}')
    texture_root = pack_root(user_directory, prompt_family, True)
    try:
        with open_pack(pack_path) as archive:
            resource_root = resource_pack_root(archive)
            if resource_root is not None:
                manifest = read_manifest(archive, resource_root)
                name, identifier = manifest['name'], manifest['id']
                compressed = manifest.get('compressed', False)
            else:
                name = pack_name(pack_path, 'Texture pack')
                identifier = re.sub(r'[<>:"\\|?*\x00-\x1f]', '-', name)
                compressed = True
            members = texture_members(archive, resource_root=resource_root, compressed=compressed)
            destination = texture_root / f'Dolphin - {identifier.lower()}'
            if has_name(pack_root(user_directory, prompt_family, False), destination.name):
                raise TexturePackError('This pack is disabled. Enable it in Manage texture packs.')
            if has_name(texture_root, destination.name):
                raise TexturePackError(f'This texture pack is already imported at {destination}.')
            texture_root.mkdir(parents=True, exist_ok=True)
            # Stage outside the renderer's texture search and publish only after all writes succeed.
            with tempfile.TemporaryDirectory(prefix='.dolphin-pack-', dir=texture_root.resolve().parent) as folder:
                staged = Path(folder) / 'textures'
                staged.mkdir()
                for entry, relative in members:
                    output = staged.joinpath(*relative)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, output.open('xb') as sink:
                        shutil.copyfileobj(source, sink)
                marker = staged / 'gameids' / f'{GAME_ID}.txt'
                marker.parent.mkdir(exist_ok=True)
                marker.touch(exist_ok=False)
                staged.rename(destination)
    except (BadZipFile, RuntimeError, EOFError) as exc:
        raise TexturePackError('The texture pack ZIP could not be read.') from exc
    return name, destination
