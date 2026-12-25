"""AI edit (#78), edit learning (#109), baseline (#96) and the eval harness (#97, #98), all with fake models."""

import csv
import json

import pytest

from app.ai.baseline import generate_baseline
from app.ai.edit import QUICK_ACTIONS, build_edit_prompt, edit_post
from app.ai.edit_learning import suggest_banned_words
from app.ai.graph.critic_node import CriticVerdict
from app.ai.graph.researcher import ResearcherOutput
from app.schemas.post_formats import OUTPUT_MODELS

SAMPLES = {
    "text": {"hook": "Smell that? Friday is here.", "body": "Our challah comes out golden at 7am, still warm for Shabbat.", "cta": "Order by Thursday."},
    "carousel": {"hook": "How our challah is made", "slides": [{"headline": "Flour", "text": "We start at 5am."}, {"headline": "Braid", "text": "Six strands, by hand."}], "cta": "Pre-order now"},
    "image": {"image_prompt": "Golden challahs cooling on a wooden rack", "caption": "Friday smells like this. See you at 7."},
    "reel": {"hook": "Watch this braid", "scenes": ["Hands roll the dough", "Six strands braided fast"], "caption": "The Friday ritual, in 30 seconds."},
}


class Usage:
    usage_metadata = {"input_tokens": 12, "output_tokens": 34}


class FakeGemini:
    """Answers every structured call with a valid sample for the requested schema."""

    def __init__(self):
        self.prompts = []

    def with_structured_output(self, schema, include_raw=False):
        fake = self

        class Structured:
            def invoke(self, prompt):
                fake.prompts.append(prompt)
                if schema is ResearcherOutput:
                    return ResearcherOutput(goal="orders", audience="parents", angles=["ritual"])
                if schema is CriticVerdict:
                    return CriticVerdict(passed=True)
                if schema.__name__ == "Scores":
                    return schema(relevancy=4, faithfulness=5, brand_voice=4)
                post_type = next(k for k, v in OUTPUT_MODELS.items() if v is schema)
                parsed = schema(**SAMPLES[post_type])
                return {"parsed": parsed, "raw": Usage()} if include_raw else parsed

        return Structured()


class FakeEmbedder:
    def embed_documents(self, texts, **_):
        return [[float(len(t) % 7), 1.0] for t in texts]

    def embed_query(self, text, **_):
        return [1.0, 1.0]


@pytest.mark.parametrize("post_type", list(OUTPUT_MODELS))
def test_edit_post_returns_the_same_schema(post_type):
    model = FakeGemini()
    out = edit_post(SAMPLES[post_type], post_type, QUICK_ACTIONS["shorter"], {"tone": "warm"}, model=model)
    assert OUTPUT_MODELS[post_type].model_validate(out)
    assert "cut at least a third" in model.prompts[0]
    assert "warm" in model.prompts[0]


def test_edit_prompt_embeds_the_current_post():
    prompt = build_edit_prompt(SAMPLES["text"], "text", "Make it rhyme")
    assert "Make it rhyme" in prompt and "Smell that?" in prompt and "$" not in prompt


def test_suggest_banned_words_lists_removed_words_most_removed_first():
    before = {"hook": "Cheap cheap bread!", "body": "Super cheap and super fresh. Sale today.", "cta": "Buy"}
    after = {"hook": "Fresh bread!", "body": "Fresh today.", "cta": "Buy"}
    assert suggest_banned_words(before, after) == ["cheap", "super", "and", "sale"]
    assert suggest_banned_words(before, after, already_banned=["Sale", "and"]) == ["cheap", "super"]


def test_suggest_banned_words_ignores_short_words_and_added_text():
    assert suggest_banned_words({"body": "a an to 2025"}, {"body": "brand new words"}) == []


@pytest.mark.parametrize("post_type", list(OUTPUT_MODELS))
def test_baseline_makes_one_call_and_reports_usage(post_type):
    model = FakeGemini()
    out = generate_baseline("Friday challah", {"tone": "warm"}, post_type, model=model)
    assert out["post"] == OUTPUT_MODELS[post_type](**SAMPLES[post_type]).model_dump()
    assert out["usage"] == {"input_tokens": 12, "output_tokens": 34}
    assert len(model.prompts) == 1 and "warm" in model.prompts[0]


def test_eval_dataset_has_30_prompts_in_every_format():
    from eval.run_eval import ROOT

    data = json.loads((ROOT / "prompts.json").read_text(encoding="utf-8"))
    assert data["version"] >= 1 and len(data["prompts"]) == 30
    assert {p["format"] for p in data["prompts"]} == set(OUTPUT_MODELS)
    assert len({p["id"] for p in data["prompts"]}) == 30


def test_eval_runs_both_arms_and_writes_json_and_csv(tmp_path):
    from eval.run_eval import run

    path = run(limit=4, model=FakeGemini(), embedder=FakeEmbedder(), out_dir=tmp_path)

    results = json.loads(path.read_text(encoding="utf-8"))["results"]
    assert len(results) == 8 and not [r for r in results if r["error"]]
    assert {r["arm"] for r in results} == {"pipeline", "baseline"}
    rows = list(csv.DictReader(path.with_suffix(".csv").open(encoding="utf-8")))
    assert len(rows) == 8
    assert rows[0]["relevancy"] == "4" and rows[0]["faithfulness"] == "5"
