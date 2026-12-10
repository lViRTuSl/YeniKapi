"""ETW (Event Tracing for Windows) ile süreç başına ağ trafiği ve DNS adları.
Microsoft-Windows-Kernel-Network: TCP/UDP gönderim/alım olayları (PID, boyut, adresler, portlar)
Microsoft-Windows-DNS-Client: sorgu sonuçları (IP -> alan adı).
Yönetici yetkisi gerekir. Yapılar sabit boyutlu tiplerle tanımlanmıştır (x64 düzeni testle doğrulanır)."""
from __future__ import annotations

import ctypes
import ipaddress
import logging
import struct
import threading
import uuid
from ctypes import POINTER, Structure, Union, c_int32, c_int64, c_uint8, c_uint16, c_uint32, c_uint64, c_void_p, c_wchar_p

log = logging.getLogger("etw")

u8, u16, u32, u64, i32, i64 = c_uint8, c_uint16, c_uint32, c_uint64, c_int32, c_int64


class GUID(Structure):
    _fields_ = [("Data1", u32), ("Data2", u16), ("Data3", u16), ("Data4", u8 * 8)]

    @classmethod
    def from_str(cls, s: str):
        b = uuid.UUID(s).bytes_le
        g = cls()
        ctypes.memmove(ctypes.byref(g), b, 16)
        return g


class WNODE_HEADER(Structure):
    _fields_ = [("BufferSize", u32), ("ProviderId", u32), ("HistoricalContext", u64), ("TimeStamp", i64),
                ("Guid", GUID), ("ClientContext", u32), ("Flags", u32)]


class EVENT_TRACE_PROPERTIES(Structure):
    _fields_ = [("Wnode", WNODE_HEADER), ("BufferSize", u32), ("MinimumBuffers", u32), ("MaximumBuffers", u32),
                ("MaximumFileSize", u32), ("LogFileMode", u32), ("FlushTimer", u32), ("EnableFlags", u32), ("AgeLimit", i32),
                ("NumberOfBuffers", u32), ("FreeBuffers", u32), ("EventsLost", u32), ("BuffersWritten", u32),
                ("LogBuffersLost", u32), ("RealTimeBuffersLost", u32), ("LoggerThreadId", c_void_p),
                ("LogFileNameOffset", u32), ("LoggerNameOffset", u32)]


class EVENT_TRACE_HEADER(Structure):
    _fields_ = [("Size", u16), ("FieldTypeFlags", u16), ("Version", u32), ("ThreadId", u32), ("ProcessId", u32),
                ("TimeStamp", i64), ("Guid", GUID), ("ProcessorTime", u64)]


class EVENT_TRACE(Structure):
    _fields_ = [("Header", EVENT_TRACE_HEADER), ("InstanceId", u32), ("ParentInstanceId", u32), ("ParentGuid", GUID),
                ("MofData", c_void_p), ("MofLength", u32), ("ClientContext", u32)]


class SYSTEMTIME(Structure):
    _fields_ = [(n, u16) for n in ("wYear", "wMonth", "wDayOfWeek", "wDay", "wHour", "wMinute", "wSecond", "wMilliseconds")]


class TIME_ZONE_INFORMATION(Structure):
    _fields_ = [("Bias", i32), ("StandardName", u16 * 32), ("StandardDate", SYSTEMTIME), ("StandardBias", i32),
                ("DaylightName", u16 * 32), ("DaylightDate", SYSTEMTIME), ("DaylightBias", i32)]


class TRACE_LOGFILE_HEADER(Structure):
    _fields_ = [("BufferSize", u32), ("Version", u32), ("ProviderVersion", u32), ("NumberOfProcessors", u32),
                ("EndTime", i64), ("TimerResolution", u32), ("MaximumFileSize", u32), ("LogFileMode", u32),
                ("BuffersWritten", u32), ("LogInstanceGuid", GUID), ("LoggerName", c_void_p), ("LogFileName", c_void_p),
                ("TimeZone", TIME_ZONE_INFORMATION), ("BootTime", i64), ("PerfFreq", i64), ("StartTime", i64),
                ("ReservedFlags", u32), ("BuffersLost", u32)]


class EVENT_DESCRIPTOR(Structure):
    _fields_ = [("Id", u16), ("Version", u8), ("Channel", u8), ("Level", u8), ("Opcode", u8), ("Task", u16), ("Keyword", u64)]


