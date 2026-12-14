"""Live Gemini text flow. Opt-in only.

  RUN_LIVE_GEMINI=1 py -3.10 -m uv run pytest tests/test_live_text_flow.py -s
"""

from __future__ import annotations

import json
import os
import time

import pytest
from dotenv import load_dotenv

from app.ai.graph import creator_node, researcher_node
from app.schemas.text_post import TextPostOutput

load_dotenv()
# Avoid LangSmith trying to phone home during local live runs.
os.environ.setdefault("LANGCHAIN_TRACING_V2", "false")


@pytest.mark.integration
def test_live_researcher_then_creator_text_post():
    if os.getenv("RUN_LIVE_GEMINI") != "1":
        pytest.skip("Set RUN_LIVE_GEMINI=1 to call Gemini")
    if not os.getenv("GEMINI_API_KEY"):
        pytest.skip("GEMINI_API_KEY not set")

    state: dict = {
        "brief": "Friday challah that makes the whole house smell like Shabbat morning",
        "post_type": "text",
        "brand": {
            "tone": "warm and homey",
            "audience": "young parents",
            "business_type": "neighborhood bakery",
        },
        "rag_context": "",
    }

    print("\ncalling researcher (timeout ~30s)...", flush=True)
    t0 = time.perf_counter()
    state = {**state, **researcher_node(state)}
    print(f"researcher done in {time.perf_counter() - t0:.1f}s", flush=True)
    print(
        "\nLIVE RESEARCHER\n"
        + json.dumps(
            {k: state[k] for k in ("brief", "post_type", "goal", "audience", "angles")},
            indent=2,
            ensure_ascii=False,
        ),
        flush=True,
    )

    print("\ncalling creator (timeout ~30s)...", flush=True)
    t1 = time.perf_counter()
    state = {**state, **creator_node(state)}
    print(f"creator done in {time.perf_counter() - t1:.1f}s", flush=True)
    print(
        "\nLIVE CREATOR\n"
        + json.dumps(state["text_post"], indent=2, ensure_ascii=False),
        flush=True,
    )

    assert state["post_type"] == "text"
    assert state["goal"]
    assert state["angles"]
    TextPostOutput.model_validate(state["text_post"])
