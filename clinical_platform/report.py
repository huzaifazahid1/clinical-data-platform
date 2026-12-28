"""Count rows loaded, kept, changed and removed, per rule, and check they add up."""

import duckdb

from .config import REQUIRED_COLUMNS

# Columns in the checked tables that say a kept row was changed or flagged.
MARKS = {
    "patients": ["gender_not_recognised"],
    "conditions": ["timestamp_to_date", "stop_before_start", "blank_optional", "after_death"],
    "medications": ["timestamp_to_date", "stop_before_start", "blank_optional", "after_death"],
    "observations": ["timestamp_to_date", "unit_relabelled", "unit_converted", "blank_optional",
                     "after_death", "lab_not_in_reference"],
}


class ReportError(Exception):
    """The row counts do not add up, so the build must not be used."""


def write_report(con: duckdb.DuckDBPyConnection) -> None:
    """Fill rejects, rule_counts and file_counts in the clean database."""
    con.execute("CREATE TABLE marks (file VARCHAR, rule VARCHAR, rows BIGINT)")
    con.execute("CREATE TABLE removed (file VARCHAR, row_number BIGINT, rule VARCHAR)")
    con.execute("INSERT INTO removed SELECT file, source_line, 'unreadable_row' FROM unreadable")
    for name in REQUIRED_COLUMNS:
        con.execute(f"INSERT INTO removed SELECT '{name}.csv', source_line, rule "
                    f"FROM checked_{name} WHERE rule IS NOT NULL")
        for mark in MARKS[name]:
            con.execute(f"INSERT INTO marks SELECT '{name}.csv', '{mark}', count(*) "
                        f"FROM checked_{name} WHERE rule IS NULL AND {mark}")
    con.execute(
        """
        INSERT INTO marks
        SELECT 'patients.csv', 'date_shifted', count(*) FROM checked_patients WHERE rule IS NULL
        UNION ALL
        SELECT 'conditions.csv', 'date_shifted', count(*) FROM checked_conditions WHERE rule IS NULL
        UNION ALL
        SELECT 'medications.csv', 'date_shifted', count(*) FROM checked_medications WHERE rule IS NULL
        UNION ALL
        SELECT 'observations.csv', 'date_shifted', count(*) FROM checked_observations WHERE rule IS NULL
        UNION ALL
        SELECT 'medications.csv', 'drug_to_generic', count(*) FROM checked_medications WHERE rule IS NULL
        UNION ALL
        SELECT 'medications.csv', 'drug_name_not_parsed', count(*)
        FROM checked_medications JOIN drug_names USING (description) WHERE rule IS NULL AND NOT parsed
        """
    )
    con.execute(
        """
        CREATE TABLE clean.rejects AS
        SELECT file, row_number, rule, reason FROM removed JOIN rules USING (rule) ORDER BY ALL
        """
    )
    con.execute(
        """
        CREATE TABLE clean.rule_counts AS
        WITH counts AS (
            SELECT file, rule, count(*) AS rows FROM removed GROUP BY ALL
            UNION ALL
            SELECT file, rule, rows FROM marks WHERE rows > 0
        )
        SELECT file, rule, action, rows, reason FROM counts JOIN rules USING (rule) ORDER BY ALL
        """
    )
    con.execute("CREATE TABLE clean.file_counts "
                "(file VARCHAR, rows_in BIGINT, rows_kept BIGINT, rows_removed BIGINT)")
    for name in REQUIRED_COLUMNS:
        con.execute(
            f"""
            INSERT INTO clean.file_counts SELECT file, rows,
                (SELECT count(*) FROM clean.{name}),
                (SELECT count(*) FROM clean.rejects WHERE file = '{name}.csv')
            FROM rows_in WHERE file = '{name}.csv'
            """
        )


def check_totals(con: duckdb.DuckDBPyConnection) -> None:
    """Rows in must equal rows kept plus rows removed, for every file."""
    wrong = con.execute(
        "SELECT file FROM clean.file_counts WHERE rows_in <> rows_kept + rows_removed").fetchall()
    if wrong:
        raise ReportError("Rows do not add up for " + ", ".join(row[0] for row in wrong))


def format_report(con: duckdb.DuckDBPyConnection) -> str:
    """The report as plain text, for the person running the build."""
    lines = [f"{'File':<18}{'Rows in':>12}{'Kept':>12}{'Removed':>12}"]
    for file, rows_in, kept, removed in con.execute("FROM clean.file_counts").fetchall():
        lines.append(f"{file:<18}{rows_in:>12,}{kept:>12,}{removed:>12,}")
    lines += ["", f"{'Action':<9}{'File':<18}{'Rows':>10}  Rule"]
    for action, file, rows, reason in con.execute(
            "SELECT action, file, rows, reason FROM clean.rule_counts "
            "ORDER BY action = 'flagged', action = 'changed', file, rows DESC").fetchall():
        lines.append(f"{action:<9}{file:<18}{rows:>10,}  {reason}")
    names = con.execute("SELECT DISTINCT d.name FROM drug_names d WHERE NOT parsed ORDER BY 1").fetchall()
    if names:
        lines += ["", "Drug names to check: " + "; ".join(row[0] for row in names)]
    return "\n".join(lines)
