"""Import local Dolphin graphics mods and register them in the game's profile."""

import filecmp
from itertools import takewhile
import json
from pathlib import Path
import posixpath
import re
import shutil
import tempfile
from zipfile import BadZipFile

from dolphin_texture_pack import (
    GAME_DIRECTORY_NAME, GAME_ID, MANIFEST_LIMIT, REGION_FREE_ID, TexturePackError, loose_texture_location,
    open_pack, pack_name, registered_roots, validate_member,
)


class GraphicsModError(ValueError):
    pass


def in_graphics_export(parts):
    return any(part.casefold() == 'graphicmods' for part in parts[:-1])


def graphics_members(archive):
    entries = [(entry, tuple(entry.orig_filename.split('/'))) for entry in archive.infolist()
               if not entry.is_dir()]
    metadata = [(entry, parts) for entry, parts in entries if parts[-1] == 'metadata.json']
    if any(in_graphics_export(parts) for _, parts in metadata):
        entries = [(entry, parts) for entry, parts in entries if in_graphics_export(parts)]
        metadata = [(entry, parts) for entry, parts in metadata if in_graphics_export(parts)]
    registrations = registered_roots(archive, allow_direct_markers=True)
    editions = {}
    for _, parts in metadata:
        location = loose_texture_location(parts, registrations)
        if location is not None:
            root, region, _ = location
            if root not in editions or region == GAME_ID:
                editions[root] = region
    if editions:
        selected = []
        roots = {}
        for entry, parts in entries:
            location = loose_texture_location(parts, registrations)
            if location is None:
                continue
            root, region, relative = location
            if editions.get(root) != region or relative[0].casefold() == 'gameids':
                continue
            selected.append((entry, parts))
            parent = parts[:-len(relative)]
            roots.setdefault(tuple(part.casefold() for part in parent), parent)
        # Preserve the separation between mod folders and their relative asset paths.
        depth = sum(1 for _ in takewhile(lambda parts: len(set(parts)) == 1, zip(*roots)))
        return ([(entry, parts, parts[depth:]) for entry, parts in selected],
                [Path(*parent[depth:]) for parent in roots.values()])
    if len(metadata) == 1 and not registrations:
        _, parts = metadata[0]
        prefix = parts[:-1]
        # A standalone download can put its mod under several enclosing folders.
        # Game folders and Dolphin exports must still select a compatible edition.
        game_folder = any(GAME_DIRECTORY_NAME.fullmatch(part.upper()) for part in prefix)
        unregistered_export = len(prefix) > 1 and any(
            part.casefold() in {'graphicmods', 'textures', 'dynamicinputtextures'} for part in prefix)
        if not game_folder and not unregistered_export:
            return ([(entry, path, path[len(prefix):]) for entry, path in entries
                     if path[:len(prefix)] == prefix], [])
    raise GraphicsModError('Choose a folder or ZIP with Dolphin graphics mod metadata.json for GGSEA4 or GGS.')


def check_metadata(path, root):
    try:
        metadata = json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, ValueError) as exc:
        raise GraphicsModError(f'Invalid graphics mod metadata in {path.parent.name}.') from exc
    if not isinstance(metadata, dict) or not any(
            isinstance(metadata.get(key), list) and metadata[key] for key in ('groups', 'features')):
        raise GraphicsModError(f'No graphics mod groups or features in {path.parent.name}.')
    assets = metadata.get('assets', [])
    if not isinstance(assets, list):
        raise GraphicsModError('Graphics mod assets must be a list.')
    for asset in assets:
        data = asset.get('data') if isinstance(asset, dict) else None
        if not isinstance(data, dict):
            raise GraphicsModError('Graphics mod assets must specify their files.')
        for source in data.values():
            if not isinstance(source, str) or not source or re.search(r'[:\x00-\x1f]', source):
                raise GraphicsModError('A graphics mod asset has an invalid file path.')
            relative = source.replace('\\', '/')
            asset_path = (path.parent / relative).resolve()
            if relative.startswith('/') or not asset_path.is_relative_to(root) or not asset_path.is_file():
                raise GraphicsModError(f'A graphics mod asset is missing from its pack: {source}')


