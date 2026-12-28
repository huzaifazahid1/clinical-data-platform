# Privacy

## Replacing IDs

`HMAC-SHA256(secret key, "patient:" + original id)`, shortened to 16 hex characters and prefixed, for example `P-3fa9...`.

- The same ID and key always give the same made-up ID, so tables still join.
- It cannot be decoded, not even with the key. The danger of a leaked key is different: someone holding a list of real IDs could hash each one and match it.
- A plain hash without a key is weaker, because anyone with a list of IDs can do that matching.
- The key is created on the first run in `build/secret.key`, or read from `ID_SECRET` in `.env`. It is never printed or shared.
- The build stops if two original IDs ever produce the same made-up ID.

## What happens to each column

| Column | Action |
|---|---|
| Patient Id | Replace |
| Encounter and payer IDs | Drop. No question needs them |
| SSN, driver licence, passport, first, last and maiden names, prefix, suffix | Drop |
| Address, city, county, state, zip, latitude, longitude, birthplace | Drop |
| Race, ethnicity, marital status, costs | Drop. Not needed for any question, and they help single people out |
| Birth date and death date | Keep inside the database, shifted. The API never returns them |
| Every other date | Shift (see below) |
| Gender | Keep |

The brief asks to replace names, addresses and ID numbers with stable made-up IDs. The patient ID does that for the whole person. The identifying columns are not replaced one by one: they are never written to the database.

Gender and ages stay in the database, so the file is pseudonymous, not anonymous. Treat it as private.

## Date shifting

All dates of one patient move by the same number of days: 1 to 365, earlier or later, taken from the keyed hash of the original ID. Times between a patient's own dates do not change, so "a test on a later day than the first metformin date" means the same thing.

Ages are worked out before shifting and stored in `drug_starts`. Working them out from shifted dates could be a year wrong next to a birthday, when a shift crosses a 29 February. A test builds the invented clinic with several keys and checks the two patients on the age boundary.

The limit: the gaps between a patient's events are real, so someone who knows the exact pattern of visits could still recognise them.

## Small counts

Any count under 10 is refused, including 0. "Nobody matches" is also information about people.

## Several questions that reveal one person

Example: "patients with diabetes" gives 50, and "patients with diabetes, aged under 95" gives 49. The difference is the one patient aged 95 or over.

**The guard.** Before a count is shown, its set of patients is compared with the set behind every earlier answered question. If one set contains the other and they differ by 1 to 9 patients, the count is refused.

- Sets are compared, not just counts. Two unrelated questions answered with 66 and 70 are fine.
- The ledger stores the filters of answered questions. The sets are worked out again from the database, so no patient list is saved.
- The ledger is shared by everyone, so two people working together gain nothing.
- A repeat of the same question is always allowed.
- The database build ID is part of the ledger. A rebuild on different data starts a new ledger.
- Refused questions are not added to the ledger.
- The number of all patients is public, so it counts as already answered. A question matching all but 1 to 9 patients is refused.

**What the public sees.** One message for both refusal reasons: "This count can't be shown, because it could point to a small group of people." The operator log records which rule fired, without counts or IDs.

**What it does not stop.**

- Three or more questions combined, where no single pair is close.
- Information leaked by the refusal itself.
- A group where everyone shares a trait, for example 215 of 215 being adults.
- Someone with outside knowledge and the database file.

Real systems add a query limit per person, random noise (differential privacy) and human review. Noise was left out, because the challenge needs an exact answer.

**A consequence to know.** The guard will refuse close variants of the main question. Asking "5.7 or more" after "above 5.7" differs by 2 patients, so it is refused. That is correct behaviour, not a fault. The operator can run `python -m clinical_platform reset-ledger` on the server. The API does not offer this.

## The answer trail

The page shows how the answer narrows from all patients to the final count. Each number is a count that leaves the system, so the same rules apply.

- A step is shown only if its count is 10 or more, and it differs from the last shown step by 0 or by at least 10.
- Otherwise it is merged with the next step under a combined label.
- The final answer is checked first. If a step would expose the difference to the final answer, the step is dropped, never the answer.
- On the official data, "had a later test" is merged into the final step: 3,539, 382, 215, 215, 66.
- Trail counts also pass the guard and go into the ledger, because they are answered questions too.

## Automated checks

- Invented patients with unusual names and IDs are built, then the database file, report, logs and API responses are searched for each of them. No match is allowed.
- No raw table or raw column name may remain in the final database.
- Bad filters are sent, and the error must not repeat the value that was sent.
