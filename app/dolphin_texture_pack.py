"""Import Dolphin texture ZIPs into the profile's existing texture loader."""
import json
import ntpath
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile


GAME_ID = 'GGSEA4'
REGION_FREE_ID = GAME_ID[:3]
MANIFEST_LIMIT = 1024 * 1024
TEXTURE_NAME = re.compile(
    r'tex1_[1-9][0-9]*x[1-9][0-9]*(?:_m)?_(?:[a-f0-9]{16}|\$)'
    r'(?:_(?:[a-f0-9]{16}|\$))?_[0-9]+(?:_arb)?(?:_mip[0-9]+)?'
)


class TexturePackError(ValueError):
    pass


def read_manifest(archive):
    manifests = [entry for entry in archive.infolist() if entry.orig_filename == 'manifest.json']
    if len(manifests) != 1 or manifests[0].file_size > MANIFEST_LIMIT:
        raise TexturePackError('The pack needs one Dolphin Resource Pack manifest.json.')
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
        if re.fullmatch(r'GGS(?:[A-Z0-9]{3})?', region):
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
        for index in range(len(parents) - 2, -1, -1):
            if parents[index:index + 2] == ('load', 'textures'):
                root = parents[:index + 2]
                roots.add(root)
                if root not in compatible and loose_texture_location(parts, registrations):
                    compatible.add(root)
                break
    roots = compatible or roots
    if len(roots) > 1:
        raise TexturePackError('The ZIP contains several Dolphin Load/Textures exports. '
                               'Import each export in its own ZIP.')
    return next(iter(roots), ())


def texture_members(archive, *, resource_pack, compressed):
    regions = {GAME_ID: {}, REGION_FREE_ID: {}}
    registered = {}
    export_registrations = set()
    registrations = registered_roots(archive, allow_direct_markers=True,
                                     parent=('textures',) if resource_pack else ())
    texture_entries = [(entry, entry.orig_filename.split('/')) for entry in archive.infolist()
                       if not entry.is_dir() and Path(entry.orig_filename).suffix.lower() in {'.png', '.dds'}]
    export = ()
    if not resource_pack:
        texture_entries = [(entry, parts) for entry, parts in texture_entries
                           if parts[-1].startswith('tex1_')]
        export = loose_export_root(texture_entries, registrations)
    # Loose releases can ship just the files that Dolphin users place inside their game folder.
    flat = not resource_pack and not registrations and all(
        len(parts) == 1 and TEXTURE_NAME.fullmatch(Path(parts[0]).stem)
        for _, parts in texture_entries
    )
    source_root = None
    for entry, parts in texture_entries:
        if resource_pack:
            if len(parts) < 3 or parts[0] != 'textures':
                continue
            region = parts[1].upper()
            if region in regions:
                files, relative = regions[region], parts[2:]
            elif registered_texture_location(parts, registrations):
                files, relative = registered, parts[1:]
            else:
                continue
        else:
            if export and tuple(part.casefold() for part in parts[:len(export)]) != export:
                continue
            if flat:
                files, relative = regions[GAME_ID], parts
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
                        raise TexturePackError('The ZIP has multiple Twin Snakes texture folders. '
                                               'Put the folder for the version you want in its own ZIP.')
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
        raise TexturePackError('Choose a ZIP with Dolphin-named PNG or DDS textures at its root, '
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


def install(archive_path, user_directory):
    try:
        with ZipFile(archive_path) as archive:
            resource_pack = any(entry.orig_filename == 'manifest.json' for entry in archive.infolist())
            if resource_pack:
                manifest = read_manifest(archive)
                name, identifier = manifest['name'], manifest['id']
                compressed = manifest.get('compressed', False)
            else:
                name = archive_path.stem.strip(' .') or 'Texture pack'
                identifier = re.sub(r'[<>:"\\|?*\x00-\x1f]', '-', name)
                compressed = True
            members = texture_members(archive, resource_pack=resource_pack, compressed=compressed)
            texture_root = user_directory / 'Load/Textures'
            destination = texture_root / f'Dolphin - {identifier.lower()}'
            if destination.exists() or destination.is_symlink():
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
