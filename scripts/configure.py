#!/usr/bin/env python3
"""Merge board-specific settings, preserving paired devices and local secrets."""
import json
import os
from pathlib import Path
import secrets
import shutil

ROOT = Path(__file__).resolve().parents[1]
directory = Path.home() / ".config/unoq-car-computer"
directory.mkdir(parents=True, exist_ok=True)
config = directory / "config.json"
if not config.exists():
    shutil.copy2(ROOT / "config/default.json", config)
config.chmod(0o600)
livi_file = Path.home() / ".config/LIVI/config.json"
livi_file.parent.mkdir(parents=True, exist_ok=True)
data = json.loads(livi_file.read_text()) if livi_file.exists() else {}
if livi_file.exists() and not livi_file.with_suffix(".before-unoq.json").exists():
    shutil.copy2(livi_file, livi_file.with_suffix(".before-unoq.json"))
country = os.environ.get("UNOQ_WIFI_COUNTRY", data.get("country", "GB")).upper()
if len(country) != 2 or not country.isalpha():
    raise SystemExit("UNOQ_WIFI_COUNTRY must be a two-letter country code")
data.update({"wirelessAaEnabled": True, "wirelessCpEnabled": False,
             "airplayEnabled": False, "pairingEnabled": True,
             "wifiInterface": "wlan0", "btAdapter": "hci0",
             "wifiDedicatedInterface": False, "wifiType": "5ghz",
             "wifiChannel": 36, "wifiChannelWidth": 20, "country": country,
             "carName": "UNO Q Car Computer", "projectionWidth": 1280,
             "projectionHeight": 800, "projectionFps": 30,
             "darkMode": True, "bindShell": False})
data["kiosk"] = {"cluster": False, "aux": False,
                 **data.get("kiosk", {}), "main": True}
data["displayRotation"] = {"main": 90, "cluster": 0, "aux": 0}
data["displayConnector"] = {"main": "DSI-1", "cluster": "", "aux": ""}
data["dashboard"] = {"main":False, "cluster":False, "aux":False}
data.setdefault("audioOutputDevice", "alsa_output.platform-sound.HiFi__LineOut__sink")
data.setdefault("audioOutputDeviceLabel", "Built-in Audio Lineout playback")
if not data.get("wifiPassword"):
    data["wifiPassword"] = secrets.token_urlsafe(18)
livi_file.write_text(json.dumps(data, indent=2) + "\n")
livi_file.chmod(0o600)
print(f"Configured wireless Android Auto ({country}); telemetry settings: {config}")
