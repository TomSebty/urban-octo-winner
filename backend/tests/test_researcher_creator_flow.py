"""Mocked end-to-end: Researcher output feeds Creator.

Run with ``pytest -s`` to print the intermediate and final payloads.
"""

import json

from app.ai.graph.creator import creator_node
from app.ai.graph.researcher import ResearcherOutput, researcher_node
from app.schemas.text_post import TextPostOutput


class _ResearcherFake:
    def with_structured_output(self, _schema):
        return self

    def invoke(self, _prompt: str) -> ResearcherOutput:
        return ResearcherOutput(
            goal="drive Friday pre-orders",
            audience="young parents nearby",
            angles=["braiding ASMR", "fresh at 7am", "order by Thursday"],
        )


class _CreatorRaw:
    content = '{"hook":"H","body":"B","cta":"C"}'


class _CreatorFake:
    def with_structured_output(self, _schema, include_raw: bool = False):
        assert include_raw is True
        return self

    def invoke(self, prompt: str):
        # Prove Creator saw Researcher fields in the prompt.
        assert "drive Friday pre-orders" in prompt
        assert "young parents nearby" in prompt
        assert "braiding ASMR" in prompt
        return {
            "parsed": TextPostOutput(
                hook="Stop scrolling — smell that?",
                body="Our Friday challah comes out golden at 7am.",
                cta="Order by Thursday for weekend pickup.",
            ),
            "raw": _CreatorRaw(),
        }


def test_researcher_then_creator_mocked_flow():
    brand = {"tone": "warm", "audience": "parents", "business_type": "bakery"}
    start = {"brief": "carousel about challah", "brand": brand}

    researched = researcher_node(start, model=_ResearcherFake())
    state = {**start, **researched}
    print(
        "\nRESEARCHER\n"
        + json.dumps(
            {k: state[k] for k in ("brief", "goal", "audience", "angles")},
            indent=2,
            ensure_ascii=False,
        )
    )

    created = creator_node(state, model=_CreatorFake())
    final = {**state, **created}
    print(
        "\nCREATOR\n"
        + json.dumps(final["text_post"], indent=2, ensure_ascii=False)
    )

    assert final["goal"] == "drive Friday pre-orders"
    assert final["angles"]
    TextPostOutput.model_validate(final["text_post"])
    assert final["creator_raw_response"] == _CreatorRaw.content
