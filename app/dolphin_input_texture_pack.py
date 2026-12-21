"""Install Dolphin Dynamic Input Textures in the profile's existing loader."""
import json
from pathlib import Path
import re
import shutil
from struct import unpack
import tempfile
from zipfile import BadZipFile

from dolphin_texture_pack import (
    GAME_DIRECTORY_NAME, GAME_ID, MANIFEST_LIMIT, REGION_FREE_ID, TexturePackError, loose_texture_location,
    generated_name, has_name, open_pack, pack_name, pack_root, registered_roots, validate_member,
)


def read_small_json(archive, entry):
    if entry.file_size > MANIFEST_LIMIT:
        return None
    with archive.open(entry) as stream:
        try:
            return json.loads(stream.read().decode('utf-8-sig'))
        except (UnicodeError, ValueError):
            return None


def is_pack_metadata(archive, entry, filename):
    if filename.casefold() not in {'manifest.json', 'metadata.json'}:
        return False
    spec = read_small_json(archive, entry)
    configuration_fields = {'output_textures', 'default_host_controls', 'generated_folder_name',
                            'preserve_aspect_ratio', 'default_device', 'specification'}
    return isinstance(spec, dict) and configuration_fields.isdisjoint(spec)


def other_game_id(name):
    # Avoid interpreting ordinary six-letter folder names such as Guides as IDs.
    code = name.upper()
    return (code != GAME_ID and re.fullmatch(r'G[A-Z0-9]{2}[A-Z][A-Z0-9]{2}', code) is not None
            and any(char.isdigit() for char in code))


def loose_pack_members(archive, entries, source_name):
    # Infer a layout only outside explicit Dolphin game folders and exports.
    dolphin_folders = {'dynamicinputtextures', 'textures', 'graphicmods', 'controllerprompts'}
    if any(GAME_DIRECTORY_NAME.fullmatch(part.upper()) for _, parts, _ in entries for part in parts[:-1]):
        return []
    roots = set()
    for entry, parts, extension in entries:
        if extension == '.json' and not any(part.casefold() in dolphin_folders for part in parts[:-1]):
            spec = read_small_json(archive, entry)
            if isinstance(spec, dict) and 'output_textures' in spec:
                roots.add(parts[:-1])
    if not roots:
        return []
    if len(roots) != 1:
        raise TexturePackError('The selected files contain multiple loose Dynamic Input Textures packs. '
                               'Import each pack separately.')
    root, = roots
    if any(other_game_id(part) for part in (source_name, *root)):
        raise TexturePackError('The loose input texture pack is named for another game.')
    for entry in archive.infolist():
        parts = tuple(entry.orig_filename.split('/'))
        if (parts[:-1] == root and parts[-1].lower().endswith('.txt')
                and other_game_id(parts[-1][:-4])):
            raise TexturePackError('The loose input texture pack has a marker for another game.')
    members = []
    for entry, parts, extension in entries:
        relative = parts[len(root):]
        if parts[:len(root)] != root or not relative:
            continue
        if extension == '.json' and (len(relative) != 1 or is_pack_metadata(archive, entry, relative[0])):
            continue
        members.append((entry, parts, relative))
    return members


