"""Fine-tune Multilingual MiniLM for the harmful-content check, on a GPU.

Used by notebooks/harmful_minilm.ipynb. Same data, thresholds and scoring as
the TF-IDF baseline, so the two results can be compared directly.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from evaluation.harmful_metrics import CATEGORIES, choose_thresholds, print_score, score  # noqa: E402

MODEL = "microsoft/Multilingual-MiniLM-L12-H384"
# MiniLM uses XLM-R's tokenizer. Loading it from MiniLM's own repository failed
# on Colab with a tiktoken parsing error; this one works, and both have the
# same sentencepiece.bpe.model (compared by SHA-256).
TOKENIZER = "FacebookAI/xlm-roberta-base"
MAX_LENGTH = 128  # longer prompts broke the 200 ms limit on the laptop


def load_model(name: str = MODEL):
    # The model card: BERT architecture with XLM-R's tokenizer, so the Auto
    # classes pick the wrong tokenizer.
    from transformers import BertForSequenceClassification, XLMRobertaTokenizer

    model = BertForSequenceClassification.from_pretrained(
        name, num_labels=len(CATEGORIES), id2label=dict(enumerate(CATEGORIES)), label2id={c: i for i, c in enumerate(CATEGORIES)}
    )
    return model, XLMRobertaTokenizer.from_pretrained(TOKENIZER)


class Rows:
    def __init__(self, frame, tokenizer):
        self.encoded = tokenizer(frame["text"].tolist(), truncation=True, max_length=MAX_LENGTH)
        self.labels = frame[CATEGORIES].to_numpy(dtype=np.float32)

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, i: int) -> dict:
        return {"input_ids": self.encoded["input_ids"][i], "attention_mask": self.encoded["attention_mask"][i], "labels": self.labels[i]}


def masked_loss(logits, labels, positive_weight):
    """Binary loss over the categories a source actually judged."""
    import torch

    known = ~torch.isnan(labels)
    loss = torch.nn.functional.binary_cross_entropy_with_logits(
        logits, torch.nan_to_num(labels), pos_weight=positive_weight.to(logits.device), reduction="none"
    )
    return (loss * known).sum() / known.sum().clamp(min=1)


def predict(model, tokenizer, texts, batch_size: int = 64) -> np.ndarray:
    import torch

    model.eval()
    out = []
    texts = list(texts)
    for i in range(0, len(texts), batch_size):
        batch = tokenizer(texts[i : i + batch_size], truncation=True, max_length=MAX_LENGTH, padding=True, return_tensors="pt")
        batch = {k: v.to(model.device) for k, v in batch.items() if k != "token_type_ids"}
        with torch.inference_mode():
            out.append(torch.sigmoid(model(**batch).logits.float()).cpu().numpy())
    return np.concatenate(out)


def train(splits: dict, output: Path, model=None, tokenizer=None, epochs: float = 4, batch_size: int = 32, learning_rate: float = 3e-5) -> dict:
    import torch
    from transformers import DataCollatorWithPadding, Trainer, TrainingArguments

    if model is None:
        model, tokenizer = load_model()
    frame = splits["train"]
    weight = torch.tensor([min(20.0, (frame[c] == 0).sum() / max(1, (frame[c] == 1).sum())) ** 0.5 for c in CATEGORIES], dtype=torch.float)

    class MaskedTrainer(Trainer):
        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            labels = inputs.pop("labels")
            outputs = model(**inputs)
            loss = masked_loss(outputs.logits, labels, weight)
            inputs["labels"] = labels
            return (loss, outputs) if return_outputs else loss

    output = Path(output)
    trainer = MaskedTrainer(
        model=model,
        args=TrainingArguments(
            output_dir=str(output / "checkpoints"), num_train_epochs=epochs, per_device_train_batch_size=batch_size,
            per_device_eval_batch_size=64, learning_rate=learning_rate, weight_decay=0.01, eval_strategy="epoch",
            save_strategy="epoch", save_total_limit=1, load_best_model_at_end=True, metric_for_best_model="eval_loss",
            greater_is_better=False, seed=42, fp16=torch.cuda.is_available(), report_to=[], remove_unused_columns=False,
        ),
        train_dataset=Rows(frame, tokenizer),
        eval_dataset=Rows(splits["val"], tokenizer),
        data_collator=DataCollatorWithPadding(tokenizer),
    )
    trainer.train()

    thresholds = choose_thresholds(splits["val"], predict(model, tokenizer, splits["val"]["text"]))
    result = score(splits["test"], predict(model, tokenizer, splits["test"]["text"]), thresholds)
    print_score(result)
    result["thresholds"] = dict(zip(CATEGORIES, thresholds.tolist()))
    model.save_pretrained(output / "final")
    tokenizer.save_pretrained(output / "final")
    (output / "final" / "results.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    return result
