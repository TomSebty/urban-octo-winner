def test_build_graph_without_api_key():
    from app.ai.graph import build_graph

    assert build_graph().invoke({"input": "hello"})["output"] == "hello"
