"""Run ingest, normalize, privacy and report in order.

Raw data is only ever held in memory. The clean database is written to a temporary file
and swapped in when every step has succeeded, so a failed build never replaces a good one.
"""

import hashlib
import os
from collections.abc import Callable
from datetime import date, datetime, timezone
from pathlib import Path

import duckdb

from . import ingest, normalize, privacy, report
from .config import DATABASE_NAME, REQUIRED_COLUMNS


class BuildError(Exception):
    """The finished database could not be put in place. The message is safe to show."""


def fingerprint(folder: Path, secret: bytes) -> str:
    """The same data and key give the same build ID, so the ledger survives a plain rebuild."""
    hashes = []
    for name in REQUIRED_COLUMNS:
        with (folder / f"{name}.csv").open("rb") as handle:
            hashes.append(hashlib.file_digest(handle, "sha256").hexdigest())
    return privacy.keyed_hash(secret, "build:" + ":".join(hashes))


def quote_path(path: Path) -> str:
    """ATTACH takes no bound parameter, so escape the path the SQL way."""
    return "'" + str(path).replace("'", "''") + "'"


def build(folder: Path, build_dir: Path, say: Callable[[str], None] = print) -> str:
    """Build the private database and return the report as text."""
    ingest.check_folder(folder)
    build_dir.mkdir(parents=True, exist_ok=True)
    secret = privacy.load_secret(build_dir)
    final = build_dir / DATABASE_NAME
    temporary = build_dir / f"building-{DATABASE_NAME}"
    temporary.unlink(missing_ok=True)

    con = duckdb.connect()  # in memory
    try:
        # Never let DuckDB spill raw rows to a file on disk.
        con.execute("SET temp_directory = ''")
        say("Loading the four files")
        columns = ingest.load_folder(con, folder)
        say("Cleaning")
        normalize.normalize(con, columns, date.today())
        say("Replacing IDs and writing the private database")
        con.execute(f"ATTACH {quote_path(temporary)} AS clean")
        privacy.write_clean_tables(con, secret)
        report.write_report(con)
        report.check_totals(con)
        con.execute("CREATE TABLE clean.build_info AS SELECT $1 AS build_id, $2 AS built_at",
                    [fingerprint(folder, secret), datetime.now(timezone.utc).isoformat(timespec="seconds")])
        text = report.format_report(con)
        con.execute("DETACH clean")
        try:
            os.replace(temporary, final)
        except PermissionError:
            raise BuildError("The database is in use. Stop the server (Ctrl+C), then build again.") from None
    finally:
        con.close()
        temporary.unlink(missing_ok=True)
    return text
