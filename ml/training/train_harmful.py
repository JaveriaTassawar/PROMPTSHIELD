"""Train and compare models for the harmful-content check (v2), on a GPU.

Used by notebooks/harmful_minilm.ipynb. Three base models, a few learning
rates each, early stopping on validation. Every finished epoch is saved, so an
interrupted run continues where it stopped. The test rows are scored once, by
test_once(), for the model chosen on validation.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
import time
from pathlib import Path

import numpy as np

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.harmful_metrics import OUTPUTS, decide, report  # noqa: E402

MODELS = {
    "minilm": "microsoft/Multilingual-MiniLM-L12-H384",
    "e5-small": "intfloat/multilingual-e5-small",
    "distilbert": "distilbert/distilbert-base-uncased",
}
LEARNING_RATES = (3e-5, 6e-5, 1.2e-4)
# MiniLM uses XLM-R's tokenizer. Loading it from MiniLM's own repository failed
# on Colab with a tiktoken parsing error; this one works, and both have the
# same sentencepiece.bpe.model (compared by SHA-256).
TOKENIZER = "FacebookAI/xlm-roberta-base"
MAX_LENGTH = 128  # longer prompts broke the 200 ms limit on the laptop
MAX_EPOCHS = 8
PATIENCE = 2  # epochs without a better validation score before stopping
BATCH = 32
SEED = 42
TRAIN_SAMPLE = 4000  # training rows scored after each epoch


def load_model(name: str = "minilm"):
    """The base model with a new six-output head, and its tokenizer."""
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, BertForSequenceClassification, XLMRobertaTokenizer

    options = {"num_labels": len(OUTPUTS), "id2label": dict(enumerate(OUTPUTS)), "label2id": {c: i for i, c in enumerate(OUTPUTS)}}
    if name == "minilm":  # BERT layers with XLM-R's tokenizer: the Auto classes pick the wrong one
        return BertForSequenceClassification.from_pretrained(MODELS[name], **options), XLMRobertaTokenizer.from_pretrained(TOKENIZER)
    return AutoModelForSequenceClassification.from_pretrained(MODELS[name], **options), AutoTokenizer.from_pretrained(MODELS[name])


def load_saved(folder: Path):
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    return AutoModelForSequenceClassification.from_pretrained(folder, dtype=torch.float32), AutoTokenizer.from_pretrained(folder)


def masked_loss(logits, labels, positive_weight):
    """Binary loss over the outputs a source actually judged."""
    import torch

    known = ~torch.isnan(labels)
    loss = torch.nn.functional.binary_cross_entropy_with_logits(
        logits, torch.nan_to_num(labels), pos_weight=positive_weight.to(logits.device), reduction="none"
    )
    return (loss * known).sum() / known.sum().clamp(min=1)


def _device():
    import torch

    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _encode(tokenizer, texts) -> list[list[int]]:
    return tokenizer(list(texts), truncation=True, max_length=MAX_LENGTH)["input_ids"]


def _pad(ids: list[list[int]], pad: int, device):
    import torch

    width = max(map(len, ids))
    tokens = torch.tensor([i + [pad] * (width - len(i)) for i in ids], device=device)
    mask = torch.tensor([[1] * len(i) + [0] * (width - len(i)) for i in ids], device=device)
    return {"input_ids": tokens, "attention_mask": mask}


def _amp():
    import torch

    return torch.autocast("cuda", dtype=torch.float16, enabled=torch.cuda.is_available())


def predict(model, tokenizer, texts, batch_size: int = 64, ids=None) -> np.ndarray:
    """One score per output, in the order of the texts."""
    import torch

    model.eval()
    ids = ids if ids is not None else _encode(tokenizer, texts)
    out = np.zeros((len(ids), model.config.num_labels))
    order = np.argsort([len(i) for i in ids], kind="stable")
    for start in range(0, len(ids), batch_size):
        rows = order[start : start + batch_size]
        with torch.inference_mode(), _amp():
            logits = model(**_pad([ids[r] for r in rows], tokenizer.pad_token_id, model.device)).logits
        out[rows] = torch.sigmoid(logits.double()).cpu().numpy()
    return out


def _batches(ids, epoch: int) -> list[np.ndarray]:
    """Shuffled batches of similar length, the same every time for one epoch."""
    rng = np.random.default_rng([SEED, epoch])
    order = rng.permutation(len(ids))
    lengths = np.array([len(i) for i in ids])
    batches = []
    for start in range(0, len(order), BATCH * 50):
        block = order[start : start + BATCH * 50]
        block = block[np.argsort(lengths[block], kind="stable")]
        batches += [block[i : i + BATCH] for i in range(0, len(block), BATCH)]
    return [batches[i] for i in rng.permutation(len(batches))]


def _weights(frame):
    import torch

    return torch.tensor([min(20.0, (frame[c] == 0).sum() / max(1, (frame[c] == 1).sum())) ** 0.5 for c in OUTPUTS], dtype=torch.float)


def _optimizer(model, rate: float, steps: int):
    """The new head learns ten times faster than the pretrained layers, up to 0.001."""
    import torch

    head = [p for n, p in model.named_parameters() if n.startswith(("classifier", "pre_classifier"))]
    ids = {id(p) for p in head}
    body = [p for p in model.parameters() if id(p) not in ids]
    optimizer = torch.optim.AdamW([{"params": body, "lr": rate}, {"params": head, "lr": min(1e-3, rate * 10)}], weight_decay=0.01)
    warmup = max(1, steps // 20)
    return optimizer, torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: min((s + 1) / warmup, max(0.0, (steps - s) / max(1, steps - warmup))))


def _train_batches(model, ids, labels, batches, pad, weight, optimizer, schedule, scaler) -> float:
    import torch

    model.train()
    total = torch.zeros((), device=model.device)
    for rows in batches:
        with _amp():
            logits = model(**_pad([ids[r] for r in rows], pad, model.device)).logits
        loss = masked_loss(logits.float(), torch.tensor(labels[rows], device=model.device), weight)
        optimizer.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        scaler.step(optimizer)
        scaler.update()
        schedule.step()
        total += loss.detach()
    return float(total) / max(1, len(batches))


# ------------------------------------------------- saving and resuming


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def _save_resume(folder: Path, state: dict, run: str, epoch: int) -> None:
    """Two files in turn, always overwritten in place: a disconnect while one is
    written leaves the other, and nothing piles up in Drive's bin."""
    import torch

    path = folder / f"resume_{'ab'[epoch % 2]}.pt"
    note = path.with_suffix(".json")
    note.write_text("{}", encoding="utf-8")
    torch.save(state, path)
    note.write_text(json.dumps({"run": run, "epoch": epoch, "sha256": _sha(path)}), encoding="utf-8")


