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
    return kernel


class CommandRing:
    """Reserve packet space, committing only the shared control page here."""

    def __init__(self, kernel, name):
        self.kernel = kernel
        self.address = None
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
        except BaseException:
            self.close()
            raise

    def snapshot(self):
        if not self.address:
            raise RuntimeError("Command ring is closed")
        return COUNTERS.unpack(ctypes.string_at(self.address, COUNTERS.size))

    def close(self):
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
        if read_tick is not None and self.generation >= 2:
            self.guard.check_progress(processes, time.monotonic_ns() // 1_000_000,
                                      read_tick, self.reservation.snapshot)

    def update(self):
        # PreviewWorkerExit calls this after carrying any detached lanes
        # forward to the pending generation. Never publish in the same poll
        # that created the replacement.
        if self.next_stream is not None:
            if all((self.next_stream / f"consumer-ready-{lane}").is_file() for lane in self.lanes):
                self.publish(self.next_stream / "capture-ready")
                self.reservation.close()
                self.reservation, self.next_reservation = self.next_reservation, None
                self.active, self.next_stream = self.next_stream, None
                self.generation += 1
            return

        request = self.active / "restart-request"
        if not request.is_file():
            return
        wanted = self.generation + 1
        if request.read_text(encoding="ascii").strip() != str(wanted):
            raise RuntimeError("Out-of-order replay stream request")
        future = self.active.parent / f"restore-{wanted}"
        future.mkdir()
        reservation = self.reserve(self.kernel, self.base + "-" + future.name)
        try:
            self.publish(future / "stream-ready")
        except BaseException:
            reservation.close()
            raise
        self.next_stream, self.next_reservation = future, reservation

    def close(self):
        self.guard.close()
        if self.next_reservation is not None:
            self.next_reservation.close()
            self.next_reservation = None
        if self.reservation is not None:
            self.reservation.close()
            self.reservation = None
