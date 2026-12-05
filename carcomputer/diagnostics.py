"""Standard OBD scans and an explicitly guarded Mode 04 acknowledgement."""
import re
import time

from .elm import payloads
from .dtc import describe

KINDS = {"stored": "03", "pending": "07", "permanent": "0A"}


def dtc_code(pair):
    value = int.from_bytes(pair, "big")
    return "PCBU"[(value >> 14) & 3] + f"{(value >> 12) & 3}{value & 0xFFF:03X}"


def messages(reply, service):
    """Accept headerless ELM CAF replies, including length/indexed multi-frame replies.

    Reject truncation or malformed frames; never turn a failed read into 'no faults'.
    ECU attribution is unavailable with ATH0, so codes are combined across replies.
    """
    result, parts, length, next_index = [], [], None, 0
    def finish():
        if length is not None:
            data = bytes.fromhex("".join(parts))
            if len(data) < length or any(data[length:]):
                raise ValueError("Incomplete diagnostic response")
            if data[0] != service:
                raise ValueError("Unexpected diagnostic service")
            result.append(data[:length])
    for raw in re.split(r"[\r\n>]", reply.upper()):
        line = re.sub(r"\s+", "", raw)
        if not line or line in (f"{service - 0x40:02X}", "SEARCHING..."):
            continue
        if re.fullmatch(r"[0-9A-F]{3}", line):
            finish()
            length, parts, next_index = int(line, 16), [], 0
            if not 1 <= length <= 512:
                raise ValueError("Diagnostic reply length out of range")
        elif re.fullmatch(r"[0-9A-F]+:[0-9A-F]+", line):
            index, data = line.split(":")
            if length is None or int(index, 16) != next_index or len(data) % 2:
                raise ValueError("Malformed diagnostic continuation")
            parts.append(data)
            next_index += 1
        elif re.fullmatch(f"{service:02X}[0-9A-F]*", line) and len(line) % 2 == 0:
            finish()
            length, parts = None, []
            result.append(bytes.fromhex(line))
        else:
            raise ValueError("Diagnostic reply unavailable or malformed")
    finish()
    if not result:
        raise ValueError("No diagnostic response")
    return result


def decode_codes(reply, mode, can):
    codes = set()
    for data in messages(reply, int(mode, 16) + 0x40):
        payload = data[1:]
        if can:
            if not payload:
                raise ValueError("Missing CAN code count")
            count, payload = payload[0], payload[1:]
            if count > 127 or len(payload) < count * 2 or any(payload[count * 2:]):
                raise ValueError("CAN diagnostic code count mismatch")
            payload = payload[:count * 2]
        elif len(payload) % 2:
            raise ValueError("Incomplete diagnostic code")
        for offset in range(0, len(payload), 2):
            pair = payload[offset:offset + 2]
            if pair != b"\0\0":
                codes.add(dtc_code(pair))
    if len(codes) > 128:
        raise ValueError('Diagnostic response exceeds the supported code count')
    return sorted(codes)


def decode_readiness(reply):
    replies = set(payloads(reply, 1, 4))
    if len(replies) != 1:
        raise ValueError("Missing or conflicting readiness response")
    a, b, c, d = replies.pop()
    diesel = bool(b & 8)
    monitors = []
    for i, name in enumerate(("Misfire", "Fuel system", "Comprehensive components")):
        monitors.append({"name": name, "supported": bool(b & (1 << i)),
                         "ready": not bool(b & (1 << (i + 4))) if b & (1 << i) else None})
    names = ({0: "NMHC catalyst", 1: "NOx/SCR", 3: "Boost pressure", 5: "Exhaust gas sensor",
              6: "Particulate filter", 7: "EGR/VVT"} if diesel else
             {0: "Catalyst", 1: "Heated catalyst", 2: "Evaporative system", 3: "Secondary air",
              5: "Oxygen sensor", 6: "Oxygen sensor heater", 7: "EGR/VVT"})
    for i, name in names.items():
        monitors.append({"name": name, "supported": bool(c & (1 << i)),
                         "ready": not bool(d & (1 << i)) if c & (1 << i) else None})
    return {"mil": bool(a & 128), "reported_code_count": a & 127,
            "ignition": "compression" if diesel else "spark", "monitors": monitors}


def scan(elm):
    protocol = elm.command("ATDPN").strip().strip(">").strip().upper()
    if not re.fullmatch(r"A?[1-9A-C]", protocol):
        raise ValueError("Could not identify vehicle protocol")
    can = protocol[-1] in "6789ABC"
    result = {"scanned_at": time.time(), "protocol": protocol[-1], "codes": {}, "readiness": None}
    try:
        result["readiness"] = decode_readiness(elm.command("0101"))
    except ValueError:
        result["readiness_error"] = "No valid readiness response"
    for name, mode in KINDS.items():
        try:
            result["codes"][name] = {"status": "ok", "values": decode_codes(elm.command(mode), mode, can)}
        except ValueError:
            result["codes"][name] = {"status": "unavailable", "values": None}
    # Keep detailed reference text out of the frequently-polled socket snapshot.
    result['descriptions'] = {code: describe(code)['title'] for codes in result['codes'].values()
                              for code in (codes.get('values') or [])}
    result['fault_time'] = 'Standard OBD does not report the calendar time a fault occurred. Console observation times are not ECU fault dates.'
    if hasattr(elm, 'freeze_many'):
        frame = elm.freeze_many(2)
        trigger = frame.get('freezeDtc')
        if trigger:
            values = {}
            # Frame 0 is the standard stored freeze frame. Values remain
            # historical; they never enter the live signal/timing registry.
            for pid in (0x0C,0x0D,0x05,0x0B,0x04,0x0F,0x11,0x06,0x07,0x0E):
                values.update(elm.freeze_many(pid))
            result['freeze_frame'] = {'status':'available', 'frame':0,
                                      'code':dtc_code(int(trigger).to_bytes(2,'big')), 'values':values}
        else:
            result['freeze_frame'] = {'status':'unavailable', 'values':{}}
    result['counters'] = {}
    for pid in (0x21,0x30,0x31,0x4D,0x4E):
        if pid in getattr(elm, 'supported_pids', ()):
            result['counters'].update(elm.read_many(pid))
    return result


def clear(elm):
    replies = messages(elm.clear_codes(), 0x44)
    if any(any(data[1:]) for data in replies):
        raise ValueError('Invalid clear-code acknowledgement; rescan to check the outcome')
    return {'acknowledged_at': time.time()}
