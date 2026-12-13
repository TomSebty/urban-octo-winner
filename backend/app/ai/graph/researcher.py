"""Researcher node: turn a brief + brand into goal/audience/angles."""

from __future__ import annotations

import os
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, Field

from app.ai.graph.builder import GraphState


class ResearcherOutput(BaseModel):
    goal: str = Field(description="What the content should achieve")
    audience: str = Field(description="Who the content is for")
    angles: list[str] = Field(description="2-5 short content angles")


def build_researcher_prompt(brief: str, brand: dict[str, Any]) -> str:
    tone = brand.get("tone", "")
    audience = brand.get("audience", "")
    business_type = brand.get("business_type", "")
    return (
        "You plan social content for a brand.\n"
        f"Brand tone: {tone}\n"
        f"Brand audience: {audience}\n"
        f"Business type: {business_type}\n"
        f"Brief: {brief}\n"
        "Return the goal, the audience to speak to, and 2-5 short angles."
    )


def researcher_node(
    state: GraphState,
    *,
    model: Any | None = None,
) -> GraphState:
    brief = state.get("brief") or ""
    brand = state.get("brand") or {}
    prompt = build_researcher_prompt(brief, brand)

    # shortcut: injectable model so tests never need GEMINI_API_KEY
    llm = model or ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        temperature=0,
        api_key=os.getenv("GEMINI_API_KEY"),
    )
    result = llm.with_structured_output(ResearcherOutput).invoke(prompt)
    return {
        "goal": result.goal,
        "audience": result.audience,
        "angles": list(result.angles),
    }
