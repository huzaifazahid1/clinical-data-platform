# Query API

## Endpoints

| Method and path | Does |
|---|---|
| `GET /api/options` | Diagnoses, drugs and labs the filters accept. Lists only items that at least 10 patients have |
| `POST /api/count` | Filters in, count or refusal out |
| `POST /api/ask` | English question in, filters out. Does not count |
| `GET /api/report` | Rows loaded, changed and removed, per rule |
| `GET /api/health` | Is the database ready? |

Numbers in `/api/report` are about rows, not patients. A patient count under 10 is hidden there too.

## Filters

The main question looks like this:

```json
{
  "condition_code": "44054006",
  "drug": "metformin",
  "min_age_at_drug_start": 18,
  "lab": {
    "code": "4548-4",
    "op": ">",
    "value": 5.7,
    "timing": "after_first_drug"
  }
}
```

| Field | Allowed |
|---|---|
| `condition_code` | A code from the options, optional |
| `drug` | An ingredient from the options, optional |
| `min_age_at_drug_start`, `max_age_at_drug_start` | 0 to 120, only with `drug` |
| `gender` | `F` or `M`, optional |
| `lab.op` | `>`, `>=`, `<`, `<=` |
| `lab.timing` | `any_time`, or `after_first_drug` (needs `drug`) |

`lab.op` and `lab.value` go together. Leave both out to mean "was tested at all".

At least one filter is required. Unknown fields are an error, not ignored: a silently ignored filter gives a wrong count.

A lab filter means "at least one result matches". The page says so next to the filter.

## Answers

```json
{ "status": "ok", "count": 123, "trail": [ { "label": "All patients", "count": 1000 } ] }
{ "status": "refused", "message": "This count can't be shown, because it could point to a small group of people." }
```

The numbers above are examples. A refusal is a normal answer with HTTP 200, not a crash.

## Gemini

Its only job is question text in, filters out.

- Package `google-genai`. Model name comes from `GEMINI_MODEL` in `.env`, default `gemini-3.8-flash`.
- The reply is JSON that follows the filter model ([structured output](https://ai.google.dev/gemini-api/docs/interactions/structured-output)).
- Gemini receives the question, the filter model and the options list. It never receives rows, counts or IDs.
- The reply is validated with the same filter model the API uses. If that fails, the page says so and the person sets the filters.
- Any part of the question without a matching filter is returned in `not_understood` and shown.
- The researcher sees and can edit the filters before anything runs. There is no automatic run.
- One attempt per question. The SDK otherwise tries a used-up limit five times.
- `store=False`, so Google does not keep the question for later turns.
- Timeout of 10 seconds. No key, an error or a used-up limit hides the text box and leaves the filters working.
- On the free tier, Google may use submitted text to improve its products. The page warns under the box: "Don't type names or personal details. Questions are sent to Google Gemini."
