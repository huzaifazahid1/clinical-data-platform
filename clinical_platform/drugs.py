"""Turn a full drug description into its generic ingredients.

"24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet" becomes ["metformin"].
"""

import csv
import re
from dataclasses import dataclass

from .config import REFERENCE_DIR

# Text before the drug itself: an application number, a pack size or a duration.
LEADING_DETAIL = re.compile(r"^(?:nda\d+\s+|abuse-deterrent\s+|\d[\d.]*\s*(?:ml|hr|actuat)\s+)+")
BRAND = re.compile(r"\s*\[[^\]]*\]")
# The first strength, such as " 500 mg". Everything after it is strength, form or route.
STRENGTH = re.compile(r"\s+\d[\d.,]*\s*(?:mg|mcg|ug|g|ml|meq|mmol|unt|unit|units|%)(?![a-z]).*$")


@dataclass(frozen=True)
class DrugName:
    ingredients: tuple[str, ...]
    parsed: bool  # False: no strength found, so a person should check the name


def read_reference(name: str) -> list[dict[str, str]]:
    with (REFERENCE_DIR / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# Brand-only names and names the rules below would get wrong.
EXCEPTIONS = {row["starts_with"]: tuple(row["ingredients"].split("|"))
              for row in read_reference("drug_exceptions.csv")}
# Salts, forms and routes that can follow an ingredient name.
ENDING_WORDS = {row["word"] for row in read_reference("drug_ending_words.csv")}


def clean_name(description: str) -> str:
    """One spelling per drug: lower case with single spaces."""
    return " ".join(description.lower().split())


def drop_ending_words(text: str) -> str:
    words = text.split()
    while len(words) > 1 and words[-1] in ENDING_WORDS:
        words.pop()
    return " ".join(words)


def parse_drug(description: str) -> DrugName:
    name = LEADING_DETAIL.sub("", BRAND.sub("", clean_name(description))).strip()
    for start, ingredients in EXCEPTIONS.items():
        if name == start or name.startswith(start + " "):
            return DrugName(ingredients, parsed=True)

    # Strengths contain "/" too (mg/ml), so split on a bare "/" only when there are no digits.
    has_digits = any(character.isdigit() for character in name)
    parts = name.split(" / ") if has_digits else re.split(r"\s*/\s*", name)
    ingredients = [drop_ending_words(STRENGTH.sub("", part)) for part in parts]
    parsed = all(STRENGTH.search(part) for part in parts)
    return DrugName(tuple(dict.fromkeys(i for i in ingredients if i)), parsed)
