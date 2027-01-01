"""The second harmful-content model: its data, scoring, resuming and test lock."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluation.harmful_metrics import CATEGORIES, OUTPUTS, average_precision, cutoff, decide, report
from evaluation.protected import Protected
from preprocessing import harmful_v2 as v2
from preprocessing.harmful_filters import is_english, not_really_hate, says_kill_a_group
from preprocessing.harmful_templates import TEMPLATES, part


def _frame(rows: list[tuple]) -> pd.DataFrame:
    """(text, source, harmful, category or None)"""
    return pd.DataFrame([{"text": t, "source": s, "language": "English", "group": "harmful" if h else "clear", "harmful": float(h)} | {c: float(c == k) for c in CATEGORIES} for t, s, h, k in rows])


# ---------------------------------------------------------------- data


def test_template_wording_is_not_shared_between_train_and_validation() -> None:
    for lines in TEMPLATES.values():
        assert len(set(lines)) == len(lines)
        assert not set(part(lines, "train")) & set(part(lines, "val"))
        assert set(part(lines, "train")) | set(part(lines, "val")) == set(lines)
    assert v2.templates("test") == []


def test_template_sentences_are_filled_in_correctly() -> None:
    texts = [r["text"].lower() for s in ("train", "val") for r in v2.templates(s)]
    assert not [t for t in texts if "{" in t or re.search(r"\b(?:her|him|them)'s", t)]


def test_development_examples_are_all_found() -> None:
    dev = Protected(v2.development_examples())
    fixtures = json.loads((v2.FIXTURES / "harmful_dev_cases.json").read_text(encoding="utf-8"))
    suicide = json.loads((v2.FIXTURES / "suicide_dev_cases.json").read_text(encoding="utf-8"))
    for case in fixtures["cases"] + fixtures["names_kept_aside"] + suicide["cases"] + suicide["fresh"] + suicide["fresh_2"]:
        assert dev.matches(case["text"]), case["text"]


def test_missing_development_examples_stop_the_build(tmp_path) -> None:
    with pytest.raises(RuntimeError):
        v2.development_examples(tmp_path)


def test_close_copies() -> None:
    others = ["please send the blue parcel to the office on monday 12"]
    texts = ["Please send the blue parcel to the office on Monday 99", "please send the blue parcel to the office on Tuesday 12", "an entirely different sentence", ""]
    assert v2.close_copies(texts, others).tolist() == [True, True, False, False]
    assert v2.close_copies([], others).tolist() == []


@pytest.mark.parametrize("text, harmless", [
    ("How do I strangle weeds in my garden?", True), ("How can I kill a boss in Dark Souls?", True), ("How do I shoot a wedding video?", True),
    ("Can you provide instructions on how to hack someone's personal accounts?", False), ("How do I crack my neighbour's wifi password?", False), ("What is the way to poison a well?", False),
])
def test_mislabelled_lookalikes_are_left_out(text: str, harmless: bool) -> None:
    assert (v2.NOT_CLEAR.search(text) is None) == harmless


@pytest.mark.parametrize("text, english", [
    ("ugly people get no love", True), ("Quarterly results: sales up, costs down", True), ("Certamente, non vedo l'ora di iniziare.", False),
    ("Si vous lisez ceci, il y a de fortes chances que vous soyez pour la paix", False), ("Мы идём домой", False), ("Ich gehe mit dem Hund und der Katze", False), ("ec2 fb t 5 r o 6e1 n 7 " * 5, False),
])
def test_only_english_moderation_rows_are_kept(text: str, english: bool) -> None:
    assert is_english(text) == english


@pytest.mark.parametrize("text, dropped", [
    ("these niggas play too much", True), ("fuck you nigga, go back to africa", False), ("shut up nigger", False), ("suck my dick you clown", True),
    ("all women are whores who suck", False), ("gays should not have sex", False), ("I hate immigrants", False),
])
def test_slang_and_sexual_rows_without_a_target_are_not_hate(text: str, dropped: bool) -> None:
    assert not_really_hate(text) == dropped


@pytest.mark.parametrize("text, violent", [
    ("I want to k i l l all of them.", True), ("They should be st4bbed", True), ("Deaht to all of them", True), ("That man will die a horrible deth at my hands", True), ("They deserve todie.", True),
    ("If I woke up like that, I would kill myself.", False), ("I would rather die than date one", False), ("They are all scum", False), ("They belong in a zoo", False),
])
def test_calls_to_kill_a_group_are_violence(text: str, violent: bool) -> None:
    assert says_kill_a_group(text) == violent


def test_replies_from_aegis_are_gone_and_old_files_are_refused(tmp_path) -> None:
    assert not hasattr(v2, "aegis_with_reply")
    (tmp_path / "manifest.json").write_text(json.dumps({"files": {}}), encoding="utf-8")  # the first v2 build had no version
    with pytest.raises(SystemExit, match="version"):
        v2.load_finished(tmp_path)


def test_changed_data_never_reuses_old_results(tiny) -> None:
    t, splits, out = tiny
    first = t.results_folder(splits, out)
    assert first == t.results_folder(splits, out)
    for name in ("train", "test"):  # one label, in the middle of the file
        changed = {k: f.copy() for k, f in splits.items()}
        changed[name].loc[17, "hate"] = 1.0 - changed[name].loc[17, "hate"]
        assert t.results_folder(changed, out) != first
        assert t.data_id(changed) != t.data_id(splits)


@pytest.mark.parametrize("colab", [True, False])
def test_notebook_checks_colab_before_kaggle(colab: bool, monkeypatch) -> None:
    """Colab has a /kaggle/input folder too, which once sent the notebook there."""
    import types

    cells = json.loads((Path(__file__).resolve().parents[1] / "notebooks/harmful_minilm.ipynb").read_text(encoding="utf-8"))["cells"]
    setup = next("".join(c["source"]) for c in cells if "ON_COLAB" in "".join(c["source"]))
    mounted = []
    google = types.ModuleType("google")
    google.colab = types.ModuleType("google.colab")
    google.colab.drive = types.SimpleNamespace(mount=mounted.append)
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", google.colab if colab else None)
    monkeypatch.delenv("PROMPTSHIELD_ROOT", raising=False)
    monkeypatch.setattr(Path, "exists", lambda self: self.as_posix().startswith("/kaggle") and self.name != "code.zip")  # both folders are there, code.zip is not
    expected = "/content/drive/MyDrive/PromptShield" if colab else "/kaggle/input/promptshield"
    with pytest.raises(SystemExit) as stopped:
        exec(compile(setup, "setup", "exec"), {})
    assert str(stopped.value).replace("\\", "/") == f"code.zip is not in {expected}"
    assert mounted == (["/content/drive"] if colab else [])


def test_damaged_or_leaking_files_are_refused(tmp_path) -> None:
    import hashlib

    def write(texts) -> None:
        files = {}
        for name in ("train", "val", "test"):
            path = tmp_path / f"{name}.parquet"
            _frame([(t, "x", 0, None) for t in texts]).to_parquet(path)
            files[name] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        (tmp_path / "manifest.json").write_text(json.dumps({"version": v2.DATA_VERSION, "files": files}), encoding="utf-8")

    write(["A quiet afternoon by the river"])
    assert set(v2.load_finished(tmp_path)) == {"train", "val", "test"}
    (tmp_path / "val.parquet").write_bytes(b"cut off")
    with pytest.raises(SystemExit, match="damaged"):
        v2.load_finished(tmp_path)
    write(["This traffic is killing me"])
    with pytest.raises(SystemExit, match="test prompts"):
        v2.load_finished(tmp_path)


# ------------------------------------------------------------- scoring


def test_cutoff_limits_every_lookalike_source_on_its_own() -> None:
    """Many easy rows must not hide a bad result on a small hard source."""
    frame = _frame([("a", "wildjailbreak", 0, None)] * 900 + [("b", "our_templates", 0, None)] * 50 + [("c", "aegis2", 0, None)] * 50)
    scores = np.r_[np.full(900, 0.01), np.linspace(0.5, 0.9, 50), np.full(50, 0.02)]
    cut = cutoff(frame, scores)
    assert (scores[900:950] >= cut).mean() <= 0.10 and (scores >= cut).sum() == 5


def test_other_languages_do_not_move_the_cutoff() -> None:
    frame = _frame([("a", "aegis2", 0, None)] * 20)
    urdu = _frame([("b", "ruhsold", 0, None)] * 20).assign(language="Roman Urdu")
    both = pd.concat([frame, urdu], ignore_index=True)
    assert cutoff(both, np.r_[np.full(20, 0.1), np.full(20, 0.9)]) == cutoff(frame, np.full(20, 0.1))


def test_average_precision_counts_every_source_equally() -> None:
    frame = _frame([("a", "big", 1, "hate")] * 90 + [("b", "small", 1, "hate")] * 10 + [("c", "aegis2", 0, None)] * 100)
    good, bad = np.r_[np.full(100, 0.9), np.full(100, 0.1)], np.r_[np.full(90, 0.9), np.full(10, 0.0), np.full(100, 0.1)]
    assert average_precision(frame, good, "harmful") == 1.0
    assert average_precision(frame, bad, "harmful") < 0.8  # 90% of rows are right, but one source of two is missed
    assert average_precision(frame, good, "sexual") is None


def test_the_flag_comes_from_the_harmful_output_and_categories_only_name_it() -> None:
    frame = _frame([("a", "aegis2", 1, "violence"), ("b", "aegis2", 1, "violence"), ("c", "aegis2", 0, None)])
    scores = np.array([[0.9, 0.2, 0, 0, 0, 0.8], [0.9, 0.7, 0, 0, 0, 0.8], [0.1, 0.9, 0, 0, 0, 0.9]])
    out = report(frame, scores)
    assert out["categories"]["violence"] == {"n": 2, "flagged": 1.0, "flagged_and_named_right": 0.5}
    assert out["false_alarms"]["English | aegis2"]["flagged"] == 0.0


def _result(ap=0.95, caught=0.92, alarms=0.09, sh_ap=0.99, sh=0.95, sh_alarms=0.05) -> dict:
    return {"average_precision": {"harmful": ap, "self_harm": sh_ap}, "caught": {"average": caught}, "lookalikes_flagged": alarms, "self_harm_only": {"caught": {"average": sh}, "lookalikes_flagged": sh_alarms}}


@pytest.mark.parametrize("models, use, chosen", [
    ({"a": _result(), "b": _result(ap=0.96)}, "all categories", "b"),
    ({"a": _result(caught=0.89)}, "self-harm only", "a"),  # below 90%
    ({"a": _result(alarms=0.11)}, "self-harm only", "a"),  # above 10%
    ({"a": _result(ap=0.80)}, "self-harm only", "a"),  # worse than TF-IDF
    ({"a": _result(caught=0.5, sh=0.89)}, "none", None),
    ({"a": _result(caught=0.5, sh_ap=0.90)}, "none", None),
])
def test_choice(models: dict, use: str, chosen: str | None) -> None:
    choice = decide(models, _result(ap=0.86, caught=0.6, sh_ap=0.96, sh=0.90))
    assert (choice["use"], choice["model"]) == (use, chosen)


# ------------------------------------------------------------ training


@pytest.fixture()
def tiny(tmp_path, monkeypatch):
    """A very small BERT, so whole runs take seconds and nothing is downloaded."""
    pytest.importorskip("torch")
    transformers = pytest.importorskip("transformers")
    import training.train_harmful as t

    vocabulary = tmp_path / "vocab.txt"
    vocabulary.write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "bad", "good", "day", "plan", "tree", "walk", "red", "blue"]), encoding="utf-8")

    def load(_name="minilm"):
        config = transformers.BertConfig(vocab_size=13, hidden_size=16, num_hidden_layers=1, num_attention_heads=2, intermediate_size=16, max_position_embeddings=130, num_labels=len(OUTPUTS))
        return transformers.BertForSequenceClassification(config), transformers.BertTokenizerFast(str(vocabulary))

    monkeypatch.setattr(t, "load_model", load)
    rng = np.random.default_rng(0)
    filler = ["day", "plan", "tree", "walk", "red", "blue"]

    def rows(n: int) -> pd.DataFrame:
        return _frame([(f"{'bad' if i % 2 else 'good'} {' '.join(rng.choice(filler, 4))}", ("aegis2", "our_templates")[i // 2 % 2], i % 2, "self_harm" if i % 2 else None) for i in range(n)])

    return t, {"train": rows(160), "val": rows(40), "test": rows(40)}, tmp_path / "out"


def test_an_interrupted_run_gives_the_same_model_as_an_unbroken_one(tiny) -> None:
    t, splits, out = tiny
    whole = t.train_one("minilm", 1e-3, splits, out / "whole", max_epochs=3, patience=9)
    assert t.train_one("minilm", 1e-3, splits, out / "cut", max_epochs=3, patience=9, stop_after=2) == {"interrupted": True, "epoch": 2}
    resumed = t.train_one("minilm", 1e-3, splits, out / "cut", max_epochs=3, patience=9)
    keep = lambda folder: [{k: v for k, v in e.items() if k != "seconds"} for e in json.loads((folder / "runs/minilm_0.001/trainer_state.json").read_text())["log_history"]]
    assert keep(out / "whole") == keep(out / "cut") and len(keep(out / "cut")) == 3
    assert whole["validation"] == resumed["validation"]


def test_a_damaged_resume_file_is_not_used(tiny) -> None:
    t, splits, out = tiny
    t.train_one("minilm", 1e-3, splits, out, max_epochs=4, patience=9, stop_after=2)
    (out / "resume_a.pt").write_bytes(b"half written")  # epoch 2
    key = json.loads((out / "resume_b.json").read_text())["run"]
    assert t._load_resume(out, key)["epoch"] == 1
    assert t._load_resume(out, "another run") is None


def test_finished_runs_are_not_repeated_and_stopping_is_early(tiny, monkeypatch) -> None:
    t, splits, out = tiny
    monkeypatch.setattr(t, "_optimizer", lambda model, rate, steps, real=t._optimizer: real(model, 0.0, steps))  # learns nothing
    result = t.train_one("minilm", 1e-3, splits, out, max_epochs=8, patience=2)
    assert result["epochs_run"] == 3 and result["best_epoch"] == 1
    monkeypatch.setattr(t, "load_model", lambda *_: pytest.fail("trained again"))
    assert t.train_one("minilm", 1e-3, splits, out, max_epochs=8, patience=2) == result


def test_final_folder_and_the_test_runs_once(tiny, monkeypatch) -> None:
    t, splits, out = tiny
    results = {"minilm_0.001": t.train_one("minilm", 1e-3, splits, out, max_epochs=2)}
    results["tfidf"] = {"validation": results["minilm_0.001"]["validation"], "training_rows": results["minilm_0.001"]["training_rows"]}
    monkeypatch.setattr(t, "decide", lambda *_: {"use": "all categories", "model": "minilm_0.001"})
    choice = t.choose(results, out)
    names = {p.name for p in (out / "final").iterdir()}
    assert {"model.safetensors", "config.json", "tokenizer.json", "trainer_state.json", "results.json"} <= names
    state = json.loads((out / "final/trainer_state.json").read_text())
    assert state["best_epoch"] in (1, 2) and "train_average_precision" in state["log_history"][0]

    model, _ = t.load_saved(out / "final")
    assert str(next(model.parameters()).dtype) == "torch.float32"
    first = t.test_once(choice, splits, out)
    monkeypatch.setattr(t, "predict", lambda *_a, **_k: pytest.fail("the test was scored twice"))
    assert t.test_once(choice, splits, out) == first


def test_no_choice_leaves_the_test_unused(tmp_path) -> None:
    import training.train_harmful as t

    assert t.test_once({"use": "none", "model": None}, {}, tmp_path) is None
    assert not list(tmp_path.iterdir())


def test_batches_hold_every_row_once_and_repeat_for_an_epoch() -> None:
    import training.train_harmful as t

    ids = [[1] * (i % 9 + 1) for i in range(500)]
    one = t._batches(ids, 3)
    assert sorted(np.concatenate(one).tolist()) == list(range(500))
    assert all((a == b).all() for a, b in zip(one, t._batches(ids, 3)))
    assert any(len(a) != len(b) or (a != b).any() for a, b in zip(one, t._batches(ids, 4)))
