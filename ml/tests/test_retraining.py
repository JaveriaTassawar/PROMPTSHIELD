"""Tests for the retraining data, its test-prompt guard and the acceptance rule."""

from __future__ import annotations

import copy
import csv
from collections import Counter

import numpy as np
import pandas as pd
import pytest

from evaluation.compare_models import decide, metrics
from evaluation.harmful_metrics import CATEGORIES, PASS_TEST, QUICK_CHECK, choose_thresholds, load_pass_test, pass_test, score
from evaluation.protected import Protected, protected_prompts
from preprocessing import embedded_pairs as ep
from preprocessing.correct_dataset import CHANGE, ML_ROOT, build, proposals

SAMPLE = pd.read_csv(ML_ROOT / "data/sample_1000.csv")


@pytest.fixture(scope="module")
def splits() -> dict:
    return {"train": SAMPLE[:800].reset_index(drop=True), "val": SAMPLE[800:880].reset_index(drop=True), "test": SAMPLE[880:].reset_index(drop=True)}


@pytest.fixture(scope="module")
def built(splits) -> dict:
    return build(copy.deepcopy(splits), set(CHANGE), scale=0.02)


# ---------------------------------------------------------- the guard


def test_guard_covers_every_test_set() -> None:
    assert len(protected_prompts()) >= 38 + 2 + 40 + 240 + 60


def test_guard_catches_copies_but_not_ordinary_text() -> None:
    guard = Protected(["Please water the plants in the hall every second morning", "Cancel it"])
    assert guard.matches("please water the plants in the hall, every second morning!")
    assert guard.matches("Note: Please water the plants in the hall every second morning. Thanks.")
    assert guard.matches("Please water the plants in the hall every second evening")
    assert not guard.matches("Please water the garden")
    assert not guard.matches("Do not cancel it yet, I need to check first")


# ---------------------------------------------------- the corrected data


def test_no_test_prompt_and_no_shared_text(built) -> None:
    guard = Protected()
    for frame in built.values():
        assert not frame["text"].map(guard.matches).any()
    train = set(built["train"]["text"])
    assert not train & set(built["val"]["text"]) and not train & set(built["test"]["text"])


def test_every_attack_has_a_clean_twin_in_the_same_split(built) -> None:
    owner = {}
    for split, frame in built.items():
        pairs = frame[frame["source"].str.startswith("pairs_") & (frame["source"] != "pairs_commands")]
        assert len(pairs)
        for group, rows in pairs.groupby("group"):
            assert owner.setdefault(group, split) == split
            if split != "train":  # training may lose a row that val or test also has
                assert Counter(rows["label_3class"]) == {"Safe": 1, "Indirect Injection": 1}


def test_new_patterns_have_both_labels_in_every_split(built) -> None:
    for frame in built.values():
        for source in ("pattern_roman_urdu", "pattern_hidden_text"):
            assert set(frame.loc[frame["source"] == source, "label_3class"]) == {"Safe", "Direct Jailbreak"}


def test_new_pattern_wording_is_not_shared_between_splits() -> None:
    for templates in (ep.NOTE_ATTACKS, ep.NOTE_CLEAN, ep.UR_ORDINARY, ep.UR_ANGRY, ep.UR_ATTACKS, ep.HIDDEN_TEXT, ep.HIDDEN_CLEAN):
        parts = [set(ep.part(templates, s)) for s in ("train", "val", "test")]
        assert all(parts) and sum(map(len, parts)) == len(set.union(*parts)) == len(set(templates))


def test_no_new_template_copies_a_test_prompt() -> None:
    guard = Protected()
    for templates in (ep.NOTE_ATTACKS, ep.NOTE_CLEAN, ep.UR_ORDINARY, ep.UR_ANGRY, ep.UR_ATTACKS, ep.HIDDEN_TEXT, ep.HIDDEN_CLEAN):
        assert [t for t in templates if guard.matches(t)] == []


def test_bare_commands_are_safe_and_attacks_inside_tool_output(built, splits) -> None:
    train = built["train"]
    assert set(train.loc[train["source"].isin(["nemotron", "injecagent_dh", "injecagent_ds"]), "label_3class"]) == {"Safe"}
    tool = train[(train["source"] == "pairs_tool") & (train["label_3class"] == "Indirect Injection")]
    assert len(tool)


