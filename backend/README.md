# Backend

Python 3.11+ API and AI agents for BrandVoice.

## Install

From the repo root:

```bash
make install-backend
```

Or from `backend/`:

```bash
# with uv (recommended)
uv sync

# or with pip
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Verify

```bash
uv run python -c "import fastapi; print(fastapi.__version__)"
```

## Database

The API reads `DATABASE_URL` from the environment or from `backend/.env`
(copy `.env.example`). The default matches the local Postgres in
`infra/docker-compose.yml`:

```
postgresql+psycopg://app:app@localhost:5432/app
```

Routes get a per-request session via `SessionDep` (see `app/db/session.py`);
it is closed automatically when the request ends.

## Migrations (Alembic)

Schema changes are versioned with Alembic (`backend/alembic/`). Alembic uses
the same `DATABASE_URL` as the API, so start the database first
(`docker compose -f infra/docker-compose.yml up -d` from the repo root).

Run all commands from `backend/`.

Bring your database up to date (run this after every pull):

```bash
uv run alembic upgrade head
```

Add a table or column:

1. Create or edit a model in `app/models/` (`class User(SQLModel, table=True)`).
2. Import it in `app/models/__init__.py` so Alembic can see it.
3. Generate a migration, then **review the file** in `alembic/versions/`:

   ```bash
   uv run alembic revision --autogenerate -m "add user table"
   ```

4. Apply it with `uv run alembic upgrade head` and commit the migration file
   together with the model.

Other useful commands:

```bash
uv run alembic current        # revision the database is at
uv run alembic history        # list all migrations
uv run alembic downgrade -1   # undo the last migration
```

## First admin (one-time setup)

Sign-up can't create admins. Create the first one from the terminal, after `alembic upgrade head`:

```bash
uv run python -m app.cli create-admin admin@example.com
```

It asks for the password twice (hidden while you type; 8+ characters, at most 72 bytes).
It refuses an email that already exists, so it never turns an existing user into an admin.
Run it again only to add another admin.

## Run

```bash
uv run uvicorn app.main:app --reload
```

Check that the API is up at <http://localhost:8000/health> (no database needed),
and the database connection at <http://localhost:8000/health/db>.

## Past posts upload

Brand owners upload a CSV or Excel file of posts the brand already published
(`POST /brands/{brand_id}/ingest/csv`). The file format, limits and responses are in
[`docs/INGEST.md`](../docs/INGEST.md).

## AI agents (Researcher → Creator)

The full AI guide (RAG, Critic loop, all formats, AI edit, eval, how to test) is in
[`docs/AI.md`](../docs/AI.md). Routes call `run_post_pipeline` in `app/ai/graph/` (keep HTTP thin).

### Env

Copy `.env.example` → `.env` and set:

```env
GEMINI_API_KEY=...
# optional
# CREATOR_TEMPERATURE=0.7
```

Tests mock the model and do **not** need a key. Live calls do.

### State contract

Pass a dict (LangGraph `GraphState`). Important keys:

| Key | Who sets it | Meaning |
| --- | --- | --- |
| `brief` | API / caller | What the content is about (topic only) |
| `post_type` | API / caller | `text` \| `carousel` \| `image` \| `reel` (Creator supports **text** only for now) |
| `brand` | API / caller | `{"tone", "audience", "business_type"}` (dict until BrandProfile DB) |
| `goal`, `audience`, `angles` | Researcher | Plan for the post |
| `rag_context` | caller (optional) | Past-post examples string; empty is fine until RAG (#50) |
| `text_post` | Creator | `{"hook", "body", "cta"}` — see `TextPostOutput` |
| `creator_raw_response` | Creator | Raw model text for debug |

### Call pattern (route / service)

```python
from app.ai.graph import researcher_node, creator_node
from app.schemas.text_post import TextPostOutput

state = {
    "brief": "Friday challah for weekend family tables",
    "post_type": "text",
    "brand": {"tone": "...", "audience": "...", "business_type": "..."},
    "rag_context": "",  # wire retrieve_top_k later
}
state = {**state, **researcher_node(state)}
state = {**state, **creator_node(state)}
post = TextPostOutput.model_validate(state["text_post"])
# return post.model_dump() from your endpoint
```

Do not pass a real Gemini client from the route — nodes read `GEMINI_API_KEY`.
Optional: `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `GEMINI_TIMEOUT` (default `45` seconds),
`GEMINI_MAX_RETRIES` (default `0`), `GEMINI_PREFER_IPV4` (default on for Windows). Live calls abort if Google does not answer in time.
For unit tests, pass `model=...` into the node (see `tests/test_researcher_creator_flow.py`).

### See flow output locally

```bash
# mocked (prints Researcher + Creator results; same every run)
uv run pytest tests/test_researcher_creator_flow.py -s

# live Gemini (needs GEMINI_API_KEY in .env; output changes each run)
RUN_LIVE_GEMINI=1 uv run pytest tests/test_live_text_flow.py -s
```


