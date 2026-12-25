from functools import partial
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

PostType = Literal["text", "carousel", "image", "reel"]

# Creator rewrites after a failed critic at most this many times (#75).
MAX_RETRIES = 2


class GraphState(TypedDict, total=False):
    # Caller input.
    brief: str  # what the content is about (not the format)
    post_type: PostType  # text | carousel | image | reel
    brand: dict  # tone, audience, business_type, banned_words
    rag_context: str  # few-shot block from app.services.retrieval
    # Researcher fields (#55).
    goal: str
    audience: str
    angles: list[str]
    # Creator fields (#56, #66).
    creator_temperature: float
    post: dict  # shape depends on post_type, see app/schemas/post_formats.py
    creator_raw_response: str
    attempts: int  # Creator runs so far
    # Critic fields (#74).
    critic_passed: bool
    critic_feedback: list[str]


def route_after_critic(state: GraphState) -> str:
    """Pass -> done. Fail -> rewrite, unless the Creator already had its retries (#75)."""
    if state.get("critic_passed") or (state.get("attempts") or 0) > MAX_RETRIES:
        return END
    return "creator"


def build_graph(*, model: Any | None = None):
    """Researcher -> Creator -> Critic, looping back to Creator on failure. No Gemini call at build time.

    `model` replaces Gemini in every node, so tests never need GEMINI_API_KEY.
    """
    # Imported here: the node modules import GraphState from this file.
    from app.ai.graph.creator import creator_node
    from app.ai.graph.critic_node import critic_node
    from app.ai.graph.researcher import researcher_node

    graph = StateGraph(GraphState)
    graph.add_node("researcher", partial(researcher_node, model=model))
    graph.add_node("creator", partial(creator_node, model=model))
    graph.add_node("critic", partial(critic_node, model=model))
    graph.add_edge(START, "researcher")
    graph.add_edge("researcher", "creator")
    graph.add_edge("creator", "critic")
    graph.add_conditional_edges("critic", route_after_critic, ["creator", END])
    return graph.compile()


def run_post_pipeline(
    brief: str,
    brand: dict | None = None,
    post_type: PostType = "text",
    *,
    rag_context: str = "",
    model: Any | None = None,
) -> GraphState:
    """Run the whole graph. Returns the final state: post, critic_passed, critic_feedback, attempts.

    After the last retry the latest draft is returned even if the critic still fails it.
    LangSmith tracing (#110) is off unless LANGSMITH_TRACING=true and LANGSMITH_API_KEY are set;
    LangChain reads those itself, the name and tags just make runs easy to find.
    """
    return build_graph(model=model).invoke(
        {"brief": brief, "post_type": post_type, "brand": brand or {}, "rag_context": rag_context},
        config={"run_name": "brandvoice_post", "tags": [f"format:{post_type}"]},
    )


def run_text_post_pipeline(
    brief: str, brand: dict | None = None, *, rag_context: str = "", model: Any | None = None
) -> dict:
    """One call for a text post: returns {"hook", "body", "cta"}."""
    return run_post_pipeline(brief, brand, "text", rag_context=rag_context, model=model)["post"]
