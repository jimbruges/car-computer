#!/usr/bin/env python3
"""Back up and flash the Movement sketch locally on the UNO Q (no host sudo)."""
import argparse
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flash", action="store_true", help="replace the current MCU sketch and its pinned Zephyr runtime")
    parser.add_argument("--build", type=Path, default=ROOT / "artifacts/vehicle-sensors")
    args = parser.parse_args()
    if not args.flash:
        raise SystemExit("Build first, then use --flash to replace the MCU sketch")
    platform = Path.home() / ".arduino15/packages/arduino/hardware/zephyr/1.1.0"
    openocd = Path("/opt/openocd/bin/openocd")
    if not openocd.is_file() or not (platform / "platform.txt").is_file():
        raise SystemExit("Run this on the UNO Q with arduino:zephyr@1.1.0 installed")
    build = args.build.expanduser().resolve()
    sketch = build / "vehicle-sensors.ino.elf-zsk.bin"
    if not sketch.is_file():
        raise SystemExit("Compile the firmware with scripts/build-vehicle-mcu.py first")
    os.umask(0o077)
    command = [str(openocd), "-s", "/opt/openocd", "-f", "openocd_gpiod.cfg"]
    backup = build / "mcu-before-vehicle-console.bin"
    if not backup.exists() or backup.stat().st_size != 2097152:
        temporary = backup.with_suffix(".partial")
        print("Saving 2 MB of MCU flash; the GPIO debugger may take several minutes", flush=True)
        try:
            subprocess.run(command + ["-c", "reset_config srst_only srst_nogate srst_push_pull connect_assert_srst; "
                           f"init; reset halt; dump_image {{{temporary}}} 0x08000000 0x200000; reset; shutdown"],
                           check=True, timeout=300)
            if temporary.stat().st_size != 2097152:
                raise ValueError("MCU backup incomplete")
            temporary.replace(backup)
        except (subprocess.SubprocessError, ValueError):
            subprocess.run(command + ["-c", "init; reset; shutdown"], timeout=15)
            raise
    print(f"Preserved MCU backup: {backup}", flush=True)
    # Use the installed 1.1.0 recipe, including its matching MCU runtime and startup
    # sequence. The older /usr/local/bin/arduino-flash helper uses another offset.
    loader = platform / "firmwares/zephyr-arduino_uno_q_stm32u585xx.elf"
    recipe = platform / "variants/arduino_uno_q_stm32u585xx/flash_sketch.cfg"
    subprocess.run(command + ["-c", f"set filename0 {{{loader}}}", "-c", f"set filename1 {{{sketch}}}",
                   "-f", str(recipe)], check=True, timeout=300)
    print("Movement sketch flashed; Linux and LIVI do not need restarting")


if __name__ == "__main__":
    main()