class EVENT_HEADER(Structure):
    _fields_ = [("Size", u16), ("HeaderType", u16), ("Flags", u16), ("EventProperty", u16), ("ThreadId", u32),
                ("ProcessId", u32), ("TimeStamp", i64), ("ProviderId", GUID), ("EventDescriptor", EVENT_DESCRIPTOR),
                ("ProcessorTime", u64), ("ActivityId", GUID)]


class EVENT_RECORD(Structure):
    _fields_ = [("EventHeader", EVENT_HEADER), ("BufferContext", u32), ("ExtendedDataCount", u16),
                ("UserDataLength", u16), ("ExtendedData", c_void_p), ("UserData", c_void_p), ("UserContext", c_void_p)]


CALLBACK_T = ctypes.WINFUNCTYPE(None, POINTER(EVENT_RECORD)) if hasattr(ctypes, "WINFUNCTYPE") else ctypes.CFUNCTYPE(None, POINTER(EVENT_RECORD))


class EVENT_TRACE_LOGFILEW(Structure):
    _fields_ = [("LogFileName", c_wchar_p), ("LoggerName", c_wchar_p), ("CurrentTime", i64), ("BuffersRead", u32),
                ("ProcessTraceMode", u32), ("CurrentEvent", EVENT_TRACE), ("LogfileHeader", TRACE_LOGFILE_HEADER),
                ("BufferCallback", c_void_p), ("BufferSize", u32), ("Filled", u32), ("EventsLost", u32),
                ("EventRecordCallback", CALLBACK_T), ("IsKernelTrace", u32), ("Context", c_void_p)]


# x64 Windows SDK boyutları
EXPECTED_SIZES = {EVENT_TRACE_PROPERTIES: 120, EVENT_TRACE: 88, TRACE_LOGFILE_HEADER: 280, EVENT_TRACE_LOGFILEW: 448,
                  EVENT_HEADER: 80, EVENT_RECORD: 112, WNODE_HEADER: 48}

KERNEL_NETWORK = "7dd42a49-5329-4832-8dfd-43d979153a88"
DNS_CLIENT = "1c95126e-7eea-49a9-a3fe-a378b03ddb4d"
SESSION = "YeniKapiNet"

# Kernel-Network olay kimlikleri: (protokol, ipv6, gönderim mi)
NET_EVENTS = {10: (6, False, True), 11: (6, False, False), 26: (6, True, True), 27: (6, True, False),
              42: (17, False, True), 43: (17, False, False), 58: (17, True, True), 59: (17, True, False)}


def parse_net(event_id: int, data: bytes, big_endian_ports: bool = True):
    """Kernel-Network veri olayını çözer: (pid, size, proto, v6, send, addr_a, port_a, addr_b, port_b) ya da None."""
    spec = NET_EVENTS.get(event_id)
    if not spec:
        return None
    proto, v6, send = spec
    alen = 16 if v6 else 4
    need = 8 + 2 * alen + 4
    if len(data) < need:
        return None
    pid, size = struct.unpack_from("<II", data, 0)
    a = data[8:8 + alen]
    b = data[8 + alen:8 + 2 * alen]
    pa, pb = struct.unpack_from(">HH" if big_endian_ports else "<HH", data, 8 + 2 * alen)
    return pid, size, proto, v6, send, ipaddress.ip_address(a), pa, ipaddress.ip_address(b), pb


def _utf16z(data: bytes, off: int) -> tuple[str, int]:
    end = off
    while end + 1 < len(data) and (data[end] or data[end + 1]):
        end += 2
    return data[off:end].decode("utf-16-le", "replace"), end + 2


def parse_dns(data: bytes) -> tuple[str, list[str]] | None:
    """DNS-Client 3008: QueryName, QueryType(u32), QueryOptions(u64), QueryStatus(u32), QueryResults."""
    try:
        name, p = _utf16z(data, 0)
        status = struct.unpack_from("<I", data, p + 12)[0]
        if status != 0:
            return None
        results, _ = _utf16z(data, p + 16)
        ips = []
        for part in results.split(";"):
            part = part.strip()
            if part.startswith("::ffff:"):
                part = part[7:]
            try:
                ips.append(str(ipaddress.ip_address(part)))
            except ValueError:
                pass
        return (name.rstrip(".").lower(), ips) if name and ips else None
    except Exception:
        return None


