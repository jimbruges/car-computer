#!/usr/bin/env python3
"""Connect an imported App Lab app to the existing telemetry owner, without root."""
import argparse
import json
import os
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="imported App Lab app directory")
    parser.add_argument("--autostart", action="store_true", help="start the prepared Python app at board boot")
    args = parser.parse_args()
    app = args.app.expanduser().resolve()
    if not (app / "app.yaml").is_file() or not (app / "python/main.py").is_file():
        raise SystemExit("Expected an imported Vehicle Console app")
    path = Path.home() / ".config/unoq-car-computer/config.json"
    config = json.loads(path.read_text())
    backup = path.with_name("config.before-vehicle-console.json")
    if not backup.exists():
        backup.write_text(path.read_text())
        backup.chmod(0o600)
    host = app / "data/host"
    host.mkdir(parents=True, exist_ok=True)
    config["console_socket"] = str(host / "vehicle.sock")
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(config, indent=2) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)
    runtime = f"/run/user/{os.getuid()}"
    environment = {**os.environ, "XDG_RUNTIME_DIR": runtime,
                   "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"}
    subprocess.run(["systemctl", "--user", "restart", "unoq-car-telemetry.service"], check=True,
                   env=environment)
    if args.autostart:
        if (app / "sketch").exists():
            raise SystemExit("For autostart use the Python-only app with the Movement sketch flashed separately")
        root = Path(__file__).resolve().parents[1]
        units = Path.home() / ".config/systemd/user"
        units.mkdir(parents=True, exist_ok=True)
        template = (root / "systemd/unoq-vehicle-console.service").read_text()
        import shutil
        cli = shutil.which("arduino-app-cli")
        if not cli:
            raise SystemExit("Arduino App Lab CLI is required for autostart")
        content = template.replace("/usr/bin/arduino-app-cli", cli).replace("__APP__", '"' + str(app) + '"')
        content = content.replace("__STARTER__", '"' + str(root / "scripts/start-vehicle-app.py") + '"')
        (units / "unoq-vehicle-console.service").write_text(content)
        subprocess.run(["systemctl", "--user", "daemon-reload"], env=environment, check=True)
        subprocess.run(["systemctl", "--user", "enable", "--now", "unoq-vehicle-console.service"], env=environment, check=True)
    applications = Path.home() / ".local/share/applications"
    applications.mkdir(parents=True, exist_ok=True)
    launcher = Path(__file__).resolve().parent / "open-vehicle-console.py"
    (applications / "unoq-vehicle-console.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=Vehicle Console\n"
        "Comment=Vehicle diagnostics and Modulino Movement alongside LIVI\n"
        f'Exec=/usr/bin/python3 "{launcher}"\nIcon=applications-science\nTerminal=false\nCategories=Utility;\n')
    print("Vehicle Console linked to the existing OBD owner. LIVI was not restarted.")


if __name__ == "__main__":
    main()