def read_profile(profile_path):
    try:
        profile = json.loads(profile_path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        profile = {}
    except (UnicodeError, ValueError) as exc:
        raise GraphicsModError('The existing Dolphin graphics mod profile is not valid JSON.') from exc
    if not isinstance(profile, dict) or not isinstance(profile.get('mods', []), list):
        raise GraphicsModError('The existing Dolphin graphics mod profile needs a mods list.')

    return profile


def profile_path_for(user):
    return user / 'Config/GraphicMods' / f'{GAME_ID}.json'


def update_profile(profile_path, paths, moved):
    profile = read_profile(profile_path)
    mods = profile.setdefault('mods', [])
    known = set()
    last_weight = -1
    changed = False
    for mod in mods:
        if not isinstance(mod, dict):
            continue
        path, weight = mod.get('path'), mod.get('weight')
        if mod.get('source') == 'user' and isinstance(path, str):
            key = posixpath.normpath(path.replace('\\', '/')).casefold()
            if key in moved:
                mod['path'] = moved[key]
                key = moved[key].casefold()
                changed = True
            known.add(key)
        if isinstance(weight, (int, float)) and 0 <= weight <= 65535:
            last_weight = max(last_weight, int(weight))
    added = [path for path in paths if path.casefold() not in known]
    if last_weight + len(added) > 65535:
        raise GraphicsModError('The existing graphics mod profile has no room in its load order.')
    mods.extend({'source': 'user', 'path': path, 'enabled': True, 'weight': weight}
                for weight, path in enumerate(added, start=last_weight + 1))
    return profile, changed or bool(added)


def same_content(staged, destination):
    if destination.is_symlink() or not destination.is_dir():
        return False
    staged_files = {path.relative_to(staged) for path in staged.rglob('*') if path.is_file()}
    installed = list(destination.rglob('*'))
    return (not any(path.is_symlink() for path in installed)
            and staged_files == {path.relative_to(destination) for path in installed if path.is_file()}
            and all(filecmp.cmp(staged / path, destination / path, shallow=False)
                    for path in staged_files))


def install_staged(staged, destination, backup, metadata, pack_roots, mod_root, profile_path,
                   save_profile):
    installed = destination.relative_to(mod_root)
    paths = sorted((installed / path).as_posix() for path in metadata)
    exists = destination.exists() or destination.is_symlink()
    current = exists and same_content(staged, destination)
    pending = backup.exists() or backup.is_symlink()
    if pending and exists and not current:
        raise GraphicsModError(f'An unfinished graphics mod import has saved files at {backup}.')

    moved = {}
    if pending or (exists and not current):
        # An older import extracted just one pack directly into the destination.
        original = backup if pending else destination
        matches = [root for root in pack_roots if root.parts and same_content(staged / root, original)]
        if len(matches) != 1:
            raise GraphicsModError(f'A different graphics mod is already installed at {original}.')
        old_root, = matches
        moved = {(installed / path.relative_to(old_root)).as_posix().casefold():
                 (installed / path).as_posix() for path in metadata if path.is_relative_to(old_root)}

    profile, changed = update_profile(profile_path, paths, moved)
    try:
        if exists and not current:
            destination.rename(backup)
        if not current:
            destination.parent.mkdir(parents=True, exist_ok=True)
            staged.rename(destination)
        if changed:
            save_profile(profile_path, profile)
    except OSError:
        if not current and not staged.exists():
            destination.rename(staged)
        if backup.exists() and not destination.exists():
            backup.rename(destination)
        raise
    if backup.exists():
        backup.rename(staged.with_name('previous'))


def install(pack_path, user_directory, save_profile):
    """Install compatible mods and enable their entries without resetting the profile."""
    name = pack_name(pack_path, 'Graphics mod')
    identifier = re.sub(r'[<>:"\\|?*\x00-\x1f]', '-', name)
    mod_root = user_directory / 'Load/GraphicMods'
    destination = mod_root / GAME_ID / f'Dolphin - {identifier.lower()}'
    backup = user_directory / f'.graphics-mod-previous-{identifier.lower()}'
    profile_path = profile_path_for(user_directory)

    try:
        with open_pack(pack_path) as archive:
            members, pack_roots = graphics_members(archive)
            user_directory.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.graphics-mod-', dir=user_directory) as folder:
                staged = (Path(folder) / 'content').resolve()
                seen = set()
                metadata = []
                for entry, parts, relative in members:
                    validate_member(entry, parts)
                    is_metadata = relative[-1] == 'metadata.json'
                    if is_metadata and entry.file_size > MANIFEST_LIMIT:
                        raise GraphicsModError('Graphics mod metadata is too large.')
                    key = tuple(part.casefold() for part in relative)
                    if key in seen:
                        raise GraphicsModError('The selected pack has duplicate graphics mod files.')
                    seen.add(key)
                    output = staged.joinpath(*relative)
                    output.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, output.open('xb') as sink:
                        shutil.copyfileobj(source, sink)
                    if is_metadata:
                        metadata.append(output)

                if not metadata:
                    raise GraphicsModError('The selected graphics mod folder has no metadata.json.')
                for path in metadata:
                    check_metadata(path, staged)
                metadata = [path.relative_to(staged) for path in metadata]
                install_staged(staged, destination, backup, metadata, pack_roots, mod_root,
                               profile_path, save_profile)
    except (BadZipFile, RuntimeError, EOFError) as exc:
        raise GraphicsModError('The graphics mod ZIP could not be read.') from exc
    except TexturePackError as exc:
        raise GraphicsModError(str(exc)) from exc
    return name, destination