def _load_resume(folder: Path, run: str) -> dict | None:
    import torch

    notes = []
    for path in folder.glob("resume_?.pt"):
        try:
            note = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if note.get("run") == run:
            notes.append((note["epoch"], path, note["sha256"]))
    for _, path, sha in sorted(notes, reverse=True, key=lambda n: n[0]):
        if _sha(path) == sha:
            return torch.load(path, map_location="cpu", weights_only=False)
    return None


def _save_model(model, tokenizer, folder: Path) -> str:
    """Half precision, half the size. config.json asks for full precision on loading."""
    import copy

    copy.deepcopy(model).to("cpu").half().save_pretrained(folder)
    tokenizer.save_pretrained(folder)
    config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
    config["dtype"] = "float32"
    (folder / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    return _sha(folder / "model.safetensors")


def data_id(splits) -> str:
    """Changes when any row or label in train, val or test changes."""
    digest = hashlib.sha256()
    for name in ("train", "val", "test"):
        if name in splits:
            digest.update(splits[name].to_csv(index=False).encode())
    return digest.hexdigest()[:12]


def results_folder(splits, output: Path) -> Path:
    """Every dataset gets its own folder, so results from other data are never reused."""
    folder = Path(output) / f"data_{data_id(splits)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def train_one(name: str, rate: float, splits: dict, output: Path, max_epochs: int = MAX_EPOCHS, patience: int = PATIENCE, stop_after: int | None = None) -> dict:
    """One model at one learning rate. Finished runs are read, not repeated.

    `stop_after` ends the function early without finishing, to test resuming."""
    import torch

    output = Path(output)
    run = f"{name}_{rate:g}"
    folder = output / "runs" / run
    folder.mkdir(parents=True, exist_ok=True)
    key = f"{run}|{data_id(splits)}|{max_epochs}|{patience}"
    done = folder / "results.json"
    if done.exists() and (saved := json.loads(done.read_text(encoding="utf-8"))).get("key") == key:
        print(f"{run}: already finished, best epoch {saved['best_epoch']}")
        return saved

    torch.manual_seed(SEED)
    model, tokenizer = load_model(name)
    model.to(_device())
    train, val = splits["train"], splits["val"]
    sample = train.sample(min(TRAIN_SAMPLE, len(train)), random_state=SEED).reset_index(drop=True)
    ids, val_ids, sample_ids = (_encode(tokenizer, f["text"]) for f in (train, val, sample))
    labels, weight = train[OUTPUTS].to_numpy(dtype=np.float32), _weights(train)
    optimizer, schedule = _optimizer(model, rate, max_epochs * math.ceil(len(ids) / BATCH))
    scaler = torch.amp.GradScaler("cuda", enabled=torch.cuda.is_available())
    history, best, start = [], {"score": -1.0, "epoch": 0, "sha256": ""}, 1

    state = _load_resume(output, key)
    if state and _sha_or_none(folder / "model/model.safetensors") == state["best"]["sha256"]:
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["schedule"])
        scaler.load_state_dict(state["scaler"])
        history, best, start = state["history"], state["best"], state["epoch"] + 1
        torch.set_rng_state(state["random"])
        if torch.cuda.is_available() and state["random_gpu"] is not None:
            torch.cuda.set_rng_state(state["random_gpu"])
        print(f"{run}: resuming after epoch {state['epoch']}")
    del state

    for epoch in range(start, max_epochs + 1):
        if epoch - best["epoch"] > patience and best["epoch"]:
            break
        began = time.time()
        loss = _train_batches(model, ids, labels, _batches(ids, epoch), tokenizer.pad_token_id, weight, optimizer, schedule, scaler)
        scores, sample_scores = predict(model, tokenizer, None, ids=val_ids), predict(model, tokenizer, None, ids=sample_ids)
        now, on_train = report(val, scores), report(sample, sample_scores)
        history.append({
            "epoch": epoch, "learning_rate": rate, "loss": round(loss, 4), "eval_loss": round(_loss_of(scores, val, weight), 4), "train_sample_loss": round(_loss_of(sample_scores, sample, weight), 4),
            "eval_average_precision": now["average_precision"], "train_average_precision": on_train["average_precision"],
            "eval_caught": now["caught"]["average"], "eval_lookalikes_flagged": now["lookalikes_flagged"], "seconds": round(time.time() - began),
        })
        score = now["average_precision"]["harmful"]
        print(f"{run} epoch {epoch}: loss {loss:.3f} | average precision: training {on_train['average_precision']['harmful']:.3f}, validation {score:.3f} | caught {now['caught']['average']:.3f} | {history[-1]['seconds']} s", flush=True)
        if score > best["score"]:
            best = {"score": score, "epoch": epoch, "sha256": _save_model(model, tokenizer, folder / "model")}
        _write_state(folder, run, history, best, max_epochs)
        _save_resume(output, {
            "model": model.state_dict(), "optimizer": optimizer.state_dict(), "schedule": schedule.state_dict(), "scaler": scaler.state_dict(), "epoch": epoch, "history": history, "best": best,
            "random": torch.get_rng_state(), "random_gpu": torch.cuda.get_rng_state() if torch.cuda.is_available() else None,
        }, key, epoch)
        if stop_after == epoch:
            return {"interrupted": True, "epoch": epoch}

    del model, optimizer
    # Score the saved file itself, so the cut-offs fit exactly what will be used.
    model, tokenizer = load_saved(folder / "model")
    model.to(_device())
    result = {
        "key": key, "model": name, "base": MODELS[name], "learning_rate": rate, "best_epoch": best["epoch"], "epochs_run": len(history), "max_epochs": max_epochs,
        "validation": report(val, predict(model, tokenizer, None, ids=val_ids)), "training_rows": report(sample, predict(model, tokenizer, None, ids=sample_ids)),
    }
    done.write_text(json.dumps(result, indent=1), encoding="utf-8")
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return result


