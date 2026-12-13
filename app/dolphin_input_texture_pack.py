"""Install Dolphin Dynamic Input Textures in the profile's existing loader."""
import json
from pathlib import Path
import re
import shutil
from struct import unpack
import tempfile
from zipfile import BadZipFile, ZipFile

from dolphin_texture_pack import (
    GAME_ID, MANIFEST_LIMIT, REGION_FREE_ID, TexturePackError, loose_texture_location,
    registered_roots, validate_member,
)


def pack_members(archive):
    registrations = registered_roots(archive, allow_direct_markers=True)
    located = []
    for entry in archive.infolist():
        if entry.is_dir():
            continue
        parts = entry.orig_filename.split('/')
        if Path(parts[-1]).suffix.lower() not in {'.json', '.png'}:
            continue
        location = loose_texture_location(parts, registrations)
        if location:
            located.append((entry, parts, location))
    # A Dolphin folder export can include static replacements as well as input templates.
    input_members = [
        (entry, parts, location) for entry, parts, location in located
        if 'dynamicinputtextures' in (part.casefold() for part in parts[:-len(location[2])])
    ]
    if input_members:
        located = input_members
    configurations = [(root, region) for _, _, (root, region, relative) in located
                      if len(relative) == 1 and relative[0].lower().endswith('.json')]
    region = GAME_ID if any(region == GAME_ID for _, region in configurations) else REGION_FREE_ID
    roots = {root for root, match in configurations if match == region}
    if not roots:
        raise TexturePackError('Choose a ZIP with Dynamic Input Textures JSON and PNG files in '
                               'a GGSEA4, GGS or Dolphin gameids-registered folder.')
    if len(roots) != 1:
        raise TexturePackError('The ZIP has multiple Dynamic Input Textures folders for this game. '
                               'Import each folder in its own ZIP.')
    root, = roots
    return [(entry, parts, relative)
            for entry, parts, (candidate, match, relative) in located
            if (candidate, match) == (root, region)
            and (len(relative) == 1 or relative[-1].lower().endswith('.png'))]


def png_size(root, filename):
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
    return width, height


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


def prepare_configuration(path, root, generated_folder, output_names):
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
    for filename, texture in textures.items():
        if not re.fullmatch(r'tex1_[A-Za-z0-9_$-]+\.png', filename):
            raise TexturePackError(f'Invalid generated texture filename in {path.name}.')
        key = filename.casefold()
        if key in output_names:
            raise TexturePackError(f'The dynamic input pack generates {filename} more than once.')
        output_names.add(key)
        if not isinstance(texture, dict):
            raise TexturePackError(f'Invalid texture definition in {path.name}.')
        width, height = png_size(root, texture.get('image'))
        check_regions(texture.get('emulated_controls'), width, height)
        host = texture.get('host_controls', spec.get('default_host_controls'))
        if not isinstance(host, dict) or not host or not all(isinstance(buttons, dict) for buttons in host.values()):
            raise TexturePackError(f'Missing or invalid host controls in {path.name}.')
        for buttons in host.values():
            for image in buttons.values():
                png_size(root, image)
    spec['generated_folder_name'] = generated_folder
    path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def install(archive_path, user_directory):
    name = archive_path.stem.strip(' .') or 'Input texture pack'
    identifier = re.sub(r'[<>:"\\|?*\x00-\x1f]', '-', name).lower()
    dynamic_root = user_directory / 'Load/DynamicInputTextures'
    destination = dynamic_root / f'Dolphin - {identifier}'
    generated_folder = f'#Generated DIT - {identifier}'
    output = user_directory / 'Load/Textures' / generated_folder
    if any(path.exists() or path.is_symlink() for path in (destination, output)):
        raise TexturePackError(f'This input texture pack or its generated textures are already installed: {name}.')

    try:
        with ZipFile(archive_path) as archive:
            members = pack_members(archive)
            dynamic_root.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix='.dolphin-input-', dir=dynamic_root.parent) as folder:
                staged = (Path(folder) / 'pack').resolve()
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
                    file = staged.joinpath(*relative)
                    file.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, file.open('xb') as target:
                        shutil.copyfileobj(source, target)
                    if is_json:
                        configurations.append(file)
                output_names = set()
                for path in configurations:
                    prepare_configuration(path, staged, generated_folder, output_names)
                marker = staged / 'gameids' / f'{GAME_ID}.txt'
                marker.parent.mkdir(exist_ok=True)
                marker.touch(exist_ok=False)
                dynamic_root.mkdir(exist_ok=True)
                staged.rename(destination)
    except (BadZipFile, RuntimeError, EOFError) as exc:
        raise TexturePackError('The input texture pack ZIP could not be read.') from exc
    return name, destination
