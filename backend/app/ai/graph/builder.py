from functools import partial
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

PostType = Literal["text", "carousel", "image", "reel"]


class GraphState(TypedDict, total=False):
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


def build_graph(*, model: Any | None = None):
    """Researcher -> Creator (#57). No Gemini call at build/import time.

    `model` replaces Gemini in both nodes, so tests never need GEMINI_API_KEY.
    """
    # Imported here: the node modules import GraphState from this file.
    from app.ai.graph.creator import creator_node
    from app.ai.graph.researcher import researcher_node

    graph = StateGraph(GraphState)
    graph.add_node("researcher", partial(researcher_node, model=model))
    graph.add_node("creator", partial(creator_node, model=model))
    graph.add_edge(START, "researcher")
    graph.add_edge("researcher", "creator")
    graph.add_edge("creator", END)
    return graph.compile()


def run_text_post_pipeline(
    brief: str, brand: dict | None = None, *, rag_context: str = "", model: Any | None = None
) -> dict:
    """One call for a text post: returns {"hook", "body", "cta"}.

    `rag_context` is the few-shot block from app.services.retrieval.build_rag_context.
    """
    state = build_graph(model=model).invoke(
        {"brief": brief, "post_type": "text", "brand": brand or {}, "rag_context": rag_context}
    )
    return state["text_post"]
