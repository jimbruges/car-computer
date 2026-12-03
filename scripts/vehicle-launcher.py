#!/usr/bin/env python3
"""Open Vehicle Console when LIVI's native reverse-camera button is selected.

LIVI publishes its selected page in state/status.json. This process observes
that file and owns the independent app window; it creates no launcher surface.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import selectors
import signal
import socket
import stat
import subprocess
import threading
import time

from livi_ipc import connect, open_page, receive
from console_health import console_ready

ROOT = Path(__file__).resolve().parents[1]
ENTRY_PAGE = "/camera"


def read_ui_path(path):
    with path.open("rb") as stream:
        content = stream.read(65537)
    if len(content) > 65536:
        raise ValueError("LIVI status file is too large")
    value = json.loads(content)
    if not isinstance(value, dict) or value.get("version") != 2:
        raise ValueError("Unsupported LIVI status format")
    payload = value.get("payload")
    ui = payload.get("ui") if isinstance(payload, dict) else None
    page = ui.get("path") if isinstance(ui, dict) else None
    if not isinstance(page, str) or not page.startswith("/") or len(page) > 256:
        raise ValueError("Invalid LIVI UI path")
    return page


class PageGate:
    """React once per entry, ignoring saved state at startup/reconnection."""
    def __init__(self):
        self.generation = None
        self.page = None

    def observe(self, generation, page):
        if generation != self.generation:
            self.generation, self.page = generation, page
            return False
        before, self.page = self.page, page
        return page == ENTRY_PAGE and before != page


class CoreMonitor:
    """Validate the IPC protocol and track core restarts without retaining state."""
    def __init__(self):
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.connection = None
        self.connected = False
        self.generation = 0
        self.worker = threading.Thread(target=self.run, daemon=True, name="livi-monitor")
        self.worker.start()

    def status(self):
        with self.lock:
            return self.connected, self.generation

    def run(self):
        while not self.stop_event.is_set():
            try:
                with connect("UNO Q native vehicle launcher") as (connection, welcome):
                    del welcome  # Never log or cache LIVI's secret-bearing welcome.
                    connection.settimeout(None)
                    with self.lock:
                        self.connection = connection
                        self.generation += 1
                        self.connected = True
                    while not self.stop_event.is_set():
                        receive(connection)  # Drain notifications; no full state mirror needed.
            except (OSError, ValueError, RuntimeError):
                pass
            finally:
                with self.lock:
                    self.connection = None
                    self.connected = False
            self.stop_event.wait(1)

    def close(self):
        self.stop_event.set()
        with self.lock:
            if self.connection is not None:
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
        self.worker.join(timeout=2)


def stop_child(child):
    if child is None or child.poll() is not None:
        return
    try:
        os.killpg(child.pid, signal.SIGTERM)
        child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid, signal.SIGKILL)
        child.wait(timeout=2)
    except ProcessLookupError:
        pass


class Launcher:
    def __init__(self, app, runtime, status_file):
        self.app, self.runtime, self.status_file = app, runtime, status_file
        self.starter = self.window = None
        self.started_at = 0
        self.error = None
        self.running = True
        self.gate = PageGate()
        self.stamp = None
        self.seen_generation = None
        self.selector = selectors.DefaultSelector()
        self.control_path = runtime / "unoq-vehicle-launcher.sock"
        self.lock = (runtime / "unoq-vehicle-launcher.lock").open("a")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if self.control_path.exists():
            if not stat.S_ISSOCK(self.control_path.stat().st_mode):
                raise ValueError("Launcher control path is not a socket")
            self.control_path.unlink()
        self.control = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.control.bind(str(self.control_path))
        self.control_path.chmod(0o600)
        self.control.listen(4)
        self.control.setblocking(False)
        self.selector.register(self.control, selectors.EVENT_READ)
        self.core = CoreMonitor()

    def console_open(self):
        with (self.runtime / "unoq-vehicle-console.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(lock, fcntl.LOCK_UN)
            return False

    def status(self):
        connected, _ = self.core.status()
        return {"connected": connected, "entry": "native-camera", "page": self.gate.page,
                "console_open": self.console_open(), "starting": self.starter is not None,
                "error": self.error}

    def open_console(self):
        if self.starter is not None or self.window is not None or self.console_open():
            return
        self.error = None
        self.started_at = time.monotonic()
        self.starter = subprocess.Popen(
            ["python3", str(ROOT / "scripts/start-vehicle-app.py"), str(self.app)],
            stdin=subprocess.DEVNULL, start_new_session=True)
        print("Vehicle Console requested from LIVI's native reverse-camera button", flush=True)

    def observe_page(self):
        connected, generation = self.core.status()
        if not connected:
            self.stamp = None
            return
        try:
            info = self.status_file.stat()
            stamp = (info.st_ino, info.st_mtime_ns, info.st_size)
            if stamp == self.stamp and generation == self.seen_generation:
                return
            page = read_ui_path(self.status_file)
        except (OSError, ValueError):
            return  # Missing/malformed status cannot launch anything.
        fresh_connection = generation != self.seen_generation
        self.stamp, self.seen_generation = stamp, generation
        entered = self.gate.observe(generation, page)
        if fresh_connection and page == ENTRY_PAGE and not self.console_open():
            # A saved camera page is not a new tap. Leave it so the native
            # button can be selected again after a reboot or service restart.
            try:
                open_page("projection")
            except (OSError, ValueError):
                self.error = "LIVI projection could not be opened"
        if entered:
            self.open_console()
        elif self.starter is not None and page != ENTRY_PAGE:
            stop_child(self.starter)
            self.starter = None  # Don't open a delayed window after the user leaves.

    def control_request(self):
        connection, _ = self.control.accept()
        with connection:
            connection.settimeout(.25)
            try:
                with connection.makefile("rb") as stream:
                    line = stream.readline(513)
                request = json.loads(line)
                if len(line) > 512 or not line.endswith(b"\n") or request not in ({"op": "status"}, {"op": "open"}):
                    raise ValueError("Invalid launcher request")
                if request["op"] == "open":
                    if not self.core.status()[0]:
                        raise ValueError("LIVI is unavailable")
                    self.open_console()
                reply = {"ok": True, "data": self.status()}
            except (OSError, ValueError, TypeError):
                reply = {"ok": False, "error": "Launcher operation unavailable"}
            try:
                connection.sendall((json.dumps(reply) + "\n").encode())
            except OSError:
                pass

    def tick(self):
        self.observe_page()
        if self.starter is not None:
            if self.starter.poll() is None and time.monotonic() - self.started_at > 45:
                stop_child(self.starter)
            if self.starter.poll() is not None:
                success = self.starter.returncode == 0
                self.starter = None
                if success and self.core.status()[0] and console_ready(timeout=.5):
                    self.window = subprocess.Popen(
                        ["python3", str(ROOT / "scripts/open-vehicle-console.py")],
                        stdin=subprocess.DEVNULL, start_new_session=True)
                else:
                    self.error = "Vehicle Console could not start; check its App Lab logs"
                    print(self.error, flush=True)
                    if self.core.status()[0] and self.gate.page == ENTRY_PAGE:
                        try:
                            open_page("projection")
                        except (OSError, ValueError):
                            pass
        if self.window is not None and self.window.poll() is not None:
            if self.window.returncode:
                self.error = "Vehicle Console window could not open"
                print(self.error, flush=True)
            self.window = None
            if self.gate.page == ENTRY_PAGE and self.core.status()[0]:
                try:
                    open_page("projection")  # Also recover from closing/crashing the window.
                except (OSError, ValueError):
                    self.error = "LIVI projection could not be opened"

    def run(self):
        print("Vehicle Console uses LIVI's native reverse-camera button", flush=True)
        try:
            while self.running:
                self.tick()
                for _, _ in self.selector.select(.1):
                    self.control_request()
        finally:
            stop_child(self.starter)
            stop_child(self.window)
            self.core.close()
            self.control.close()
            self.control_path.unlink(missing_ok=True)
            self.selector.close()
            self.lock.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--livi-status", type=Path,
                        default=Path.home() / ".config/LIVI/state/status.json")
    args = parser.parse_args()
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    os.environ["XDG_RUNTIME_DIR"] = str(runtime)
    launcher = Launcher(args.app.expanduser().resolve(), runtime, args.livi_status.expanduser())
    def stop(*_):
        launcher.running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    launcher.run()


if __name__ == "__main__":
    main()
