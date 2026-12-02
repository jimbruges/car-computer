#!/usr/bin/env python3
"""Apply a native LIVI colour preset live, or restore the previous appearance."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile

from livi_ipc import action, connect

ROOT = Path(__file__).resolve().parents[1]
COLOR_KEYS = tuple(f"{role}Color{mode}" for mode in ("Dark", "Light")
                   for role in ("primary", "highlight", "background", "text"))
KEYS = (*COLOR_KEYS, "darkMode")


def validate_patch(patch):
    if not isinstance(patch, dict) or set(patch) != set(KEYS):
        raise ValueError("Appearance must contain only the nine supported theme keys")
    if type(patch["darkMode"]) is not bool:
        raise ValueError("darkMode must be a boolean")
    for key in COLOR_KEYS:
        value = patch[key]
        # null and empty string are both existing LIVI default representations.
        if value is not None and value != "" and (
                not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value)):
            raise ValueError("Colours must be #RRGGBB or native defaults")
    return patch


def read_backup(path):
    saved = json.loads(path.read_text())
    if not isinstance(saved, dict) or saved.get("version") != 1:
        raise ValueError("Unsupported appearance backup")
    return validate_patch(saved.get("config"))


def save_baseline(path, config):
    if path.exists():
        read_backup(path)  # Refuse to overwrite an invalid or unrelated backup.
        return
    if not isinstance(config, dict) or any(key not in config for key in KEYS):
        raise ValueError("LIVI did not provide the expected appearance settings")
    baseline = validate_patch({key: config[key] for key in KEYS})
    path.parent.mkdir(parents=True, exist_ok=True)
    # Atomic, exclusive creation: repeated theme switches preserve the original.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as temp:
        temporary = Path(temp.name)
        try:
            json.dump({"version": 1, "config": baseline}, temp, indent=2)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                read_backup(path)
        finally:
            temporary.unlink(missing_ok=True)


def apply_theme(connection, welcome, patch, backup):
    validate_patch(patch)
    save_baseline(backup, welcome.get("state", {}).get("config"))
    action(connection, 1, {"kind": "setConfig", "patch": patch})


def restore_theme(connection, backup):
    patch = read_backup(backup)
    action(connection, 1, {"kind": "setConfig", "patch": patch})
    # Keep the baseline on rejection/timeout so restore can be retried.
    backup.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=("renault-orange", "livi-default", "restore", "list"))
    parser.add_argument("--mode", choices=("dark", "light"),
                        help="select dark amber text or light orange-backlit mode")
    args = parser.parse_args()
    if args.mode and args.theme in ("list", "restore"):
        parser.error("--mode applies only to a colour preset")
    if args.theme == "list":
        for path in sorted((ROOT / "config/themes").glob("*.json")):
            preset = json.loads(path.read_text())
            print(f"{path.stem}: {preset['name']}")
        return
    state = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local/state")))
    backup = state / "unoq-car-computer/appearance-before-theme.json"
    if args.theme == "restore":
        # Validate before connecting; do not change anything without a baseline.
        read_backup(backup)
        with connect("UNO Q appearance restore") as (connection, _):
            restore_theme(connection, backup)
        print("Restored previous colours and dark mode. Applied live.")
        return
    preset = json.loads((ROOT / "config/themes" / f"{args.theme}.json").read_text())
    patch = validate_patch(preset["config"]).copy()
    if args.mode:
        patch["darkMode"] = args.mode == "dark"
    with connect("UNO Q colour theme") as (connection, welcome):
        apply_theme(connection, welcome, patch, backup)
    print(f"Applied {preset['name']} ({'dark' if patch['darkMode'] else 'light'}). "
          "Previous appearance saved; use 'restore' to undo.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ConnectionError, KeyError, TypeError) as error:
        # Keep paths, full IPC state and any echoed credentials out of diagnostics.
        raise SystemExit(f"Could not change theme: {type(error).__name__}. "
                         "Run as the LIVI user with the display service running; "
                         "restore also requires a saved appearance backup.")
