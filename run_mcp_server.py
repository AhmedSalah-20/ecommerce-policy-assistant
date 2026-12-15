"""Launch the MCP server from a source checkout."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))


def main() -> None:
    from assistant.mcp_server.server import main as run_server

    run_server()


if __name__ == "__main__":
    main()
