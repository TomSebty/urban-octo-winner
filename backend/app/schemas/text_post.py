"""Structured contract for a standard text post (#54 / used by Creator #56)."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TextPostOutput(BaseModel):
    # Trim surrounding whitespace before the length checks, so blank text
    # like "   " fails min_length instead of counting as content.
    model_config = ConfigDict(str_strip_whitespace=True)

    hook: str = Field(min_length=1, max_length=200, description="Opening line that stops the scroll")
    body: str = Field(min_length=1, max_length=2200, description="Main post copy")
    cta: str = Field(min_length=1, max_length=200, description="Call to action")


def text_post_json_schema() -> dict[str, Any]:
    """JSON Schema of TextPostOutput (fields, types, min/max lengths)."""
    return TextPostOutput.model_json_schema()
