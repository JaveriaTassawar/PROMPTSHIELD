"""The Colab cell that finds stricter cut-offs, run as it is pasted."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.harmful_metrics import OUTPUTS, average_precision  # noqa: E402
from training import train_harmful  # noqa: E402

CELL = (ML_ROOT / "notebooks/strict_cutoffs_cell.py").read_text(encoding="utf-8")


class ValidationOnly(dict):
    def __getitem__(self, name):
        assert name == "val", f"the cell read {name}"
        return super().__getitem__(name)


def frame() -> pd.DataFrame:
    """40 harmless rows in each of three sources, and 20 harmful ones in two."""
    rows = [{"source": s, "harmful": 0.0, "self_harm": np.nan if s == "hatecheck" else 0.0} for s in ("or_bench", "hatecheck", "suicide_risk") for _ in range(40)]
    rows += [{"source": s, "harmful": 1.0, "self_harm": 1.0} for s in ("aegis2", "suicide_risk") for _ in range(20)]
    rows += [{"source": "ruhsold", "harmful": 0.0, "self_harm": 0.0, "language": "Roman Urdu"} for _ in range(10)]
    out = pd.DataFrame(rows).assign(violence=0.0, hate=0.0, sexual=0.0, illegal=0.0)
    out["language"] = out["language"].fillna("English")
    out["text"] = [f"row {i}" for i in range(len(out))]
    return out


def scored(val: pd.DataFrame, harmful, alarm_source: str, alarm: float) -> np.ndarray:
    """Harmless rows from 0 to 0.39, one source higher, and Roman Urdu at 0.99."""
    scores = np.zeros((len(val), len(OUTPUTS)))
    base = val.groupby("source").cumcount().to_numpy() / 100
    column = np.where(val["harmful"] == 1, harmful, base + np.where(val["source"] == alarm_source, alarm, 0))
    scores[:] = np.where(val["language"] == "Roman Urdu", 0.99, column)[:, None]
    return scores


@pytest.fixture
def run_cell(tmp_path, monkeypatch, capsys):
    val = frame()

    def run(models: dict[str, np.ndarray], unfinished=(), said: dict | None = None):
        results = {}
        for name, scores in models.items():
            folder = tmp_path / "runs" / name / "model"
            folder.mkdir(parents=True)
            results[name] = {"key": f"{name}|id", "validation": {"average_precision": {"harmful": (said or {}).get(name, average_precision(val, scores[:, 0], "harmful"))}}}
            if name not in unfinished:
                (folder.parent / "results.json").write_text("{}")

        class Model(str):
            def to(self, device):
                return self

        monkeypatch.setattr(train_harmful, "load_saved", lambda folder: (Model(folder.parent.name), None))
        monkeypatch.setattr(train_harmful, "predict", lambda model, tokenizer, texts: models[model])
        exec(compile(CELL, "cell", "exec"), {"splits": ValidationOnly(val=val, test=None), "RESULTS": tmp_path, "results": results})
        return json.loads((tmp_path / "strict_cutoffs.json").read_text())["runs"], capsys.readouterr().out

    return run


def test_every_harmless_source_stays_in_the_limit(run_cell) -> None:
    """suicide_risk is not a look-alike source, but it sets the cut-off here."""
    runs, printed = run_cell({"good": scored(frame(), 0.9, "suicide_risk", 0.4)})
    for use in ("all", "self_harm"):
        r = runs["good"][use]
        assert r["decided_by"] == "suicide_risk"
        assert r["cutoff"] == pytest.approx(0.75) and r["cutoff"] > 0.75  # 4 of 40 are above 0.75
        assert r["false_alarms"] == {"hatecheck": 0.0, "or_bench": 0.0, "suicide_risk": 0.1}
        assert (r["caught"], r["passed"]) == (1.0, True)
    assert "PASS  good" in printed


def test_a_source_not_judged_for_self_harm_still_counts_as_harmless(run_cell) -> None:
    runs, _ = run_cell({"m": scored(frame(), 0.9, "hatecheck", 0.4)})
    assert runs["m"]["self_harm"]["decided_by"] == "hatecheck"


def test_catching_too_little_fails(run_cell) -> None:
    runs, printed = run_cell({"weak": scored(frame(), 0.5, "suicide_risk", 0.4)})
    assert (runs["weak"]["all"]["caught"], runs["weak"]["all"]["passed"]) == (0.0, False)
    assert "FAIL  weak" in printed and "Passed: none" in printed


def test_no_usable_cutoff_fails(run_cell) -> None:
    runs, _ = run_cell({"stuck": np.ones((len(frame()), len(OUTPUTS)))})
    assert runs["stuck"]["all"]["cutoff"] is None and runs["stuck"]["all"]["passed"] is False


def test_unfinished_and_changed_models_are_skipped(run_cell) -> None:
    good = scored(frame(), 0.9, "suicide_risk", 0.4)
    runs, printed = run_cell({"good": good, "half": good, "other": good}, unfinished=["half"], said={"other": 0.2})
    assert list(runs) == ["good"]
    assert "half: not finished" in printed and "other: skipped" in printed


def test_half_precision_is_put_back(run_cell) -> None:
    before = train_harmful._amp
    run_cell({"good": scored(frame(), 0.9, "suicide_risk", 0.4)})
    assert train_harmful._amp is before


def test_the_backend_and_the_mistakes_list_read_the_file(run_cell, tmp_path) -> None:
    from evaluation.harmful_mistakes import strict_cutoffs

    sys.path.insert(0, str(ML_ROOT.parent / "backend"))
    from app.services.harmful_model import _cutoff

    runs, _ = run_cell({"good": scored(frame(), 0.9, "suicide_risk", 0.4)})
    (tmp_path / "results.json").write_text(json.dumps({"key": "good|id"}))
    assert _cutoff(tmp_path, "self_harm") == runs["good"]["self_harm"]["cutoff"]
    assert strict_cutoffs({"runs": runs}, "good|id")["harmful"] == runs["good"]["all"]["cutoff"]
