"""Creator node: turn Researcher output (+ RAG examples, + critic feedback) into a post.

The output shape depends on post_type (#66): text, carousel, image or reel.
"""

from __future__ import annotations

import os
from typing import Any

from app.ai.graph.builder import GraphState, PostType
from app.ai.graph.llm import call_with_timeout, make_gemini
from app.schemas.post_formats import OUTPUT_MODELS

DEFAULT_CREATOR_TEMPERATURE = 0.7

FORMAT_INSTRUCTIONS: dict[str, str] = {
    "text": "One Instagram caption-style post. Return hook, body and cta.",
    "carousel": "A swipeable Instagram carousel of 3-7 slides. Return a cover hook, "
    "slides (each with a short headline and text) and a cta for the last slide.",
    "image": "One Instagram image post. Return image_prompt (what the photo or graphic should show, "
    "for a designer or image model), caption, and an optional cta.",
    "reel": "A 15-30 second Instagram reel. Return the hook for the first 3 seconds, "
    "scenes (a shot-by-shot script, 3-6 lines), caption, and an optional cta.",
}


def _creator_temperature() -> float:
    raw = os.getenv("CREATOR_TEMPERATURE")
    if raw is None or raw == "":
        return DEFAULT_CREATOR_TEMPERATURE
    return float(raw)


def build_creator_prompt(
    *,
    brief: str,
    post_type: PostType,
    goal: str,
    audience: str,
    angles: list[str],
    brand: dict[str, Any],
    rag_context: str = "",
    feedback: list[str] | None = None,
) -> str:
    angles_block = "\n".join(f"- {a}" for a in angles) or "- (none)"
    examples = rag_context.strip() or "(no past-post examples yet)"
    prompt = (
        "Write social content for this brand.\n"
        f"Format: {post_type}. {FORMAT_INSTRUCTIONS[post_type]}\n"
        f"Brand tone: {brand.get('tone', '')}\n"
        f"Business type: {brand.get('business_type', '')}\n"
        f"Content brief: {brief}\n"
        f"Goal: {goal}\n"
        f"Audience: {audience}\n"
        f"Angles:\n{angles_block}\n"
        f"Similar past posts (match their voice and style, do not copy them):\n{examples}\n"
    )
    if feedback:
        fixes = "\n".join(f"- {note}" for note in feedback)
        prompt += f"A reviewer rejected the previous draft. Fix these problems:\n{fixes}\n"
    return prompt


def creator_node(
    state: GraphState,
    *,
    model: Any | None = None,
) -> GraphState:
    post_type: PostType = state.get("post_type") or "text"
    if post_type not in OUTPUT_MODELS:
        raise ValueError(f"Unknown post_type {post_type!r}")

    prompt = build_creator_prompt(
        brief=state.get("brief") or "",
        post_type=post_type,
        goal=state.get("goal") or "",
        audience=state.get("audience") or "",
        angles=list(state.get("angles") or []),
        brand=state.get("brand") or {},
        rag_context=state.get("rag_context") or "",
        feedback=state.get("critic_feedback") or None,
    )
    temperature = state.get("creator_temperature")
    if temperature is None:
        temperature = _creator_temperature()

    # shortcut: injectable model so unit tests never need GEMINI_API_KEY
    llm = model or make_gemini(temperature=temperature)
    structured = llm.with_structured_output(OUTPUT_MODELS[post_type], include_raw=True)
    payload = call_with_timeout(lambda: structured.invoke(prompt))

    if isinstance(payload, dict) and "parsed" in payload:
        parsed = payload["parsed"]
        raw = payload.get("raw")
        raw_text = getattr(raw, "content", None) or str(raw)
    else:
        parsed = payload
        raw_text = parsed.model_dump_json()

    return {
        "post": parsed.model_dump(),
        "creator_raw_response": raw_text,
        "attempts": (state.get("attempts") or 0) + 1,
    }
