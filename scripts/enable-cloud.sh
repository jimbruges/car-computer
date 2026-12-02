#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$HOME/.config/unoq-car-computer/cloud.env"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Create $ENV_FILE with ARDUINO_DEVICE_ID and ARDUINO_SECRET_KEY first; see README.md." >&2
  exit 1
fi
chmod 600 "$ENV_FILE"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install -r "$ROOT/requirements-cloud.txt"
systemctl --user enable --now unoq-car-cloud.service
