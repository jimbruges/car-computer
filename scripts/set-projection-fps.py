#!/usr/bin/env python3
"""Change the pinned LIVI release's projection frame rate through local IPC."""
import argparse
import json
import os
from pathlib import Path
import socket
import struct
import time

PROTOCOL = 11
MAX_FRAME = 8 * 1024 * 1024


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
    return json.loads(exact(size))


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
                raise RuntimeError("LIVI rejected the action")
            return
    raise TimeoutError("LIVI did not acknowledge the action")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fps", type=int, choices=(30, 60))
    parser.add_argument("--resolution", choices=("full", "low"),
                        help="full: 1280x800; low: 800x500 (480p Android Auto tier)")
    parser.add_argument("--cluster", choices=("original", "light"),
                        help="original: 1280x720/60 fps; light: 800x480/30 fps auxiliary stream")
    parser.add_argument("--apply", action="store_true",
                        help="apply immediately; connected phones briefly reconnect")
    args = parser.parse_args()
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.settimeout(10)
        connection.connect(str(runtime / "livi/core.sock"))
        send(connection, {"type": "hello", "protocol": PROTOCOL,
                          "client": "UNO Q projection settings"})
        # Welcome contains the full configuration; never print or save it.
        welcome = receive(connection)
        if welcome.get("type") != "welcome" or welcome.get("protocol") != PROTOCOL:
            raise RuntimeError("Unsupported LIVI IPC protocol")
        patch = {"projectionFps": args.fps}
        if args.resolution:
            width, height = (1280, 800) if args.resolution == "full" else (800, 500)
            patch.update(projectionWidth=width, projectionHeight=height)
        if args.cluster:
            width, height, fps = ((1280, 720, 60) if args.cluster == "original"
                                  else (800, 480, 30))
            patch.update(clusterWidth=width, clusterHeight=height, clusterFps=fps)
        action(connection, 1, {"kind": "setConfig", "patch": patch})
        if args.apply:
            action(connection, 2, {"kind": "applySettings"})
    print(f"Saved {args.fps} fps. " + ("Applying now; phones may reconnect."
          if args.apply else "Reconnect the phone to apply."))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ConnectionError) as error:
        raise SystemExit(f"Could not change projection frame rate: {type(error).__name__}")
