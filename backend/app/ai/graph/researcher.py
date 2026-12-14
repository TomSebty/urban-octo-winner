"""Researcher node: turn a brief + brand into goal/audience/angles."""

from __future__ import annotations

import os
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

from app.ai.graph.builder import GraphState, PostType


class ResearcherOutput(BaseModel):
    goal: str = Field(description="What the content should achieve")
    audience: str = Field(description="Who the content is for")
    angles: list[str] = Field(description="2-5 short content angles")


def build_researcher_prompt(
    brief: str,
    brand: dict[str, Any],
    post_type: PostType = "text",
) -> str:
    tone = brand.get("tone", "")
    audience = brand.get("audience", "")
    business_type = brand.get("business_type", "")
    return (
        "You plan social content for a brand.\n"
        f"Format: {post_type}\n"
        f"Brand tone: {tone}\n"
        f"Brand audience: {audience}\n"
        f"Business type: {business_type}\n"
        f"Content brief: {brief}\n"
        "The brief describes the topic only; the format is given separately.\n"
        "Return the goal, the audience to speak to, and 2-5 short angles."
    )


def researcher_node(
    state: GraphState,
    *,
    model: Any | None = None,
) -> GraphState:
    brief = state.get("brief") or ""
    brand = state.get("brand") or {}
    post_type: PostType = state.get("post_type") or "text"
    prompt = build_researcher_prompt(brief, brand, post_type)

    # shortcut: injectable model so unit tests never need GEMINI_API_KEY
    llm = model or ChatGoogleGenerativeAI(
        model=os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
        temperature=0,
        api_key=os.getenv("GEMINI_API_KEY"),
    )
    result = llm.with_structured_output(ResearcherOutput).invoke(prompt)
    return {
        "goal": result.goal,
        "audience": result.audience,
        "angles": list(result.angles),
    }
