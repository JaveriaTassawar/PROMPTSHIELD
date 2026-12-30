"""Continue training run01_ck28371 on the corrected dataset.

    from training.continue_training import run
    run(data_dir, checkpoint, output_dir)

This starts a new, short run from the old weights. It is not a resume: the
old optimizer state is not used, so optimizer.pt is not needed. The learning
rate is half of run01's, to change the model less.
"""

from __future__ import annotations

import sys
from pathlib import Path

ML_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ML_ROOT))

from training.dataset import ID2LABEL, LABEL2ID, PromptDataset  # noqa: E402
from training.train import _Subset, build_args, build_trainer  # noqa: E402


def run(data_dir, checkpoint, output_dir, epochs: float = 2, learning_rate: float = 1e-5, train_batch: int = 16, limit: int | None = None):
    """Trains, keeps the epoch with the lowest validation loss, returns its folder."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    data_dir, output_dir = Path(data_dir).resolve(), Path(output_dir)
    tokenizer = AutoTokenizer.from_pretrained(checkpoint)
    model = AutoModelForSequenceClassification.from_pretrained(checkpoint)
    if {k.lower(): v for k, v in model.config.label2id.items()} != {k.lower(): v for k, v in LABEL2ID.items()}:
        raise ValueError(f"unexpected labels in the checkpoint: {model.config.label2id}")

    train = PromptDataset(data_dir / "train.parquet", tokenizer=tokenizer)
    val = PromptDataset(data_dir / "val.parquet", tokenizer=tokenizer)
    counts = train.label_counts()
    total = sum(counts.values())
    weights = torch.tensor([total / (len(counts) * counts[ID2LABEL[i]]) for i in range(len(ID2LABEL))], dtype=torch.float)
    print(f"train {total:,} rows {counts}, val {len(val):,} rows, device {'cuda' if torch.cuda.is_available() else 'cpu'}")
    if limit:
        train, val = _Subset(train, limit), _Subset(val, max(8, limit // 4))

    args = build_args(
        output_dir=output_dir / "checkpoints", epochs=epochs, learning_rate=learning_rate, train_batch=train_batch,
        warmup_steps=0 if limit else 200, logging_steps=5 if limit else 50,
    )
    trainer = build_trainer(model, args, train, val, tokenizer=tokenizer, class_weights=weights)
    trainer.train()
    final = output_dir / "final"
    trainer.save_model(str(final))
    tokenizer.save_pretrained(str(final))
    print(f"saved to {final}")
    return final
