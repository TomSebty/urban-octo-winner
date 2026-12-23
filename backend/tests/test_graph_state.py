from app.ai.graph.builder import GraphState, run_text_post_pipeline
from app.ai.graph.researcher import ResearcherOutput
from app.schemas.text_post import TextPostOutput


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


class FakeModel:
    """Stands in for Gemini in both nodes and records the prompts it got."""

    def __init__(self):
        self.prompts = []

    def with_structured_output(self, schema, include_raw: bool = False):
        fake = self

        class Structured:
            def invoke(self, prompt):
                fake.prompts.append(prompt)
                if schema is ResearcherOutput:
                    return ResearcherOutput(goal="pre-orders", audience="parents", angles=["Friday ritual"])
                post = TextPostOutput(hook="Smell that?", body="Challah at 7am.", cta="Order by Thursday.")
                return {"parsed": post, "raw": None} if include_raw else post

        return Structured()


def test_pipeline_runs_researcher_then_creator():
    model = FakeModel()
    post = run_text_post_pipeline("Friday challah", {"tone": "warm"}, model=model)

    assert post == {"hook": "Smell that?", "body": "Challah at 7am.", "cta": "Order by Thursday."}
    researcher_prompt, creator_prompt = model.prompts
    assert "Friday challah" in researcher_prompt
    # The creator sees what the researcher found.
    assert "Friday ritual" in creator_prompt


def test_pipeline_passes_rag_examples_to_the_creator():
    model = FakeModel()
    run_text_post_pipeline("Friday challah", {}, rag_context="1. Challah out at 7am", model=model)
    assert "1. Challah out at 7am" in model.prompts[1]
