"""Bluetooth Classic ELM327, restricted to current data and standard diagnostics.

Code clearing has a separate guarded entry point in the single polling owner.
No ECU coding, actuator control, or raw CAN transmission API.
ATH0/ATS0 make expected responses headerless; reject malformed or conflicting
ECU replies instead of inventing a reading.
"""
import re
import socket
import time
from .pids import PID_DEFINITIONS, field_value

# Retain the first-reading API for existing callers. Polling uses decode_many
# so both voltage/trim or lambda/current readings survive a single response.
PIDS = {pid: (item['fields'][0]['id'], item['size'],
              lambda data, field=item['fields'][0]: field_value(data, field))
        for pid, item in PID_DEFINITIONS.items()}


def payloads(reply, pid, size, freeze=False):
    found = []
    for line in re.split(r"[\r\n>]", reply.upper()):
        line = re.sub(r"\s+", "", line)
        prefix = f"42{pid:02X}00" if freeze else f"41{pid:02X}"
        if re.fullmatch(prefix + r"[0-9A-F]{" + str(size * 2) + r"}", line):
            found.append(bytes.fromhex(line[len(prefix):]))
    return found


def decode(reply, pid):
    readings = decode_many(reply, pid)
    return next(iter(readings.items())) if readings else None


def decode_many(reply, pid, freeze=False):
    item = PID_DEFINITIONS.get(pid)
    if not item:
        return {}
    candidates = set(payloads(reply, pid, item['size'], freeze))
    if len(candidates) != 1:
        return {}  # No data, truncation or conflicting ECUs cannot invent values.
    data = candidates.pop()
    result = {}
    for field in item['fields']:
        value = field_value(data, field)
        if value is not None:
            result[field['id']] = value
    return result


def raw_current_data(reply, pid):
    """Recognise bounded headerless positive replies for an unknown PID."""
    prefix = f'41{pid:02X}'
    matches = {re.sub(r'\s+', '', line) for line in re.split(r'[\r\n>]', reply.upper())}
    return any(re.fullmatch(prefix + r'(?:[0-9A-F]{2}){1,128}', line) for line in matches)


def supported(reply, base):
    masks = payloads(reply, base, 4)
    if not masks:
        raise ValueError(f"No valid supported-PID reply for 01{base:02X}")
    mask = 0
    for value in masks:
        mask |= int.from_bytes(value, "big")
    return {base + bit + 1 for bit in range(32) if mask & (1 << (31 - bit))}


class ELM:
    def __init__(self, address, channel=1, timeout=4):
        if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", address):
            raise ValueError("obd_address must be the ELM327 Bluetooth MAC address")
        if not 1 <= channel <= 30:
            raise ValueError("RFCOMM channel must be 1..30")
        self.timeout = timeout
        self.last_reply = ''
        self.sock = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        try:
            self.sock.settimeout(timeout)
            self.sock.connect((address, channel))
            self.command("ATZ")
            for cmd in ("ATE0", "ATL0", "ATS0", "ATH0", "ATSP0"):
                if "OK" not in self.command(cmd).upper():
                    raise ValueError(f"ELM327 refused required initialization {cmd}")
            available = set()
            for base in range(0x00, 0xE1, 0x20):
                if base and base not in available:
                    break
                available |= supported(self.command(f"01{base:02X}"), base)
            self.pids = sorted(pid for pid in available if pid % 0x20)
            self.supported_pids = available
            if not self.pids:
                raise ValueError("Vehicle exposes none of the configured Mode 01 PIDs")
        except BaseException:
            self.close()
            raise

    def command(self, cmd):
        if not (cmd in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH0", "ATSP0", "ATDPN", "03", "07", "0A")
                or re.fullmatch(r"01[0-9A-F]{2}|02[0-9A-F]{2}00", cmd)):
            raise ValueError("Only ELM initialization, current data and read-only diagnostics are allowed")
        return self._exchange(cmd)

    def clear_codes(self):
        """Only called after the polling owner validates a one-use confirmation."""
        return self._exchange('04')

    def _exchange(self, cmd):
        self.sock.sendall((cmd + "\r").encode("ascii"))
        reply = bytearray()
        deadline = time.monotonic() + self.timeout
        while b">" not in reply:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("ELM327 response timed out")
            self.sock.settimeout(remaining)
            chunk = self.sock.recv(1024)
            if not chunk:
                raise ConnectionError("ELM327 disconnected")
            reply.extend(chunk)
            if len(reply) > 8192:
                raise ValueError("ELM327 response too large")
        return reply.decode("ascii", errors="replace")

    def read(self, pid):
        return decode(self.command(f"01{pid:02X}"), pid)

    def read_many(self, pid):
        self.last_reply = self.command(f'01{pid:02X}')
        return decode_many(self.last_reply, pid)

    def freeze_many(self, pid):
        return decode_many(self.command(f'02{pid:02X}00'), pid, freeze=True)

    def close(self):
        self.sock.close()
