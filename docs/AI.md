# AI: how BrandVoice writes posts

This guide explains what the AI part of the backend does, how it works, and how to check that it works.

## What was built

- **RAG (brand memory).** When past posts are uploaded, they get embedded with Gemini and stored in Postgres (pgvector). On every generation, the 5 past posts closest to the brief are given to the Creator as examples, so the new post sounds like the brand.
- **All four formats.** The same pipeline writes `text`, `carousel`, `image` and `reel` posts. Each format has its own strict JSON shape.
- **A Critic with a retry loop.** Every draft is checked first by fixed rules (length per field, a call to action, banned words) and then by a Gemini review. A failed draft goes back to the Creator with the reasons, up to 2 more times.
- **AI edit.** A draft can be rewritten with a quick action (shorter, more formal, more casual, add emojis) or a custom instruction. The JSON shape stays the same.
- **Learning from edits.** When a user deletes words from an AI draft, those words are offered to the owner as banned-word candidates. Nothing is banned until the owner saves it.
- **Image stub.** An endpoint that will produce an image for image posts. Today it returns a placeholder URL, and it is off by default.
- **Eval.** 30 fixed briefs, a single-prompt baseline, and a script that runs both, scores them with a Gemini judge and writes JSON and CSV results.
- **Tracing.** Every pipeline run can show up in LangSmith.

## How it works

```mermaid
flowchart LR
    U[POST /brands/id/generate] --> R[build_rag_context: top 5 similar past posts]
    R --> Re[Researcher: goal, audience, angles]
    Re --> C[Creator: post JSON for the format]
    C --> K{Critic}
    K -- rules or review fail, attempts <= 2 --> C
    K -- passed, or 3rd failure --> S[Save post: approved if owner, else draft]
```

1. **Upload.** `POST /brands/{id}/ingest/csv` saves the past posts ([format](INGEST.md)). It then embeds the new posts in the background (`embed_missing_past_posts`). If Gemini is down, the upload still succeeds and you can embed later with `python -m app.cli embed-posts <brand_id>`.
2. **Retrieve.** `build_rag_context` embeds the brief and finds the closest posts by cosine distance. A brand without vectors gets an empty context, and no Gemini call is made for it.
3. **Researcher.** Turns the brief into a goal, an audience and angles.
4. **Creator.** Writes the post using the format's output model (`app/schemas/post_formats.py`), the brand profile and the examples. On a retry it also gets the Critic's notes.
5. **Critic.** `check_rules` (`app/ai/critic.py`) runs first and makes no LLM call. If a rule fails, the draft goes straight back to the Creator. If all rules pass, Gemini reviews the draft against a 4-point rubric: on brief, on tone, clear, and no invented facts.
6. **Result.** After a pass, or after the third failed attempt, the last draft is saved. The response includes `critic_passed`, `critic_feedback` and `attempts`, so the UI can show that a post did not fully pass.

Rule limits (characters):

| Format | Fields checked | CTA required |
|---|---|---|
| text | hook 10-200, body 40-2200, cta 5-200 | yes |
| carousel | hook 10-200, each slide text 10-400, cta 5-200 | yes |
| image | image_prompt 20-1000, caption 20-2200 | no |
| reel | hook 5-200, each scene 10-400, caption 20-2200 | no |

### Endpoints

| Endpoint | Who | What |
|---|---|---|
| `POST /brands/{id}/generate` | brand members | `{"brief", "format"}` → saved post + critic result |
| `POST /brands/{id}/generate/text` | brand members | old text-only route, kept for the current frontend |
| `POST /posts/{id}/edit-ai` | author or owner, draft/rejected only | `{"action": "shorter"\|"more_formal"\|"more_casual"\|"add_emojis"\|"custom", "custom_prompt"}` |
| `POST /brands/{id}/banned-words/suggestions` | owner | `{"before": {...}, "after": {...}}` → `{"suggestions": [...]}`; save them with `PUT /brands/{id}/profile` |
| `POST /posts/{id}/generate-image` | brand members, image posts | 501 unless `IMAGE_GENERATION_ENABLED=true`, then a placeholder URL |

A Gemini timeout returns 504, and in that case nothing is saved.

## How to test it

### 1. Unit tests (no API key, no database, about 20 s)

```bash
cd backend
uv run pytest                      # whole suite
uv run pytest tests/test_graph_state.py tests/test_critic.py tests/test_creator.py tests/test_rag.py tests/test_ai_extras.py
```

