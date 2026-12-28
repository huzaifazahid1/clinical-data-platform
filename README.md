<div align="center">

# Clinical data platform

**Ask questions about a group of patients. Get counts, never records.**

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-14553F?logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-one%20file-14553F?logo=duckdb&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API%20and%20page-14553F?logo=fastapi&logoColor=white)
![Three.js](https://img.shields.io/badge/Three.js-no%20build%20step-14553F?logo=threedotjs&logoColor=white)
![Tests](https://img.shields.io/badge/tests-75%20passing-14553F)
![Data](https://img.shields.io/badge/data-synthetic%2C%20CC%20BY%204.0-5B6660)

[Quick start](#quick-start) · [The answer](#the-answer) · [How it works](#how-it-works) · [Privacy](#privacy) · [Limits](#limits) · [Documentation](#documentation)

<img src="docs/images/overview.png" alt="The opening page: a cloud of dots, one per patient, beside the title 'Two harmless questions can expose one patient'" width="880">

</div>

One command turns four CSV files of patient records into a clean, private database. Researchers set filters, or type a question in English, and get a number.

Hiding names is not enough. If 50 patients have diabetes and 49 of them are under 95, two harmless counts have just pointed at one person. This platform compares each question with the ones already answered, and refuses when the difference would single someone out.

Built for the Dumroo Hackathon 2026, Problem 3. Every patient in the data is synthetic.

## The answer

> How many patients aged 18 or over when they started metformin, with type 2 diabetes, had at least one HbA1c above 5.7% after their first metformin date?

### 66 patients

<img src="docs/images/answer.png" alt="The question tool: filters on the left, and on the right the answer 66 with the steps that lead to it" width="880">

| Step | Patients |
|---|---:|
| All patients | 3,539 |
| With type 2 diabetes | 382 |
| And took metformin | 215 |
| And aged 18 or over at the first dose | 215 |
| **And a later HbA1c above 5.7%** | **66** |

"After" means a later calendar day, and "above" means strictly greater. Counting same-day tests would give 70, and "5.7 or more" would give 68.

## Quick start

You need Python 3.11 or newer.

**1. Add the data.** Download the data zip linked in the Problem 3 PDF and put it in `data/raw/`. It is not part of this repository.

**2. Set up.** This creates `.venv`, installs the packages, unpacks the CSV files and checks everything.

```
python scripts/setup.py
```

**3. Build and open.** Use the Python inside `.venv`.

Windows:

```
.venv\Scripts\python.exe -m clinical_platform build --data data/raw
.venv\Scripts\python.exe -m clinical_platform serve
```

Mac and Linux:

```
.venv/bin/python -m clinical_platform build --data data/raw
.venv/bin/python -m clinical_platform serve
```

Then open http://localhost:8000. The build takes about 15 seconds, and `--data` accepts any folder with the same four files.

**Optional: typed questions.** Copy `.env.example` to `.env` and add a Gemini key. Everything else works without one.

| Also useful, with the same Python | |
|---|---|
| `python -m pytest` | Run the tests, on invented patients |
| `python scripts/show_bad_inputs.py` | See seven bad inputs and how each is handled |
| `python -m clinical_platform reset-ledger` | Forget which questions were answered |

## How it works

```mermaid
flowchart LR
    CSV[Four CSV files] --> Load[Load as text]
    Load --> Clean[Clean and count<br/>every change]
    Clean --> Private[Replace IDs<br/>Shift dates]
    Private --> DB[(DuckDB file)]
    Question[Typed question] -. Gemini .-> Filters
    Filters --> Guard{Guard}
    DB --> Guard
    Guard -->|safe| Count[A count]
    Guard -->|risky| Refused[Not shown]
```

- **Every row is accounted for.** For each file, rows in must equal rows kept plus rows removed, or the build stops. On the official data 1,891,032 rows went in and 1,249 exact repeats were removed.
- **Mislabelled units are corrected.** 12,773 total protein results say g/dL but hold g/L values. The same number of globulin results have the opposite problem. The [data rules](docs/03-data-rules.md) explain the reasoning.
- **Questions are filters, not SQL.** Most new questions need new filters, not new code. Values reach the database as bound parameters.
- **Gemini only fills in the filters.** It receives the question and the list of options, never rows, counts or IDs. A person checks the filters before anything is counted.

## Privacy

| Protection | How |
|---|---|
| Identity | Patient IDs become keyed hashes. Names, addresses and other ID numbers are never written to the database |
| Dates | All dates of one patient move together by a hidden number of days |
| Small groups | A count under 10 is refused, including 0 |
| Pairs of questions | A count is refused if its group differs from an earlier answered group by 1 to 9 people |
| The steps behind an answer | A step that would reveal a small difference is merged into the next one |

Try it: after the main question, ask for "5.7 or more". It is refused, because the two answers differ by 2 patients. The refusal does not say which rule was used, since that would be a clue too.

## Bad inputs

| Input | Response |
|---|---|
| HbA1c of 48 labelled % | Removed as impossible |
| HbA1c of 48 labelled mmol/mol | Converted to 6.5% |
| A test dated 30 February | Removed |
| A test for an unknown patient | Removed |
| The same row twice | One copy removed |
| A test dated before birth | Removed |
| Two questions that differ by one person | The second is refused |

## Limits

- The guard compares questions in pairs. Three or more questions combined can still narrow down a small group.
- A refusal is itself a small clue.
- If everyone in a group shares a trait, the count reveals that trait for each of them.
- Dates are shifted, but the gaps between one patient's events are real.
- Gender and ages are in the database, so the file is pseudonymous, not anonymous, and must stay private.

## Beyond the brief

- **A working guard and a safe answer trail.** The brief asks for a written plan against questions that together reveal one person. Here the check for pairs of questions is built and tested.
- **Date shifting.** The answer does not change. Ages are worked out before the shift, so nobody crosses the age of 18 by accident.

## Documentation

| | |
|---|---|
| [Architecture](docs/02-architecture.md) | Modules, tables and the reasons behind the main decisions |
| [Data rules](docs/03-data-rules.md) | Every cleaning rule and how many rows it affected |
| [Privacy](docs/04-privacy.md) | IDs, date shifting, the guard and what it cannot stop |
| [Query API](docs/05-api.md) | Endpoints, filters and the Gemini step |
| [AI log](docs/08-ai-log.md) | What AI was used for, what it got wrong and what was rejected |
| [Proposal](submission/proposal.pdf) | The project on one page |

## Credits

- **Data:** Coherent Data Set, MITRE, CC BY 4.0.
- **Libraries and fonts:** Three.js (MIT), GSAP (GSAP standard licence), Schibsted Grotesk and Spline Sans Mono (SIL Open Font License).
