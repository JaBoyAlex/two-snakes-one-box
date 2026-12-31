"""Windows command streams shared by the high-refresh producer and replay workers."""

import ctypes
from ctypes import wintypes
import struct
import time

if __package__:
    from .preview_worker_exit import PreviewWorkerExit
else:
    from preview_worker_exit import PreviewWorkerExit


HEADER_BYTES = 4096
RING_BYTES = HEADER_BYTES + 16 * 16 * 1024 * 1024
COUNTERS = struct.Struct("<36i")


def windows_kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    handle, ptr, size, word = wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD
    kernel.CreateFileMappingW.argtypes = (handle, ptr, word, word, word, wintypes.LPCWSTR)
    kernel.CreateFileMappingW.restype = handle
    kernel.MapViewOfFile.argtypes = (handle, word, word, word, size)
    kernel.MapViewOfFile.restype = ptr
    kernel.VirtualAlloc.argtypes = (ptr, size, word, word)
    kernel.VirtualAlloc.restype = ptr
    kernel.UnmapViewOfFile.argtypes = (ptr,)
    kernel.CloseHandle.argtypes = (handle,)
    kernel.CreateEventW.argtypes = (ptr, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    kernel.CreateEventW.restype = handle
    kernel.SetEvent.argtypes = (handle,)
    kernel.WaitForSingleObject.argtypes = (handle, word)
    kernel.WaitForSingleObject.restype = word
    return kernel


class CommandRing:
    """Reserve packet space, committing only the shared control page here."""

    def __init__(self, kernel, name):
        self.kernel = kernel
        self.address = self.restart_event = None
        page_readwrite, sec_reserve, file_map_write, mem_commit = 4, 0x04000000, 2, 0x1000
        self.handle = kernel.CreateFileMappingW(wintypes.HANDLE(-1), None,
                                                page_readwrite | sec_reserve, 0, RING_BYTES, name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                raise FileExistsError("Replay command ring is already in use")
            self.address = kernel.MapViewOfFile(self.handle, file_map_write, 0, 0, HEADER_BYTES)
            if not self.address or not kernel.VirtualAlloc(self.address, HEADER_BYTES, mem_commit,
                                                           page_readwrite):
                raise ctypes.WinError(ctypes.get_last_error())
            # Same manual-reset event as the compositor. Keep it alive until
            # both readers have moved to the next generation.
            self.restart_event = kernel.CreateEventW(None, True, False, name + "-pose-restart")
            if not self.restart_event:
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def restart_requested(self, timeout_ms=0):
        if not self.restart_event:
            raise RuntimeError("Command ring is closed")
        result = self.kernel.WaitForSingleObject(self.restart_event, timeout_ms)
        if result == 0x102:  # WAIT_TIMEOUT
            return False
        if result != 0:  # WAIT_OBJECT_0
            raise ctypes.WinError(ctypes.get_last_error())
        return True

    def snapshot(self):
        if not self.address:
            raise RuntimeError("Command ring is closed")
        return COUNTERS.unpack(ctypes.string_at(self.address, COUNTERS.size))

    def close(self):
        if self.restart_event:
            self.kernel.CloseHandle(self.restart_event)
            self.restart_event = None
        if self.address:
            self.kernel.UnmapViewOfFile(self.address)
            self.address = None
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class ReplayStreams:
    """One active command ring and at most one replacement waiting for readers."""

    def __init__(self, first_stream, mapping_base, lanes, kernel=None, reserve=CommandRing):
        self.lanes = tuple(lanes)
        if self.lanes not in ((1,), (1, 2)):
            raise ValueError("Expected one or two ordered replay lanes")
        self.kernel = kernel or windows_kernel()
        self.base = mapping_base
        self.reserve = reserve
        self.first = self.active = first_stream
        self.generation = 1
        self.next_stream = self.next_reservation = None
        self.reservation = reserve(self.kernel, mapping_base + "-late")
        self.guard = PreviewWorkerExit(self, mapping_base, self.kernel)

    @staticmethod
    def publish(path):
        pending = path.with_suffix(".tmp")
        pending.write_text("ready\n", encoding="ascii")
        pending.replace(path)

    def poll(self, processes, read_tick=None):
        if self.reservation is None:
            raise RuntimeError("Replay streams are closed")
        self.guard.update(processes)
        if read_tick is not None and (self.generation >= 2 or self.next_stream is not None):
            self.guard.check_progress(processes, time.monotonic_ns() // 1_000_000,
                                      read_tick, self.reservation.snapshot)

    def wait_for_restart(self):
        # Wake as soon as the producer retires a stream. Its manual-reset
        # event stays signaled while replacement readers are attaching.
        if not self.lanes:
            time.sleep(.03)
        elif self.next_stream is None:
            self.reservation.restart_requested(30)
        else:
            # Give both workers a chance to attach within one game field.
            # Bound the faster checks if a worker takes longer to initialize.
            if self.quick_checks:
                self.quick_checks -= 1
                time.sleep(.004)
            else:
                time.sleep(.03)

    def update(self):
        # PreviewWorkerExit calls this after carrying any detached lanes
        # forward to the pending generation. Never publish in the same poll
        # that created the replacement.
        if not self.lanes:
            # Keep any mappings alive until shutdown, but leave the producer on
            # originals when no readers can consume a replacement stream.
            return
        if self.next_stream is not None:
            if all((self.next_stream / f"consumer-ready-{lane}").is_file() for lane in self.lanes):
                self.publish(self.next_stream / "capture-ready")
                self.reservation.close()
                self.reservation, self.next_reservation = self.next_reservation, None
                self.active, self.next_stream = self.next_stream, None
                self.generation += 1
            return

        if not self.reservation.restart_requested():
            return
        wanted = self.generation + 1
        future = self.active.parent / f"restore-{wanted}"
        future.mkdir()
        reservation = self.reserve(self.kernel, self.base + "-" + future.name)
        try:
            self.publish(future / "stream-ready")
        except BaseException:
            reservation.close()
            raise
        self.next_stream, self.next_reservation = future, reservation
        self.quick_checks = 4

    def close(self):
        self.guard.close()
        if self.next_reservation is not None:
            self.next_reservation.close()
            self.next_reservation = None
        if self.reservation is not None:
            self.reservation.close()
            self.reservation = None
