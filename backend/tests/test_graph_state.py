from app.ai.graph.builder import GraphState, run_post_pipeline, run_text_post_pipeline
from app.ai.graph.critic_node import CriticVerdict
from app.ai.graph.researcher import ResearcherOutput
from app.schemas.text_post import TextPostOutput

GOOD = TextPostOutput(
    hook="Smell that? Friday is here.",
    body="Our challah comes out golden at 7am, still warm for your Shabbat table.",
    cta="Order by Thursday.",
)
TOO_SHORT = TextPostOutput(hook="Smell that? Friday is here.", body="Challah at 7am.", cta="Order by Thursday.")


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
    """Stands in for Gemini in every node. Creator drafts and critic verdicts come from the given lists."""

    def __init__(self, drafts=(GOOD,), verdicts=(True,)):
        self.prompts = []
        self.drafts, self.verdicts = list(drafts), list(verdicts)

    def with_structured_output(self, schema, include_raw: bool = False):
        fake = self

        class Structured:
            def invoke(self, prompt):
                fake.prompts.append(prompt)
                if schema is ResearcherOutput:
                    return ResearcherOutput(goal="pre-orders", audience="parents", angles=["Friday ritual"])
                if schema is CriticVerdict:
                    passed = fake.verdicts.pop(0) if len(fake.verdicts) > 1 else fake.verdicts[0]
                    return CriticVerdict(passed=passed, notes=[] if passed else ["Mention the Shabbat table."])
                post = fake.drafts.pop(0) if len(fake.drafts) > 1 else fake.drafts[0]
                return {"parsed": post, "raw": None} if include_raw else post

        return Structured()


def test_pipeline_runs_researcher_creator_critic():
    model = FakeModel()
    post = run_text_post_pipeline("Friday challah", {"tone": "warm"}, model=model)

    assert post == GOOD.model_dump()
    researcher_prompt, creator_prompt, critic_prompt = model.prompts
    assert "Friday challah" in researcher_prompt
    assert "Friday ritual" in creator_prompt  # the creator sees what the researcher found
    assert "Rubric" in critic_prompt


def test_pipeline_passes_rag_examples_to_the_creator():
    model = FakeModel()
    run_text_post_pipeline("Friday challah", {}, rag_context="1. Challah out at 7am", model=model)
    assert "1. Challah out at 7am" in model.prompts[1]


def test_failed_rules_send_feedback_back_to_the_creator():
    model = FakeModel(drafts=[TOO_SHORT, GOOD])
    state = run_post_pipeline("Friday challah", {}, "text", model=model)

    assert (state["attempts"], state["critic_passed"], state["post"]) == (2, True, GOOD.model_dump())
    # researcher, creator, (rules fail: no LLM critic call), creator again, critic
    assert len(model.prompts) == 4
    assert "body is 15 characters; write at least 40" in model.prompts[2]


def test_llm_critic_failure_triggers_a_rewrite():
    model = FakeModel(verdicts=[False, True])
    state = run_post_pipeline("Friday challah", {}, "text", model=model)
    assert (state["attempts"], state["critic_passed"]) == (2, True)
    assert "Mention the Shabbat table." in model.prompts[3]


def test_third_failure_exits_with_the_last_draft():
    model = FakeModel(drafts=[TOO_SHORT], verdicts=[False])
    state = run_post_pipeline("Friday challah", {}, "text", model=model)
    assert (state["attempts"], state["critic_passed"]) == (3, False)
    assert state["post"] == TOO_SHORT.model_dump()
    assert state["critic_feedback"]


def test_banned_words_fail_the_draft():
    model = FakeModel(drafts=[GOOD])
    state = run_post_pipeline("Friday challah", {"banned_words": ["golden"]}, "text", model=model)
    assert state["critic_passed"] is False
    assert any('banned word "golden"' in note for note in state["critic_feedback"])