class EtwSession:
    """Gerçek zamanlı ETW oturumu. on_net(...) ve on_dns(...) olay iş parçacığından çağrılır."""

    def __init__(self, on_net, on_dns=None):
        self.on_net, self.on_dns = on_net, on_dns
        self.handle = None
        self.trace = None
        self.thread = None
        self._cb = CALLBACK_T(self._callback)  # GC'den korunur
        self.ok = False
        self.error = ""

    def start(self) -> bool:
        adv = ctypes.WinDLL("advapi32")
        self._adv = adv
        adv.OpenTraceW.restype = u64
        adv.OpenTraceW.argtypes = [POINTER(EVENT_TRACE_LOGFILEW)]
        adv.ProcessTrace.argtypes = [POINTER(u64), u32, c_void_p, c_void_p]
        adv.CloseTrace.argtypes = [u64]
        adv.StartTraceW.argtypes = [POINTER(u64), c_wchar_p, c_void_p]
        adv.ControlTraceW.argtypes = [u64, c_wchar_p, c_void_p, u32]
        adv.EnableTraceEx2.argtypes = [u64, POINTER(GUID), u32, u8, u64, u64, u32, c_void_p]

        self._stop_existing()
        buf, props = self._props()
        h = u64()
        rc = adv.StartTraceW(ctypes.byref(h), SESSION, ctypes.byref(buf))
        if rc != 0:
            self.error = f"StartTrace {rc}"
            return False
        self.handle = h.value
        rc = adv.EnableTraceEx2(self.handle, ctypes.byref(GUID.from_str(KERNEL_NETWORK)), 1, 4, 0x30, 0, 0, None)
        if rc != 0:
            self.error = f"EnableTrace {rc}"
            self.stop()
            return False
        if self.on_dns:
            adv.EnableTraceEx2(self.handle, ctypes.byref(GUID.from_str(DNS_CLIENT)), 1, 4, 0, 0, 0, None)
        lf = EVENT_TRACE_LOGFILEW()
        lf.LoggerName = SESSION
        lf.ProcessTraceMode = 0x00000100 | 0x10000000  # REAL_TIME | EVENT_RECORD
        lf.EventRecordCallback = self._cb
        self._lf = lf
        t = adv.OpenTraceW(ctypes.byref(lf))
        if t == 0xFFFFFFFFFFFFFFFF:
            self.error = "OpenTrace"
            self.stop()
            return False
        self.trace = t
        self.thread = threading.Thread(target=self._run, name="etw", daemon=True)
        self.thread.start()
        self.ok = True
        return True

    def _props(self):
        size = ctypes.sizeof(EVENT_TRACE_PROPERTIES) + 1024
        buf = (u8 * size)()
        p = ctypes.cast(buf, POINTER(EVENT_TRACE_PROPERTIES)).contents
        p.Wnode.BufferSize = size
        p.Wnode.Flags = 0x00020000  # WNODE_FLAG_TRACED_GUID
        p.Wnode.ClientContext = 1   # QPC
        p.Wnode.Guid = GUID.from_str(str(uuid.uuid4()))
        p.LogFileMode = 0x00000100  # EVENT_TRACE_REAL_TIME_MODE
        p.BufferSize = 64
        p.MinimumBuffers = 4
        p.MaximumBuffers = 32
        p.FlushTimer = 1
        p.LoggerNameOffset = ctypes.sizeof(EVENT_TRACE_PROPERTIES)
        return buf, p

    def _stop_existing(self):
        buf, _ = self._props()
        self._adv.ControlTraceW(0, SESSION, ctypes.byref(buf), 1)  # EVENT_TRACE_CONTROL_STOP

    def _run(self):
        h = u64(self.trace)
        rc = self._adv.ProcessTrace(ctypes.byref(h), 1, None, None)
        log.info("ProcessTrace bitti: %s", rc)

    def _callback(self, rec):
        try:
            r = rec.contents
            n = r.UserDataLength
            if not n or not r.UserData:
                return
            data = ctypes.string_at(r.UserData, n)
            eid = r.EventHeader.EventDescriptor.Id
            if eid in NET_EVENTS:
                self.on_net(eid, data)
            elif eid == 3008 and self.on_dns:
                d = parse_dns(data)
                if d:
                    self.on_dns(*d)
        except Exception:  # olay iş parçacığı asla düşmemeli
            pass

    def stop(self):
        try:
            if self.handle is not None:
                buf, _ = self._props()
                self._adv.ControlTraceW(self.handle, None, ctypes.byref(buf), 1)
                self.handle = None
            if self.trace is not None:
                self._adv.CloseTrace(self.trace)
                self.trace = None
            if self.thread:
                self.thread.join(3)
        except Exception:
            log.exception("etw stop")
        self.ok = False
