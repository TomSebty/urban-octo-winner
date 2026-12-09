from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict, total=False):
    input: str
    output: str


def _passthrough(state: GraphState) -> GraphState:
    return {"output": state.get("input", "")}


def build_graph():
    """Pass-through stub; no Gemini call at build/import time."""
    graph = StateGraph(GraphState)
    graph.add_node("passthrough", _passthrough)
    graph.add_edge(START, "passthrough")
    graph.add_edge("passthrough", END)
    return graph.compile()
