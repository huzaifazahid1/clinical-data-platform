"""Check that this laptop and the data folder are ready.

Uses only the standard library, so it can run before anything is installed.

    python scripts/check_setup.py
    python scripts/check_setup.py --data path/to/another/folder
"""

import argparse
import csv
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUIRED_COLUMNS = {
    "patients.csv": {"Id", "BIRTHDATE", "DEATHDATE", "GENDER"},
    "conditions.csv": {"START", "STOP", "PATIENT", "CODE", "DESCRIPTION"},
    "medications.csv": {"START", "STOP", "PATIENT", "CODE", "DESCRIPTION"},
    "observations.csv": {"DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"},
}
PACKAGES = ["duckdb", "fastapi", "uvicorn", "pydantic", "dotenv", "google.genai", "httpx", "pytest"]


def is_installed(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ModuleNotFoundError:  # raised when a parent package is missing
        return False


def data_problem(path: Path, required: set[str]) -> str | None:
    if not path.is_file():
        return f"not found at {path}"
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = set(next(csv.reader(handle), []))
    missing = sorted(required - header)
    return f"missing columns: {', '.join(missing)}" if missing else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=ROOT / "data" / "raw")
    data = parser.parse_args().data

    problems = 0

    def show(ok: bool, text: str) -> None:
        nonlocal problems
        problems += not ok
        print(f"  {'OK ' if ok else 'FIX'}  {text}")

    print("Python")
    show(sys.version_info >= (3, 11), f"{sys.version.split()[0]} (needs 3.11 or newer)")
    in_venv = sys.prefix != sys.base_prefix
    show(in_venv, "virtual environment is active" if in_venv else "activate .venv first")

    print("Packages")
    missing = [name for name in PACKAGES if not is_installed(name)]
    show(not missing, f"missing {', '.join(missing)}: python -m pip install -r requirements.txt"
         if missing else "all installed")

    print("Data")
    for name, required in REQUIRED_COLUMNS.items():
        problem = data_problem(data / name, required)
        show(problem is None, f"{name}: {problem}" if problem else name)

    print("Optional")
    has_env = (ROOT / ".env").is_file()
    print(f"  {'OK ' if has_env else '-- '}  .env {'found' if has_env else 'not created yet (only needed for Gemini)'}")

    print(f"\n{problems} thing(s) to fix." if problems else "\nReady.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
