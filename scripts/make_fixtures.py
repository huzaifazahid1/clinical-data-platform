"""Write the invented patient folders used by the tests.

Every patient here is made up. The expected answers are worked out by hand in
tests/fixtures/README.md, not taken from the program's output.

    python scripts/make_fixtures.py
"""

import csv
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "tests" / "fixtures"

HEADERS = {
    "patients": "Id,BIRTHDATE,DEATHDATE,SSN,DRIVERS,PASSPORT,PREFIX,FIRST,LAST,SUFFIX,MAIDEN,MARITAL,RACE,"
                "ETHNICITY,GENDER,BIRTHPLACE,ADDRESS,CITY,STATE,COUNTY,ZIP,LAT,LON,HEALTHCARE_EXPENSES,"
                "HEALTHCARE_COVERAGE",
    "conditions": "START,STOP,PATIENT,ENCOUNTER,CODE,DESCRIPTION",
    "medications": "START,STOP,PATIENT,PAYER,ENCOUNTER,CODE,DESCRIPTION,BASE_COST,PAYER_COVERAGE,DISPENSES,"
                   "TOTALCOST,REASONCODE,REASONDESCRIPTION",
    "observations": "DATE,PATIENT,ENCOUNTER,CODE,DESCRIPTION,VALUE,UNITS,TYPE",
}

DIABETES = ("44054006", "Diabetes")
PREDIABETES = ("15777000", "Prediabetes")
METFORMIN = ("860975", "24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet")
METFORMIN_COMBINATION = ("861769", "Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet [Janumet]")
LISINOPRIL = ("314076", "lisinopril 10 MG Oral Tablet")
HBA1C = ("4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood")
GLOBULIN = ("10834-0", "Globulin [Mass/volume] in Serum by calculation")
PROTEIN = ("2885-2", "Protein [Mass/volume] in Serum or Plasma")