def _sha_or_none(path: Path) -> str | None:
    return _sha(path) if path.exists() else None


def _loss_of(scores: np.ndarray, frame, weight) -> float:
    import torch

    logits = torch.logit(torch.tensor(scores), eps=1e-7)
    return float(masked_loss(logits, torch.tensor(frame[OUTPUTS].to_numpy(dtype=np.float64)), weight))


def _write_state(folder: Path, run: str, history: list, best: dict, max_epochs: int) -> None:
    (folder / "trainer_state.json").write_text(json.dumps({
        "run": run, "best_epoch": best["epoch"], "best_metric": best["score"], "metric": "validation average precision, harmful at all", "epoch": len(history), "num_train_epochs": max_epochs, "log_history": history,
    }, indent=1), encoding="utf-8")


# ------------------------------------------------- comparing and choosing


def baseline(splits: dict, output: Path) -> dict:
    """TF-IDF on the same rows. Runs on the CPU."""
    import joblib

    from training.train_harmful_baseline import fit, predict as tfidf

    folder = Path(output) / "runs" / "tfidf"
    done, key = folder / "results.json", f"tfidf|{data_id(splits)}"
    if done.exists() and (saved := json.loads(done.read_text(encoding="utf-8"))).get("key") == key:
        return saved
    folder.mkdir(parents=True, exist_ok=True)
    bundle = fit(splits["train"], OUTPUTS)
    sample = splits["train"].sample(min(TRAIN_SAMPLE, len(splits["train"])), random_state=SEED).reset_index(drop=True)
    result = {"key": key, "model": "tfidf", "validation": report(splits["val"], tfidf(bundle, splits["val"]["text"])), "training_rows": report(sample, tfidf(bundle, sample["text"]))}
    joblib.dump({"bundle": bundle, "outputs": OUTPUTS}, folder / "model.joblib")
    done.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result


