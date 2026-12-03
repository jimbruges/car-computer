#!/usr/bin/env python3
"""Stage files over ADB. Never reboot or change USB role during deployment."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--adb", default="adb")
parser.add_argument("--serial", required=True)
args = parser.parse_args()
adb = [args.adb, "-s", args.serial]
subprocess.run(adb + ["shell", "mkdir", "-p", "/home/arduino/unoq-car-computer"], check=True)
with tempfile.TemporaryDirectory(prefix="unoq-deploy-") as temp:
    bundle = Path(temp) / "bundle.tar.gz"
    contents = ["carcomputer", "config/default.json", "config/versions.json", "config/app-lab-versions.json", "config/wireplumber", "config/themes", "scripts",
                "systemd", "tests", "docs", "apps", "firmware", "README.md", "requirements-cloud.txt"]
    if (ROOT / "artifacts").is_dir():
        contents.append("artifacts")
    subprocess.run(["tar", "--no-xattrs", "--exclude=__pycache__", "--exclude=apps/*/data",
                    "--exclude=apps/*/.cache", "-czf", str(bundle), "-C", str(ROOT), *contents],
                   env={**os.environ, "COPYFILE_DISABLE": "1"}, check=True)
    subprocess.run(adb + ["push", str(bundle), "/home/arduino/unoq-car-computer.tar.gz"], check=True)
    subprocess.run(adb + ["shell", "tar -xzf /home/arduino/unoq-car-computer.tar.gz -C /home/arduino/unoq-car-computer && rm /home/arduino/unoq-car-computer.tar.gz"], check=True)
print("Staged. In a board terminal run: bash ~/unoq-car-computer/scripts/install.sh")
