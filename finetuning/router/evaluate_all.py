"""Compare R0 (rules), R1 (TF-IDF+LR) and R2 (DistilBERT, all seeds found) on test, challenge and the
original 44-question quick set. Writes evaluation/results/router_comparison.json and prints a table.
Run from the repository root with the .venv-ft interpreter."""

from __future__ import annotations

import json
import statistics
import time

from common import MODELS, ROOT, load

from assistant.routing.model_router import ModelRouter
from assistant.routing.rule_router import RuleBasedRouter
from evaluation.evaluate_router import DATASET_PATH, evaluate, load_dataset


def latency_ms(router, questions) -> float:
    router.predict(questions[0])  # warm-up
    started = time.perf_counter()
    for q in questions:
        router.predict(q)
    return (time.perf_counter() - started) / len(questions) * 1000


def main() -> None:
    sets = {"test": load("test"), "challenge": load("challenge"), "challenge2": load("challenge2"), "quick44": load_dataset(DATASET_PATH)}
    routers = {"R0 rule-based": [("", RuleBasedRouter())]}
    if (MODELS / "tfidf_lr.joblib").exists():
        routers["R1 tfidf+lr"] = [("", ModelRouter(MODELS / "tfidf_lr.joblib"))]
    seeds = sorted(MODELS.glob("distilbert_seed*"))
    if seeds:
        routers["R2 distilbert"] = [(p.name[-1], ModelRouter(p)) for p in seeds]

    report: dict = {}
    print(f"{'router':16s} {'set':10s} {'acc':>7s} {'macroF1':>8s}  seeds")
    for name, variants in routers.items():
        questions = [r["question"] for r in sets["test"]]
        report[name] = {"latency_ms": round(statistics.mean(latency_ms(r, questions) for _, r in variants), 2)}
        for set_name, examples in sets.items():
            results = [evaluate(router, examples) for _, router in variants]
            accs = [r["accuracy"] for r in results]
            f1s = [r["macro_f1"] for r in results]
            report[name][set_name] = {
                "accuracy_mean": statistics.mean(accs), "macro_f1_mean": statistics.mean(f1s),
                "macro_f1_std": statistics.pstdev(f1s) if len(f1s) > 1 else 0.0,
                "runs": [{"seed": s, "accuracy": r["accuracy"], "macro_f1": r["macro_f1"],
                          "confusion_matrix": r["confusion_matrix"],
                          "errors": [(m["question"], m["expected"], m["predicted"]) for m in r["misclassifications"]]}
                         for (s, _), r in zip(variants, results)],
            }
            print(f"{name:16s} {set_name:10s} {statistics.mean(accs):7.3f} {statistics.mean(f1s):8.3f}"
                  f"  ±{report[name][set_name]['macro_f1_std']:.3f} (n={len(variants)})")
        print(f"{name:16s} latency {report[name]['latency_ms']} ms/question (CPU/GPU default device)")
    import sys
    out = ROOT / "evaluation" / "results" / (sys.argv[1] if len(sys.argv) > 1 else "router_comparison.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
