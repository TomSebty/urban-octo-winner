from app.ai.graph.builder import GraphState, build_graph


def test_graph_state_accepts_caller_and_researcher_fields():
    state: GraphState = {
        "brief": "Friday challah for weekend family tables",
        "post_type": "text",
        "goal": "promote weekend orders",
        "audience": "young parents",
        "angles": ["warm", "family table"],
    }
    assert state["post_type"] == "text"
    assert state["angles"] == ["warm", "family table"]


def test_build_graph_still_passthrough():
    assert build_graph().invoke({"input": "hello"})["output"] == "hello"
