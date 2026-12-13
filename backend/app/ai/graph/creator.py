"""Creator node: turn Researcher output (+ optional RAG) into a TextPost."""

from __future__ import annotations

import os
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI

from app.ai.graph.builder import GraphState
from app.schemas.text_post import TextPostOutput

DEFAULT_CREATOR_TEMPERATURE = 0.7


def _creator_temperature() -> float:
    raw = os.getenv("CREATOR_TEMPERATURE")
    if raw is None or raw == "":
        return DEFAULT_CREATOR_TEMPERATURE
    return float(raw)


def build_creator_prompt(
    *,
    brief: str,
    goal: str,
    audience: str,
    angles: list[str],
    brand: dict[str, Any],
    rag_context: str = "",
) -> str:
    angles_block = "\n".join(f"- {a}" for a in angles) or "- (none)"
    # shortcut: empty rag_context until retrieve_top_k (#50) lands
    examples = rag_context.strip() or "(no past-post examples yet)"
    return (
        "Write one Instagram text post for this brand.\n"
        f"Brand tone: {brand.get('tone', '')}\n"
        f"Business type: {brand.get('business_type', '')}\n"
        f"Brief: {brief}\n"
        f"Goal: {goal}\n"
        f"Audience: {audience}\n"
        f"Angles:\n{angles_block}\n"
        f"Similar past posts:\n{examples}\n"
        "Return hook, body, and cta only."
    )


def creator_node(
    state: GraphState,
    *,
    model: Any | None = None,
) -> GraphState:
    prompt = build_creator_prompt(
        brief=state.get("brief") or "",
        goal=state.get("goal") or "",
        audience=state.get("audience") or "",
        angles=list(state.get("angles") or []),
        brand=state.get("brand") or {},
        rag_context=state.get("rag_context") or "",
    )
    temperature = state.get("creator_temperature")
    if temperature is None:
        temperature = _creator_temperature()

    # shortcut: injectable model so tests never need GEMINI_API_KEY
    llm = model or ChatGoogleGenerativeAI(
        model="gemini-2.0-flash",
        temperature=temperature,
        api_key=os.getenv("GEMINI_API_KEY"),
    )
    payload = llm.with_structured_output(TextPostOutput, include_raw=True).invoke(prompt)

    if isinstance(payload, dict) and "parsed" in payload:
        parsed: TextPostOutput = payload["parsed"]
        raw = payload.get("raw")
        raw_text = getattr(raw, "content", None) or str(raw)
    else:
        parsed = payload  # type: ignore[assignment]
        raw_text = parsed.model_dump_json()

    return {
        "text_post": parsed.model_dump(),
        "creator_raw_response": raw_text,
    }