Gemini is faked in these tests. They cover the retry loop (pass, retry then pass, exit after the third failure), each format's shape, rule edge cases, RAG ranking, AI edit, edit learning, the baseline, the eval runner and every new endpoint.

### 2. Live, end to end (needs `GEMINI_API_KEY` in `backend/.env`)

```bash
docker compose -f infra/docker-compose.yml up -d     # Postgres with pgvector
cd backend
uv run alembic upgrade head
uv run python -m scripts.seed_demo                   # demo brand + 6 past posts
uv run python -m app.cli embed-posts 1               # embed them (use the brand id it printed)
uv run uvicorn app.main:app --reload
```

Open <http://localhost:8000/docs> and do the following:

1. `POST /auth/login` as `owner@demo.brandvoice` / `demo-pass-123`, then click **Authorize** and paste the token.
2. `POST /brands/1/generate` with `{"brief": "Friday challah for the weekend", "format": "carousel"}`. Expect 201, a carousel JSON, and `critic_passed`.
3. In the server log, look for `RAG brand=1 past_post_ids=[...]` (the examples used) and `Critic attempt=...` lines.
4. `POST /posts/{id}/edit-ai` with `{"action": "shorter"}` on that post.
5. Upload a CSV on `POST /brands/1/ingest/csv`. The new rows are embedded automatically.

Quick live check of the graph alone: `RUN_LIVE_GEMINI=1 uv run pytest tests/test_live_text_flow.py -s`.

A short live report with real inputs/outputs: [`GEMINI_LIVE_SMOKE_REPORT.md`](GEMINI_LIVE_SMOKE_REPORT.md) (regenerate with `uv run python -m eval.smoke_live`).

**Local Docker + UI:** [`DOCKER_LOCAL.md`](DOCKER_LOCAL.md).

### 3. Baseline and eval

```bash
uv run python -m app.ai.baseline "Friday challah" --format text --tone warm   # one prompt, prints post + latency + tokens
EVAL_LIMIT=3 uv run python -m eval.run_eval                                   # quick smoke run
uv run python -m eval.run_eval                                                # all 30 briefs x 2 arms
```

Results are written to `backend/eval/results/<time>.json` (every output) and `.csv` (one row per brief per arm: relevancy, faithfulness, brand_voice 1-5, rules_passed, critic_passed, attempts, latency_ms). The summary printed at the end compares the pipeline arm against the baseline arm. A full run makes about 200 Gemini calls. On the free tier, use `EVAL_LIMIT` or `EVAL_ARMS=pipeline`.

To extend the dataset, add entries to `backend/eval/prompts.json` (`id`, `format`, `brief`) and bump `version` whenever you change existing ones, so old results stay comparable. The demo brand and its past posts are in the same file, and RAG runs on them in memory, so no database is needed.

### 4. LangSmith (optional)

Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `backend/.env`. Every run then appears at <https://smith.langchain.com> as `brandvoice_post`, tagged with the format, and shows each node's prompt, output and latency.

## Notes and limits

- **#98 scoring:** the issue suggested Ragas or DeepEval. I used a small Gemini judge (`eval/run_eval.py: judge`) instead, to avoid a heavy dependency. It scores relevancy, faithfulness and brand voice from 1 to 5.
- **#109:** there is no manual-edit endpoint yet (#118), so suggestions come from a before/after pair the frontend sends. The owner confirms them by saving the profile.
- **#113:** this is a stub only. A real image model plugs into `generate_image` in `app/routes/posts.py`.
- **Frontend:** the frontend still calls `/generate/text`. Switching it to `/generate` with a format picker is frontend work.

## Tasks worked on

- RAG: #43 (pgvector `post_embeddings` table), #47 (embed past posts), #48 (embed automatically after upload), #50 (`retrieve_top_k`), #51 (few-shot examples in the Creator prompt)
- Pipeline: #55 (Researcher), #56 (Creator), #57 (graph wiring), the Gemini timeout and retry fix, #66 (carousel, image and reel formats), #73 (length and CTA rules), #74 (Critic node), #75 (Critic retry loop)
- Editing: #77 (`POST /posts/{id}/edit-ai`), #78 (edit prompts per format), #109 (banned-word suggestions from edits)
- Eval and ops: #95 (30-brief dataset), #96 (baseline), #97 (eval runner), #98 (LLM-judge scores), #110 (LangSmith tracing), #113 (image generation stub)
- Upload past posts: the endpoint already existed (#180), so only the embedding hook (#48) was added.
