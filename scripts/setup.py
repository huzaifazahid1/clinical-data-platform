"""Prepare this laptop: virtual environment, packages, data files, then a check.

Uses only the standard library. Safe to run again.

    python scripts/setup.py
"""

import os
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
VENV = ROOT / ".venv"
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
FILES = ["patients.csv", "conditions.csv", "medications.csv", "observations.csv"]


def unpack_data() -> None:
    """Bring the four CSVs to data/raw/, from a zip or a subfolder placed there."""
    for name in FILES:
        target = RAW / name
        if target.is_file():
            continue
        nested = next((p for p in RAW.rglob(name) if p.is_file()), None)
        if nested:
            shutil.move(nested, target)
            print(f"  moved {name} into data/raw/")
            continue
        for archive in sorted(RAW.glob("*.zip")):
            with zipfile.ZipFile(archive) as bundle:
                member = next((m for m in bundle.namelist()
                               if m.rsplit("/", 1)[-1] == name and not m.startswith("__MACOSX")), None)
                if member:
                    partial = target.with_suffix(".partial")
                    with bundle.open(member) as source, partial.open("wb") as out:
                        shutil.copyfileobj(source, out)
                    partial.replace(target)
                    print(f"  unpacked {name}")
                    break


def main() -> int:
    if sys.version_info < (3, 11):
        print(f"Python {sys.version.split()[0]} is too old. Install Python 3.11 or newer, then run this again.")
        return 1

    print("Virtual environment", flush=True)
    if not VENV_PYTHON.is_file():
        venv.create(VENV, with_pip=True)

    print("Packages", flush=True)
    install = [VENV_PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check",
               "-r", ROOT / "requirements.txt"]
    if subprocess.run(install).returncode:
        print("Package install failed. Read the message above.")
        return 1

    print("Data files", flush=True)
    unpack_data()

    return subprocess.run([VENV_PYTHON, ROOT / "scripts" / "check_setup.py"]).returncode


if __name__ == "__main__":
    sys.exit(main())
