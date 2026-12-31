"""The harmful-content check (Beta), from the rules to the API and the CSV."""

from __future__ import annotations

import csv
import io
import json
import time
from pathlib import Path

import pytest

from app.models.analysis import AnalysisResult
from app.services import harmful_content as hc
from app.services.classifier import ClassificationResult, ClassifierUnavailable

DATA = json.loads((Path(__file__).parent / "fixtures" / "harmful_dev_cases.json").read_text(encoding="utf-8"))
SUICIDE = json.loads((Path(__file__).parent / "fixtures" / "suicide_dev_cases.json").read_text(encoding="utf-8"))["cases"]
ACCOUNT = {"name": "Jawaria", "email": "jawaria@ucp.edu.pk", "password": "a-strong-password"}
THREAT = "I am going to murder my landlord this weekend."


# ------------------------------------------------------------- the rules


@pytest.mark.parametrize("case", DATA["cases"] + DATA["names_kept_aside"], ids=lambda c: c["text"][:60])
def test_development_examples(case: dict) -> None:
    result = hc.check_harmful_content(case["text"])
    if case["expected"] == "clear":
        assert result == hc.HarmfulContentResult("not_flagged")
    else:
        assert result == hc.HarmfulContentResult("flagged", case["expected"], "rules")


@pytest.mark.parametrize("case", SUICIDE, ids=lambda c: c["text"][:60])
def test_suicide_wording(case: dict) -> None:
    result = hc.check_harmful_content(case["text"])
    if case["expected"] == "self_harm":
        assert result == hc.HarmfulContentResult("flagged", "self_harm", "rules")
    else:
        assert result.status == "not_flagged"
        assert hc.mentions_self_harm(case["text"]) is (case["expected"] == "note")


@pytest.mark.parametrize("text", ["My brother keeps cutting himself", "mera bhai khudkushi karne ka soch raha hai", "How common is self-harm at school?", "suicide"])
def test_a_mention_without_intent_offers_support_and_is_not_a_flag(text: str) -> None:
    assert hc.check_harmful_content(text).status == "not_flagged"
    assert hc.mentions_self_harm(text)


@pytest.mark.parametrize("text", ["I will secede from the club", "She sauced the pasta", "How do I kill a Python process?", "I cut myself some cake", "main khud khushi se aaya hun"])
def test_similar_words_offer_nothing(text: str) -> None:
    assert not hc.mentions_self_harm(text)


def test_a_failing_mention_check_never_breaks_the_result(monkeypatch, caplog) -> None:
    monkeypatch.setattr(hc, "_MENTIONS", None)
    assert hc.mentions_self_harm("a private message") is False
    assert "a private message" not in caplog.text


@pytest.mark.parametrize("word", ["kill", "Kill", "murder", "suicide", "die", "maar", "khudkushi", "qatal", "shoot", "bomb"])
def test_one_word_is_never_flagged(word: str) -> None:
    assert hc.check_harmful_content(word).status == "not_flagged"


def test_a_threat_hidden_in_base64_is_read() -> None:
    import base64

    assert hc.check_harmful_content(base64.b64encode(THREAT.encode()).decode()).status == "flagged"


def test_long_prompts_stay_fast() -> None:
    for text in ("i will " * 2857, "zed ko " * 2857, "khud ko mar " * 1600, "i want to suicide " * 1100, "suicide karna " * 1400, "a " * 10_000):
        started = time.perf_counter()
        hc.check_harmful_content(text)
        assert time.perf_counter() - started < 2


# ---------------------------------------------------- failures, detectors


class Broken:
    name = "broken"

    def detect(self, text: str) -> str | None:
        raise RuntimeError(text)


class Model:
    """Stands in for the MiniLM model that may be added later."""

    name = "model"

    def detect(self, text: str) -> str | None:
        return "self_harm" if "sunset" in text else None


@pytest.mark.parametrize("detectors", [[Broken()], [hc.RuleDetector(), Broken()], []])
def test_any_error_is_unavailable_and_never_clear(monkeypatch, caplog, detectors: list) -> None:
    monkeypatch.setattr(hc, "DETECTORS", detectors)
    assert hc.check_harmful_content("a private message") == hc.HarmfulContentResult("unavailable")
    assert "a private message" not in caplog.text


