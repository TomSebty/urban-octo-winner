"""Structured contract for a standard text post (#54 / used by Creator #56)."""

from pydantic import BaseModel, Field


class TextPostOutput(BaseModel):
    hook: str = Field(min_length=1, max_length=200, description="Opening line that stops the scroll")
    body: str = Field(min_length=1, max_length=2200, description="Main post copy")
    cta: str = Field(min_length=1, max_length=200, description="Call to action")