def pack_members(archive, source_name):
    registrations = registered_roots(archive, allow_direct_markers=True)
    entries = []
    for entry in archive.infolist():
        if entry.is_dir():
            continue
        parts = tuple(entry.orig_filename.split('/'))
        extension = Path(parts[-1]).suffix.lower()
        if extension in {'.json', '.png'}:
            entries.append((entry, parts, extension))

    exports = {}
    for entry, parts, extension in entries:
        location = loose_texture_location(parts, registrations)
        if not location:
            continue
        root, region, relative = location
        if extension == '.json' and (len(relative) != 1 or is_pack_metadata(archive, entry, relative[-1])):
            continue
        parents = tuple(part.casefold() for part in parts[:-len(relative)])
        export = next((parents[:index] for index in range(len(parents), 0, -1)
                       if parents[index - 1] == 'dynamicinputtextures'), ())
        groups = exports.setdefault(export, {})
        groups.setdefault((root, region), []).append((entry, parts, relative))

    # Prefer the dynamic folders over static texture folders in a full Load export.
    explicit = [groups for export, groups in exports.items() if export]
    if len(explicit) > 1:
        raise TexturePackError('The selected pack has multiple DynamicInputTextures exports. '
                               'Import each export separately.')
    groups = explicit[0] if explicit else exports.get((), {})
    configured = {(root, region) for (root, region), members in groups.items()
                  if any(relative[-1].lower().endswith('.json') for _, _, relative in members)}
    if not configured:
        if not registrations and (loose := loose_pack_members(archive, entries, source_name)):
            return [loose]
        raise TexturePackError('Choose a folder or ZIP with Dynamic Input Textures JSON and PNG files together, '
                               'in a GGSEA4 or GGS folder, or in a folder registered by a gameids marker.')
    if explicit:
        # A Dolphin export can include independent registered packs and a per-region folder.
        selected = [(root, region) for root, region in groups if (root, region) in configured
                    and (region == GAME_ID or (root, GAME_ID) not in configured)]
        return [groups[key] for key in selected]

    region = GAME_ID if any(match == GAME_ID for _, match in configured) else REGION_FREE_ID
    selected = [key for key in configured if key[1] == region]
    if len(selected) != 1:
        raise TexturePackError('The selected pack has multiple Dynamic Input Textures folders for this game. '
                               'Import each folder separately.')
    return [groups[selected[0]]]


def read_png_header(root, filename):
    if not isinstance(filename, str) or not filename or ':' in filename or '\x00' in filename:
        raise TexturePackError('A dynamic input texture has an invalid PNG path.')
    path = (root / filename.replace('\\', '/')).resolve()
    if not path.is_relative_to(root) or path.suffix.lower() != '.png' or not path.is_file():
        raise TexturePackError(f'Missing or invalid PNG in the dynamic input texture pack: {filename}')
    with path.open('rb') as image:
        header = image.read(24)
    if len(header) != 24 or header[:16] != b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR':
        raise TexturePackError(f'Invalid PNG in the dynamic input texture pack: {filename}')
    width, height = unpack('>II', header[16:])
    if not width or not height:
        raise TexturePackError(f'Invalid PNG dimensions in the dynamic input texture pack: {filename}')
    return width, height, path.relative_to(root).as_posix()


def check_regions(controls, width, height):
    if not isinstance(controls, dict):
        raise TexturePackError('Dynamic input textures need an emulated_controls map.')
    for gamepad in controls.values():
        if not isinstance(gamepad, dict):
            raise TexturePackError('An emulated controller needs a map of buttons.')
        for regions in gamepad.values():
            if not isinstance(regions, list):
                raise TexturePackError('An emulated button needs a list of image regions.')
            for rect in regions:
                if (not isinstance(rect, list) or len(rect) != 4 or
                        any(type(offset) is not int for offset in rect) or
                        not (0 <= rect[0] < rect[2] <= width and 0 <= rect[1] < rect[3] <= height)):
                    raise TexturePackError('A dynamic input texture region is outside its template PNG.')


