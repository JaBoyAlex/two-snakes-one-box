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


def application_id(settings):
    if settings.get('discord_presence', '').strip().lower() not in {'true', '1', 'on'}:
        return None
    return configured_application_id(settings)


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


def publish(pipe, client_id, pid, activity, stop):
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
                    return False
                if activity_nonce is None and event == 'READY':
                    activity_nonce = send_activity(pipe, pid, activity)
                    deadline = time.monotonic() + REPLY_TIMEOUT
                elif (activity_nonce is not None and reply_nonce == activity_nonce
                      and message.get('cmd') == 'SET_ACTIVITY' and event is None):
                    published = True
            stop.wait(0.1 if not published else 0.5)
    finally:
        if activity_nonce is not None and stop.is_set():
            send_activity(pipe, pid, None)
    return published


def worker(stop, client_id, pid):
    activity = {'details': 'Playing The Twin Snakes',
                'timestamps': {'start': int(time.time())},
                'instance': False}
    while not stop.is_set():
        for index in range(10):
            if stop.is_set():
                return
            try:
                with open_pipe(index) as pipe:
                    if publish(pipe, client_id, pid, activity, stop):
                        break
            except (OSError, ValueError):
                continue
        stop.wait(5)


@contextmanager
def session(client_id, pid):
    if os.name != 'nt' or not client_id:
        yield
        return

    stop = Event()
    publisher = Thread(target=worker, args=(stop, client_id, pid), daemon=True)
    publisher.start()
    try:
        yield
    finally:
        stop.set()
        publisher.join(timeout=0.25)
