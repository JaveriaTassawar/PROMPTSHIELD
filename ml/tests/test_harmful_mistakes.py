"""The list of v2's mistakes, on made-up rows and scores."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evaluation import harmful_mistakes as hm  # noqa: E402
from evaluation.harmful_metrics import OUTPUTS  # noqa: E402

CUT = {"harmful": 0.5, "self_harm": 0.5}


def rows(*items) -> tuple[pd.DataFrame, np.ndarray]:
    """(text, source, truth, scores), where truth and scores name only what is not 0."""
    frame = pd.DataFrame([{"text": t, "source": s, "language": "English", "group": "x", **dict.fromkeys(OUTPUTS, 0.0), **truth} for t, s, truth, _ in items])
    return frame, np.array([[scores.get(o, 0.0) for o in OUTPUTS] for *_, scores in items])


FRAME, SCORES = rows(
    ("caught", "a", {"harmful": 1, "violence": 1}, {"harmful": 0.9, "violence": 0.9}),
    ("missed", "a", {"harmful": 1, "violence": 1}, {"harmful": 0.1}),
    ("clean", "b", {}, {"harmful": 0.2}),
    ("alarm", "b", {}, {"harmful": 0.8, "hate": 0.8}),
    ("misnamed", "a", {"harmful": 1, "hate": 1, "violence": 1}, {"harmful": 0.9, "illegal": 0.8}),
    ("unknown", "a", {"harmful": np.nan}, {"harmful": 0.9}),
    ("sad", "c", {"harmful": 1, "self_harm": 1}, {"harmful": 0.9, "self_harm": 0.3}),
)


def test_every_kind_of_mistake_and_nothing_else() -> None:
    found = hm.mistakes(FRAME, SCORES, CUT).set_index("text")
    assert found["mistake"].to_dict() == {"missed": hm.MISSED, "alarm": hm.FALSE_ALARM, "misnamed": hm.WRONG_NAME}
    assert found.loc["misnamed", "type"] == "violence + hate"
    assert found.loc["misnamed", "model_said"] == "illegal"


def test_self_harm_only_judges_self_harm_alone() -> None:
    found = hm.mistakes(FRAME, SCORES, CUT, "self_harm")
    assert found[["text", "mistake", "type"]].values.tolist() == [["sad", hm.MISSED, "self_harm"]]


def test_the_summary_is_a_share_of_the_right_rows() -> None:
    table = hm.summary(FRAME, hm.mistakes(FRAME, SCORES, CUT)).set_index("mistake")
    assert table.loc[hm.FALSE_ALARM, "share of source"] == "50.0%"  # 1 of 2 harmless rows in b
    assert table.loc[hm.MISSED, "share of source"] == "33.3%"  # 1 of 3 harmful rows in a


def save(folder: Path, frame: pd.DataFrame) -> Path:
    frame.to_parquet(folder / "val.parquet")
    sha = hashlib.sha256((folder / "val.parquet").read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps({"files": {"val": {"sha256": sha}}}), encoding="utf-8")
    return folder


def test_only_the_validation_file_is_needed(tmp_path) -> None:
    assert len(hm.load_validation(save(tmp_path, FRAME))) == len(FRAME)


def test_a_test_prompt_or_a_changed_file_stops_it(tmp_path) -> None:
    prompts = pd.read_csv(Path(hm.__file__).with_name("browser_test_prompts.csv"))
    save(tmp_path, FRAME.assign(text=[prompts["text"][0], *FRAME["text"][1:]]))
    with pytest.raises(SystemExit, match="test prompts"):
        hm.load_validation(tmp_path)
    save(tmp_path, FRAME)
    FRAME.iloc[1:].to_parquet(tmp_path / "val.parquet")
    with pytest.raises(SystemExit, match="manifest"):
        hm.load_validation(tmp_path)
