"""Question to filters. Gemini is replaced by a fake reply, so no key or internet is needed."""

import json

import pytest

from clinical_platform import ask

from .test_api import MAIN_QUESTION, client  # noqa: F401  (client is a fixture)

QUESTION = {"question": "Adults with diabetes on metformin whose HbA1c went above 5.7 afterwards, who smoke"}


@pytest.fixture
def gemini(monkeypatch):
    """gemini(reply) sets what Gemini will say. gemini.prompts holds what was sent to it."""
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    prompts = []

    def set_reply(reply):
        def fake(prompt):
            prompts.append(prompt)
            if isinstance(reply, Exception):
                raise reply
            return reply if isinstance(reply, str) else json.dumps(reply)

        monkeypatch.setattr(ask, "call_gemini", fake)

    set_reply.prompts = prompts
    return set_reply


def test_a_question_becomes_filters_and_is_not_counted(client, gemini, tmp_path):  # noqa: F811
    gemini({"filters": MAIN_QUESTION, "not_understood": ["who smoke"]})
    reply = client("small_clinic").post("/api/ask", json=QUESTION).json()
    assert reply == {"status": "ok", "filters": MAIN_QUESTION, "not_understood": ["who smoke"]}
    assert not (tmp_path / "small_clinic" / "ledger.jsonl").exists()


@pytest.mark.parametrize("reply", [
    "not json",
    {"filters": {"sql": "DROP TABLE patients"}},
    {"filters": {"drug": "a drug that is not in the list"}},
    {"filters": {"min_age_at_drug_start": 18}},
    {"filters": {}},
    TimeoutError("took too long"),
])
def test_an_unusable_reply_leaves_the_filters_to_the_person(client, gemini, reply):  # noqa: F811
    gemini(reply)
    answer = client("small_clinic").post("/api/ask", json=QUESTION).json()
    assert answer["status"] == "failed" and "couldn't turn that into filters" in answer["message"]


def test_gemini_never_receives_counts_or_ids(client, gemini):  # noqa: F811
    gemini({"filters": MAIN_QUESTION})
    api = client("small_clinic")
    api.post("/api/count", json=MAIN_QUESTION)
    api.post("/api/ask", json=QUESTION)
    prompt = gemini.prompts[0]
    assert "metformin" in prompt and QUESTION["question"] in prompt
    assert "P-" not in prompt and "orig-" not in prompt and "26" not in prompt


def test_without_a_key_everything_else_works(client, monkeypatch):  # noqa: F811
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    api = client("small_clinic")
    assert api.get("/api/options").json()["ask_available"] is False
    assert api.post("/api/ask", json=QUESTION).json()["status"] == "unavailable"
    assert api.post("/api/count", json=MAIN_QUESTION).json()["count"] == 12


def test_the_schema_sent_to_gemini_has_no_references():
    text = json.dumps(ask.reply_schema())
    assert "$ref" not in text and "$defs" not in text
    assert "after_first_drug" in text and "max_age_at_drug_start" in text
