# ntptime_debug.py
# Diagnostic replacement for MicroPython ntptime.py.
# Prints useful details only when an NTP sync fails.

import socket
import struct
import time

try:
    import machine
except ImportError:
    machine = None

host = "pool.ntp.org"
timeout = 3

# MicroPython ports can use either 1970 or 2000 as their epoch.
if time.gmtime(0)[0] == 2000:
    NTP_DELTA = 3155673600
else:
    NTP_DELTA = 2208988800

_QUERY = bytearray(48)
_QUERY[0] = 0x1B


def _diag_print(lines):
    print("NTP debug failure:")
    for line in lines:
        print("  " + line)


def _exception_text(e):
    try:
        return "{}: {}".format(type(e).__name__, e)
    except Exception:
        return str(e)


def time_from_host(ntp_host=None, timeout_s=None):
    """Return UTC seconds from an NTP server.

    On failure, prints the diagnostic path then re-raises the original
    exception so existing TimeUtils error handling still works.
    """
    if ntp_host is None:
        ntp_host = host
    if timeout_s is None:
        timeout_s = timeout

    diag = []
    addr = None
    sock = None
    start_ms = None
    stage = "start"

    try:
        diag.append("host={}".format(ntp_host))
        diag.append("timeout_s={}".format(timeout_s))

        stage = "dns"
        info = socket.getaddrinfo(ntp_host, 123)[0]
        addr = info[-1]
        diag.append("resolved_addr={}".format(addr))

        stage = "socket"
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout_s)
        diag.append("socket=udp")

        stage = "send"
        start_ms = time.ticks_ms()
        sent = sock.sendto(_QUERY, addr)
        diag.append("sent_bytes={}".format(sent))

        stage = "recv"
        msg = sock.recv(48)
        elapsed_ms = time.ticks_diff(time.ticks_ms(), start_ms)
        diag.append("received_bytes={}".format(len(msg)))
        diag.append("round_trip_ms={}".format(elapsed_ms))

        if len(msg) < 48:
            stage = "validate"
            raise OSError("short NTP reply: {} bytes".format(len(msg)))

        stage = "parse"
        ntp_seconds = struct.unpack("!I", msg[40:44])[0]
        unix_seconds = ntp_seconds - NTP_DELTA
        diag.append("ntp_seconds={}".format(ntp_seconds))
        diag.append("unix_seconds={}".format(unix_seconds))

        return unix_seconds

    except Exception as e:
        diag.append("failed_stage={}".format(stage))
        diag.append("exception={}".format(_exception_text(e)))
        _diag_print(diag)
        raise

    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def settime(ntp_host=None, timeout_s=None):
    """Set the RTC from NTP.

    Uses the same broad behaviour as ntptime.settime(), but provides
    diagnostics when any step fails.
    """
    t = time_from_host(ntp_host, timeout_s)
    tm = time.gmtime(t)

    if machine is None:
        raise OSError("machine module not available; cannot set RTC")

    machine.RTC().datetime((tm[0], tm[1], tm[2], tm[6] + 1,
                            tm[3], tm[4], tm[5], 0))
