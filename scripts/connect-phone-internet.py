#!/usr/bin/env python3
"""Connect a paired phone's Bluetooth PAN internet without changing projection Wi-Fi."""
import argparse
import re
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="paired phone Bluetooth MAC address")
    parser.add_argument("--autoconnect", action="store_true", help="reconnect when this phone offers tethering")
    args = parser.parse_args()
    address = args.address.upper()
    if not re.fullmatch(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}", address):
        raise SystemExit("Expected a Bluetooth MAC address")
    profiles = subprocess.check_output(["nmcli", "-t", "-f", "UUID,TYPE", "connection", "show"], text=True)
    selected = None
    for line in profiles.splitlines():
        identifier, kind = line.split(":", 1)
        if kind != "bluetooth":
            continue
        existing = subprocess.check_output(["nmcli", "-g", "bluetooth.bdaddr", "connection", "show", identifier], text=True).strip()
        if existing.upper() == address:
            selected = identifier
            break
    if selected is None:
        selected = f"UNO Q phone internet {address.replace(':', '')[-6:]}"
        subprocess.run(["nmcli", "connection", "add", "type", "bluetooth", "con-name", selected,
                        "bluetooth.type", "panu", "bluetooth.bdaddr", address], check=True)
    subprocess.run(["nmcli", "connection", "modify", selected, "connection.autoconnect",
                    "yes" if args.autoconnect else "no", "connection.autoconnect-retries", "1",
                    "ipv4.route-metric", "750"], check=True)
    subprocess.run(["nmcli", "connection", "up", selected], check=True)
    subprocess.run(["ip", "route", "show", "default"], check=True)
    request = Request("https://api2.arduino.cc", method="HEAD")
    try:
        with urlopen(request, timeout=15) as response:
            status = response.status
    except HTTPError as response:
        status = response.code
    print(f"Arduino API reachable over HTTPS (HTTP {status}); Cloud credentials still required")
    print(f"To disable reconnection: nmcli connection modify '{selected}' connection.autoconnect no")


if __name__ == "__main__":
    main()
