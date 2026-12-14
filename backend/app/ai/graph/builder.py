from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

PostType = Literal["text", "carousel", "image", "reel"]


class GraphState(TypedDict, total=False):
    # Passthrough stub keys (kept until real nodes replace this graph).
    input: str
    output: str
    # Caller input.
    brief: str  # what the content is about (not the format)
    post_type: PostType  # text | carousel | image | reel
    brand: dict
    # Researcher fields (#55).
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
