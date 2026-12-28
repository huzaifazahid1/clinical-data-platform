"""Questions through the public API. Expected values are worked out in tests/fixtures/README.md."""

import logging

import pytest
from fastapi.testclient import TestClient

from clinical_platform.api import create_app
from clinical_platform.config import DATABASE_NAME, LEDGER_NAME
from clinical_platform.guard import REFUSAL_MESSAGE

from .test_privacy import identifying_values

DIABETES = "44054006"
MAIN_QUESTION = {
    "condition_code": DIABETES, "drug": "metformin", "min_age_at_drug_start": 18,
    "lab": {"code": "4548-4", "op": ">", "value": 5.7, "timing": "after_first_drug"},
}
ALL_FIFTY = {"condition_code": DIABETES, "drug": "metformin"}
ALL_BUT_ONE = {**ALL_FIFTY, "max_age_at_drug_start": 94}
REFUSED = {"status": "refused", "message": REFUSAL_MESSAGE}


@pytest.fixture
def client(built, tmp_path):
    """client("small_clinic") starts an API with an empty ledger."""
    def start(fixture: str) -> TestClient:
        folder = tmp_path / fixture
        folder.mkdir(exist_ok=True)
        if not (folder / DATABASE_NAME).exists():
            (folder / DATABASE_NAME).write_bytes((built(fixture) / DATABASE_NAME).read_bytes())
        return TestClient(create_app(folder))

    return start


def ask(client, filters):
    response = client.post("/api/count", json=filters)
    assert response.status_code == 200, response.text
    return response.json()


def test_main_question(client):
    answer = ask(client("small_clinic"), MAIN_QUESTION)
    assert answer["status"] == "ok"
    assert answer["count"] == 12


def test_trail_hides_steps_that_would_reveal_a_small_group(client):
    """The hidden steps are 21, 20, 19 and 15: each is under 10 away from 26 or from 12."""
    trail = ask(client("small_clinic"), MAIN_QUESTION)["trail"]
    assert [step["count"] for step in trail] == [26, 12]
    assert "metformin" in trail[1]["label"] and "above 5.7" in trail[1]["label"]


def test_counts_under_ten_and_zero_look_the_same(client):
    api = client("small_clinic")
    # Nobody has an HbA1c above 15. Only M10 is above 6.9 after starting.
    for value in (15, 6.9):
        lab = {"code": "4548-4", "op": ">", "value": value, "timing": "after_first_drug"}
        assert ask(api, {"drug": "metformin", "lab": lab}) == REFUSED


@pytest.mark.parametrize("size, shown", [(9, False), (10, True)])
def test_the_limit_is_ten(size, shown):
    from clinical_platform.guard import too_close

    everyone = frozenset(range(100))
    assert too_close(everyone, frozenset(range(100 - size))) is not shown


@pytest.mark.parametrize("first, second, count", [(ALL_FIFTY, ALL_BUT_ONE, 50), (ALL_BUT_ONE, ALL_FIFTY, 49)])
def test_second_question_of_a_pair_is_refused_in_both_orders(client, first, second, count):
    api = client("differencing")
    assert ask(api, first)["count"] == count
    assert ask(api, second) == REFUSED
    assert ask(api, first)["count"] == count  # a repeat is always fine


def test_a_restart_does_not_forget_the_ledger(client):
    ask(client("differencing"), ALL_FIFTY)
    assert ask(client("differencing"), ALL_BUT_ONE) == REFUSED


def test_resetting_the_ledger_works_while_the_server_runs(client, tmp_path):
    api = client("differencing")
    ask(api, ALL_FIFTY)
    (tmp_path / "differencing" / LEDGER_NAME).unlink()
    assert ask(api, ALL_BUT_ONE)["count"] == 49


def test_different_groups_with_close_counts_are_both_answered(client):
    api = client("differencing")
    assert ask(api, ALL_FIFTY)["count"] == 50
    assert ask(api, {"drug": "lisinopril"})["count"] == 49


def test_nearly_everyone_is_refused(client):
    """22 of the 26 patients have diabetes or prediabetes: 21 with diabetes leaves 5 without."""
    assert ask(client("small_clinic"), {"condition_code": DIABETES}) == REFUSED


def test_ledger_holds_no_patient_ids(client, tmp_path):
    ask(client("differencing"), ALL_FIFTY)
    assert "P-" not in (tmp_path / "differencing" / LEDGER_NAME).read_text(encoding="utf-8")


def test_log_names_the_rule_without_counts(client, caplog):
    api = client("differencing")
    with caplog.at_level(logging.INFO, logger="clinical_platform"):
        ask(api, ALL_FIFTY)
        ask(api, ALL_BUT_ONE)
    messages = [record.getMessage() for record in caplog.records if record.name.startswith("clinical")]
    assert messages == ["Answered", "Refused: too close to an answered question"]


@pytest.mark.parametrize("filters", [
    {},
    {"gendr": "F"},
    {"gender": "X"},
    {"condition_code": "no-such-code"},
    {"drug": "metformin' OR 1=1 --"},
    {"min_age_at_drug_start": 18},
    {"drug": "metformin", "min_age_at_drug_start": -1},
    {"drug": "metformin", "min_age_at_drug_start": 50, "max_age_at_drug_start": 40},
    {"lab": {"code": "4548-4", "op": "> 0 OR 1=1 --", "value": 1}},
    {"lab": {"code": "4548-4", "op": ">"}},
    {"lab": {"code": "4548-4", "op": ">", "value": 1, "timing": "after_first_drug"}},
])
def test_bad_filters_are_an_error_not_a_count(client, filters):
    response = client("small_clinic").post("/api/count", json=filters)
    assert response.status_code == 422
    assert response.json()["problems"]


def test_errors_do_not_repeat_what_was_sent(client):
    response = client("small_clinic").post("/api/count", json={"gender": "orig-M01", "drug": ["Quorlast"]})
    assert "orig-M01" not in response.text and "Quorlast" not in response.text


def test_report_adds_up_and_hides_small_patient_counts(client):
    report = client("bad_inputs").get("/api/report").json()
    observations = next(file for file in report["files"] if file["file"] == "observations.csv")
    assert observations == {"file": "observations.csv", "rows_in": 23, "rows_kept": 7, "rows_removed": 16}
    patients = next(file for file in report["files"] if file["file"] == "patients.csv")
    assert set(patients.values()) == {"patients.csv", None}
    assert all(rule["rows"] is None for rule in report["rules"] if rule["file"] == "patients.csv")


def test_options_leave_out_anything_rare(client):
    options = client("small_clinic").get("/api/options").json()
    assert [item["name"] for item in options["drugs"]] == ["metformin"]  # lisinopril and sitagliptin: 1 each
    assert [item["code"] for item in options["conditions"]] == [DIABETES]  # prediabetes: 1 patient


def test_nothing_identifying_in_any_response(client):
    api = client("small_clinic")
    text = "".join(api.get(path).text for path in ("/api/options", "/api/report", "/api/health"))
    text += str(ask(api, MAIN_QUESTION))
    assert not [value for value in identifying_values("small_clinic") if value in text]
    assert "P-" not in text


def test_without_a_database_the_api_explains_itself(tmp_path):
    api = TestClient(create_app(tmp_path))
    assert api.get("/api/health").json() == {"ready": False}
    response = api.post("/api/count", json={"gender": "F"})
    assert response.status_code == 503 and "build" in response.json()["detail"]
