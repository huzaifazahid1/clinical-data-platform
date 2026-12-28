"""Paths, clinical codes and the minimum count. The only home for such constants."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = Path(__file__).resolve().parent / "reference"
WEB_DIR = ROOT / "web"
BUILD_DIR = ROOT / "build"

# Names of the files the pipeline creates inside the build folder.
DATABASE_NAME = "clinic.duckdb"
SECRET_NAME = "secret.key"
LEDGER_NAME = "ledger.jsonl"

PRODUCT_NAME = "Clinical data platform"

# A count under this is never shown, and neither is a difference under this.
MINIMUM_COUNT = 10

MAXIMUM_AGE = 120

# Each patient's dates move by 1 to this many days, earlier or later.
LARGEST_DATE_SHIFT = 365

# The four files, and the columns the pipeline cannot work without.
REQUIRED_COLUMNS = {
    "patients": ["Id", "BIRTHDATE", "DEATHDATE", "GENDER"],
    "conditions": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "medications": ["START", "STOP", "PATIENT", "CODE", "DESCRIPTION"],
    "observations": ["DATE", "PATIENT", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"],
}

GEMINI_DEFAULT_MODEL = "gemini-3.8-flash"
GEMINI_TIMEOUT_SECONDS = 10
