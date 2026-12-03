#!/usr/bin/env python3
"""Idempotent startup for a prepared App Lab app, including manual App Lab Run."""
import argparse
import json
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    args = parser.parse_args()
    app = str(args.app.expanduser().resolve())
    details = json.loads(subprocess.check_output(
        ["arduino-app-cli", "app", "details", app, "--format", "json"], text=True))
    if details.get("status") == "running":
        print("Vehicle Console is already running in App Lab")
    else:
        subprocess.run(["arduino-app-cli", "app", "start", app, "--no-prepare"], check=True)
    # App Lab returns when the container starts; WebUI needs a little longer.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urlopen("http://127.0.0.1:7000/api/state", timeout=2) as response:
                if response.status == 200 and json.load(response).get("schema") == 1:
                    print("Vehicle Console WebUI is ready on port 7000")
                    return
        except (OSError, ValueError):
            pass
        time.sleep(.25)
    raise SystemExit("Vehicle Console did not become ready on port 7000")


if __name__ == "__main__":
    main()
