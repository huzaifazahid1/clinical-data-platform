"""Load the four CSV files as text, keeping the line number of every row.

Stops with a clear message when a file or required column is missing.
"""

import csv
from pathlib import Path

import duckdb

from .config import REQUIRED_COLUMNS


class DataFolderError(Exception):
    """The data folder cannot be used. The message is safe to show."""


def quote_name(name: str) -> str:
    """Quote a column name taken from a CSV header, so it is safe inside SQL."""
    return '"' + name.replace('"', '""') + '"'


def read_header(path: Path) -> list[str]:
    # Bad characters further down the file are found and counted by load_file, not here.
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        return next(csv.reader(handle), [])


def check_folder(folder: Path) -> dict[str, list[str]]:
    """Return the header of each file, or list everything that is missing at once."""
    if not folder.is_dir():
        raise DataFolderError(f"Data folder not found: {folder}")
    headers: dict[str, list[str]] = {}
    problems = []
    for name, required in REQUIRED_COLUMNS.items():
        path = folder / f"{name}.csv"
        if not path.is_file():
            problems.append(f"{name}.csv is missing")
            continue
        headers[name] = read_header(path)
        missing = [column for column in required if column not in headers[name]]
        if missing:
            problems.append(f"{name}.csv has no column {', '.join(missing)}")
        if len(set(headers[name])) != len(headers[name]):
            problems.append(f"{name}.csv has two columns with the same name")
    if problems:
        raise DataFolderError("Cannot use this data folder:\n  - " + "\n  - ".join(problems))
    return headers


def load_file(con: duckdb.DuckDBPyConnection, path: Path, name: str, header: list[str]) -> None:
    """Create raw_<name>: every column as text, plus source_line (the header is line 1)."""
    con.execute(
        """
        CREATE TABLE loaded AS
        SELECT * FROM read_csv(?, columns = ?, auto_detect = false, header = true,
                               delim = ',', quote = '"', escape = '"', store_rejects = true)
        """,
        [str(path), {column: "VARCHAR" for column in header}],
    )
    # Lines DuckDB could not read: the wrong number of columns, or not UTF-8. "earlier_rows" is how
    # many good rows come before the bad line, which keeps later line numbers correct.
    con.execute(
        """
        CREATE TABLE bad_lines AS
        SELECT line, line - 1 - row_number() OVER (ORDER BY line) AS earlier_rows
        FROM (SELECT DISTINCT line FROM reject_errors)
        """
    )
    con.execute("INSERT INTO unreadable SELECT ?, line FROM bad_lines", [f"{name}.csv"])
    # Counted here, before any cleaning, so the final report can be checked against it.
    con.execute("INSERT INTO rows_in SELECT ?, (SELECT count(*) FROM loaded) + "
                "(SELECT count(*) FROM bad_lines)", [f"{name}.csv"])
    con.execute(
        f"""
        CREATE TABLE raw_{name} AS
        SELECT rowid + 2 + (SELECT count(*) FROM bad_lines WHERE earlier_rows <= loaded.rowid)
               AS source_line, *
        FROM loaded
        """
    )
    con.execute("DROP TABLE loaded; DROP TABLE bad_lines")
    con.execute("DROP TABLE reject_errors; DROP TABLE reject_scans")


def load_folder(con: duckdb.DuckDBPyConnection, folder: Path) -> dict[str, list[str]]:
    """Load all four files. Returns each file's column names."""
    headers = check_folder(folder)
    con.execute("CREATE TABLE unreadable (file VARCHAR, source_line BIGINT)")
    con.execute("CREATE TABLE rows_in (file VARCHAR, rows BIGINT)")
    for name, header in headers.items():
        load_file(con, folder / f"{name}.csv", name, header)
    return headers
