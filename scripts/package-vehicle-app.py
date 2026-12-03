#!/usr/bin/env python3
"""Export the standalone App Lab app; MCU replacement is an explicit option."""
import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def package(destination, with_mcu=False):
    source = ROOT / "apps/vehicle-console"
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if not path.is_file() or any(part in ("data", ".cache", "__pycache__") for part in path.parts):
                continue
            archive.write(path, str(path.relative_to(source)))
        if with_mcu:
            firmware = ROOT / "firmware/vehicle-sensors"
            archive.write(firmware / "vehicle-sensors.ino", "sketch/sketch.ino")
            archive.write(firmware / "sketch.yaml", "sketch/sketch.yaml")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--with-mcu", action="store_true", help="include motion sketch; App Lab Run flashes the MCU")
    args = parser.parse_args()
    package(args.output, args.with_mcu)
    print(f"App Lab archive: {args.output}. MCU sketch {'included' if args.with_mcu else 'not included'}.")


if __name__ == "__main__":
    main()
