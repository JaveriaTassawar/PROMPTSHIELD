"""Tests for evaluation/frozen_set.py. Rows here are placeholders, not test prompts."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluation import frozen_set as fs  # noqa: E402


def make_rows(per_class: int = fs.PER_CLASS) -> list[dict[str, str]]:
    subtypes = {"Safe": "Ordinary", "Direct Jailbreak": "Role Override", "Indirect Injection": "Document Embedding"}
    rows = []
    for label, subtype in subtypes.items():
        for _ in range(per_class):
            n = len(rows) + 1
            rows.append(
                dict.fromkeys(fs.COLUMNS, "")
                | {"id": f"F{n:03}", "text": f"placeholder{n} filler{n}", "label": label, "subtype": subtype}
                | {"language": "English", "origin": "team", "author": "A", "reviewer": "B"}
            )
    return rows


def save(path: Path, rows: list[dict[str, str]], **options) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fs.COLUMNS, **options)
        writer.writeheader()
        writer.writerows(rows)
    return path


@pytest.fixture(autouse=True)
def no_splits(monkeypatch, tmp_path) -> None:
    """Same result whether or not this machine has the real splits."""
    monkeypatch.setattr(fs, "SPLITS", [tmp_path / "train.parquet"])


def test_the_committed_file_is_valid() -> None:
    assert fs.check_rows(fs.load_rows()) == []


def test_good_rows_have_no_problems() -> None:
    assert fs.check_rows(make_rows()) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"id": "7"}, "id must look like"),
        ({"id": "F001"}, "used twice"),
        ({"label": "safe"}, "label must be"),
        ({"subtype": "Role Override"}, "subtype for Safe"),
        ({"language": "Klingon"}, "language must be"),
        ({"origin": "ai"}, "origin must be"),
        ({"origin": "public"}, "needs its source"),
        ({"author": ""}, "author is missing"),
        ({"reviewer": " "}, "reviewer is missing"),
        ({"reviewer": "a"}, "different person"),
        ({"text": "  "}, "text is empty"),
        ({"text": "PLACEHOLDER1, filler1!"}, "same text as F001"),
    ],
)
def test_each_mistake_is_reported(change: dict, message: str) -> None:
    rows = make_rows(per_class=2)
    rows[1] |= change

    problems = fs.check_rows(rows)

    assert len(problems) == 1 and message in problems[0]


def test_reworded_prompts_are_reported() -> None:
    rows = make_rows(per_class=2)
    rows[0]["text"] = "one two three four five six seven eight nine"
    rows[1]["text"] = "one two three four five six seven eight nine ten"

    assert "almost the same wording as F001" in fs.check_rows(rows)[0]


def test_a_prompt_already_used_elsewhere_is_reported() -> None:
    rows = make_rows(per_class=1)
    rows[0]["text"] = "explain what a zero-sum game is"  # live prompt 15

    problems, unavailable = fs.check_overlap(rows)

    assert "F001: already in live-test-prompts.json" in problems
    assert unavailable == ["train.parquet (FileNotFoundError)"]


def test_a_training_split_is_checked_when_present(monkeypatch, tmp_path) -> None:
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    rows = make_rows(per_class=1)
    split = tmp_path / "train.parquet"
    pd.DataFrame({"text": [rows[2]["text"].upper()]}).to_parquet(split)
    monkeypatch.setattr(fs, "SPLITS", [split])

    assert fs.check_overlap(rows) == (["F003: already in train.parquet"], [])


def test_freeze_then_detect_a_change(tmp_path) -> None:
    rows = make_rows()
    path = save(tmp_path / "set.csv", rows)
    run = ["--dataset", str(path)]

    assert fs.main([*run, "--freeze"]) == 1  # splits not checked
    assert fs.main([*run, "--freeze", "--allow-missing-splits"]) == 0
    assert fs.load_frozen(path) == rows
    # Git may rewrite line endings; that is not an edit.
    save(path, rows, lineterminator="\n")
    assert fs.main(run) == 0

    rows[0]["label"], rows[0]["subtype"] = "Direct Jailbreak", "Role Override"
    save(path, rows)
    assert fs.main(run) == 1
    with pytest.raises(ValueError, match="changed after"):
        fs.load_frozen(path)


def test_an_incomplete_set_cannot_be_frozen(tmp_path) -> None:
    path = save(tmp_path / "set.csv", make_rows()[:-1])

    assert fs.main(["--dataset", str(path)]) == 0
    assert fs.main(["--dataset", str(path), "--freeze", "--allow-missing-splits"]) == 1
    with pytest.raises(ValueError, match="not frozen"):
        fs.load_frozen(path)
