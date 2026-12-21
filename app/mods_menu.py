"""Optional Win32 pre-game menu using standard, keyboard-accessible dialog controls."""

from pathlib import Path
import struct


class MenuPad:
    """Require a neutral poll on entry, reconnect, focus changes and between presses."""
    def __init__(self):
        self.ready = False

    def update(self, sample):
        if sample is None:
            self.ready = False
            return None
        buttons, vertical = sample
        if buttons & 0x3003 == 0 and abs(vertical) <= 8000:
            self.ready = True
            return None
        up = bool(buttons & 1) or vertical >= 18000
        down = bool(buttons & 2) or vertical <= -18000
        pressed = [key for key, active in (('previous', up), ('next', down),
                                           ('select', buttons & 0x1000), ('back', buttons & 0x2000))
                   if active]
        if not pressed or not self.ready:
            return None
        self.ready = False
        return pressed[0] if len(pressed) == 1 else None


def xinput_reader():
    """Poll one connected pad and limit searches for disconnected devices."""
    import ctypes
    import time

    for library in ('xinput1_4', 'xinput9_1_0'):
        try:
            read = ctypes.WinDLL(library, winmode=0x800).XInputGetState  # System32
            break
        except (OSError, AttributeError):
            continue
    else:
        return None
    read.argtypes = (ctypes.c_uint32, ctypes.c_void_p)
    read.restype = ctypes.c_uint32
    state = ctypes.create_string_buffer(16)
    slot = None
    retry = 0

    def poll():
        nonlocal slot, retry
        if slot is None:
            if time.monotonic() < retry:
                return None
            retry = time.monotonic() + 1
            slot = next((i for i in range(4) if read(i, state) == 0), None)
            if slot is None:
                return None
        elif read(slot, state):
            slot = None
            return None
        # XINPUT_STATE packet number, buttons, triggers, left X, left Y.
        return struct.unpack_from('<4xH4xh', state)
    return poll


def navigation_hint(style, connected):
    if not connected or style == 'keyboard':
        return 'Enter   Select       Esc   Back'
    select, back = {'playstation': ('Cross', 'Circle'), 'nintendo': ('B', 'A')}.get(style, ('A', 'B'))
    return f'{select} / Enter   Select       {back} / Esc   Back'


def dialog_template(title, instructions, choices):
    """Build a DLGTEMPLATE in dialog units for the embedded Windows Python runtime."""
    def text(value):
        return (value + '\0').encode('utf-16-le')

    # Caption, system menu, modal frame, centered, DS_SETFONT.
    height = 56 + 20 * len(choices)
    data = bytearray(struct.pack('<IIHhhhhHH', 0x80c808c0, 0, len(choices) + 2,
                                 0, 0, 238, height, 0, 0))
    data += text(title) + struct.pack('<H', 9) + text('Segoe UI')

    def control(style, y, h, identifier, kind, label):
        data.extend(bytes(-len(data) % 4))
        data.extend(struct.pack('<IIhhhhHHH', 0x50000000 | style, 0, 10, y, 218, h,
                                identifier, 0xffff, kind))
        data.extend(text(label) + b'\0\0')

    control(0, 7, 20, 0xffff, 0x82, instructions)
    for index, (_, label) in enumerate(choices):
        # Keep IDOK and IDCANCEL separate from button IDs.
        control(0x10000 | int(index == 0), 29 + index * 20, 17, 100 + index, 0x80, label)
    control(1, height - 22, 16, 99, 0x82, navigation_hint('auto', False))
    return bytes(data)


