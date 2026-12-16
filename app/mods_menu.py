"""Optional Win32 pre-game menu using standard, keyboard-accessible dialog controls."""

from pathlib import Path
import struct


def dialog_template(title, instructions, choices):
    """Build a DLGTEMPLATE in dialog units for the embedded Windows Python runtime."""
    def text(value):
        return (value + '\0').encode('utf-16-le')

    # Caption, system menu, modal frame, centered, DS_SETFONT.
    height = 38 + 20 * len(choices)
    data = bytearray(struct.pack('<IIHhhhhHH', 0x80c808c0, 0, len(choices) + 1,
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
    return bytes(data)


def choose(title, instructions, choices):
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

    @callback
    def handle(window, message, wparam, lparam):
        if message == 0x110:  # WM_INITDIALOG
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


def show(user, pick_zip, install):
    kinds = [('texture', '&Texture pack'), ('prompts', '&Controller prompts'),
             ('input', '&Dynamic Input Textures'), ('graphics', '&Graphics mod')]
    choices = [('play', '&Play'), *((key, label + ' ZIP\u2026') for key, label in kinds),
               ('folder', 'Import from &folder\u2026'), (None, 'Close')]
    families = [('xbox', '&Xbox'), ('playstation', '&PlayStation'), ('nintendo', '&Nintendo'),
                ('gamecube', '&GameCube'), ('keyboard', '&Keyboard'), (None, 'Back')]
    while True:
        action = choose('Two Snakes, One Box — Mods',
                        'Import a ZIP or extracted folder. Enable packs in Game Settings under Mods.',
                        choices)
        if action in ('play', None):
            return action == 'play'
        folder = action == 'folder'
        if folder:
            action = choose('Import from folder', 'Which type of Dolphin pack is in the folder?',
                            [*kinds, (None, 'Back')])
            if not action:
                continue
        family = None
        if action == 'prompts':
            family = choose('Controller prompts', 'Show this artwork when using these prompts.', families)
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
