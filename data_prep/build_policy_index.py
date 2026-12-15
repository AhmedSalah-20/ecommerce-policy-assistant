"""Build the reproducible policy chunk JSONL used by the BM25 retriever.

Run from the project root:
    python data_prep/build_policy_index.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from assistant.retrieval.chunker import chunk_policies
from assistant.retrieval.loader import DEFAULT_POLICIES_DIR, load_policies

DEFAULT_OUTPUT = ROOT / "data" / "processed" / "policy_chunks.jsonl"


def build_index(
    policies_dir: str | Path = DEFAULT_POLICIES_DIR,
    output_path: str | Path = DEFAULT_OUTPUT,
) -> int:
    """Load policies, chunk sections, and write one JSON object per line."""
    chunks = chunk_policies(load_policies(policies_dir))
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as file:
        for chunk in chunks:
            file.write(json.dumps(chunk.to_dict(), ensure_ascii=False) + "\n")
    return len(chunks)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the policy chunk JSONL file.")
    parser.add_argument("--policies-dir", type=Path, default=DEFAULT_POLICIES_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    chunk_count = build_index(args.policies_dir, args.output)
    print(f"Wrote {chunk_count} policy chunks to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
