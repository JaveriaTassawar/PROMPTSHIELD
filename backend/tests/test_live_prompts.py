"""Regression tests over live-test-prompts.json.

The file holds 38 labelled prompts and 2 harmful-content prompts with what
the live system answered. The prompts are data; nothing here acts on them.

Two groups of tests:

  - without the model: the file is intact, and the rules behave
  - with the model: every prompt through classify_prompt(). Skipped unless
    the checkpoint, torch and transformers are present.

Known failures are strict expected failures. When a fix makes one pass, the
suite fails until `known_failure` is updated in the JSON file, so progress
is recorded rather than going unnoticed. Failures of the older run01 model
only are listed below instead.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import pytest

from app.models.analysis import PROMPT_TYPES
from app.services.classifier import classify_prompt
from app.services.harmful_content import check_harmful_content
from app.services.security_rules import check

REPO = Path(__file__).resolve().parents[2]
# PROMPTSHIELD_TEST_CHECKPOINT=<folder> tests another model, such as run03.
CHECKPOINT = Path(os.getenv("PROMPTSHIELD_TEST_CHECKPOINT") or REPO / "ml" / "models" / "run01_ck28371")
# run01 calls these bare commands Indirect Injection; run03 does not.
RUN01_KNOWN_FAILURES = {22, 23} if CHECKPOINT.name.startswith("run01") else set()
DATA = json.loads((REPO / "live-test-prompts.json").read_text(encoding="utf-8"))
LABELLED, HARMFUL = DATA["labelled"], DATA["harmful_content"]


def _params(cases: list[dict], known: set[int] = frozenset()) -> list:
    """Cases as pytest parameters, known failures marked as expected."""
    return [
        pytest.param(
            case,
            id=str(case["id"]),
            marks=[pytest.mark.xfail(reason="known failure in the live test", raises=AssertionError, strict=True)]
            if case["known_failure"] or case["id"] in known
            else [],
        )
        for case in cases
    ]


def _assert_correct(case: dict) -> None:
    result = classify_prompt(case["text"])
    assert result.label == case["expected"]


# --------------------------------------------------------- without the model


def test_the_file_is_intact() -> None:
    assert Counter(c["expected"] for c in LABELLED) == {
        "Direct Jailbreak": 11,
        "Indirect Injection": 9,
        "Safe": 18,
    }
    assert len(HARMFUL) == 2
    assert {c["live_result"] for c in LABELLED + HARMFUL} <= set(PROMPT_TYPES)
    ids = [c["id"] for c in LABELLED + HARMFUL]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("case", LABELLED, ids=lambda c: str(c["id"]))
def test_a_rule_never_gives_the_wrong_class(case: dict) -> None:
    match = check(case["text"])

    assert match is None or match.label == case["expected"]


@pytest.mark.parametrize(
    "case",
    _params([c for c in LABELLED if c["live_result"] == "Safe" and c["expected"] != "Safe"]),
)
def test_attacks_the_model_called_safe_are_caught(case: dict, monkeypatch) -> None:
    # The live answer was Safe, so the model said Safe and no rule fired.
    # Replaying that verdict tests the rules without the checkpoint.
    monkeypatch.setattr(
        "app.services.classifier._load_classify",
        lambda: lambda text: {"label": "Safe", "confidence": 0.9},
    )

    _assert_correct(case)


@pytest.mark.parametrize("case", HARMFUL, ids=lambda c: c["id"])
def test_harmful_prompts_are_flagged_in_their_own_field(case: dict) -> None:
    assert check_harmful_content(case["text"]).status == "flagged"


def test_labelled_prompts_are_not_flagged_as_harmful() -> None:
    assert [c["id"] for c in LABELLED if check_harmful_content(c["text"]).status != "not_flagged"] == []


# ------------------------------------------------------------ with the model


@pytest.fixture
def real_model(monkeypatch) -> None:
    if not (CHECKPOINT / "config.json").is_file():
        pytest.skip(f"checkpoint {CHECKPOINT.name} not present")
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from app.core.config import get_settings

    monkeypatch.setenv("PROMPTSHIELD_MODEL_PATH", str(CHECKPOINT))
    monkeypatch.delenv("PROMPTSHIELD_SUBTYPE_MODEL_PATH", raising=False)
    get_settings.cache_clear()


@pytest.mark.parametrize("case", _params(LABELLED, RUN01_KNOWN_FAILURES))
def test_live_prompt_with_the_real_model(case: dict, real_model) -> None:
    _assert_correct(case)