class Folder:
    """Collects rows for the four files, then writes them."""

    def __init__(self) -> None:
        self.rows: dict[str, list[list[str]]] = {name: [] for name in HEADERS}

    def patient(self, key: str, birth: str, gender: str = "F", death: str = "", last: str = "") -> None:
        # Odd, easy to search for values, so the leak test can look for each of them.
        self.rows["patients"].append([
            f"orig-{key}", birth, death, f"999-{key}", f"DRV{key}", f"PASS{key}", "Mx.", f"Zyxfirst{key}",
            last or f"Quorlast{key}", "", f"Vexmaiden{key}", "S", "invented", "invented", gender,
            f"Birthtown{key}", f"{key} Nowhere Lane", f"Faketown{key}", "Fakestate", "Fakecounty",
            f"ZIP{key}", "0.0", "0.0", "0", "0"])

    def condition(self, key: str, start: str, what: tuple[str, str] = DIABETES, stop: str = "") -> None:
        self.rows["conditions"].append([start, stop, f"orig-{key}", f"enc-{key}", *what])

    def medication(self, key: str, start: str, what: tuple[str, str] = METFORMIN, stop: str = "") -> None:
        self.rows["medications"].append(
            [start, stop, f"orig-{key}", f"payer-{key}", f"enc-{key}", *what, "1", "0", "1", "1", "", ""])

    def lab(self, key: str, date: str, value: str, unit: str = "%", what: tuple[str, str] = HBA1C,
            kind: str = "numeric") -> None:
        self.rows["observations"].append([date, f"orig-{key}", f"enc-{key}", *what, value, unit, kind])

    def write(self, name: str) -> None:
        folder = FIXTURES / name
        folder.mkdir(parents=True, exist_ok=True)
        for file, rows in self.rows.items():
            with (folder / f"{file}.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(HEADERS[file].split(","))
                writer.writerows(rows)


def small_clinic() -> None:
    """26 patients. The main question has the answer 12: see tests/fixtures/README.md."""
    f = Folder()
    start = "2015-03-10T09:00:00Z"
    # M01 to M08: plain matches.
    for number in range(1, 9):
        key = f"M{number:02}"
        f.patient(key, f"19{50 + number}-06-15", "F" if number % 2 else "M")
        f.condition(key, "2014-01-05")
        f.medication(key, start)
        f.lab(key, "2016-01-01T08:00:00Z", "6.4")
    # M09: turns 18 on the very day metformin starts.
    f.patient("M09", "1997-03-10")
    f.condition("M09", "2014-01-05")
    f.medication("M09", start)
    f.lab("M09", "2015-03-11T00:00:00Z", "5.8")
    # M10: takes metformin only as part of a combination product.
    f.patient("M10", "1960-01-01", "M")
    f.condition("M10", "2014-01-05")
    f.medication("M10", start, METFORMIN_COMBINATION)
    f.lab("M10", "2016-01-01T08:00:00Z", "7.0")
    # M11: result in mmol/mol. 48 becomes 6.5 %.
    f.patient("M11", "1961-01-01")
    f.condition("M11", "2014-01-05")
    f.medication("M11", start)
    f.lab("M11", "2016-01-01T08:00:00Z", "48", "mmol/mol")
    # M12: diagnosed after starting. Two starts, and the test falls between them.
    f.patient("M12", "1962-01-01", "M")
    f.condition("M12", "2018-01-05")
    f.medication("M12", "2017-01-01T09:00:00Z")
    f.medication("M12", start)
    f.lab("M12", "2016-01-01T08:00:00Z", "6.0")

    # N01 to N10: each misses the question for one reason.
    f.patient("N01", "1960-01-01")  # only test above the limit is on the start day itself
    f.condition("N01", "2014-01-05")
    f.medication("N01", start)
    f.lab("N01", "2015-03-10T23:59:00Z", "8.0")
    f.patient("N02", "1960-01-01", "M")  # exactly 5.7
    f.condition("N02", "2014-01-05")
    f.medication("N02", start)
    f.lab("N02", "2016-01-01T08:00:00Z", "5.7")
    f.patient("N03", "1997-03-11")  # turns 18 the day after starting
    f.condition("N03", "2014-01-05")
    f.medication("N03", start)
    f.lab("N03", "2016-01-01T08:00:00Z", "8.0")
    f.patient("N04", "1960-01-01", "M")  # prediabetes, not diabetes
    f.condition("N04", "2014-01-05", PREDIABETES)
    f.medication("N04", start)
    f.lab("N04", "2016-01-01T08:00:00Z", "8.0")
    f.patient("N05", "1960-01-01")  # another drug
    f.condition("N05", "2014-01-05")
    f.medication("N05", start, LISINOPRIL)
    f.lab("N05", "2016-01-01T08:00:00Z", "8.0")
    f.patient("N06", "1960-01-01", "M")  # high test only before starting
    f.condition("N06", "2014-01-05")
    f.medication("N06", start)
    f.lab("N06", "2015-03-09T08:00:00Z", "8.0")
    f.patient("N07", "1960-01-01")  # low test after starting
    f.condition("N07", "2014-01-05")
    f.medication("N07", start)
    f.lab("N07", "2016-01-01T08:00:00Z", "5.6")
    f.patient("N08", "1960-01-01", "M")  # never tested
    f.condition("N08", "2014-01-05")
    f.medication("N08", start)
    f.patient("N09", "1960-01-01")  # 39 mmol/mol is 5.7 % on the lab's own scale, not above it
    f.condition("N09", "2014-01-05")
    f.medication("N09", start)
    f.lab("N09", "2016-01-01T08:00:00Z", "39", "mmol/mol")
    f.patient("N10", "1960-01-01", "M")  # 48 labelled % is impossible and is removed
    f.condition("N10", "2014-01-05")
    f.medication("N10", start)
    f.lab("N10", "2016-01-01T08:00:00Z", "48")
    # O01 to O04: nothing recorded at all.
    for number in range(1, 5):
        f.patient(f"O0{number}", "1980-01-01")
    f.write("small_clinic")


def bad_inputs() -> None:
    """One bad row per rule. Expected counts are in tests/fixtures/README.md."""
    f = Folder()
    day = "2018-05-01T10:00:00Z"
    f.patient("B01", "1960-01-01")
    f.patient("B02", "1961-01-01", "M", death="2019-01-01")
    f.patient("B02", "1961-01-01", "M", death="2019-01-01")  # identical copy
    f.patient("B03", "1970-01-01")
    f.patient("B03", "1971-01-01")  # same Id, different person
    f.patient("B04", "")  # no birth date
    f.patient("B05", "1990-01-01", death="1980-01-01")  # died before being born
    f.patient("B06", "2001-02-29")  # 2001 was not a leap year
    f.patient("B07", "1970-01-01", gender="x")

    f.condition("B01", "2015-01-01")
    f.condition("B01", "2015-01-01", PREDIABETES, stop="2014-01-01")  # stops before it starts
    f.condition("B01", "2015-13-01")  # month 13

    f.medication("B01", day)
    f.medication("B01", day, ("1", ""))  # no drug name
    f.medication("B02", "2020-01-01T00:00:00Z")  # after death
    f.medication("B01", day, ("2", "Mystery tonic"))  # no strength to parse

    f.lab("B01", day, "48")  # 1. impossible
    f.lab("B01", day, "48", "mmol/mol")  # 2. converted to 6.5
    f.lab("B01", "2020-02-30T10:00:00Z", "6.1")  # 3. no such day
    f.lab("NOBODY", day, "6.1")  # 4. unknown patient
    f.lab("B01", "2018-06-01T10:00:00Z", "6.2")
    f.lab("B01", "2018-06-01T10:00:00Z", "6.2")  # 5. the same row twice
    f.lab("B01", "1950-01-01T10:00:00Z", "6.1")  # 6. before birth
    f.lab("B01", "2999-01-01T10:00:00Z", "6.1")  # future
    f.lab("B03", day, "6.1")  # belongs to a patient whose own rows were removed
    f.lab("B01", day, "high")
    f.lab("B01", day, "nan")
    f.lab("B01", day, "")
    f.lab("B01", day, "6.1", "")
    f.lab("B01", day, "6.1", "furlongs")
    f.lab("B01", "", "6.1")
    f.lab("B01", day, "3", "{score}", ("X-1", "Unknown lab"), kind="picture")
    f.lab("B01", day, "2.7", "g/L", GLOBULIN)  # wrong label, value kept
    f.lab("B01", day, "28", "g/L", GLOBULIN)  # genuine g/L, becomes 2.8
    f.lab("B01", day, "70", "g/dL", PROTEIN)  # wrong label, becomes 7.0
    f.lab("B01", day, "Never smoker", "", ("72166-2", "Tobacco smoking status NHIS"), kind="text")
    f.lab("B01", "2018-07-01T10:00:00Z", "6.3", kind="text")  # HbA1c is a number whatever TYPE says
    f.rows["observations"].append([day, "orig-B01", "enc-B01"])  # too few columns
    f.lab("B01", "2018-08-01T10:00:00Z", "61", "furlongs")  # checks line numbers after the short line
    f.write("bad_inputs")


def differencing() -> None:
    """Two harmless questions that differ by exactly one person: see tests/fixtures/README.md."""
    f = Folder()
    start = "2015-03-10T09:00:00Z"
    for number in range(1, 71):
        key = f"D{number:02}"
        oldest = number == 50
        f.patient(key, "1918-01-01" if oldest else "1955-01-01", "F" if number % 2 else "M")
        if number <= 50:  # 50 people with diabetes on metformin, one of them aged 97
            f.condition(key, "2014-01-05")
            f.medication(key, start)
        if number >= 22:  # 49 people on lisinopril, 29 of them in the group above
            f.medication(key, start, LISINOPRIL)
    f.write("differencing")


if __name__ == "__main__":
    small_clinic()
    bad_inputs()
    differencing()
    print(f"Wrote three folders to {FIXTURES}")
