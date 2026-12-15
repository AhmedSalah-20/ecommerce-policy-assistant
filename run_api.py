"""Start the API on localhost from a source checkout."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    import uvicorn

    uvicorn.run("assistant.api.main:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
