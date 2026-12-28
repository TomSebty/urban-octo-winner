"""Eval harness (#97, #98): run eval/prompts.json through the full pipeline and the baseline, then score both.

    uv run python -m eval.run_eval                         # 30 prompts x 2 arms (~150+ Gemini calls)
    EVAL_LIMIT=3 uv run python -m eval.run_eval            # quick smoke run
    EVAL_ARMS=pipeline uv run python -m eval.run_eval      # one arm only

Writes eval/results/<timestamp>.json (every output) and <timestamp>.csv (one row of scores per prompt per arm).
RAG runs in memory on the brand's past_posts from prompts.json, so no database is needed.
"""

from __future__ import annotations

import csv
import json
import os
import time
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Any

from pydantic import BaseModel, Field

from app.ai.baseline import generate_baseline
from app.ai.critic import check_rules
from app.ai.graph.builder import run_post_pipeline
from app.ai.graph.llm import call_with_timeout, make_gemini
from app.services.embedding_service import embed_query, embed_texts
from app.services.retrieval import RetrievedPost, _cosine_distance, format_few_shot

ROOT = Path(__file__).parent
ARMS = ("pipeline", "baseline")
CSV_FIELDS = [
    "id", "format", "arm", "relevancy", "faithfulness", "brand_voice",
    "rules_passed", "critic_passed", "attempts", "latency_ms", "error",
]


class Scores(BaseModel):
    """LLM-as-judge scores, 1 (bad) to 5 (great)."""

    relevancy: int = Field(ge=1, le=5, description="How well the post answers the brief")
    faithfulness: int = Field(ge=1, le=5, description="Only facts from the brief and brand; no invented prices, dates or claims")
    brand_voice: int = Field(ge=1, le=5, description="Matches the brand tone and audience")


def judge(brief: str, post: dict, post_type: str, brand: dict, *, model: Any | None = None) -> Scores:
    prompt = (
        "Score this social media post from 1 (bad) to 5 (great) on relevancy, faithfulness and brand_voice.\n"
        f"Brand: {brand.get('business_type')}, tone: {brand.get('tone')}, audience: {brand.get('audience')}\n"
        f"Brief: {brief}\nFormat: {post_type}\nPost JSON:\n{json.dumps(post, ensure_ascii=False)}"
    )
    llm = model or make_gemini(temperature=0)
    return call_with_timeout(lambda: llm.with_structured_output(Scores).invoke(prompt))


def rag_context(brief: str, past_posts: list[str], vectors: list[list[float]], *, embedder: Any | None = None) -> str:
    query = embed_query(brief, embedder=embedder)
    ranked = sorted(
        (RetrievedPost(id=i, text=t, distance=_cosine_distance(v, query)) for i, (t, v) in enumerate(zip(past_posts, vectors))),
        key=lambda p: p.distance,
    )
    return format_few_shot(ranked[:5])


def run(
    *,
    limit: int | None = None,
    arms: tuple[str, ...] = ARMS,
    model: Any | None = None,
    judge_model: Any | None = None,
    embedder: Any | None = None,
    out_dir: Path = ROOT / "results",
) -> Path:
    """Run the eval and return the path of the JSON results file."""
    data = json.loads((ROOT / "prompts.json").read_text(encoding="utf-8"))
    brand, prompts = data["brand"], data["prompts"][:limit]
    past = brand["past_posts"]
    vectors = embed_texts(past, task_type="RETRIEVAL_DOCUMENT", embedder=embedder) if "pipeline" in arms else []

    results: list[dict[str, Any]] = []
    for item in prompts:
        brief, post_type = item["brief"], item["format"]
        for arm in arms:
            record: dict[str, Any] = {"id": item["id"], "format": post_type, "arm": arm, "brief": brief, "error": None}
            started = time.perf_counter()
            try:
                if arm == "pipeline":
                    context = rag_context(brief, past, vectors, embedder=embedder)
                    state = run_post_pipeline(brief, brand, post_type, rag_context=context, model=model)
                    record |= {"post": state["post"], "critic_passed": state.get("critic_passed"), "attempts": state.get("attempts")}
                else:
                    out = generate_baseline(brief, brand, post_type, model=model)
                    record |= {"post": out["post"], "usage": out["usage"]}
                record["rule_issues"] = [i.model_dump() for i in check_rules(record["post"], post_type, brand["banned_words"])]
                record["scores"] = judge(brief, record["post"], post_type, brand, model=judge_model or model).model_dump()
            except Exception as exc:  # noqa: BLE001 - one bad prompt must not lose the whole run
                record["error"] = f"{type(exc).__name__}: {exc}"
            record["latency_ms"] = round((time.perf_counter() - started) * 1000)
            results.append(record)
            print(f"#{item['id']} {post_type} {arm}: {record.get('scores') or record['error']}", flush=True)

    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    json_path = out_dir / f"{stamp}.json"
    json_path.write_text(json.dumps({"version": data["version"], "results": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out_dir / f"{stamp}.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in results:
            writer.writerow({
                **{k: r.get(k) for k in ("id", "format", "arm", "critic_passed", "attempts", "latency_ms", "error")},
                **(r.get("scores") or {}),
                "rules_passed": None if r["error"] else not r["rule_issues"],
            })
    _print_summary(results)
    return json_path


def _print_summary(results: list[dict[str, Any]]) -> None:
    for arm in sorted({r["arm"] for r in results}):
        ok = [r for r in results if r["arm"] == arm and not r["error"]]
        if not ok:
            print(f"{arm}: no successful runs")
            continue
        avg = {k: round(mean(r["scores"][k] for r in ok), 2) for k in ("relevancy", "faithfulness", "brand_voice")}
        rules = sum(not r["rule_issues"] for r in ok)
        print(f"{arm}: {len(ok)} ok, rules passed {rules}/{len(ok)}, avg {avg}")


if __name__ == "__main__":
    limit = os.getenv("EVAL_LIMIT")
    arms = tuple(a.strip() for a in os.getenv("EVAL_ARMS", ",".join(ARMS)).split(",") if a.strip())
    print(f"Results: {run(limit=int(limit) if limit else None, arms=arms)}")
