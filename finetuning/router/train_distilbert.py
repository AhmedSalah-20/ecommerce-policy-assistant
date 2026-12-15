"""R2: fine-tune distilbert-base-uncased for 3-way question routing (plain PyTorch loop).

Usage (repository root, in .venv-ft):  python finetuning/router/train_distilbert.py --seed 1
Selects the epoch with the best validation macro-F1 and saves it to models/distilbert_seed<seed>/.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import time

import numpy as np
import torch
from sklearn.metrics import f1_score
from torch.utils.data import DataLoader
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

from common import HERE, LABELS, LABEL2ID, MODELS, load

BASE = "distilbert-base-uncased"


def encode(tokenizer, rows, max_len):
    enc = tokenizer([r["question"] for r in rows], truncation=True, max_length=max_len, padding=True, return_tensors="pt")
    labels = torch.tensor([LABEL2ID[r["label"]] for r in rows])
    return [{"input_ids": enc["input_ids"][i], "attention_mask": enc["attention_mask"][i], "labels": labels[i]}
            for i in range(len(rows))]


def predict(model, loader, device):
    model.eval()
    preds, gold = [], []
    with torch.no_grad():
        for batch in loader:
            labels = batch.pop("labels")
            logits = model(**{k: v.to(device) for k, v in batch.items()}).logits
            preds += logits.argmax(-1).cpu().tolist()
            gold += labels.tolist()
    return gold, preds


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--lr", type=float, default=3e-5)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-len", type=int, default=64)
    args = parser.parse_args()

    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed); torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device:", device, torch.cuda.get_device_name(0) if device.type == "cuda" else "")

    tokenizer = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForSequenceClassification.from_pretrained(
        BASE, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)), label2id=LABEL2ID).to(device)
    train, val = load("train"), load("val")
    train_loader = DataLoader(encode(tokenizer, train, args.max_len), batch_size=args.batch_size, shuffle=True,
                              generator=torch.Generator().manual_seed(args.seed))
    val_loader = DataLoader(encode(tokenizer, val, args.max_len), batch_size=64)

    no_decay = ("bias", "LayerNorm.weight")
    groups = [
        {"params": [p for n, p in model.named_parameters() if not any(k in n for k in no_decay)], "weight_decay": 0.01},
        {"params": [p for n, p in model.named_parameters() if any(k in n for k in no_decay)], "weight_decay": 0.0},
    ]
    optimizer = torch.optim.AdamW(groups, lr=args.lr)
    steps = args.epochs * len(train_loader)
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.1 * steps), steps)

    best, best_epoch, started = -1.0, 0, time.time()
    out_dir = MODELS / f"distilbert_seed{args.seed}"
    for epoch in range(1, args.epochs + 1):
        model.train()
        total = 0.0
        for batch in train_loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            loss = model(**batch).loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step(); scheduler.step(); optimizer.zero_grad()
            total += loss.item()
        gold, preds = predict(model, val_loader, device)
        f1 = f1_score(gold, preds, average="macro")
        print(f"epoch {epoch}: train loss {total / len(train_loader):.4f}  val macro-F1 {f1:.4f}")
        if f1 > best:
            best, best_epoch = f1, epoch
            out_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(out_dir); tokenizer.save_pretrained(out_dir)
    minutes = (time.time() - started) / 60
    (out_dir / "train_config.json").write_text(json.dumps({**vars(args), "base": BASE, "best_epoch": best_epoch,
                                                          "val_macro_f1": best, "minutes": round(minutes, 1)}, indent=2))
    results = HERE / "results.csv"
    new = not results.exists()
    with results.open("a", newline="") as file:
        writer = csv.writer(file)
        if new:
            writer.writerow(["model", "seed", "lr", "batch_size", "epochs", "best_epoch", "val_macro_f1", "minutes"])
        writer.writerow(["distilbert-base-uncased", args.seed, args.lr, args.batch_size, args.epochs, best_epoch, f"{best:.4f}", round(minutes, 1)])
    print(f"best epoch {best_epoch}, val macro-F1 {best:.4f}, {minutes:.1f} min -> {out_dir}")


if __name__ == "__main__":
    main()
