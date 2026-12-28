"""The filter model, and the one function that turns filters into SQL.

See docs/05-api.md. A new research question is a new set of filters, not new code.
"""

from typing import Annotated, Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .config import MAXIMUM_AGE, MINIMUM_COUNT

Age = Annotated[int, Field(ge=0, le=MAXIMUM_AGE)]

# The only comparison signs that can ever reach the SQL text.
COMPARE = {">": ">", ">=": ">=", "<": "<", "<=": "<="}

class LabFilter(BaseModel):
    """At least one result of this lab matches."""

    model_config = ConfigDict(extra="forbid")

    code: str
    op: Literal[">", ">=", "<", "<="] | None = None
    value: float | None = Field(default=None, allow_inf_nan=False)
    timing: Literal["any_time", "after_first_drug"] = "any_time"

    @model_validator(mode="after")
    def check(self) -> "LabFilter":
        if (self.op is None) != (self.value is None):
            raise ValueError("lab.op and lab.value go together")
        return self


class Filters(BaseModel):
    """One research question. An unknown field is an error, because ignoring it gives a wrong count."""

    model_config = ConfigDict(extra="forbid")

    condition_code: str | None = None
    drug: str | None = None
    min_age_at_drug_start: Age | None = None
    max_age_at_drug_start: Age | None = None
    gender: Literal["F", "M"] | None = None
    lab: LabFilter | None = None

    @model_validator(mode="after")
    def check(self) -> "Filters":
        low, high = self.min_age_at_drug_start, self.max_age_at_drug_start
        if self.drug is None:
            if low is not None or high is not None:
                raise ValueError("age at drug start needs a drug")
            if self.lab and self.lab.timing == "after_first_drug":
                raise ValueError("lab.timing after_first_drug needs a drug")
        if low is not None and high is not None and low > high:
            raise ValueError("the minimum age is above the maximum age")
        return self

    def is_empty(self) -> bool:
        return not self.model_dump(exclude_none=True)


def find_patients(con: duckdb.DuckDBPyConnection, filters: Filters) -> frozenset[str]:
    """The made-up IDs of everyone who matches every filter. Only guard.py may call this."""
    joins, conditions, values = "", [], {}
    if filters.drug is not None:
        joins = """
            JOIN (SELECT patient_id, start_date AS start, age
                  FROM drug_starts WHERE ingredient = $drug) USING (patient_id)
        """
        values["drug"] = filters.drug
    if filters.condition_code is not None:
        conditions.append("patient_id IN (SELECT patient_id FROM conditions WHERE code = $condition)")
        values["condition"] = filters.condition_code
    if filters.gender is not None:
        conditions.append("gender = $gender")
        values["gender"] = filters.gender
    if filters.min_age_at_drug_start is not None:
        conditions.append("age >= $min_age")
        values["min_age"] = filters.min_age_at_drug_start
    if filters.max_age_at_drug_start is not None:
        conditions.append("age <= $max_age")
        values["max_age"] = filters.max_age_at_drug_start
    if filters.lab is not None:
        lab = ["o.patient_id = p.patient_id", "o.code = $lab", "o.value_num IS NOT NULL"]
        values["lab"] = filters.lab.code
        if filters.lab.op is not None:
            lab.append(f"o.value_num {COMPARE[filters.lab.op]} $value")
            values["value"] = filters.lab.value
        if filters.lab.timing == "after_first_drug":
            lab.append("o.date > start")  # a later day, so a test on the same day does not count
        conditions.append(f"EXISTS (SELECT 1 FROM observations o WHERE {' AND '.join(lab)})")

    where = " AND ".join(conditions) or "true"
    rows = con.execute(f"SELECT patient_id FROM patients p {joins} WHERE {where}", values).fetchall()
    return frozenset(row[0] for row in rows)


def load_options(con: duckdb.DuckDBPyConnection) -> dict[str, list[dict[str, str]]]:
    """What the filters accept. An item that fewer than 10 patients have is left out."""
    def rows(sql: str) -> list[tuple]:
        return con.execute(sql, [MINIMUM_COUNT]).fetchall()

    diagnoses = rows("SELECT code, any_value(name ORDER BY name) AS label FROM conditions "
                     "GROUP BY code HAVING count(DISTINCT patient_id) >= ? ORDER BY lower(label), code")
    drugs = rows("SELECT ingredient FROM medications JOIN medication_ingredients USING (name) "
                 "GROUP BY ingredient HAVING count(DISTINCT patient_id) >= ? ORDER BY ingredient")
    labs = rows("SELECT code, any_value(name ORDER BY name) AS label, any_value(unit) FROM observations "
                "WHERE value_num IS NOT NULL "
                "GROUP BY code HAVING count(DISTINCT patient_id) >= ? ORDER BY lower(label), code")
    return {
        "conditions": [{"code": code, "name": name or code} for code, name in diagnoses],
        "drugs": [{"name": name} for (name,) in drugs],
        "labs": [{"code": code, "name": name or code, "unit": unit} for code, name, unit in labs],
    }


def find_unknown(filters: Filters, options: dict[str, list[dict[str, str]]]) -> list[str]:
    """Names of the fields whose value is not in the options, so a typo is not mistaken for zero."""
    unknown = []
    if filters.condition_code and filters.condition_code not in {c["code"] for c in options["conditions"]}:
        unknown.append("condition_code")
    if filters.drug and filters.drug not in {d["name"] for d in options["drugs"]}:
        unknown.append("drug")
    if filters.lab and filters.lab.code not in {lab["code"] for lab in options["labs"]}:
        unknown.append("lab.code")
    return unknown


def split_into_steps(filters: Filters, options: dict[str, list[dict[str, str]]]) -> list[tuple[str, Filters]]:
    """The question built up one filter at a time, for the answer trail. The last step is the question."""
    added: dict = {}
    steps: list[tuple[str, Filters]] = []

    def add(label: str, **fields) -> None:
        added.update(fields)
        steps.append((label, Filters(**added)))

    if filters.condition_code:
        name = next((c["name"] for c in options["conditions"] if c["code"] == filters.condition_code), "")
        add(f"Diagnosed with {name}", condition_code=filters.condition_code)
    if filters.gender:
        add("Women" if filters.gender == "F" else "Men", gender=filters.gender)
    if filters.drug:
        add(f"Took {filters.drug}", drug=filters.drug)
    if filters.min_age_at_drug_start is not None:
        add(f"Aged {filters.min_age_at_drug_start} or over when they started {filters.drug}",
            min_age_at_drug_start=filters.min_age_at_drug_start)
    if filters.max_age_at_drug_start is not None:
        add(f"Aged {filters.max_age_at_drug_start} or under when they started {filters.drug}",
            max_age_at_drug_start=filters.max_age_at_drug_start)
    if filters.lab:
        lab = filters.lab
        found = next((item for item in options["labs"] if item["code"] == lab.code), {"name": "", "unit": ""})
        when = f" after starting {filters.drug}" if lab.timing == "after_first_drug" else ""
        add(f"Had {found['name']} tested{when}", lab=LabFilter(code=lab.code, timing=lab.timing))
        if lab.op is not None:
            words = {">": "above", ">=": "at or above", "<": "below", "<=": "at or below"}[lab.op]
            unit = found["unit"] or ""
            add(f"At least one of those results {words} {lab.value:g} {unit}".strip(), lab=lab)
    return steps
