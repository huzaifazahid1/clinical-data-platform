"""Loading and cleaning. Expected values are worked out in tests/fixtures/README.md."""

import shutil
import subprocess
import sys

import duckdb
import pytest

from clinical_platform import pipeline
from clinical_platform.config import DATABASE_NAME, ROOT
from clinical_platform.ingest import DataFolderError
from clinical_platform.pipeline import build

from .conftest import FIXTURES

# Written separately from cohort.py, so the two can disagree.
MAIN_QUESTION = """
    SELECT count(DISTINCT s.patient_id)
    FROM drug_starts s
    JOIN conditions c ON c.patient_id = s.patient_id AND c.code = '44054006'
    JOIN observations o ON o.patient_id = s.patient_id AND o.code = '4548-4'
    WHERE s.ingredient = 'metformin' AND s.age >= 18 AND o.date > s.start_date AND o.value_num > 5.7
"""


def removed(con, file):
    return dict(con.execute(
        "SELECT rule, rows FROM rule_counts WHERE action = 'removed' AND file = ?", [file]).fetchall())


def test_main_question_matches_the_hand_worked_answer(built, open_database):
    assert open_database(built("small_clinic")).execute(MAIN_QUESTION).fetchone() == (12,)


@pytest.mark.parametrize("fixture", ["small_clinic", "bad_inputs", "differencing"])
def test_rows_add_up(built, open_database, fixture):
    con = open_database(built(fixture))
    for file, rows_in, kept, gone in con.execute("FROM file_counts").fetchall():
        lines = (FIXTURES / fixture / file).read_text(encoding="utf-8").splitlines()
        assert rows_in == len(lines) - 1 == kept + gone


def test_every_bad_row_is_removed_for_the_right_reason(built, open_database):
    con = open_database(built("bad_inputs"))
    assert removed(con, "patients.csv") == {
        "repeated_row": 1, "conflicting_patient": 2, "blank_required": 1, "before_birth": 1, "bad_date": 1}
    assert removed(con, "conditions.csv") == {"bad_date": 1}
    assert removed(con, "medications.csv") == {"blank_required": 1}
    assert removed(con, "observations.csv") == {
        "impossible_value": 1, "bad_date": 1, "unknown_patient": 2, "repeated_row": 1, "before_birth": 1,
        "future_date": 1, "not_a_number": 2, "blank_required": 2, "blank_unit": 1,
        "unit_not_convertible": 2, "unknown_result_type": 1, "unreadable_row": 1}


def test_units_are_converted_or_relabelled(built, open_database):
    con = open_database(built("bad_inputs"))
    values = con.execute("SELECT code, value_num, unit FROM observations WHERE value_num IS NOT NULL "
                         "ORDER BY code, value_num").fetchall()
    assert values == [("10834-0", 2.7, "g/dL"), ("10834-0", 2.8, "g/dL"), ("2885-2", 7.0, "g/dL"),
                      ("4548-4", 6.2, "%"), ("4548-4", 6.3, "%"), ("4548-4", 6.5, "%")]


def test_changed_and_flagged_rows_are_counted(built, open_database):
    con = open_database(built("bad_inputs"))
    marks = {(file, rule): rows for file, rule, rows in con.execute(
        "SELECT file, rule, rows FROM rule_counts WHERE action <> 'removed'").fetchall()}
    assert marks[("patients.csv", "gender_not_recognised")] == 1
    assert marks[("conditions.csv", "stop_before_start")] == 1
    assert marks[("medications.csv", "after_death")] == 1
    assert marks[("medications.csv", "drug_name_not_parsed")] == 1
    assert marks[("observations.csv", "unit_converted")] == 3
    assert marks[("observations.csv", "unit_relabelled")] == 1


def test_reported_line_number_is_the_line_in_the_file(built, open_database):
    con = open_database(built("bad_inputs"))
    lines = (FIXTURES / "bad_inputs" / "observations.csv").read_text(encoding="utf-8").splitlines()
    rejects = con.execute("SELECT rule, row_number FROM rejects WHERE file = 'observations.csv'").fetchall()
    assert ("unreadable_row", 23) in rejects
    assert ("unit_not_convertible", 24) in rejects
    bad_date = next(line for rule, line in rejects if rule == "bad_date")
    assert "2020-02-30" in lines[bad_date - 1]


def test_missing_file_is_named(tmp_path):
    folder = shutil.copytree(FIXTURES / "small_clinic", tmp_path / "data")
    (folder / "medications.csv").unlink()
    with pytest.raises(DataFolderError, match="medications.csv is missing"):
        build(folder, tmp_path / "out")
    assert not (tmp_path / "out" / DATABASE_NAME).exists()


def test_missing_column_is_named(tmp_path):
    folder = shutil.copytree(FIXTURES / "small_clinic", tmp_path / "data")
    path = folder / "observations.csv"
    path.write_text(path.read_text(encoding="utf-8").replace("UNITS", "UNIT", 1), encoding="utf-8")
    with pytest.raises(DataFolderError, match="observations.csv has no column UNITS"):
        build(folder, tmp_path / "out")


def test_a_line_that_is_not_utf8_is_removed_and_counted(tmp_path):
    folder = shutil.copytree(FIXTURES / "small_clinic", tmp_path / "data")
    path = folder / "patients.csv"
    path.write_bytes(path.read_bytes().replace(b"ZyxfirstO04", b"Zyxf\xefrstO04"))
    build(folder, tmp_path / "out", say=lambda text: None)
    with duckdb.connect(str(tmp_path / "out" / DATABASE_NAME), read_only=True) as con:
        assert con.execute("SELECT rows_in, rows_kept FROM file_counts WHERE file = 'patients.csv'"
                           ).fetchone() == (26, 25)
        assert removed(con, "patients.csv") == {"unreadable_row": 1}


def test_windows_line_endings_and_byte_order_mark(tmp_path, open_database):
    folder = shutil.copytree(FIXTURES / "small_clinic", tmp_path / "data")
    for path in folder.glob("*.csv"):
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n"))
    build(folder, tmp_path / "out", say=lambda text: None)
    assert open_database(tmp_path / "out").execute(MAIN_QUESTION).fetchone() == (12,)


def test_a_failed_build_keeps_the_last_good_database(tmp_path, monkeypatch):
    build(FIXTURES / "small_clinic", tmp_path, say=lambda text: None)
    before = (tmp_path / DATABASE_NAME).read_bytes()

    def fail(con):
        raise RuntimeError("stopped halfway")

    monkeypatch.setattr(pipeline.report, "check_totals", fail)
    with pytest.raises(RuntimeError):
        build(FIXTURES / "bad_inputs", tmp_path, say=lambda text: None)
    assert (tmp_path / DATABASE_NAME).read_bytes() == before
    assert [path.name for path in tmp_path.glob("*.duckdb")] == [DATABASE_NAME]


def test_the_command_works_on_another_folder(tmp_path):
    run = subprocess.run(
        [sys.executable, "-m", "clinical_platform", "build", "--data", str(FIXTURES / "small_clinic"),
         "--build-dir", str(tmp_path)], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    with duckdb.connect(str(tmp_path / DATABASE_NAME), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM patients").fetchone() == (26,)


def test_the_command_explains_a_bad_folder(tmp_path):
    run = subprocess.run(
        [sys.executable, "-m", "clinical_platform", "build", "--data", str(tmp_path / "nowhere"),
         "--build-dir", str(tmp_path)], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert run.returncode == 1
    assert "Data folder not found" in run.stderr and "Traceback" not in run.stderr
