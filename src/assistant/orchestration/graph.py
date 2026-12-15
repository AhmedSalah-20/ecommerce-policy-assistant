"""Compiled LangGraph workflow: bounded, no open-ended agent loop."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from assistant.orchestration.nodes import Nodes
from assistant.orchestration.state import AssistantState

# Longest legal path: guard, route, split, generate, (execute, repair) x3, policy, compose.
RECURSION_LIMIT = 20


def build_graph(nodes: Nodes):
    graph = StateGraph(AssistantState)
    graph.add_node("guard", nodes.guard)
    graph.add_node("route", nodes.route)
    graph.add_node("split", nodes.split)
    graph.add_node("sql_generate", nodes.sql_generate)
    graph.add_node("sql_execute", nodes.sql_execute)
    graph.add_node("sql_repair", nodes.sql_repair)
    graph.add_node("policy_search", nodes.policy_search)
    graph.add_node("compose", nodes.compose)

    graph.add_edge(START, "guard")
    graph.add_conditional_edges("guard", nodes.after_guard, {"route": "route", "end": END})
    graph.add_conditional_edges(
        "route", nodes.after_route,
        {"sql_generate": "sql_generate", "policy_search": "policy_search", "split": "split"},
    )
    graph.add_edge("split", "sql_generate")
    sql_targets = {"sql_execute": "sql_execute", "policy_search": "policy_search",
                   "compose": "compose", "end": END}
    graph.add_conditional_edges("sql_generate", nodes.after_generate, sql_targets)
    graph.add_conditional_edges(
        "sql_execute", nodes.after_execute, {**sql_targets, "sql_repair": "sql_repair"}
    )
    graph.add_conditional_edges("sql_repair", nodes.after_repair, sql_targets)
    graph.add_conditional_edges("policy_search", nodes.after_policy, {"compose": "compose", "end": END})
    graph.add_edge("compose", END)
    return graph.compile()
