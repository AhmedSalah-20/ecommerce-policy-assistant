import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "finetuning" / "router" / "data"
LABELS = {"sql", "policy", "both"}


def load(name):
    path = DATA / f"{name}.jsonl"
    if not path.exists():
        pytest.skip("router dataset not built")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def norm(text):
    return "".join(ch for ch in text.lower() if ch.isalnum() or ch == " ").strip()


def test_every_split_is_valid_and_covers_all_labels():
    for name in ("train", "val", "test", "challenge"):
        rows = load(name)
        assert len(rows) >= 50
        assert {r["label"] for r in rows} == LABELS
        assert len({r["id"] for r in rows}) == len(rows)
        assert all(r["question"].strip() for r in rows)


def test_no_group_or_question_leaks_between_splits():
    train, val, test, chal = (load(n) for n in ("train", "val", "test", "challenge"))
    train_groups = {r["group"] for r in train}
    assert not train_groups & {r["group"] for r in val + test}
    seen = {norm(r["question"]) for r in train + val + test}
    assert not seen & {norm(r["question"]) for r in chal}, "challenge questions must never appear in training data"
    assert not {norm(r["question"]) for r in train} & {norm(r["question"]) for r in val + test}


def test_dataset_size_is_in_the_planned_range():
    total = sum(len(load(n)) for n in ("train", "val", "test"))
    assert 900 <= total <= 1800
