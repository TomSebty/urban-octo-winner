from app.ai.graph.researcher import (
    ResearcherOutput,
    build_researcher_prompt,
    researcher_node,
)


def test_build_researcher_prompt_includes_brief_and_brand():
    prompt = build_researcher_prompt(
        "carousel about challah",
        {"tone": "warm", "audience": "parents", "business_type": "bakery"},
    )
    assert "carousel about challah" in prompt
    assert "warm" in prompt
    assert "parents" in prompt
    assert "bakery" in prompt


class _FakeStructured:
    def invoke(self, _prompt: str) -> ResearcherOutput:
        return ResearcherOutput(
            goal="drive Friday pre-orders",
            audience="young parents nearby",
            angles=["braiding ASMR", "fresh at 7am", "order by Thursday"],
        )


class _FakeModel:
    def with_structured_output(self, _schema):
        return _FakeStructured()


def test_researcher_node_fills_state_with_mocked_model():
    out = researcher_node(
        {
            "brief": "carousel about challah",
            "brand": {"tone": "warm", "audience": "parents", "business_type": "bakery"},
        },
        model=_FakeModel(),
    )
    assert out["goal"] == "drive Friday pre-orders"
    assert out["audience"] == "young parents nearby"
    assert len(out["angles"]) == 3
