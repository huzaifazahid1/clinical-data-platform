"""Clean dates, units, drug names, repeats and blanks.

The rules are explained in docs/03-data-rules.md and listed in reference/rules.csv.

Each raw_<file> table becomes a checked_<file> table with the same number of rows and a
"rule" column. If "rule" is empty the row is kept, otherwise it names the first rule the
row broke. No row is deleted here, so nothing can disappear without being counted.
"""

from datetime import date

import duckdb

from .config import REFERENCE_DIR
from .drugs import clean_name, parse_drug
from .ingest import quote_name

# A date, or a date with a time. The time is checked but not used.
DATE_PATTERN = (
    r"\d{4}-\d{2}-\d{2}"
    r"([T ]([01]\d|2[0-3]):[0-5]\d(:[0-5]\d(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?"
)
NUMBER_PATTERN = r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?"

# Decimals kept after a unit conversion when the rule table does not say.
DEFAULT_DECIMALS = 4


def add_helpers(con: duckdb.DuckDBPyConnection) -> None:
    """Small SQL functions shared by all four files."""
    con.execute(
        f"""
        CREATE MACRO clean_text(x) AS nullif(trim(x), '');
        CREATE MACRO to_day(x) AS
            CASE WHEN regexp_full_match(trim(x), '{DATE_PATTERN}')
                 THEN try_cast(left(trim(x), 10) AS DATE) END;
        CREATE MACRO to_number(x) AS
            CASE WHEN regexp_full_match(trim(x), '{NUMBER_PATTERN}')
                      AND isfinite(try_cast(trim(x) AS DOUBLE))
                 THEN try_cast(trim(x) AS DOUBLE) END;
        """
    )


def load_reference(con: duckdb.DuckDBPyConnection) -> None:
    for name in ("rules", "labs", "unit_rules"):
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM read_csv(?, header = true, all_varchar = true)",
                    [str(REFERENCE_DIR / f"{name}.csv")])


def mark_repeats(con: duckdb.DuckDBPyConnection, name: str, columns: list[str]) -> None:
    """Add is_repeat: true for every copy after the first of a fully identical row."""
    every_column = ", ".join(quote_name(column) for column in columns)
    con.execute(
        f"""
        CREATE TABLE marked_{name} AS
        SELECT *, row_number() OVER (PARTITION BY {every_column} ORDER BY source_line) > 1 AS is_repeat
        FROM raw_{name}
        """
    )
    con.execute(f"DROP TABLE raw_{name}")


def check_patients(con: duckdb.DuckDBPyConnection, today: date) -> None:
    con.execute(
        """
        CREATE TABLE checked_patients AS
        WITH typed AS (
            SELECT source_line, is_repeat,
                   clean_text(Id) AS original_id,
                   clean_text(BIRTHDATE) AS birth_text, to_day(BIRTHDATE) AS birth_date,
                   clean_text(DEATHDATE) AS death_text, to_day(DEATHDATE) AS death_date,
                   upper(clean_text(GENDER)) AS gender_text,
                   count(*) FILTER (NOT is_repeat) OVER (PARTITION BY clean_text(Id)) AS versions
            FROM marked_patients
        )
        SELECT source_line, original_id, birth_date, death_date,
               CASE WHEN gender_text IN ('F', 'M') THEN gender_text END AS gender,
               gender_text IS NOT NULL AND gender_text NOT IN ('F', 'M') AS gender_not_recognised,
               CASE
                   WHEN is_repeat THEN 'repeated_row'
                   WHEN original_id IS NULL OR birth_text IS NULL THEN 'blank_required'
                   WHEN versions > 1 THEN 'conflicting_patient'
                   WHEN birth_date IS NULL THEN 'bad_date'
                   WHEN death_text IS NOT NULL AND death_date IS NULL THEN 'bad_date'
                   WHEN birth_date > $today OR death_date > $today THEN 'future_date'
                   WHEN death_date < birth_date THEN 'before_birth'
               END AS rule
        FROM typed
        """,
        {"today": today},
    )
    con.execute(
        """
        CREATE TABLE known_patients AS
        SELECT original_id, birth_date, death_date FROM checked_patients WHERE rule IS NULL
        """
    )