def prepare_configuration(path, assets, staged, generated_folder, output_names):
    try:
        spec = json.loads(path.read_text(encoding='utf-8-sig'))
    except (UnicodeError, ValueError) as exc:
        raise TexturePackError(f'Invalid Dynamic Input Textures JSON: {path.name}') from exc
    if not isinstance(spec, dict):
        raise TexturePackError(f'Invalid Dynamic Input Textures JSON: {path.name}')
    version = spec.get('specification', 1)
    if isinstance(version, bool) or version != 1:
        raise TexturePackError(f'Unsupported Dynamic Input Textures specification in {path.name}.')
    textures = spec.get('output_textures')
    if not isinstance(textures, dict) or not textures:
        raise TexturePackError(f'Missing output_textures in {path.name}.')
    prefix = f'{assets.name}/' if assets != staged else ''
    host_maps = []
    for filename, texture in textures.items():
        if not re.fullmatch(r'tex1_[A-Za-z0-9_$-]+\.png', filename):
            raise TexturePackError(f'Invalid generated texture filename in {path.name}.')
        key = filename.casefold()
        if key in output_names:
            raise TexturePackError(f'The dynamic input pack generates {filename} more than once.')
        output_names.add(key)
        if not isinstance(texture, dict):
            raise TexturePackError(f'Invalid texture definition in {path.name}.')
        width, height, relative = read_png_header(assets, texture.get('image'))
        check_regions(texture.get('emulated_controls'), width, height)
        texture['image'] = prefix + relative
        if 'host_controls' in texture:
            host_maps.append(texture['host_controls'])
    if len(host_maps) < len(textures):
        host_maps.append(spec.get('default_host_controls'))
    for host in host_maps:
        if not isinstance(host, dict) or not host or not all(isinstance(buttons, dict) for buttons in host.values()):
            raise TexturePackError(f'Missing or invalid host controls in {path.name}.')
        for buttons in host.values():
            for button, image in buttons.items():
                _, _, relative = read_png_header(assets, image)
                buttons[button] = prefix + relative
    spec['generated_folder_name'] = generated_folder
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def stage_pack(archive, members, staged, assets, generated_folder, output_names):
    configurations = []
    seen = set()
    for entry, parts, relative in members:
        validate_member(entry, parts)
        is_json = relative[-1].lower().endswith('.json')
        if is_json and entry.file_size > MANIFEST_LIMIT:
            raise TexturePackError('A dynamic input texture configuration is too large.')
        key = tuple(part.casefold() for part in relative)
        if key in seen:
            raise TexturePackError('The input texture pack has duplicate files.')
        seen.add(key)
        file = assets.joinpath(*relative)
        if is_json and assets != staged:
            # Dolphin looks for JSON at the root of each registered pack.
            file = staged / f'{assets.name}-{file.name}'
        file.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(entry) as source, file.open('xb') as target:
            shutil.copyfileobj(source, target)
        if is_json:
            configurations.append(file)
    for path in configurations:
        prepare_configuration(path, assets, staged, generated_folder, output_names)


def install(pack_path, user_directory):
    name = pack_name(pack_path, 'Input texture pack')
    identifier = re.sub(r'[<>:"\\|?*\x00-\x1f]', '-', name).lower()
    dynamic_root = pack_root(user_directory, 'dynamic', True)
    destination = dynamic_root / f'Dolphin - {identifier}'
    generated_folder = generated_name(identifier)
    if (has_name(pack_root(user_directory, 'dynamic', False), destination.name)
            or has_name(pack_root(user_directory, None, False), generated_folder)):
        raise TexturePackError('This pack is disabled. Enable it in Manage texture packs.')
    if has_name(dynamic_root, destination.name) or has_name(pack_root(user_directory, None, True), generated_folder):
        raise TexturePackError(f'This input texture pack or its generated textures are already installed: {name}.')

    try:
        with open_pack(pack_path) as archive:
            packs = pack_members(archive, pack_path.name if pack_path.is_dir() else pack_path.stem)
            dynamic_root.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.dolphin-input-', dir=dynamic_root.parent) as folder:
                staged = (Path(folder) / 'pack').resolve()
                output_names = set()
                for index, members in enumerate(packs, start=1):
                    assets = staged / f'pack-{index}' if len(packs) > 1 else staged
                    stage_pack(archive, members, staged, assets, generated_folder, output_names)
                marker = staged / 'gameids' / f'{GAME_ID}.txt'
                marker.parent.mkdir(exist_ok=True)
                marker.touch(exist_ok=False)
                dynamic_root.mkdir(exist_ok=True)
                staged.rename(destination)
    except (BadZipFile, RuntimeError, EOFError) as exc:
        raise TexturePackError('The input texture pack ZIP could not be read.') from exc
    return name, destination
