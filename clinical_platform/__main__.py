"""Command line: build, serve, reset-ledger."""

import argparse
import logging
import sys
import time
from pathlib import Path

import duckdb
from dotenv import load_dotenv

from .config import BUILD_DIR, DATABASE_NAME, LEDGER_NAME, PRODUCT_NAME, ROOT
from .ingest import DataFolderError
from .pipeline import BuildError, build
from .privacy import PrivacyError
from .report import ReportError


def run_build(options: argparse.Namespace) -> int:
    started = time.perf_counter()
    try:
        text = build(options.data, options.build_dir)
    except (DataFolderError, PrivacyError, ReportError, BuildError) as problem:
        print(f"Build stopped. {problem}", file=sys.stderr)
        return 1
    except duckdb.Error as problem:
        # DuckDB messages can quote a cell from the file, so only the kind of error is shown.
        print(f"Build stopped. Unexpected database error: {type(problem).__name__}", file=sys.stderr)
        return 1
    print(f"\n{text}\n\nDone in {time.perf_counter() - started:.0f} seconds: "
          f"{options.build_dir / DATABASE_NAME}")
    return 0


def run_serve(options: argparse.Namespace) -> int:
    import uvicorn

    from .api import create_app

    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    if not (options.build_dir / DATABASE_NAME).is_file():
        print("No database yet. Run: python -m clinical_platform build --data data/raw", file=sys.stderr)
        return 1
    print(f"Open http://localhost:{options.port}  (Ctrl+C to stop)")
    uvicorn.run(create_app(options.build_dir), host="127.0.0.1", port=options.port, log_level="warning")
    return 0


def run_reset_ledger(options: argparse.Namespace) -> int:
    """For the operator only. The API does not offer this."""
    (options.build_dir / LEDGER_NAME).unlink(missing_ok=True)
    print("The ledger is empty. Earlier answers no longer affect new questions.")
    return 0


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(prog="clinical_platform", description=PRODUCT_NAME)
    commands = parser.add_subparsers(dest="command", required=True)

    build_command = commands.add_parser("build", help="turn a folder of CSV files into the private database")
    build_command.add_argument("--data", type=Path, required=True, help="folder with the four CSV files")
    build_command.set_defaults(run=run_build)

    serve_command = commands.add_parser("serve", help="start the API and the page")
    serve_command.add_argument("--port", type=int, default=8000)
    serve_command.set_defaults(run=run_serve)

    reset_command = commands.add_parser("reset-ledger", help="forget which questions were answered")
    reset_command.set_defaults(run=run_reset_ledger)

    for command in (build_command, serve_command, reset_command):
        command.add_argument("--build-dir", type=Path, default=BUILD_DIR, help="where the database lives")

    options = parser.parse_args()
    return options.run(options)


if __name__ == "__main__":
    sys.exit(main())
