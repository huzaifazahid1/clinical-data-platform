# Project proposal: clinical data platform

**Dumroo Hackathon 2026, Problem 3** | 28 December 2026 | Status: working prototype

## 1. Summary

Hospitals hold data that could answer useful questions, but sharing records exposes patients. This project turns four CSV files into one clean, private database that researchers can question. They get counts, never records.

## 2. Problem

Raw patient files contain repeats, wrong units and names. Removing the names is not enough: if 50 patients have diabetes and 49 of them are under 95, two harmless counts reveal one person.

## 3. Objectives and results

| Objective | Result |
|---|---|
| Answer the research question correctly | **66 patients.** Confirmed by a separately written query, and by an invented clinic with a hand-worked answer |
| Account for every row | 1,891,032 rows in, 1,249 exact repeats removed, each change counted by reason |
| Keep patients private | No names, addresses or original IDs in the database. Counts under 10 refused |
| Survive bad input | Seven bad inputs demonstrated. 75 automated tests pass |

## 4. Approach

- **Pipeline (Python, DuckDB).** One command loads every value as text, applies written rules for dates, units, drug names and repeats, then replaces IDs and shifts each patient's dates.
- **Questions (FastAPI, web page).** A question is a set of filters, not SQL, so it can be checked and compared. Gemini can turn a typed question into filters. It never sees rows, counts or IDs.
- **My own contribution: the guard.** The brief asks for a written plan against questions that together reveal one person. I built the check for pairs: a count is refused if its group differs from an earlier answer by 1 to 9 people. The steps shown behind an answer follow the same rule.

## 5. Limits and risks

- Three or more questions combined can still narrow down a small group, and a refusal is itself a small clue.
- The database keeps gender, ages and the real gaps between dates, so the file must stay private.
- Two labs had unit labels that did not fit their values. Treating the labels as wrong is an assumption.

## 6. Out of scope, and why

- **Random noise:** the challenge needs exact counts.
- **User accounts and question limits per person:** one shared question history is used instead.
- **A live link:** the data must not be uploaded.

## 7. Use of AI

Claude helped plan the project and Claude Code wrote the code, tests and page. **It got wrong:** a query without the age limit, a mislabelled unit it missed, and a form that kept an old filter selected. **I rejected or changed:** a filters-only design, the Claude API (I chose Gemini) and two page designs. The full log is in `docs/08-ai-log.md`.
