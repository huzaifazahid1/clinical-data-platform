"""HTTP endpoints, and serving the web page.

See docs/05-api.md. Counts come from guard.py only.
"""

import threading
from pathlib import Path

import duckdb
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import ask
from .cohort import Filters, find_unknown
from .config import DATABASE_NAME, LEDGER_NAME, MINIMUM_COUNT, PRODUCT_NAME, WEB_DIR
from .guard import REFUSAL_MESSAGE, Guard

ASK_FAILED = "I couldn't turn that into filters. Please set them yourself."
NOT_READY = "The database is not ready. Run the build command first."


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def read_report(con: duckdb.DuckDBPyConnection) -> dict:
    files = [{"file": file, "rows_in": rows_in, "rows_kept": kept, "rows_removed": removed}
             for file, rows_in, kept, removed in con.execute("FROM file_counts").fetchall()]
    rules = [{"file": file, "rule": rule, "action": action, "reason": reason, "rows": rows}
             for file, rule, action, rows, reason in con.execute(
                 "SELECT file, rule, action, rows, reason FROM rule_counts ORDER BY rows DESC").fetchall()]
    hide_small_patient_counts(files, rules)
    return {"files": files, "rules": rules}


def hide_small_patient_counts(files: list[dict], rules: list[dict]) -> None:
    """In patients.csv a row is a person, so a count of 1 to 9 is hidden there too.

    One hidden number could be worked out from the others, so then they are all hidden.
    """
    patients = next(file for file in files if file["file"] == "patients.csv")
    patient_rules = [rule for rule in rules if rule["file"] == "patients.csv"]
    numbers = [patients["rows_kept"], patients["rows_removed"]] + [rule["rows"] for rule in patient_rules]
    if any(0 < number < MINIMUM_COUNT for number in numbers):
        patients.update(rows_in=None, rows_removed=None)
        if patients["rows_kept"] < MINIMUM_COUNT:
            patients["rows_kept"] = None
        for rule in patient_rules:
            rule["rows"] = None


def create_app(build_dir: Path) -> FastAPI:
    app = FastAPI(title=PRODUCT_NAME, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    state: dict = {}
    opening = threading.Lock()

    def open_guard() -> Guard:
        """Open the database on first use, so the page can explain a missing build."""
        with opening:
            if "guard" not in state:
                database = build_dir / DATABASE_NAME
                if not database.is_file():
                    raise HTTPException(503, NOT_READY)
                con = duckdb.connect(str(database), read_only=True)
                if not con.execute("SELECT 1 FROM duckdb_tables() WHERE table_name = 'drug_starts'").fetchone():
                    con.close()
                    raise HTTPException(503, "The database is from an older version. Run the build command again.")
                state["report"] = read_report(con)
                state["guard"] = Guard(con, build_dir / LEDGER_NAME)
            return state["guard"]

    @app.exception_handler(RequestValidationError)
    def explain_bad_filters(request: Request, error: RequestValidationError) -> JSONResponse:
        """Name the field and the problem, but never repeat the value that was sent."""
        problems = [{"field": ".".join(str(part) for part in item["loc"][1:]), "problem": item["msg"]}
                    for item in error.errors()]
        return JSONResponse({"status": "invalid", "problems": problems}, status_code=422)

    @app.get("/api/health")
    def health() -> dict:
        return {"ready": (build_dir / DATABASE_NAME).is_file()}

    @app.get("/api/options")
    def options() -> dict:
        guard = open_guard()
        return {"product": PRODUCT_NAME, "total_patients": guard.total_patients(),
                "ask_available": ask.is_available(), **guard.options}

    @app.get("/api/report")
    def report() -> dict:
        open_guard()
        return state["report"]

    @app.post("/api/count")
    def count(filters: Filters) -> JSONResponse:
        guard = open_guard()
        problems = [{"field": field, "problem": "Not in the list of options"}
                    for field in find_unknown(filters, guard.options)]
        if filters.is_empty():
            problems.append({"field": "", "problem": "Choose at least one filter"})
        if problems:
            return JSONResponse({"status": "invalid", "problems": problems}, status_code=422)
        answer = guard.answer(filters)
        if answer is None:
            return JSONResponse({"status": "refused", "message": REFUSAL_MESSAGE})
        trail = [{"label": step.label, "count": step.count} for step in answer.trail]
        return JSONResponse({"status": "ok", "count": answer.count, "trail": trail})

    @app.post("/api/ask")
    def suggest_filters(body: Question) -> dict:
        """English in, filters out. Nothing is counted here."""
        guard = open_guard()
        if not ask.is_available():
            return {"status": "unavailable", "message": "Typed questions are off. No Gemini key is set."}
        try:
            suggestion = ask.question_to_filters(body.question, guard.options)
        except ask.AskFailed:
            return {"status": "failed", "message": ASK_FAILED}
        return {"status": "ok", "filters": suggestion.filters.model_dump(exclude_none=True),
                "not_understood": suggestion.not_understood}

    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
