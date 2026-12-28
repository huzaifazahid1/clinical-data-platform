"""Replace every ID, shift every date and drop identifying columns.

The clean database is a new file that only ever receives the columns listed here. Names,
addresses, original IDs and real dates are never written to it, so there is nothing to
delete later. See docs/04-privacy.md.
"""

import hashlib
import hmac
import os
import secrets
from pathlib import Path

import duckdb

from .config import LARGEST_DATE_SHIFT, SECRET_NAME

ID_LENGTH = 16
SHORTEST_SECRET = 16

# The only patient-level columns that reach the clean database.
# Rows are sorted, so their order says nothing about their order in the original files.
# Every date column is moved by the same number of days for one patient, so the time
# between any two of their dates does not change.
CLEAN_TABLES = {
    "patients": ("birth_date + shift_days AS birth_date, death_date + shift_days AS death_date, gender",
                 "patient_id"),
    "conditions": ("start_date + shift_days AS start_date, stop_date + shift_days AS stop_date, "
                   "code, description AS name", "code, patient_id, start_date"),
    "medications": ("start_date + shift_days AS start_date, stop_date + shift_days AS stop_date, "
                    "code, d.name", "name, patient_id, start_date"),
    "observations": ("date + shift_days AS date, code, name, value_num, value_text, unit",
                     "code, patient_id, date"),
}

# Whole years between two dates. A 29 February birthday counts from 1 March in other years.
AGE_AT_START = """
    year(start) - year(birth_date)
    - CAST((month(start), day(start)) < (month(birth_date), day(birth_date)) AS INTEGER)
"""


class PrivacyError(Exception):
    """The private database cannot be built safely. The message is safe to show."""


def load_secret(build_dir: Path) -> bytes:
    """Read the key from ID_SECRET or build/secret.key. Create the file on the first run."""
    from_environment = os.environ.get("ID_SECRET", "").strip()
    if from_environment:
        if len(from_environment) < SHORTEST_SECRET:
            raise PrivacyError(f"ID_SECRET is too short. Use {SHORTEST_SECRET} characters or more.")
        return from_environment.encode()
    path = build_dir / SECRET_NAME
    if not path.is_file():
        path.write_text(secrets.token_hex(32), encoding="ascii")
    return path.read_text(encoding="ascii").strip().encode()


def keyed_hash(secret: bytes, text: str) -> str:
    return hmac.new(secret, text.encode(), hashlib.sha256).hexdigest()[:ID_LENGTH]


def date_shift(secret: bytes, original_id: str) -> int:
    """The same patient and key always give the same shift. It is never zero."""
    step = int(keyed_hash(secret, "shift:" + original_id), 16) % (2 * LARGEST_DATE_SHIFT)
    days = step - LARGEST_DATE_SHIFT
    return days if days < 0 else days + 1


def make_patient_ids(con: duckdb.DuckDBPyConnection, secret: bytes) -> None:
    originals = [row[0] for row in con.execute("SELECT original_id FROM known_patients").fetchall()]
    made_up = ["P-" + keyed_hash(secret, "patient:" + original) for original in originals]
    if len(set(made_up)) != len(originals):
        raise PrivacyError("Two patients got the same made-up ID. Build stopped.")
    con.execute("CREATE TABLE patient_ids AS "
                "SELECT unnest($1::VARCHAR[]) AS original_id, unnest($2::VARCHAR[]) AS patient_id, "
                "unnest($3::INTEGER[]) AS shift_days",
                [originals, made_up, [date_shift(secret, original) for original in originals]])


def write_drug_starts(con: duckdb.DuckDBPyConnection) -> None:
    """First date and age for each patient and ingredient.

    The age is worked out from the real dates. Working it out after shifting could be a
    year wrong near a birthday, when a shift crosses a 29 February.
    """
    con.execute(
        f"""
        CREATE TABLE clean.drug_starts AS
        WITH firsts AS (
            SELECT original_id, ingredient, min(start_date) AS start
            FROM checked_medications
            JOIN drug_names d USING (description)
            JOIN drug_ingredients i ON i.name = d.name
            WHERE rule IS NULL
            GROUP BY original_id, ingredient
        )
        SELECT patient_id, ingredient, start + shift_days AS start_date, {AGE_AT_START} AS age
        FROM firsts
        JOIN known_patients USING (original_id)
        JOIN patient_ids USING (original_id)
        ORDER BY ingredient, patient_id
        """
    )


def write_clean_tables(con: duckdb.DuckDBPyConnection, secret: bytes) -> None:
    """Copy the kept rows into the attached "clean" database, with made-up IDs."""
    make_patient_ids(con, secret)
    for name, (columns, order) in CLEAN_TABLES.items():
        drug_join = "JOIN drug_names d USING (description)" if name == "medications" else ""
        con.execute(
            f"""
            CREATE TABLE clean.{name} AS
            SELECT patient_id, {columns}
            FROM checked_{name} JOIN patient_ids USING (original_id) {drug_join}
            WHERE rule IS NULL
            ORDER BY {order}
            """
        )
    con.execute("CREATE TABLE clean.medication_ingredients AS FROM drug_ingredients ORDER BY ALL")
    write_drug_starts(con)
