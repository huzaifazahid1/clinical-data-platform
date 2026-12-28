# Fixtures

Small invented patient folders for tests, written by `scripts/make_fixtures.py`. Each has the same four files and columns as the official data. The expected values below were worked out by hand from the rules in `docs/03-data-rules.md`.

## `small_clinic/`: the main question, answer 12

26 patients: 12 who match (M01 to M12), 10 who each miss for one reason (N01 to N10), and 4 with no records (O01 to O04). Metformin starts on 2015-03-10 unless noted.

| Patient | Why it is here | Counts? |
|---|---|---|
| M01 to M08 | Diabetes, metformin, HbA1c 6.4 in 2016 | Yes, 8 |
| M09 | Turns 18 on the start day. Test of 5.8 on the next day | Yes |
| M10 | Metformin only inside a combination product | Yes |
| M11 | HbA1c 48 mmol/mol. 0.0915 x 48 + 2.15 = 6.542, so 6.5 % | Yes |
| M12 | Diagnosed after starting. Starts in 2015 and 2017, test in 2016. The earliest start counts | Yes |
| N01 | High test on the start day only | No |
| N02 | Exactly 5.7 | No |
| N03 | Turns 18 one day after starting | No |
| N04 | Prediabetes, not diabetes | No |
| N05 | Takes lisinopril, not metformin | No |
| N06 | High test one day before starting | No |
| N07 | 5.6 after starting | No |
| N08 | Never tested | No |
| N09 | 39 mmol/mol. 0.0915 x 39 + 2.15 = 5.7185, reported as 5.7 % | No |
| N10 | 48 labelled %. Impossible, so the row is removed | No |

8 + 4 = **12**.

Step by step: all patients 26. With diabetes: 26 - 4 (O) - 1 (N04) = 21. And metformin: 21 - 1 (N05) = 20. And 18 or over: 20 - 1 (N03) = 19. And a later HbA1c: 19 minus N01, N06, N08 and N10 = 15. And above 5.7: 15 minus N02, N07 and N09 = 12.

What the answer trail may show: 26, then 12. The steps 21, 20, 19 and 15 are each less than 10 away from 26 or from 12, so they stay hidden.

## `bad_inputs/`: one bad row per rule

| File | Rows in | Kept | Removed |
|---|---|---|---|
| patients.csv | 9 | 3 (B01, B02, B07) | 6: repeated_row 1, conflicting_patient 2, blank_required 1, before_birth 1, bad_date 1 |
| conditions.csv | 3 | 2 | 1: bad_date |
| medications.csv | 4 | 3 | 1: blank_required (no drug name) |
| observations.csv | 23 | 7 | 16: see below |

Observations removed: impossible_value 1, bad_date 1, unknown_patient 2 (NOBODY, and B03 whose own rows were removed), repeated_row 1, before_birth 1, future_date 1, not_a_number 2, blank_required 2 (no value, no date), blank_unit 1, unit_not_convertible 2, unknown_result_type 1, unreadable_row 1. Total 16.

Observations kept: 48 mmol/mol as 6.5, 6.2, globulin 2.7 and 2.8, protein 7.0, the smoking answer, and 6.3 whose TYPE wrongly says text. Total 7.

The short line is line 23 of the file, so the last row must be reported as line 24.

## `differencing/`: two questions, one person

70 patients, all adults. D01 to D50 have diabetes and take metformin. D50 was 97 when starting, everyone else was 60. D22 to D70 take lisinopril.

| Question | Count |
|---|---|
| Diabetes and metformin | 50 |
| The same, aged 94 or under at the start | 49. The difference is one person, so only one of the two may be answered |
| Lisinopril | 49. Close to 50, but a different group of people (D22 to D70), so it may be answered |
