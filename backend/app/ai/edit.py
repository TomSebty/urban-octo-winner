"""AI edits of an existing post (#78): one prompt template per format in prompts/edit/.

    new_body = edit_post(post.body_json, "text", QUICK_ACTIONS["shorter"], {"tone": "warm"})

The result is validated against the same output model as generation, so the JSON shape never changes.
"""

from __future__ import annotations

import json
from pathlib import Path
from string import Template
from typing import Any

from app.ai.graph.llm import call_with_timeout, make_gemini
from app.schemas.post_formats import OUTPUT_MODELS

PROMPTS_DIR = Path(__file__).parent / "prompts" / "edit"
EDIT_TEMPERATURE = 0.2  # low: edit what was asked, don't reinvent the post

QUICK_ACTIONS = {
    "shorter": "Make it noticeably shorter: cut at least a third of the words, keep the key message.",
    "more_formal": "Make the wording more formal and professional.",
    "more_casual": "Make the wording more casual and friendly.",
    "add_emojis": "Add a few fitting emojis. Do not change the words.",
}


def build_edit_prompt(post: dict, post_type: str, instruction: str, brand: dict[str, Any] | None = None) -> str:
    template = Template((PROMPTS_DIR / f"{post_type}.txt").read_text(encoding="utf-8"))
    return template.substitute(
        tone=(brand or {}).get("tone") or "(not set)",
        instruction=instruction,
        post_json=json.dumps(post, ensure_ascii=False, indent=2),
    )


def edit_post(
    post: dict, post_type: str, instruction: str, brand: dict[str, Any] | None = None, *, model: Any | None = None
) -> dict:
    prompt = build_edit_prompt(post, post_type, instruction, brand)
    llm = model or make_gemini(temperature=EDIT_TEMPERATURE)
    result = call_with_timeout(lambda: llm.with_structured_output(OUTPUT_MODELS[post_type]).invoke(prompt))
    return result.model_dump()
