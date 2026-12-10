from app.ai.graph.builder import GraphState, build_graph


def test_graph_state_accepts_researcher_fields():
    state: GraphState = {
        "brief": "carousel about challah",
        "goal": "promote weekend orders",
        "audience": "young parents",
        "angles": ["warm", "family table"],
    }
    assert state["angles"] == ["warm", "family table"]


def test_build_graph_still_passthrough():
    assert build_graph().invoke({"input": "hello"})["output"] == "hello"