def compare(results: dict[str, dict]):
    """One line per run, best validation score first."""
    import pandas as pd

    lines = []
    for run, r in results.items():
        v, t = r["validation"], r["training_rows"]
        lines.append({
            "run": run, "best epoch": r.get("best_epoch", "-"), "AP training": t["average_precision"]["harmful"], "AP validation": v["average_precision"]["harmful"], "caught": v["caught"]["average"],
            "aegis2 caught": v["caught"]["by_source"].get("aegis2"), "look-alikes flagged": v["lookalikes_flagged"], "self-harm caught": v["self_harm_only"]["caught"]["average"],
            **{f"AP {c}": v["average_precision"][c] for c in OUTPUTS[1:]},
        })
    return pd.DataFrame(lines).sort_values("AP validation", ascending=False).reset_index(drop=True)


def choose(results: dict[str, dict], output: Path) -> dict:
    """Decide on validation and collect the chosen model in output/final."""
    models = {k: r["validation"] for k, r in results.items() if k != "tfidf"}
    choice = decide(models, results["tfidf"]["validation"])
    final = Path(output) / "final"
    if choice["model"]:
        source = Path(output) / "runs" / choice["model"]
        final.mkdir(parents=True, exist_ok=True)
        for path in [*(source / "model").iterdir(), source / "trainer_state.json", source / "results.json"]:
            shutil.copyfile(path, final / path.name)
    (Path(output) / "choice.json").write_text(json.dumps(choice, indent=1), encoding="utf-8")
    compare(results).to_csv(Path(output) / "comparison.csv", index=False)
    return choice


