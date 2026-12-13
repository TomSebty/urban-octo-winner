from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class GraphState(TypedDict, total=False):
    # Passthrough stub keys (kept until real nodes replace this graph).
    input: str
    output: str
    # Researcher fields (#55).
    brief: str
    brand: dict
    goal: str
    audience: str
    angles: list[str]
    # Creator fields (#56).
    rag_context: str
    creator_temperature: float
    text_post: dict
    creator_raw_response: str



def _passthrough(state: GraphState) -> GraphState:
    return {"output": state.get("input", "")}


def build_graph():
    """Pass-through stub; no Gemini call at build/import time."""
    graph = StateGraph(GraphState)
    graph.add_node("passthrough", _passthrough)
    graph.add_edge(START, "passthrough")
    graph.add_edge("passthrough", END)
    return graph.compile()
