"""Import a Dolphin Resource Pack into the profile's existing texture loader."""
import json
import ntpath
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile


GAME_ID = 'GGSEA4'
MANIFEST_LIMIT = 1024 * 1024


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


def texture_members(archive, compressed):
    regions = {GAME_ID: {}, GAME_ID[:3]: {}}
    is_reserved = getattr(ntpath, 'isreserved', lambda name: PureWindowsPath(name).is_reserved())
    for entry in archive.infolist():
        parts = entry.orig_filename.split('/')
        if (entry.is_dir() or len(parts) < 3 or parts[0] != 'textures' or
                parts[1] not in regions or Path(parts[-1]).suffix.lower() not in {'.png', '.dds'}):
            continue
        relative = parts[2:]
        if any(not part or part in {'.', '..'} or part.endswith(('.', ' ')) or
               re.search(r'[<>:"\\|?*\x00-\x1f]', part) or is_reserved(part) for part in relative):
            raise TexturePackError('A texture in the pack has an invalid file path.')
        if stat.S_ISLNK(entry.external_attr >> 16):
            raise TexturePackError('The texture pack contains a symbolic link.')
        if not compressed and entry.compress_type != ZIP_STORED:
            raise TexturePackError('Compressed textures require the compressed flag in manifest.json.')
        region = regions[parts[1]]
        key = tuple(part.casefold() for part in relative)
        if key in region:
            raise TexturePackError('The texture pack contains duplicate texture files.')
        region[key] = (entry, relative)

    members = regions[GAME_ID] or regions[GAME_ID[:3]]
    if not members:
        raise TexturePackError('The pack contains no Twin Snakes PNG or DDS textures.')
    return members.values()


def install(archive_path, user_directory):
    try:
        with ZipFile(archive_path) as archive:
            manifest = read_manifest(archive)
            members = texture_members(archive, manifest.get('compressed', False))
            texture_root = user_directory / 'Load/Textures'
            destination = texture_root / f"Dolphin - {manifest['id'].lower()}"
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
    return manifest['name'], destination
