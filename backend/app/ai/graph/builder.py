"""LangGraph skeleton — pass-through graph until agent nodes land."""

from __future__ import annotations

from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict, total=False):
    """Shared state for the agent pipeline."""

    input: str
    output: str


def _passthrough(state: GraphState) -> GraphState:
    """Echo input so the compiled graph is callable without an LLM."""

    return {"output": state.get("input", "")}


def build_graph():
    """Compile a minimal pass-through graph (no Gemini calls at build time)."""

    graph = StateGraph(GraphState)
    graph.add_node("passthrough", _passthrough)
    graph.add_edge(START, "passthrough")
    graph.add_edge("passthrough", END)
    return graph.compile()
