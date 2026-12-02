#!/usr/bin/env python3
"""Fetch a fixed release and its matching installer. No latest-at-install-time."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
lock = json.loads((ROOT / "config/versions.json").read_text())
artifacts = ROOT / "artifacts"
artifacts.mkdir(exist_ok=True)
image = artifacts / "LIVI.AppImage"
def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()

if not image.exists() or digest(image) != lock["livi_sha256"]:
    temporary = image.with_suffix(".download")
    with urlopen(lock["livi_url"], timeout=60) as response, temporary.open("wb") as target:
        shutil.copyfileobj(response, target)
    if digest(temporary) != lock["livi_sha256"]:
        temporary.unlink()
        raise SystemExit("LIVI download checksum mismatch")
    temporary.replace(image)
image.chmod(0o755)
with tempfile.TemporaryDirectory(prefix="unoq-livi-") as temp:
    subprocess.run(["git", "init", "-q", temp], check=True)
    subprocess.run(["git", "-C", temp, "fetch", "--depth", "1",
                    "https://github.com/f-io/LIVI.git", lock["livi_commit"]], check=True)
    subprocess.run(["git", "-C", temp, "checkout", "--detach", "FETCH_HEAD"], check=True)
    source = Path(temp)
    shutil.copytree(source / "scripts/install", artifacts / "livi/scripts/install", dirs_exist_ok=True)
    for filename in ("LICENSE", "NOTICE", "README.md"):
        shutil.copy2(source / filename, artifacts / "livi" / filename)
    (artifacts / "livi/COMMIT").write_text(lock["livi_commit"] + "\n")
print(f"Prepared LIVI {lock['livi_version']} and matching installer in {artifacts}")
