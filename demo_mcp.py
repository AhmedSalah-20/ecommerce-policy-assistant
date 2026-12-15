"""Demo: talk to the MCP server directly, with no LLM (proves MCP is a real, reusable interface).

Run from the repository root:  python demo_mcp.py
Starts the MCP server as a stdio subprocess, lists its tools, and calls each one once.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from assistant.mcp_client.client import MCPToolClient  # noqa: E402


def show(title: str, payload: object, limit: int = 700) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
    print(f"\n=== {title} ===\n{text[:limit]}{' ...' if len(text) > limit else ''}")


def main() -> None:
    with MCPToolClient() as client:
        print("Tools exposed by the MCP server:", client.list_tool_names())
        overview = client.explain_schema()
        show("explain_schema() - tables", [t["name"] for t in overview["tables"]])
        show("explain_schema('orders')", client.explain_schema("orders")["table"]["columns"][:3])
        show("run_sql: delivered orders", client.run_sql("SELECT COUNT(*) AS delivered FROM orders WHERE order_status = 'delivered'"))
        show("run_sql: a write is rejected", client.run_sql("DELETE FROM orders"))
        hit = client.search_policies("Can a customer cancel after shipping?", top_k=2)
        show("search_policies: top 2", [(r["chunk_id"], round(r["score"], 2)) for r in hit["results"]])


if __name__ == "__main__":
    main()
