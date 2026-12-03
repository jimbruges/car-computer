import argparse
import json
import logging
import signal
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from .elm import ELM
from .state import State, load_config, read_gps
from .console_host import ConsoleHost


def push(url, telemetry):
    request = Request(url, data=json.dumps(telemetry, allow_nan=False).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=2) as response:
        response.read(1024)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    config = load_config(args.config)
    state = State(config["state_dir"], config["history_rows"])
    console = ConsoleHost()
    if config.get("console_socket"):
        console.start(config["console_socket"])
    running = True
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    elm = None
    retry_at = 0
    last_error_log = -60
    try:
        while running:
            if config["obd_address"] and elm is None and time.monotonic() >= retry_at:
                try:
                    elm = ELM(config["obd_address"], config["obd_channel"], config["obd_timeout_seconds"])
                    logging.info("ELM327 connected; %d supported telemetry PIDs", len(elm.pids))
                except (OSError, ValueError, AttributeError) as error:
                    logging.warning("ELM327 connection failed: %s", error)
                    retry_at = time.monotonic() + 10
            if elm:
                try:
                    for pid in elm.pids:
                        if not running:
                            break
                        reading = elm.read(pid)
                        if reading:
                            state.update(*reading)
                except (OSError, ValueError) as error:
                    logging.warning("ELM327 disconnected: %s", error)
                    elm.close()
                    elm = None
                    retry_at = time.monotonic() + 10
            gps = read_gps(config["gps_file"], config["stale_seconds"])
            snapshot = state.snapshot(config["stale_seconds"], elm is not None, gps)
            console.publish(snapshot)
            state.save(snapshot)
            try:
                push(config["livi_url"], snapshot["telemetry"])
            except (OSError, URLError) as error:
                if time.monotonic() - last_error_log >= 60:
                    logging.warning("LIVI telemetry unavailable: %s", error)
                    last_error_log = time.monotonic()
            # The polling thread owns all ELM operations; never race a second socket.
            console.perform_scan(elm)
            if args.once:
                break
            deadline = time.monotonic() + config["poll_seconds"]
            while running and time.monotonic() < deadline:
                time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    finally:
        console.close()
        if elm:
            elm.close()
        state.close()


if __name__ == "__main__":
    main()