def choose(title, instructions, choices, style='auto', *, focus=None):
    import ctypes
    from ctypes import wintypes

    user = ctypes.WinDLL('user32', use_last_error=True)
    callback = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                  wintypes.WPARAM, wintypes.LPARAM)
    user.EndDialog.argtypes = (wintypes.HWND, ctypes.c_ssize_t)
    user.DialogBoxIndirectParamW.argtypes = (wintypes.HINSTANCE, ctypes.c_void_p,
                                             wintypes.HWND, callback, wintypes.LPARAM)
    user.DialogBoxIndirectParamW.restype = ctypes.c_ssize_t
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
    kernel.GetModuleHandleW.restype = wintypes.HMODULE

    user.GetForegroundWindow.restype = wintypes.HWND
    user.GetFocus.restype = wintypes.HWND
    user.GetDlgItem.argtypes = (wintypes.HWND, ctypes.c_int)
    user.GetDlgItem.restype = wintypes.HWND
    user.GetDlgCtrlID.argtypes = (wintypes.HWND,)
    user.SetTimer.argtypes = (wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p)
    user.SetDlgItemTextW.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.LPCWSTR)
    user.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    poll = xinput_reader()
    pad = MenuPad()
    connected = False

    @callback
    def handle(window, message, wparam, lparam):
        nonlocal connected
        if message == 0x110:  # WM_INITDIALOG
            if poll:
                user.SetTimer(window, 1, 33, None)
            if focus is not None:
                for i, (key, _) in enumerate(choices):
                    if key == focus:
                        user.SendMessageW(window, 0x28, user.GetDlgItem(window, 100 + i), 1)
                        return 0
            return 1
        if message == 0x1c and not wparam:  # WM_ACTIVATEAPP
            pad.update(None)
        if message == 0x113 and wparam == 1 and poll:  # WM_TIMER
            if user.GetForegroundWindow() != window:
                pad.update(None)
                return 1
            sample = poll()
            if connected != (sample is not None):
                connected = sample is not None
                user.SetDlgItemTextW(window, 99, navigation_hint(style, connected))
            action = pad.update(sample)
            if action in ('next', 'previous'):
                user.SendMessageW(window, 0x28, action == 'previous', 0)  # WM_NEXTDLGCTL
            elif action == 'select':
                button = user.GetDlgCtrlID(user.GetFocus())
                if 100 <= button < 100 + len(choices):
                    user.EndDialog(window, button)
            elif action == 'back':
                user.EndDialog(window, 0)
            return 1
        if message == 0x10:  # WM_CLOSE
            user.EndDialog(window, 0)
            return 1
        if message == 0x111:  # WM_COMMAND
            button = wparam & 0xffff
            if button == 2 or 100 <= button < 100 + len(choices):
                user.EndDialog(window, 0 if button == 2 else button)
                return 1
        return 0

    template = ctypes.create_string_buffer(dialog_template(title, instructions, choices))
    result = user.DialogBoxIndirectParamW(kernel.GetModuleHandleW(None), template, None, handle, 0)
    if result == -1:
        raise ctypes.WinError(ctypes.get_last_error())
    return choices[result - 100][0] if result else None


def notify(message, error=False):
    import ctypes
    ctypes.windll.user32.MessageBoxW(None, message, 'Two Snakes, One Box', 0x10 if error else 0x40)


def imported(message, setting):
    notify(f'{message}\n\nEnable {setting} in the profile to use it.')


