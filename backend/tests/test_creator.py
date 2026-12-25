import pytest
from pydantic import ValidationError

from app.ai.graph.creator import build_creator_prompt, creator_node
from app.schemas.post_formats import CarouselPostOutput, ImagePostOutput, ReelPostOutput
from app.schemas.text_post import TextPostOutput


def test_text_post_output_rejects_empty_hook():
    with pytest.raises(ValidationError):
        TextPostOutput(hook="", body="hello", cta="shop now")


def test_build_creator_prompt_includes_researcher_and_rag():
    prompt = build_creator_prompt(
        brief="Friday challah for weekend family tables",
        post_type="text",
        goal="pre-orders",
        audience="parents",
        angles=["warm kitchen", "Friday ritual"],
        brand={"tone": "cozy", "business_type": "bakery"},
        rag_context="Old post: Fresh loaves every Friday",
    )
    assert "Friday challah for weekend family tables" in prompt
    assert "Format: text" in prompt
    assert "pre-orders" in prompt
    assert "warm kitchen" in prompt
    assert "cozy" in prompt
    assert "Fresh loaves every Friday" in prompt


def test_build_creator_prompt_allows_empty_rag():
    prompt = build_creator_prompt(
        brief="x",
        post_type="text",
        goal="y",
        audience="z",
        angles=[],
        brand={},
        rag_context="",
    )
    assert "no past-post examples yet" in prompt


def test_creator_node_rejects_unknown_post_type():
    with pytest.raises(ValueError, match="Unknown post_type"):
        creator_node({"brief": "x", "post_type": "story"}, model=object())


@pytest.mark.parametrize(
    "post_type, schema, sample",
    [
        ("carousel", CarouselPostOutput, {"hook": "How challah is made", "slides": [{"headline": "Flour", "text": "We start at 5."}, {"headline": "Braid", "text": "Six strands."}], "cta": "Pre-order now"}),
        ("image", ImagePostOutput, {"image_prompt": "Golden challahs cooling on a rack", "caption": "Friday smells like this."}),
        ("reel", ReelPostOutput, {"hook": "Watch this braid", "scenes": ["Hands roll dough", "Six strands braided"], "caption": "Friday ritual."}),
    ],
)
def test_creator_uses_the_output_shape_of_each_format(post_type, schema, sample):
    seen = []

    class Model:
        def with_structured_output(self, s, include_raw=False):
            seen.append(s)
            return type("S", (), {"invoke": lambda self, prompt: seen.append(prompt) or {"parsed": s(**sample), "raw": None}})()

    out = creator_node({"brief": "Friday challah", "post_type": post_type, "brand": {}}, model=Model())

    assert seen[0] is schema
    assert f"Format: {post_type}" in seen[1]
    assert schema.model_validate(out["post"]).model_dump() == schema(**sample).model_dump()
    assert out["attempts"] == 1


def test_creator_prompt_includes_critic_feedback():
    prompt = build_creator_prompt(
        brief="x", post_type="text", goal="", audience="", angles=[], brand={},
        feedback=["body is 12 characters; write at least 40."],
    )
    assert "Fix these problems" in prompt
    assert "write at least 40" in prompt


class _FakeRaw:
    content = '{"hook":"H","body":"B","cta":"C"}'


class _FakeStructured:
    def invoke(self, _prompt: str):
        return {
            "parsed": TextPostOutput(
                hook="Stop scrolling — smell that?",
                body="Our Friday challah comes out golden at 7am.",
                cta="Order by Thursday for weekend pickup.",
            ),
            "raw": _FakeRaw(),
        }


class _FakeModel:
    def with_structured_output(self, _schema, include_raw: bool = False):
        assert include_raw is True
        return _FakeStructured()


def test_creator_node_fills_text_post_with_mocked_model():
    out = creator_node(
        {
            "brief": "Friday challah for weekend family tables",
            "post_type": "text",
            "goal": "drive pre-orders",
            "audience": "young parents",
            "angles": ["Friday ritual"],
            "brand": {"tone": "warm", "business_type": "bakery"},
            "rag_context": "",
        },
        model=_FakeModel(),
    )
    assert out["post"]["hook"].startswith("Stop scrolling")
    assert out["post"]["cta"]
    assert out["creator_raw_response"] == _FakeRaw.content
    TextPostOutput.model_validate(out["post"])
