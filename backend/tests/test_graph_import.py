"""Graph module must import and build without a live Gemini API key."""

from unittest.mock import patch


def test_build_graph_without_api_key():
    with patch.dict("os.environ", {"GEMINI_API_KEY": ""}, clear=False):
        from app.ai.graph import build_graph

        compiled = build_graph()
        result = compiled.invoke({"input": "hello"})

    assert result["output"] == "hello"


def test_settings_reads_gemini_api_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")
    from app.core.config import Settings

    assert Settings().gemini_api_key == "test-key-not-real"