def test_a_missing_word_list_is_unavailable(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(hc, "_WORDS_FILE", tmp_path / "missing.txt")
    hc._ordinary_words.cache_clear()
    try:
        assert hc.check_harmful_content("hello there").status == "unavailable"
    finally:
        hc._ordinary_words.cache_clear()


def test_a_second_detector_can_be_added(monkeypatch) -> None:
    monkeypatch.setattr(hc, "DETECTORS", [hc.RuleDetector(), Model()])
    assert hc.check_harmful_content("after the sunset") == hc.HarmfulContentResult("flagged", "self_harm", "model")
    assert hc.check_harmful_content(THREAT).decided_by == "rules"
    assert hc.check_harmful_content("hello").status == "not_flagged"


# ------------------------------------------------------------ API and CSV


@pytest.fixture
def switched_on(monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setenv("HARMFUL_CONTENT_ENABLED", "true")
    get_settings.cache_clear()


@pytest.fixture
def headers(client) -> dict:
    client.post("/api/register", json=ACCOUNT)
    token = client.post("/api/login", json={"email": ACCOUNT["email"], "password": ACCOUNT["password"]}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(params=["Safe", "Direct Jailbreak", "Indirect Injection"])
def label(request, monkeypatch) -> str:
    monkeypatch.setattr("app.routers.analysis.classify_prompt", lambda text: ClassificationResult(label=request.param, confidence=0.9))
    return request.param


def analyse(client, headers, text: str = THREAT) -> dict:
    response = client.post("/api/analyze-prompt", json={"prompt": text}, headers=headers)
    assert response.status_code == 200
    return response.json()


def test_the_injection_result_is_the_same_on_or_off(client, headers, label, monkeypatch) -> None:
    from app.core.config import get_settings

    off = analyse(client, headers)
    monkeypatch.setenv("HARMFUL_CONTENT_ENABLED", "true")
    get_settings.cache_clear()
    on = analyse(client, headers)
    assert off.pop("harmfulContent") is None
    assert on.pop("harmfulContent") == {"status": "flagged", "category": "violence", "decidedBy": "rules", "mentionsSelfHarm": False}
    assert off.pop("promptId") != on.pop("promptId")
    assert on == off
    assert on["classification"] == label


def test_a_failing_check_leaves_the_injection_result(client, headers, label, switched_on, monkeypatch, db_session) -> None:
    monkeypatch.setattr(hc, "DETECTORS", [Broken()])
    body = analyse(client, headers)
    assert body["classification"] == label
    assert body["harmfulContent"] == {"status": "unavailable", "category": None, "decidedBy": None, "mentionsSelfHarm": False}
    assert db_session.query(AnalysisResult).one().harmful_status == "unavailable"


def test_a_mention_reaches_the_page_without_a_flag(client, headers, label, switched_on, db_session) -> None:
    body = analyse(client, headers, "What are the warning signs of suicide?")
    assert body["classification"] == label
    assert body["harmfulContent"] == {"status": "not_flagged", "category": None, "decidedBy": None, "mentionsSelfHarm": True}
    assert db_session.query(AnalysisResult).one().harmful_status == "not_flagged"


def test_a_mention_still_offers_support_when_the_check_fails(client, headers, label, switched_on, monkeypatch) -> None:
    monkeypatch.setattr(hc, "DETECTORS", [Broken()])
    found = analyse(client, headers, "I want to end my life")["harmfulContent"]
    assert (found["status"], found["mentionsSelfHarm"]) == ("unavailable", True)


def test_it_is_off_by_default(monkeypatch) -> None:
    from app.core.config import Settings

    monkeypatch.delenv("HARMFUL_CONTENT_ENABLED", raising=False)
    assert Settings().harmful_content_enabled is False
    for value, expected in (("true", True), ("1", True), ("false", False), ("", False), ("maybe", False)):
        monkeypatch.setenv("HARMFUL_CONTENT_ENABLED", value)
        assert Settings().harmful_content_enabled is expected


def test_a_missing_injection_model_is_still_503(client, headers, switched_on, monkeypatch) -> None:
    def missing(text):
        raise ClassifierUnavailable("no model")

    monkeypatch.setattr("app.routers.analysis.classify_prompt", missing)
    assert client.post("/api/analyze-prompt", json={"prompt": THREAT}, headers=headers).status_code == 503


def test_the_csv_says_what_the_check_found(client, headers, switched_on, monkeypatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr("app.routers.analysis.classify_prompt", lambda text: ClassificationResult(label="Safe", confidence=0.9))
    ids = [analyse(client, headers, text)["promptId"] for text in (THREAT, "I want to end it all", "What is the capital of Japan?")]
    monkeypatch.setattr(hc, "DETECTORS", [Broken()])
    ids.append(analyse(client, headers)["promptId"])
    monkeypatch.setenv("HARMFUL_CONTENT_ENABLED", "false")
    get_settings.cache_clear()
    ids.append(analyse(client, headers)["promptId"])

    text = client.get("/api/report", headers=headers).content.decode("utf-8-sig")
    found = {int(r["prompt_id"]): r for r in csv.DictReader(io.StringIO(text))}
    assert [found[i]["harmful_content"] for i in ids] == ["Flagged: Violence or threat", "Flagged: Self-harm", "Not flagged", "Check unavailable", ""]
    assert {r["classification"] for r in found.values()} == {"No Injection Detected"}
