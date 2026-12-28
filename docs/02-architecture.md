# Architecture

```
data/raw/*.csv
     |  ingest.py      load as text, check columns, count rows
     |  normalize.py   dates, units, drug names, repeats, blanks, unknown patients
     |  privacy.py     drop identifying columns, replace every ID
     v
build/clinic.duckdb    clean and private, plus the report of every row removed
     |  cohort.py      filters in, set of matching patients inside the database
     |  guard.py       may this count be shown?
     v
api.py  ----------->   web/   (and ask.py: English question -> filters, through Gemini)
```

One Python process does everything. DuckDB is a file, so there is no database server.

## Folder map

| Path | What it holds |
|---|---|
| `clinical_platform/` | All Python code |
| `clinical_platform/reference/` | Small lookup tables: units, lab limits, drug names |
| `web/` | The page, its fonts and libraries |
| `tests/` | Tests and tiny invented patient folders |
| `scripts/` | Setup, setup check, bad input demo, fixture generator |
| `docs/` | Architecture, data rules, privacy, API, AI log |
| `data/raw/` | The four official CSV files. Not in the repository |
| `build/` | Database and secret key, created by the pipeline. Not in the repository |

## Modules

| File | Its one job |
|---|---|
| `__main__.py` | Commands: `build`, `serve`, `reset-ledger` |
| `config.py` | Paths, codes, the threshold of 10 |
| `ingest.py` | Load four CSVs as text with file name and row number. Fail clearly on a missing file or column |
| `normalize.py` | Apply `docs/03-data-rules.md`. Send bad rows to the reject table with a reason |
| `drugs.py` | Drug description to generic ingredients |
| `privacy.py` | Make stable IDs, shift dates, and write only the allowed columns to the clean database |
| `report.py` | Rows in, kept, changed, removed, per rule. Check that they add up |
| `pipeline.py` | Run the steps in order. Write to a temporary database and swap it in only on success |
| `cohort.py` | The filter model and the one function that turns filters into SQL |
| `guard.py` | Small count rule, near-duplicate rule, ledger of answered questions |
| `ask.py` | Gemini: question text to filters. Nothing else |
| `api.py` | Endpoints and serving `web/` |

## Tables in `build/clinic.duckdb`

| Table | Columns |
|---|---|
| `patients` | patient_id, birth_date, death_date, gender |
| `conditions` | patient_id, start_date, stop_date, code, name |
| `medications` | patient_id, start_date, stop_date, code, name |
| `medication_ingredients` | name, ingredient |
| `drug_starts` | patient_id, ingredient, start_date (shifted), age (from real dates) |
| `observations` | patient_id, date, code, name, value_num, value_text, unit |
| `rejects` | file, row_number, rule, reason |
| `rule_counts` | file, rule, action (removed, changed, flagged), rows, reason |
| `file_counts` | file, rows_in, rows_kept, rows_removed |
| `build_info` | build_id, built_at |

A drug with two ingredients has two rows in `medication_ingredients`, joined by drug name.

## Decisions and why

- **DuckDB, not Postgres.** Reads CSV fast, one file, nothing to install or start.
- **All columns load as text first.** Automatic type guessing hides bad values, and catching them is the job.
- **Raw tables never stay in the final database.** Deleting rows can leave old pages in a file, so the raw rows stay in memory and the file on disk only ever receives clean rows. Rows are sorted before writing, so their order says nothing about the original files.
- **Filters, not free SQL.** Filters can be checked, shown to the researcher and compared by the guard.