def check_periods(con: duckdb.DuckDBPyConnection, name: str, today: date) -> None:
    """Conditions and medications: both have a start date, a stop date and a code."""
    # Without its name a drug cannot be matched by ingredient, so the row would be missed silently.
    name_is_required = name == "medications"
    con.execute(
        f"""
        CREATE TABLE checked_{name} AS
        WITH typed AS (
            SELECT source_line, is_repeat,
                   clean_text(PATIENT) AS original_id,
                   clean_text(CODE) AS code,
                   clean_text(DESCRIPTION) AS description,
                   clean_text(START) AS start_text, to_day(START) AS start_date,
                   clean_text(STOP) AS stop_text, to_day(STOP) AS stop_date
            FROM marked_{name}
        )
        SELECT source_line, original_id, code, description, start_date,
               CASE WHEN stop_date >= start_date THEN stop_date END AS stop_date,
               stop_text IS NULL AS blank_optional,
               stop_date < start_date AS stop_before_start,
               length(start_text) > 10 AS timestamp_to_date,
               start_date > death_date AS after_death,
               CASE
                   WHEN is_repeat THEN 'repeated_row'
                   WHEN original_id IS NULL OR code IS NULL OR start_text IS NULL THEN 'blank_required'
                   WHEN $name_is_required AND description IS NULL THEN 'blank_required'
                   WHEN start_date IS NULL THEN 'bad_date'
                   WHEN stop_text IS NOT NULL AND stop_date IS NULL THEN 'bad_date'
                   WHEN birth_date IS NULL THEN 'unknown_patient'
                   WHEN start_date < birth_date THEN 'before_birth'
                   WHEN start_date > $today THEN 'future_date'
               END AS rule
        FROM typed LEFT JOIN known_patients USING (original_id)
        """,
        {"today": today, "name_is_required": name_is_required},
    )


def add_ingredients(con: duckdb.DuckDBPyConnection) -> None:
    """Parse each different drug name once, then join the result back to the rows."""
    descriptions = [row[0] for row in con.execute(
        "SELECT DISTINCT description FROM checked_medications WHERE rule IS NULL").fetchall()]
    parsed = [parse_drug(description) for description in descriptions]
    con.execute("CREATE TABLE drug_names AS "
                "SELECT unnest($1::VARCHAR[]) AS description, unnest($2::VARCHAR[]) AS name, "
                "unnest($3::BOOLEAN[]) AS parsed",
                [descriptions, [clean_name(d) for d in descriptions], [p.parsed for p in parsed]])
    pairs = sorted({(clean_name(description), ingredient)
                    for description, drug in zip(descriptions, parsed)
                    for ingredient in drug.ingredients})
    con.execute("CREATE TABLE drug_ingredients AS "
                "SELECT unnest($1::VARCHAR[]) AS name, unnest($2::VARCHAR[]) AS ingredient",
                [[name for name, _ in pairs], [ingredient for _, ingredient in pairs]])


