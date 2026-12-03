#!/usr/bin/env python3
"""Build the Movement sketch offline with the installed core and locked libraries."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/vehicle-sensors")
    parser.add_argument("--cli", default="arduino-cli")
    args = parser.parse_args()
    installed = json.loads(subprocess.check_output([args.cli, "core", "list", "--format", "json"], text=True))
    platforms = installed.get("platforms", []) if isinstance(installed, dict) else installed
    if not any(p.get("id") == "arduino:zephyr" and p.get("installed_version") == "1.1.0" for p in platforms):
        raise SystemExit("Install arduino:zephyr@1.1.0 in App Lab/Arduino CLI before this offline build")
    libraries = json.loads((ROOT / "firmware/vehicle-sensors/libraries.lock.json").read_text())["libraries"]
    with tempfile.TemporaryDirectory(prefix="vehicle-mcu-") as directory:
        work = Path(directory)
        library_root = work / "libraries"
        library_root.mkdir()
        for library in libraries:
            archive = ROOT / "artifacts/mcu-libraries" / library["archiveFileName"]
            expected = library["checksum"].split(":", 1)[1]
            if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
                raise SystemExit(f"Missing/invalid {archive.name}; run scripts/fetch-mcu-libraries.py and deploy again")
            with zipfile.ZipFile(archive) as zipped:
                for entry in zipped.infolist():
                    target = (library_root / entry.filename).resolve()
                    if not target.is_relative_to(library_root.resolve()):
                        raise ValueError("Unsafe library archive path")
                zipped.extractall(library_root)
        sketch = work / "vehicle-sensors"
        sketch.mkdir()
        shutil.copyfile(ROOT / "firmware/vehicle-sensors/vehicle-sensors.ino", sketch / "vehicle-sensors.ino")
        # A profile creates another platform installation and may download even when
        # the same core is already present. This path verifies and uses the installed core.
        output = args.output.expanduser().resolve()
        output.mkdir(parents=True, exist_ok=True)
        subprocess.run([args.cli, "compile", "--fqbn", "arduino:zephyr:unoq",
                        "--libraries", str(library_root), "--output-dir", str(output), str(sketch)], check=True)
        shutil.copyfile(ROOT / "firmware/vehicle-sensors/libraries.lock.json", output / "libraries.lock.json")
        print(f"Built Movement firmware in {output}; compilation does not flash the MCU")


if __name__ == "__main__":
    main()