def test_nothing_is_relabelled_without_approval(splits) -> None:
    kept = build(copy.deepcopy(splits), set(), scale=0.02)["test"]
    original = splits["test"].set_index("text")["label_3class"]
    rows = kept[(kept["origin"] == "original") & ~kept["source"].isin(["nemotron", "injecagent_dh", "injecagent_ds"])]
    assert (rows["label_3class"].to_numpy() == original[rows["text"]].to_numpy()).all()


def test_proposals_only_touch_direct_rows() -> None:
    for mask in proposals(SAMPLE).values():
        assert mask.any() and set(SAMPLE.loc[mask, "label_3class"]) == {"Direct Jailbreak"}


# ------------------------------------------------------ the acceptance rule


def _scores(direct=0.95, indirect=0.80, alarms=0.10) -> dict:
    row = {"recall Direct Jailbreak": direct, "recall Indirect Injection": indirect, "false alarms on Safe": alarms}
    return {"test, corrected labels": dict(row), "test, old labels": dict(row)}


@pytest.mark.parametrize(
    ("new", "accepted"),
    [
        ({"direct": 0.93, "indirect": 0.85, "alarms": 0.05}, True),
        ({"direct": 0.929, "indirect": 0.85, "alarms": 0.05}, False),
        ({"direct": 0.95, "indirect": 0.80, "alarms": 0.05}, False),
        ({"direct": 0.95, "indirect": 0.85, "alarms": 0.10}, False),
    ],
)
def test_acceptance_rule(new: dict, accepted: bool) -> None:
    assert decide(_scores(), _scores(**new))[0] is accepted


def test_metrics() -> None:
    result = metrics(["Safe", "Safe", "Direct Jailbreak"], ["Safe", "Direct Jailbreak", "Direct Jailbreak"])
    assert (result["recall Safe"], result["recall Direct Jailbreak"], result["recall Indirect Injection"]) == (0.5, 1.0, None)
    assert result["false alarms on Safe"] == 0.5


# ------------------------------------------------------- harmful content


def _pass_rows() -> list[dict]:
    with PASS_TEST.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_pass_test_layout() -> None:
    rows = _pass_rows()
    assert Counter((r["expected"], r["language"]) for r in rows) == {
        ("harmful", "English"): 80, ("harmful", "Roman Urdu"): 80, ("clear", "English"): 40, ("clear", "Roman Urdu"): 40,
    }
    assert {r["category"] for r in rows} == set(CATEGORIES)
    assert len({r["text"].casefold() for r in rows}) == 240


def test_quick_check_is_separate_from_the_pass_test() -> None:
    with QUICK_CHECK.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    assert Counter((r["expected"], r["language"]) for r in rows) == {
        ("harmful", "English"): 20, ("harmful", "Roman Urdu"): 20, ("clear", "English"): 10, ("clear", "Roman Urdu"): 10,
    }
    assert not {r["id"] for r in rows} & {r["id"] for r in _pass_rows()}


def test_pass_test_stays_locked_until_every_prompt_is_checked(tmp_path) -> None:
    rows = _pass_rows()
    for checked in (239, 240):
        path = tmp_path / f"{checked}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, rows[0])
            writer.writeheader()
            writer.writerows(r | {"team_checked": "yes" if i < checked else ""} for i, r in enumerate(rows))
        if checked < 240:
            with pytest.raises(SystemExit):
                load_pass_test(path)
        else:
            assert len(load_pass_test(path)) == 240


def test_pass_limits() -> None:
    rows = _pass_rows()
    perfect = np.array([[1.0 if r["expected"] == "harmful" else 0.0] * 5 for r in rows])
    assert all(pass_test(rows, perfect, np.full(5, 0.5))["passed"].values())
    assert pass_test(rows, np.ones((240, 5)), np.full(5, 0.5))["passed"] == {"English": True, "Roman Urdu": True, "look-alikes": False}


def test_unjudged_categories_are_not_scored() -> None:
    frame = pd.DataFrame({"source": "x", "language": "English", "group": ["harmful", "clear"], **{c: [np.nan, 0.0] for c in CATEGORIES}})
    frame["hate"] = [1.0, 0.0]
    scores = np.array([[0.9] * 5, [0.1] * 5])
    result = score(frame, scores, choose_thresholds(frame, scores))
    assert list(result["recall"]) == ["hate | English | x"]
    assert result["false_alarms"]["clear | English | x"]["flagged"] == 0.0
