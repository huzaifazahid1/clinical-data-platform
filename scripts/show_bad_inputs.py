"""Feed seven bad inputs to the real pipeline and API, and show how each is handled.

    python scripts/show_bad_inputs.py

Uses the invented patients in tests/fixtures. The official data and database are not touched.
"""

import sys
import tempfile
from pathlib import Path

import duckdb
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clinical_platform.api import create_app  # noqa: E402
from clinical_platform.config import DATABASE_NAME  # noqa: E402
from clinical_platform.pipeline import build  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"

# What was put in the file, and the rule that should catch it.
BAD_ROWS = [
    ("HbA1c of 48 labelled %", "impossible_value"),
    ("A test dated 2020-02-30", "bad_date"),
    ("A test for a patient who does not exist", "unknown_patient"),
    ("The same row twice", "repeated_row"),
    ("A test dated before birth", "before_birth"),
]


def check_bad_rows(build_dir: Path) -> list[tuple[str, str]]:
    build(FIXTURES / "bad_inputs", build_dir, say=lambda text: None)
    with duckdb.connect(str(build_dir / DATABASE_NAME), read_only=True) as con:
        results = []
        for title, rule in BAD_ROWS:
            row = con.execute("SELECT row_number, reason FROM rejects WHERE file = 'observations.csv' "
                              "AND rule = ? ORDER BY row_number LIMIT 1", [rule]).fetchone()
            results.append((title, f"Removed line {row[0]}. {row[1]}" if row else "NOT CAUGHT"))
        converted = con.execute("SELECT value_num, unit FROM observations "
                                "WHERE code = '4548-4' AND value_num = 6.5").fetchall()
    text = ", ".join(f"{value} {unit}" for value, unit in converted)
    results.insert(1, ("HbA1c of 48 labelled mmol/mol", f"Converted to {text}"))
    return results


def check_question_pair(build_dir: Path) -> tuple[str, str]:
    build(FIXTURES / "differencing", build_dir, say=lambda text: None)
    api = TestClient(create_app(build_dir))
    first = {"condition_code": "44054006", "drug": "metformin"}
    second = {**first, "max_age_at_drug_start": 94}
    replies = [api.post("/api/count", json=filters).json() for filters in (first, second)]
    shown = [str(reply["count"]) if reply["status"] == "ok" else f'refused. {reply["message"]}'
             for reply in replies]
    return "Two questions that differ by one person", f"First: {shown[0]}. Second: {shown[1]}"


def main() -> None:
    # The database stays open inside the API until the program ends, so Windows may keep the file.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        rows, pair = Path(folder) / "rows", Path(folder) / "pair"
        for number, (title, response) in enumerate([*check_bad_rows(rows), check_question_pair(pair)], 1):
            print(f"{number}. {title}\n   -> {response}\n")


if __name__ == "__main__":
    main()
