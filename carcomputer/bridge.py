import argparse
import json
import logging
import signal
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from .elm import ELM, PIDS, raw_current_data
from .state import State, load_config, read_gps
from .console_host import ConsoleHost
from .polling import PollSchedule
from .capabilities import Capabilities

# Keep stock LIVI's existing telemetry contract independent of the much larger
# App Lab/CSV/Cloud catalog. New values remain in the full host snapshot.
LIVI_FIELDS = ('coolantC', 'rpm', 'speedKph', 'iatC', 'throttlePct', 'fuelPct', 'batteryV', 'ambientC', 'gps', 'ts')


def projection_telemetry(telemetry):
    return {key: telemetry[key] for key in LIVI_FIELDS if key in telemetry}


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
    capabilities = Capabilities(state.directory, state.db)
    capabilities.select(config['obd_address'])
    console = ConsoleHost(args.config)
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
    retry_delay = 10
    retry_failed = False
    last_error_log = -60
    selection_revision = -1
    schedule = PollSchedule()
    try:
        while running:
            address, channel, revision = console.devices.selection()
            if revision != selection_revision:
                if elm:
                    elm.close()
                    elm = None
                config.update(obd_address=address, obd_channel=channel)
                capabilities.select(console.devices.snapshot()['obd']['address'])
                state.values.clear()
                state.raw_pids.clear()
                schedule = PollSchedule()
                with console.lock:
                    console.pending = False
                    console.pending_engine_off = False
                    console.clear_confirmation = None
                    console.preparation_error = None
                    console.latest = None
                retry_at, selection_revision = 0, revision
                retry_delay = 10
                retry_failed = False
                console.devices.obd_status(False, revision=revision)
            if (config["obd_address"] and elm is None and time.monotonic() >= retry_at and
                    console.devices.obd_retry_allowed(retry_failed)):
                try:
                    elm = ELM(config["obd_address"], config["obd_channel"], config["obd_timeout_seconds"])
                    state.values.clear()
                    state.raw_pids.clear()
                    schedule = PollSchedule()
                    capabilities.connected(elm.supported_pids)
                    logging.info("ELM327 connected; telemetry=%s; supported Mode 01 PIDs=%s",
                                 ','.join(PIDS[pid][0] if pid in PIDS else f'raw-01{pid:02X}' for pid in elm.pids),
                                 ','.join(f'{pid:02X}' for pid in sorted(elm.supported_pids)))
                except (OSError, ValueError, AttributeError) as error:
                    logging.warning("ELM327 connection failed: %s", error)
                    console.devices.obd_status(False, "Adapter connection failed; check ignition, range, PIN and RFCOMM channel. Retrying automatically.", revision=revision)
                    retry_at = time.monotonic() + retry_delay
                    retry_delay = min(60, retry_delay*2)
                    retry_failed = True
                else:
                    retry_delay = 10
                    retry_failed = False
                    console.devices.obd_status(True, revision=revision)
            performance = console.performance_active()
            if elm:
                try:
                    for pid in schedule.plan(elm.pids, performance):
                        if not running or console.devices.selection()[2] != revision or console.diagnostic_pending():
                            break
                        readings = elm.read_many(pid)
                        state.raw_reading(pid, elm.last_reply, readings)
                        capabilities.reading(pid, readings, state.raw_pids.get(f'01{pid:02X}'))
                        # Unknown advertised PIDs keep raw evidence, but no
                        # guessed numeric interpretation reaches the display.
                        schedule.result(pid, bool(readings) if pid in PIDS else raw_current_data(elm.last_reply, pid))
                        for field, value in readings.items():
                            state.update(field, value)
                        current = state.snapshot(config['stale_seconds'], True, read_gps(config['gps_file'], config['stale_seconds']))
                        current['obd_address'] = console.devices.snapshot()['obd']['address']
                        current['obd_profile'] = capabilities.snapshot()
                        console.publish(current)  # Publish before another slow query.
                except (OSError, ValueError) as error:
                    logging.warning("ELM327 disconnected: %s", error)
                    elm.close()
                    elm = None
                    console.devices.obd_status(False, "Adapter disconnected; retrying automatically. Check power and range.", revision=revision)
                    retry_at = time.monotonic() + 10
                    retry_failed = False # Allow one recovery of a previously working connection.
            if console.devices.selection()[2] != revision:
                continue # Close the old owner before publishing or scanning again.
            gps = read_gps(config["gps_file"], config["stale_seconds"])
            snapshot = state.snapshot(config["stale_seconds"], elm is not None, gps)
            snapshot["obd_address"] = console.devices.snapshot()['obd']['address']
            snapshot['obd_profile'] = capabilities.snapshot()
            console.publish(snapshot)
            # Diagnostic requests interrupt background rotation and run through
            # this owner before file/network work can delay their fresh checks.
            if console.devices.selection()[2] == revision:
                console.perform_scan(elm)
            state.save(snapshot)
            try:
                push(config["livi_url"], projection_telemetry(snapshot["telemetry"]))
            except (OSError, URLError) as error:
                if time.monotonic() - last_error_log >= 60:
                    logging.warning("LIVI telemetry unavailable: %s", error)
                    last_error_log = time.monotonic()
            if args.once:
                break
            extended = elm is not None and len(elm.pids) > 8
            deadline = time.monotonic() + (min(.1, config['poll_seconds']) if performance or extended else config['poll_seconds'])
            while running and time.monotonic() < deadline and not console.diagnostic_pending():
                time.sleep(min(0.2, max(0, deadline - time.monotonic())))
    finally:
        console.close()
        if elm:
            elm.close()
        state.close()
        capabilities.save()


if __name__ == "__main__":
    main()
