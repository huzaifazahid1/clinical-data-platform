# Data rules

The numbers below were measured on the official files. The rules work on any folder with the same layout, so none of these numbers appear in the code.

## What the files look like

| File | Rows | Dates | Exact repeats |
|---|---|---|---|
| patients.csv | 3,539 | `YYYY-MM-DD` | 0 |
| conditions.csv | 35,874 | `YYYY-MM-DD` | 0 |
| medications.csv | 371,210 | `YYYY-MM-DDTHH:MM:SSZ` | 0 |
| observations.csv | 1,480,409 | `YYYY-MM-DDTHH:MM:SSZ` | 1,249 extra copies |

Every record belongs to a known patient in the official data. Unknown patients appear only in the bad input tests.

## Rules

| Rule | Action | Seen in official data |
|---|---|---|
| Missing file or required column | Stop with a clear message | none |
| Line with the wrong number of columns, or not UTF-8 text | Reject row | none |
| Date does not parse, or does not exist (30 February) | Reject row | none |
| Timestamp | Keep the calendar date as written. No time zone conversion | all medications and observations |
| Date before birth | Reject row | none |
| Date in the future (after the day the pipeline runs) | Reject row | none; the latest date is 2021-07-24 |
| Patient not in patients.csv | Reject row | none |
| Every column identical to an earlier row | Remove the copy, keep one | 1,249 observations |
| Two patients rows with the same Id | Identical: remove the copy. Different: reject all copies and report | none |
| Medication stop before start | Keep row, blank the stop date, count as changed | 70 |
| Record dated after death | Keep, count as flagged | 2,081 observations (1,502 are "Cause of Death"), 141 medications |
| Numeric result that is not a number | Reject row | none |
| Blank required value (patient, date, code) | Reject row | none |
| Blank optional value (stop date, encounter, reason) | Keep as NULL. Never write "unknown" or 0 | many |
| Blank unit on a text result | Keep. Text answers have no unit | 51,831 |
| Blank unit on a numeric result | Reject row. Do not guess | none |
| Unit differs from the lab's standard unit | Convert if the rule table has a conversion, otherwise reject | see below |
| Value impossible for that lab | Reject row | none for HbA1c, which runs 2.3 to 9.6 |

Same date, patient and drug can appear in more than one row that differs elsewhere (8,455 groups). These are not exact repeats, so they are kept. Counting distinct patients makes them harmless.

Seven social security numbers are shared by two different patients, so a patient is identified by `Id` only. On seven patient-days there are two different HbA1c values. Both are kept, because one result above the limit is enough to match.

A row that breaks several rules is counted once, under the first rule it breaks. The rules, with the reason shown to people, are in `clinical_platform/reference/rules.csv`.

Also handled: a numeric lab whose TYPE says "text" is still checked as a number, a medication without a drug name is rejected (it could never match a drug filter), and the word `null` in UNITS counts as blank (1,539 "Cause of Death" rows).

After cleaning, every date is shifted for privacy (`docs/04-privacy.md`). Every rule above runs on the real dates, before the shift.

## Units: four traps

| Lab | LOINC | What the files say | Decision |
|---|---|---|---|
| ALT, AST, ALP | 1742-6, 1920-8, 6768-6 | `U/L` and `[iU]/L` | Same unit written two ways. Rename to `U/L`, values unchanged |
| Globulin | 10834-0 | 12,773 rows `g/L` from 2.0 to 3.5, 10 rows `g/dL` from 2.4 to 4.0 | **The `g/L` label looks wrong**: both groups hold the same size of number, and normal adult globulin is roughly 2 to 3.5 g/dL. Dividing by 10 would damage good values. Relabel to `g/dL`, count as changed, and treat it as an assumption |
| Total protein | 2885-2 | All 14,584 rows say `g/dL`, but 12,773 of them run from 60 to 80 and the other 1,811 are all under 10 | **The `g/dL` label looks wrong** on the large group: adult total protein is about 6 to 8.3 g/dL, which is 60 to 83 g/L. Nothing lies between the two groups, and the number of rows equals the mislabelled globulin rows. Divide by 10 when the value is 30 to 150, count as changed, and treat it as an assumption |
| eGFR | 33914-3 | `mL/min` and `mL/min/{1.73_m2}` | Not safely convertible without body size, though eGFR is normally reported per 1.73 m2. Standard label `mL/min/{1.73_m2}`, count as changed, and treat it as an assumption |

Creatinine (38483-4) runs up to 89.2 mg/dL. Values above about 30 are hardly possible, but the numbers fall off smoothly with no second group, so a unit mistake cannot be proven. They are kept and this is a known limit.

Standard units and impossible limits are in `reference/labs.csv`, conversions in `reference/unit_rules.csv`. A lab that is not in the table uses the most common unit in the folder as its standard, and its rows are flagged.

The globulin rule is tied to a value range, so a genuine g/L result such as 28 on another folder is divided by 10 and not just relabelled.

HbA1c is always `%` in the official data. A result in `mmol/mol` converts with: % = 0.0915 x (mmol/mol) + 2.15. The converted value is rounded to one decimal, as labs report it, so 39 mmol/mol is 5.7 % and does not count as above 5.7. A value of 48 labelled `%` is impossible and gets rejected, not converted, because nobody can know what was meant.

## Drug names

There are 161 drug codes and 164 descriptions, so a few codes have two spellings that differ only in capital letters. Metformin appears as one product: "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet".

- Generic name means the ingredient: lower case, without strength, form, duration, salt or brand in `[ ]`.
- Combination products are split on ` / `. Some strengths contain `/` too (`MG/ML`), so split only where there are spaces on both sides.
- Another folder may hold a metformin combination, so matching is by ingredient, not by one drug code.
- Names that cannot be parsed are kept in cleaned full form and listed in the report.

## The official question, step by step

Two independent methods gave the same numbers.

| Step | Patients |
|---|---|
| All patients | 3,539 |
| Type 2 diabetes | 382 |
| And metformin | 215 |
| And 18 or over at first metformin | 215 |
| And a later HbA1c test | 206 |
| **And one above 5.7** | **66** |

Common mistakes and what they give: counting same-day tests gives 70, and using "5.7 or more" gives 68.

215 to 206 is a drop of 9, which is under 10. Showing both numbers would break the privacy rule. See the answer trail section in `docs/04-privacy.md`.

## Bad inputs and responses

`python scripts/show_bad_inputs.py` runs these on invented patients from `tests/fixtures/`.

1. HbA1c of `48` labelled `%`: rejected as impossible.
2. HbA1c of `48` labelled `mmol/mol`: converted to 6.5%.
3. A date of `2020-02-30`: rejected.
4. An observation for a patient who does not exist: rejected.
5. The same row twice: one copy removed.
6. A test dated before birth: rejected.
7. Two questions built to single out one patient: the second is refused.