def check_observations(con: duckdb.DuckDBPyConnection, today: date) -> None:
    con.execute(
        """
        CREATE TABLE typed_observations AS
        SELECT source_line, is_repeat,
               clean_text(PATIENT) AS original_id,
               clean_text(raw.CODE) AS code,
               coalesce(labs.name, clean_text(DESCRIPTION)) AS name,
               clean_text(DATE) AS date_text, to_day(DATE) AS date,
               clean_text(VALUE) AS value_text, to_number(VALUE) AS number,
               -- Some files write the word null instead of leaving the unit blank.
               nullif(lower(clean_text(UNITS)), 'null') AS unit_key,
               clean_text(UNITS) AS unit_text,
               -- A lab we know to be numeric is checked as a number whatever TYPE says.
               CASE WHEN labs.code IS NOT NULL THEN 'numeric' ELSE lower(clean_text(TYPE)) END AS type,
               labs.unit AS reference_unit,
               labs.lowest::DOUBLE AS lowest, labs.highest::DOUBLE AS highest
        FROM marked_observations raw LEFT JOIN labs ON labs.code = clean_text(raw.CODE)
        """
    )
    con.execute("DROP TABLE marked_observations")
    # A lab outside our reference table: its most common unit in this folder is the standard.
    con.execute(
        """
        CREATE TABLE other_labs AS
        SELECT code, unit_text AS common_unit
        FROM typed_observations
        WHERE type = 'numeric' AND reference_unit IS NULL AND unit_key IS NOT NULL
        GROUP BY code, unit_text
        QUALIFY row_number() OVER (PARTITION BY code ORDER BY count(*) DESC, unit_text) = 1
        """
    )
    con.execute(
        """
        CREATE TABLE checked_observations AS
        WITH standard AS (
            SELECT o.*, coalesce(reference_unit, common_unit) AS standard_unit,
                   r.code IS NOT NULL AS has_unit_rule,
                   r.factor::DOUBLE AS factor, r."add"::DOUBLE AS addition,
                   coalesce(r.decimals::INTEGER, $decimals) AS decimals
            FROM typed_observations o
            LEFT JOIN other_labs USING (code)
            LEFT JOIN unit_rules r
              ON r.code = o.code AND lower(r.from_unit) = o.unit_key
             AND o.number >= coalesce(r.value_from::DOUBLE, '-infinity'::DOUBLE)
             AND o.number < coalesce(r.value_below::DOUBLE, 'infinity'::DOUBLE)
        ),
        converted AS (
            SELECT *,
                   has_unit_rule AND (factor <> 1 OR addition <> 0) AS unit_converted,
                   CASE WHEN has_unit_rule AND (factor <> 1 OR addition <> 0)
                             THEN round(number * factor + addition, decimals)
                        WHEN has_unit_rule OR unit_key = lower(standard_unit) THEN number
                   END AS value_num
            FROM standard
        )
        SELECT source_line, original_id, code, name, date,
               CASE WHEN type = 'numeric' THEN value_num END AS value_num,
               CASE WHEN type = 'text' THEN value_text END AS value_text,
               CASE WHEN type = 'numeric' THEN standard_unit END AS unit,
               type = 'text' AND unit_key IS NULL AS blank_optional,
               type = 'numeric' AND unit_converted AS unit_converted,
               type = 'numeric' AND NOT unit_converted AND unit_text <> standard_unit AS unit_relabelled,
               type = 'numeric' AND reference_unit IS NULL AS lab_not_in_reference,
               length(date_text) > 10 AS timestamp_to_date,
               date > death_date AS after_death,
               CASE
                   WHEN is_repeat THEN 'repeated_row'
                   WHEN original_id IS NULL OR code IS NULL OR date_text IS NULL THEN 'blank_required'
                   WHEN date IS NULL THEN 'bad_date'
                   WHEN birth_date IS NULL THEN 'unknown_patient'
                   WHEN date < birth_date THEN 'before_birth'
                   WHEN date > $today THEN 'future_date'
                   WHEN type IS NULL OR type NOT IN ('numeric', 'text') THEN 'unknown_result_type'
                   WHEN type = 'text' THEN NULL
                   WHEN value_text IS NULL THEN 'blank_required'
                   WHEN number IS NULL THEN 'not_a_number'
                   WHEN unit_key IS NULL THEN 'blank_unit'
                   WHEN value_num IS NULL THEN 'unit_not_convertible'
                   WHEN value_num < lowest OR value_num > highest THEN 'impossible_value'
               END AS rule
        FROM converted LEFT JOIN known_patients USING (original_id)
        """,
        {"today": today, "decimals": DEFAULT_DECIMALS},
    )
    con.execute("DROP TABLE typed_observations")


def normalize(con: duckdb.DuckDBPyConnection, columns: dict[str, list[str]], today: date) -> None:
    """Apply every cleaning rule. Patients go first, because the others are checked against them."""
    add_helpers(con)
    load_reference(con)
    for name, names in columns.items():
        mark_repeats(con, name, names)
    check_patients(con, today)
    check_periods(con, "conditions", today)
    check_periods(con, "medications", today)
    add_ingredients(con)
    check_observations(con, today)
