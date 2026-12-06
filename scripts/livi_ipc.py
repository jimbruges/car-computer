"""Small client for the pinned LIVI release's local configuration IPC."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import struct
import time
from urllib.request import Request, urlopen

PROTOCOL = 11
MAX_FRAME = 8 * 1024 * 1024


def open_page(page):
    """Ask LIVI to open a page; IPC ``path`` only reports the UI's position.

    The pinned release documents page commands on its telemetry HTTP endpoint.
    Projection commands are emitted even when the telemetry path hasn't changed.
    """
    paths = {"projection": "/projection", "settings": "/settings", "media": "/media",
             "telemetry": "/telemetry", "camera": "/camera"}
    if page not in paths:
        raise ValueError("Unsupported LIVI page")
    request = Request("http://127.0.0.1:4000/telemetry",
                      data=json.dumps({"path": paths[page]}).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=2) as response:
        response.read(1024)


def receive(connection):
    def exact(size):
        chunks = bytearray()
        while len(chunks) < size:
            chunk = connection.recv(size - len(chunks))
            if not chunk:
                raise ConnectionError("LIVI closed the connection")
            chunks.extend(chunk)
        return bytes(chunks)

    size, = struct.unpack("<I", exact(4))
    if not 0 < size <= MAX_FRAME:
        raise ValueError("Invalid LIVI message size")
    message = json.loads(exact(size))
    if not isinstance(message, dict):
        raise ValueError("Invalid LIVI message")
    return message


def send(connection, message):
    data = json.dumps(message).encode()
    connection.sendall(struct.pack("<I", len(data)) + data)


def action(connection, identifier, value):
    send(connection, {"type": "action", "id": identifier, "action": value})
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        connection.settimeout(max(0.01, deadline - time.monotonic()))
        message = receive(connection)
        if message.get("type") == "reply" and message.get("id") == identifier:
            if message.get("error"):
                # Errors may echo configuration; never expose their contents.
                raise RuntimeError("LIVI rejected the action")
            return
    raise TimeoutError("LIVI did not acknowledge the action")


@contextmanager
def connect(client, *, timeout=10):
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(timeout)
        connection.connect(str(runtime / "livi/core.sock"))
        send(connection, {"type": "hello", "protocol": PROTOCOL, "client": client})
        # Welcome contains secrets: consumers must never print or save it whole.
        welcome = receive(connection)
        if welcome.get("type") != "welcome" or welcome.get("protocol") != PROTOCOL:
            raise RuntimeError("Unsupported LIVI IPC protocol")
        yield connection, welcome
