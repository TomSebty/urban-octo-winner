import json

import pytest
from pydantic import ValidationError

from app.schemas import TextPostOutput, text_post_json_schema

VALID = {"hook": "Smell that?", "body": "Challah at 7am.", "cta": "Order by Thursday."}
LIMITS = {"hook": 200, "body": 2200, "cta": 200}


def test_valid_post_is_accepted():
    assert TextPostOutput.model_validate(VALID).model_dump() == VALID


def test_surrounding_whitespace_is_trimmed():
    post = TextPostOutput(hook="  Smell that? ", body="\nChallah at 7am.\n", cta=" Order ")
    assert (post.hook, post.body, post.cta) == ("Smell that?", "Challah at 7am.", "Order")


@pytest.mark.parametrize("field", LIMITS)
def test_text_at_max_length_is_accepted(field):
    TextPostOutput.model_validate({**VALID, field: "x" * LIMITS[field]})


@pytest.mark.parametrize("field", LIMITS)
@pytest.mark.parametrize("value", ["", "   ", "\n\t"])
def test_empty_or_blank_field_is_rejected(field, value):
    with pytest.raises(ValidationError) as exc:
        TextPostOutput.model_validate({**VALID, field: value})
    assert exc.value.errors()[0]["loc"] == (field,)
    assert exc.value.errors()[0]["type"] == "string_too_short"


@pytest.mark.parametrize("field", LIMITS)
def test_too_long_field_is_rejected(field):
    with pytest.raises(ValidationError) as exc:
        TextPostOutput.model_validate({**VALID, field: "x" * (LIMITS[field] + 1)})
    assert exc.value.errors()[0]["loc"] == (field,)
    assert exc.value.errors()[0]["type"] == "string_too_long"


@pytest.mark.parametrize("field", LIMITS)
def test_missing_field_is_rejected(field):
    data = {k: v for k, v in VALID.items() if k != field}
    with pytest.raises(ValidationError) as exc:
        TextPostOutput.model_validate(data)
    assert exc.value.errors()[0]["type"] == "missing"


@pytest.mark.parametrize("value", [123, None, ["a"], {"text": "a"}])
def test_non_string_field_is_rejected(value):
    with pytest.raises(ValidationError):
        TextPostOutput.model_validate({**VALID, "hook": value})


@pytest.mark.parametrize(
    "raw",
    [
        '{"hook": "Smell that?", "body": "Challah at 7am.", "cta": ',  # truncated
        "not json at all",
        '["Smell that?", "Challah at 7am.", "Order by Thursday."]',  # wrong shape
        '{"hook": "", "body": "Challah at 7am.", "cta": "Order"}',  # valid JSON, invalid post
    ],
)
def test_invalid_json_is_rejected(raw):
    with pytest.raises(ValidationError):
        TextPostOutput.model_validate_json(raw)


def test_valid_json_is_accepted():
    assert TextPostOutput.model_validate_json(json.dumps(VALID)).model_dump() == VALID


def test_json_schema_export():
    schema = text_post_json_schema()

    assert schema["type"] == "object"
    assert sorted(schema["required"]) == ["body", "cta", "hook"]
    for field, max_length in LIMITS.items():
        prop = schema["properties"][field]
        assert prop["type"] == "string"
        assert prop["minLength"] == 1
        assert prop["maxLength"] == max_length
        assert prop["description"]
    json.dumps(schema)  # serializable as-is
