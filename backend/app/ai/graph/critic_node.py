"""Critic node (#74): deterministic rules first (#72, #73), then a Gemini quality check."""

from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import BaseModel, Field

from app.ai.critic import check_rules
from app.ai.graph.builder import GraphState
from app.ai.graph.llm import call_with_timeout, make_gemini

logger = logging.getLogger(__name__)


class CriticVerdict(BaseModel):
    passed: bool = Field(description="True if the post is ready to publish")
    notes: list[str] = Field(default_factory=list, description="What to fix; empty when passed")


def build_critic_prompt(post: dict, post_type: str, brand: dict[str, Any], brief: str) -> str:
    return (
        "You review social posts before a brand publishes them.\n"
        f"Brand tone: {brand.get('tone', '')}\n"
        f"Audience: {brand.get('audience', '')}\n"
        f"Brief: {brief}\n"
        f"Format: {post_type}\n"
        f"Post JSON:\n{json.dumps(post, ensure_ascii=False)}\n"
        "Rubric: (1) on-brief, (2) matches the brand tone, (3) clear and engaging for the audience, "
        "(4) no false claims or made-up prices or dates.\n"
        "Pass it only if all four hold. If it fails, list short, concrete fixes."
    )


def critic_node(state: GraphState, *, model: Any | None = None) -> GraphState:
    post = state.get("post") or {}
    post_type = state.get("post_type") or "text"
    brand = state.get("brand") or {}

    issues = check_rules(post, post_type, brand.get("banned_words") or [])
    if issues:
        # Skip the Gemini call: the draft gets rewritten anyway.
        passed, notes = False, [issue.message for issue in issues]
    else:
        llm = model or make_gemini(temperature=0)
        prompt = build_critic_prompt(post, post_type, brand, state.get("brief") or "")
        verdict: CriticVerdict = call_with_timeout(
            lambda: llm.with_structured_output(CriticVerdict).invoke(prompt)
        )
        passed, notes = verdict.passed, ([] if verdict.passed else verdict.notes)

    logger.info(
        "Critic attempt=%s passed=%s rule_issues=%s notes=%s",
        state.get("attempts"), passed, [i.code for i in issues], notes,
    )
    return {"critic_passed": passed, "critic_feedback": notes}
