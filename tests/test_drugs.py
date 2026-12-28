"""Drug descriptions to generic ingredients."""

import pytest

from clinical_platform.drugs import parse_drug


@pytest.mark.parametrize("description, ingredients", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", ("metformin",)),
    ("Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet [Janumet]", ("metformin", "sitagliptin")),
    ("METFORMIN 500 mg tablet", ("metformin",)),
    ("Metformin hydrochloride", ("metformin",)),
    ("Acetaminophen 21.7 MG/ML / doxylamine succinate 0.417 MG/ML Oral Solution", ("acetaminophen", "doxylamine")),
    ("Acetaminophen/Hydrocodone", ("acetaminophen", "hydrocodone")),
    ("Vitamin B 12 5 MG/ML Injectable Solution", ("vitamin b 12",)),
    ("PACLitaxel 100 MG Injection", ("paclitaxel",)),
    ("Mirena 52 MG Intrauterine System", ("levonorgestrel",)),
    ("Sodium Chloride 9 MG/ML Injectable Solution", ("sodium chloride",)),
])
def test_ingredients(description, ingredients):
    assert parse_drug(description).ingredients == ingredients


def test_a_name_without_a_strength_is_reported():
    assert not parse_drug("Mystery tonic").parsed
    assert parse_drug("Mystery tonic").ingredients == ("mystery tonic",)
