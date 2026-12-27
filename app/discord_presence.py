"""Optional local Discord desktop IPC for an ordinary gameplay session."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import struct
from threading import Event, Thread
import time
import uuid


PACKAGED_APPLICATION_ID = Path(__file__).with_name('discord-application-id.txt')
REPLY_TIMEOUT = 3


def valid_application_id(value):
    return bool(re.fullmatch(r'[1-9][0-9]{16,19}', value))


def configured_application_id(settings):
    value = settings.get('discord_application_id', '').strip()
    if not value:
        try:
            value = PACKAGED_APPLICATION_ID.read_text(encoding='ascii').strip()
        except (OSError, UnicodeError):
            return None
    return value if valid_application_id(value) else None


def enabled(settings):
    return settings.get('discord_presence', '').strip().lower() in {'true', '1', 'on'}


def application_id(settings):
    return configured_application_id(settings) if enabled(settings) else None


def packet(opcode, body):
    payload = json.dumps(body, separators=(',', ':')).encode('utf-8')
    return struct.pack('<II', opcode, len(payload)) + payload


def read_frames(buffer):
    while len(buffer) >= 8:
        opcode, size = struct.unpack_from('<II', buffer)
        if size > 1024 * 1024:
            raise ValueError('Discord IPC frame too large')
        if len(buffer) < 8 + size:
            return
        payload = bytes(buffer[8:8 + size])
        del buffer[:8 + size]
        yield opcode, payload


def open_pipe(index):
    return open(fr'\\.\pipe\discord-ipc-{index}', 'r+b', buffering=0)


def read_available(pipe):
    import ctypes
    import msvcrt
    from ctypes import wintypes

    peek = ctypes.WinDLL('kernel32', use_last_error=True).PeekNamedPipe
    peek.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD, wintypes.LPDWORD,
                     wintypes.LPDWORD, wintypes.LPDWORD)
    peek.restype = wintypes.BOOL
    available = wintypes.DWORD()
    if not peek(msvcrt.get_osfhandle(pipe.fileno()), None, 0, None, ctypes.byref(available), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return pipe.read(min(65536, available.value)) if available.value else b''


def write_frame(pipe, frame):
    if pipe.write(frame) != len(frame):
        raise OSError('Incomplete Discord IPC write')


def send_activity(pipe, pid, activity):
    nonce = uuid.uuid4().hex
    write_frame(pipe, packet(1, {'cmd': 'SET_ACTIVITY', 'args': {'pid': pid, 'activity': activity},
                                 'nonce': nonce}))
    return nonce


def publish(pipe, client_id, pid, activity, stop, notes=None):
    if notes is None:
        notes = {}
    write_frame(pipe, packet(0, {'v': 1, 'client_id': client_id}))
    pending = bytearray()
    activity_nonce = None
    published = False
    deadline = time.monotonic() + REPLY_TIMEOUT
    try:
        while not stop.is_set() and (published or time.monotonic() < deadline):
            pending.extend(read_available(pipe))
            for opcode, payload in read_frames(pending):
                if opcode == 2:
                    try:
                        close = json.loads(payload)
                    except ValueError:
                        close = None
                    code = close.get('code') if isinstance(close, dict) else None
                    suffix = f' (RPC code {code})' if type(code) is int and 0 <= code <= 65535 else ''
                    when = 'after accepting activity' if published else 'before confirming activity'
                    notes.setdefault('closed', f'Desktop client closed the connection {when}{suffix}.')
                    return published
                if opcode == 3:
                    write_frame(pipe, struct.pack('<II', 4, len(payload)) + payload)
                if opcode != 1:
                    continue
                message = json.loads(payload)
                if not isinstance(message, dict):
                    continue
                event = message.get('evt')
                reply_nonce = message.get('nonce')
                if event == 'ERROR' and (reply_nonce is None or reply_nonce == activity_nonce):
                    notes.setdefault('rejected', 'Desktop client rejected the Rich Presence request.')
                    return False
                if activity_nonce is None and event == 'READY':
                    activity_nonce = send_activity(pipe, pid, activity)
                    deadline = time.monotonic() + REPLY_TIMEOUT
                elif (activity_nonce is not None and reply_nonce == activity_nonce
                      and message.get('cmd') == 'SET_ACTIVITY' and event is None):
                    published = True
                    notes.setdefault('confirmed', 'Desktop client confirmed Rich Presence.')
            stop.wait(0.1 if not published else 0.5)
        if not stop.is_set():
            notes.setdefault('timeout', 'Desktop client timed out before confirming Rich Presence.')
    finally:
        if activity_nonce is not None and stop.is_set():
            send_activity(pipe, pid, None)
            notes.setdefault('clear', 'Sent the Rich Presence cleanup request.')
    return published


def worker(stop, client_id, pid, notes=None):
    if notes is None:
        notes = {}
    activity = {'details': 'Metal Gear Solid: The Twin Snakes',
                'timestamps': {'start': int(time.time())},
                'instance': False}
    while not stop.is_set():
        opened = False
        for index in range(10):
            if stop.is_set():
                return
            try:
                with open_pipe(index) as pipe:
                    opened = True
                    if publish(pipe, client_id, pid, activity, stop, notes):
                        break
            except (OSError, ValueError):
                continue
        if not opened:
            notes.setdefault('unavailable', 'No Discord desktop IPC endpoint was available.')
        stop.wait(5)


@contextmanager
def session(client_id, pid):
    notes = {}
    if os.name != 'nt' or not client_id:
        yield notes
        return

    stop = Event()
    publisher = Thread(target=worker, args=(stop, client_id, pid, notes), daemon=True)
    publisher.start()
    try:
        yield notes
    finally:
        stop.set()
        publisher.join(timeout=0.25)