def test_once(choice: dict, splits: dict, output: Path) -> dict | None:
    """The test rows, for the chosen model only, and only the first time."""
    output = Path(output)
    path = output / "test_results.json"
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        print(f"The test was already run, for {saved['choice']['model']}. These are its saved results.")
        return saved
    if not choice["model"]:
        print("No model passed on validation, so the test rows stay unused.")
        return None
    result = json.loads((output / "final/results.json").read_text(encoding="utf-8"))
    model, tokenizer = load_saved(output / "final")
    model.to(_device())
    scores = predict(model, tokenizer, splits["test"]["text"])
    saved = {"choice": choice, "test": report(splits["test"], scores, result["validation"]["cutoffs"])}
    path.write_text(json.dumps(saved, indent=1), encoding="utf-8")
    return saved


# ------------------------------------------------- smoke run and time


def smoke(splits: dict, work: Path, names=tuple(MODELS), rate: float = LEARNING_RATES[0]) -> None:
    """A tiny run of every model, one of them interrupted and resumed. Learns nothing useful."""
    small = {k: f.groupby(["source", "group"]).head(12 if k == "train" else 6).reset_index(drop=True) for k, f in splits.items() if k != "test"}
    shutil.rmtree(work, ignore_errors=True)
    for i, name in enumerate(names):
        if i == 0:
            assert train_one(name, rate, small, work, max_epochs=2, stop_after=1).get("interrupted")
        result = train_one(name, rate, small, work, max_epochs=2)
        assert result["epochs_run"] == 2, result
    choice = choose({f"{n}_{rate:g}": train_one(n, rate, small, work, max_epochs=2) for n in names} | {"tfidf": baseline(small, work)}, work)
    shutil.rmtree(work, ignore_errors=True)
    print(f"smoke run passed: trained, stopped, resumed, compared (its choice, {choice['use']!r}, means nothing)")


def estimate(splits: dict, names=tuple(MODELS), rates=LEARNING_RATES, batches: int = 60) -> dict:
    """Time real batches on this machine and work out the whole job. Nothing is saved."""
    import torch

    total = {}
    for name in names:
        model, tokenizer = load_model(name)
        model.to(_device())
        ids = _encode(tokenizer, splits["train"]["text"])
        labels, weight = splits["train"][OUTPUTS].to_numpy(dtype=np.float32), _weights(splits["train"])
        optimizer, schedule = _optimizer(model, LEARNING_RATES[0], 1000)
        scaler = torch.amp.GradScaler("cuda", enabled=torch.cuda.is_available())
        plan = _batches(ids, 0)
        warm = min(5, len(plan) // 2)
        _train_batches(model, ids, labels, plan[:warm], tokenizer.pad_token_id, weight, optimizer, schedule, scaler)
        began = time.time()
        used = plan[warm : warm + batches]
        _train_batches(model, ids, labels, used, tokenizer.pad_token_id, weight, optimizer, schedule, scaler)
        training = (time.time() - began) / len(used) * len(plan)
        rows = splits["val"]["text"][:640]
        began = time.time()
        predict(model, tokenizer, rows)
        scoring = (time.time() - began) / len(rows) * (len(splits["val"]) + TRAIN_SAMPLE)
        total[name] = training + scoring
        print(f"{name:<11} {(training + scoring) / 60:5.1f} minutes per epoch")
        del model, optimizer
    runs = sum(total.values()) * len(rates) / 3600
    print(f"{len(names) * len(rates)} runs: about {runs * 3:.1f} hours if every run stops after 3 epochs, at most {runs * MAX_EPOCHS:.1f} hours, plus saving to Drive")
    return total
