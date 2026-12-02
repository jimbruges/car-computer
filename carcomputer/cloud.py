"""Publish the latest fresh sample through Arduino's official Python SDK.

Projection and OBD remain independent of the cloud process. Local history is
retained; this publisher does not claim to backfill Cloud's historical charts.
"""
import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import time

from .state import load_config


def apply_sample(client, sample, fields, stale_seconds, now=None):
    now = time.time() if now is None else now
    fresh = 0 <= now - sample["updated_at"] <= stale_seconds
    delay = now - sample["updated_at"]
    telemetry = sample["telemetry"]
    ages = sample.get("field_ages", {})
    valid_fields = [field for field in fields if telemetry.get(field) is not None
                    and 0 <= ages.get(field, float("inf")) + delay <= stale_seconds]
    gps = telemetry.get("gps")
    gps_fresh = fresh and sample["gps_fresh"] and bool(gps) and (
        0 <= now - gps.get("fixTs", 0) / 1000 <= stale_seconds)
    client["obdFresh"] = fresh and sample["obd_fresh"] and bool(valid_fields)
    client["gpsFresh"] = gps_fresh
    client["validFields"] = ",".join((valid_fields if fresh else []) + (["location"] if gps_fresh else []))
    if not fresh:
        return
    for field in valid_fields:
        client[field] = telemetry[field]
    if gps_fresh:
        client["location"].lat = gps["lat"]
        client["location"].lon = gps["lng"]
    client["sampleTime"] = datetime.fromtimestamp(sample["updated_at"], timezone.utc).isoformat()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    config = load_config(args.config)
    logging.basicConfig(level=logging.INFO)
    from arduino_iot_cloud import ArduinoCloudClient, Location, Task
    device_id = os.environ["ARDUINO_DEVICE_ID"]
    client = ArduinoCloudClient(device_id=device_id, username=device_id,
                                password=os.environ["ARDUINO_SECRET_KEY"])
    for field in config["cloud_fields"] + ["sampleTime", "validFields"]:
        client.register(field, value=None)
    client.register("obdFresh", value=False)
    client.register("gpsFresh", value=False)
    client.register(Location("location", lat=None, lon=None))
    def publish(cloud, _):
        try:
            sample = json.loads((Path(config["state_dir"]) / "latest.json").read_text())
            apply_sample(cloud, sample, config["cloud_fields"], config["stale_seconds"])
        except (OSError, ValueError, KeyError, TypeError):
            cloud["obdFresh"] = False
            cloud["gpsFresh"] = False
    client.register(Task("telemetry_reader", on_run=publish,
                         interval=config["cloud_interval_seconds"]))
    client.start()


if __name__ == "__main__":
    main()
