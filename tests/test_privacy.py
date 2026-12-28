"""Nothing identifying may leave the raw folder."""

import csv
from datetime import date

import pytest

from clinical_platform import privacy
from clinical_platform.config import DATABASE_NAME, LARGEST_DATE_SHIFT
from clinical_platform.pipeline import build

from .conftest import FIXTURES

# Every column that names a person, a place or an original ID.
IDENTIFYING = {
    "patients.csv": ["Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN", "BIRTHPLACE", "ADDRESS",
                     "CITY", "ZIP"],
    "medications.csv": ["PATIENT", "PAYER", "ENCOUNTER"],
    "observations.csv": ["PATIENT", "ENCOUNTER"],
}


def identifying_values(fixture):
    values = set()
    for file, columns in IDENTIFYING.items():
        with (FIXTURES / fixture / file).open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                values.update(row[column] for column in columns if row[column])
    return values


def test_no_original_value_is_in_the_database_file_or_report(tmp_path):
    report = build(FIXTURES / "bad_inputs", tmp_path, say=lambda text: None)
    stored = (tmp_path / DATABASE_NAME).read_bytes()
    values = identifying_values("bad_inputs")
    assert len(values) > 50
    assert not [value for value in values if value.encode() in stored or value in report]


def test_no_original_value_is_in_any_text_column(built, open_database):
    """Compressed text can hide from a byte search, so look through SQL as well."""
    con = open_database(built("small_clinic"))
    values = identifying_values("small_clinic")
    columns = con.execute("SELECT table_name, column_name FROM duckdb_columns() "
                          "WHERE data_type = 'VARCHAR' AND NOT internal").fetchall()
    assert len(columns) > 10
    for table, column in columns:
        found = {row[0] for row in con.execute(f'SELECT DISTINCT "{column}" FROM {table}').fetchall()}
        assert not found & values, f"{table}.{column}"


def test_only_the_expected_tables_exist(built, open_database):
    tables = {row[0] for row in open_database(built("small_clinic")).execute("SHOW TABLES").fetchall()}
    assert tables == {"patients", "conditions", "medications", "medication_ingredients", "observations",
                      "drug_starts", "rejects", "rule_counts", "file_counts", "build_info"}


def test_ids_are_stable_with_the_same_key_and_change_with_another(tmp_path, built, open_database):
    def ids(build_dir):
        return open_database(build_dir).execute("SELECT patient_id FROM patients ORDER BY 1").fetchall()

    same_key, other_key = tmp_path / "same", tmp_path / "other"
    same_key.mkdir()
    (same_key / "secret.key").write_bytes((built("small_clinic") / "secret.key").read_bytes())
    build(FIXTURES / "small_clinic", same_key, say=lambda text: None)
    build(FIXTURES / "small_clinic", other_key, say=lambda text: None)
    assert ids(same_key) == ids(built("small_clinic"))
    assert not set(ids(other_key)) & set(ids(same_key))


def test_all_dates_of_one_patient_move_by_the_same_amount(built, open_database):
    build_dir = built("small_clinic")
    con = open_database(build_dir)
    secret = privacy.load_secret(build_dir)
    shifts = set()
    # From the fixture: (key, birth date). Diagnosed 2014-01-05, metformin 2015-03-10, test 2016-01-01.
    for key, birth in [("M01", date(1951, 6, 15)), ("M02", date(1952, 6, 15)), ("M03", date(1953, 6, 15))]:
        patient = "P-" + privacy.keyed_hash(secret, "patient:orig-" + key)
        stored = con.execute(
            "SELECT p.birth_date, c.start_date, m.start_date, o.date, s.start_date FROM patients p "
            "JOIN conditions c USING (patient_id) JOIN medications m USING (patient_id) "
            "JOIN observations o USING (patient_id) JOIN drug_starts s USING (patient_id) "
            "WHERE patient_id = ?", [patient]).fetchone()
        original = [birth, date(2014, 1, 5), date(2015, 3, 10), date(2016, 1, 1), date(2015, 3, 10)]
        moved = {(new - old).days for new, old in zip(stored, original)}
        assert len(moved) == 1
        shifts |= moved
    assert all(0 < abs(days) <= LARGEST_DATE_SHIFT for days in shifts)
    assert len(shifts) > 1  # not one shift for everybody


@pytest.mark.parametrize("number", range(4))
def test_shifting_does_not_change_ages_at_the_boundary(tmp_path, monkeypatch, open_database, number):
    """M09 turns 18 on the start day and N03 one day later, whatever the shift is."""
    monkeypatch.setenv("ID_SECRET", f"an-invented-test-key-{number}")
    build(FIXTURES / "small_clinic", tmp_path, say=lambda text: None)
    con = open_database(tmp_path)
    for key, age in [("M09", 18), ("N03", 17)]:
        patient = "P-" + privacy.keyed_hash(privacy.load_secret(tmp_path), "patient:orig-" + key)
        assert con.execute("SELECT age FROM drug_starts WHERE patient_id = ?", [patient]).fetchone() == (age,)
