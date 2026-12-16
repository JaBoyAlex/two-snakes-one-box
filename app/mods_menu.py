"""Optional Win32 pre-game menu using standard, keyboard-accessible dialog controls."""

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


def show(user, pick_zip, install):
    choices = [('play', '&Play'), ('texture', 'Import &texture pack…'),
               ('prompts', 'Import &controller prompts…'),
               ('input', 'Import &Dynamic Input Textures…'),
               ('graphics', 'Import &graphics mod…'), (None, 'Close')]
    families = [('xbox', '&Xbox'), ('playstation', '&PlayStation'), ('nintendo', '&Nintendo'),
                ('gamecube', '&GameCube'), ('keyboard', '&Keyboard'), (None, 'Back')]
    while True:
        action = choose('Two Snakes, One Box — Mods',
                        'Import a Dolphin ZIP into this installation. Enable packs in Game Settings under Mods.',
                        choices)
        if action in ('play', None):
            return action == 'play'
        family = None
        if action == 'prompts':
            family = choose('Controller prompts', 'Show this artwork when using these prompts.', families)
            if not family:
                continue
            action = 'texture'
        try:
            pack = pick_zip(action)
            if pack is None:
                continue
            message, setting = install(action, pack, user, family)
        except (OSError, ValueError) as exc:
            notify(str(exc), error=True)
        else:
            imported(message, setting)