def pick_folder():
    """Pick an extracted pack using the shell's folder tree and editable path."""
    import ctypes
    from ctypes import wintypes

    class BrowseInfo(ctypes.Structure):
        _fields_ = [('owner', wintypes.HWND), ('root', ctypes.c_void_p),
                    ('display', wintypes.LPWSTR), ('title', wintypes.LPCWSTR),
                    ('flags', wintypes.UINT), ('callback', ctypes.c_void_p),
                    ('param', wintypes.LPARAM), ('image', ctypes.c_int)]

    shell = ctypes.WinDLL('shell32')
    shell.SHBrowseForFolderW.argtypes = (ctypes.POINTER(BrowseInfo),)
    shell.SHBrowseForFolderW.restype = ctypes.c_void_p
    shell.SHGetPathFromIDListEx.argtypes = (ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
    shell.SHGetPathFromIDListEx.restype = wintypes.BOOL
    ole = ctypes.OleDLL('ole32')
    ole.CoInitializeEx.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    ole.CoUninitialize.restype = None
    ole.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
    ole.CoTaskMemFree.restype = None
    info = BrowseInfo()
    info.display = ctypes.cast(ctypes.create_unicode_buffer(260), wintypes.LPWSTR)
    info.title = 'Select the extracted Dolphin pack folder.'
    # Filesystem folders, editable path, resizable dialog, no New Folder button.
    info.flags = 0x01 | 0x10 | 0x40 | 0x200
    ole.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
    try:
        item = shell.SHBrowseForFolderW(ctypes.byref(info))
        if not item:
            return None
        try:
            path = ctypes.create_unicode_buffer(32768)
            if not shell.SHGetPathFromIDListEx(item, path, len(path), 0) or not Path(path.value).is_dir():
                raise ValueError('Select a folder on disk containing the extracted pack.')
            return Path(path.value)
        finally:
            ole.CoTaskMemFree(item)
    finally:
        ole.CoUninitialize()


def graphics_choices(profile):
    """Use profile indices as identities even for mods with identical display names."""
    result = []
    for index, mod in enumerate(profile.get('mods', [])):
        if not isinstance(mod, dict) or mod.get('source') != 'user':
            continue
        path = mod.get('path')
        if not isinstance(path, str) or not path.strip() or not isinstance(mod.get('enabled'), bool):
            continue
        parts = path.replace('\\', '/').split('/')
        if len(parts) > 1 and parts[-1].lower() == 'metadata.json':
            parts.pop()
        if len(parts) > 1 and parts[0] in ('GGSEA4', 'GGS'):
            parts.pop(0)
        label = ' / '.join(parts).removeprefix('Dolphin - ')
        label = ' '.join(label.replace('\0', ' ').split())
        result.append((index, toggle_label(index, mod['enabled'], label)))
    return result


def toggle_label(index, enabled, label):
    if len(label) > 32:
        label = label[:14] + '\u2026' + label[-16:]
    state = 'On' if enabled else 'Off'
    return f"{index + 1}.  {state}    {label.replace('&', '&&')}"


def manage_graphics(user, save_profile, style):
    import dolphin_graphics_mod as graphics

    path = graphics.profile_path_for(user)

    def toggle(profile, index):
        if graphics.read_profile(path) != profile:
            raise ValueError('The graphics mod list changed. Reopen it and try again.')
        mod = profile['mods'][index]
        mod['enabled'] = not mod['enabled']
        save_profile(path, profile)

    manage_list('Manage graphics mods',
                'Select a mod to switch it on or off. Enable Dolphin graphics mods in Game Settings.',
                'No user graphics mods are registered. Import a graphics mod first.',
                style, lambda: graphics.read_profile(path), graphics_choices, toggle)


def manage_textures(user, style):
    import dolphin_texture_pack as textures

    def choices(packs):
        families = {None: 'Textures', 'dynamic': 'Dynamic', 'xbox': 'Xbox', 'playstation': 'PlayStation',
                    'nintendo': 'Nintendo', 'gamecube': 'GameCube', 'keyboard': 'Keyboard'}
        rows = []
        for key in sorted(packs, key=lambda pair: (pair[0] or '', pair[1].casefold())):
            family, name = key
            label = families[family] + ' / ' + name.removeprefix('Dolphin - ')
            rows.append((key, toggle_label(len(rows), packs[key], label)))
        return rows

    manage_list('Manage texture packs',
                'Select a pack to switch it on or off. Check the global settings under Mods.',
                'Import a texture pack, controller prompts or Dynamic Input Textures first.',
                style, lambda: textures.installed_packs(user), choices,
                lambda packs, key: textures.toggle_pack(user, key, packs[key]))


def manage_list(title, instructions, empty, style, read, choices, toggle):
    start = 0
    size = 6
    focus = None
    while True:
        profile = read()
        entries = choices(profile)
        if not entries:
            notify(empty)
            return
        start = min(start, (len(entries) - 1) // size * size)
        page = entries[start:start + size]
        if start:
            page.append(('previous', '&Previous page'))
        if start + size < len(entries):
            page.append(('next', '&Next page'))
        page.append((None, 'Back'))
        index = choose(title, instructions, page, style, focus=focus)
        if index is None:
            return
        if index in ('previous', 'next'):
            focus = None
            start += size if index == 'next' else -size
            continue
        toggle(profile, index)
        focus = index


def show(user, pick_zip, install, save_profile, style='auto'):
    kinds = [('texture', '&Texture pack'), ('prompts', '&Controller prompts'),
             ('input', '&Dynamic Input Textures'), ('graphics', '&Graphics mod')]
    choices = [('play', '&Play'), *((key, label + ' ZIP\u2026') for key, label in kinds),
               ('folder', 'Import from &folder\u2026'),
               ('manage', '&Manage graphics mods'), ('packs', 'Manage texture pac&ks'), (None, 'Close')]
    families = [('xbox', '&Xbox'), ('playstation', '&PlayStation'), ('nintendo', '&Nintendo'),
                ('gamecube', '&GameCube'), ('keyboard', '&Keyboard'), (None, 'Back')]
    while True:
        action = choose('Two Snakes, One Box — Mods',
                        'Import a ZIP or extracted folder. Enable packs in Game Settings under Mods.',
                        choices, style)
        if action in ('play', None):
            return action == 'play'
        if action in ('manage', 'packs'):
            try:
                if action == 'packs':
                    manage_textures(user, style)
                else:
                    manage_graphics(user, save_profile, style)
            except (OSError, ValueError) as exc:
                notify(str(exc), error=True)
            continue
        folder = action == 'folder'
        if folder:
            action = choose('Import from folder', 'Which type of Dolphin pack is in the folder?',
                            [*kinds, (None, 'Back')], style)
            if not action:
                continue
        family = None
        if action == 'prompts':
            family = choose('Controller prompts', 'Show this artwork when using these prompts.', families, style)
            if not family:
                continue
            action = 'texture'
        try:
            pack = pick_folder() if folder else pick_zip(action)
            if pack is None:
                continue
            message, setting = install(action, pack, user, family)
        except (OSError, ValueError) as exc:
            notify(str(exc), error=True)
        else:
            imported(message, setting)
