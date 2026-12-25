"""Naive baseline (#96): one Gemini prompt, no Researcher, no RAG, no Critic. The comparison arm for eval.

    uv run python -m app.ai.baseline "Friday challah" --format text --tone "warm"
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from typing import Any

from app.ai.graph.llm import call_with_timeout, make_gemini
from app.schemas.post_formats import OUTPUT_MODELS

logger = logging.getLogger(__name__)


def build_baseline_prompt(brief: str, post_type: str, brand: dict[str, Any]) -> str:
    return (
        f"Write one Instagram {post_type} post for a {brand.get('business_type') or 'business'} "
        f"in a {brand.get('tone') or 'friendly'} tone about: {brief}"
    )


def generate_baseline(brief: str, brand: dict[str, Any] | None = None, post_type: str = "text", *, model: Any | None = None) -> dict:
    """Returns {"post", "latency_ms", "usage"}. usage is Gemini's token counts ({} if unknown)."""
    prompt = build_baseline_prompt(brief, post_type, brand or {})
    llm = model or make_gemini(temperature=0.7)
    structured = llm.with_structured_output(OUTPUT_MODELS[post_type], include_raw=True)
    started = time.perf_counter()
    payload = call_with_timeout(lambda: structured.invoke(prompt))
    latency_ms = round((time.perf_counter() - started) * 1000)
    usage = getattr(payload.get("raw"), "usage_metadata", None) or {}
    logger.info("Baseline %s post in %sms, usage=%s", post_type, latency_ms, usage)
    return {"post": payload["parsed"].model_dump(), "latency_ms": latency_ms, "usage": dict(usage)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.ai.baseline", description="Single-prompt baseline generator.")
    parser.add_argument("brief")
    parser.add_argument("--format", default="text", choices=list(OUTPUT_MODELS))
    parser.add_argument("--tone", default="")
    parser.add_argument("--business-type", default="")
    args = parser.parse_args(argv)
    result = generate_baseline(args.brief, {"tone": args.tone, "business_type": args.business_type}, args.format)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
