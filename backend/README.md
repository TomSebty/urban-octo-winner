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

## Run

```bash
uv run uvicorn app.main:app --reload
```

Check that the API is up at <http://localhost:8000/health> (no database needed),
and the database connection at <http://localhost:8000/health/db>.

## AI agents (Researcher → Creator)

There is **no HTTP generate route yet** (#57 / #58). Backend routes should call the
nodes in `app/ai/graph/` directly (keep HTTP thin).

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
| `brief` | API / caller | User request text |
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
    "brief": brief,
    "brand": {"tone": "...", "audience": "...", "business_type": "..."},
    "rag_context": "",  # wire retrieve_top_k later
}
state = {**state, **researcher_node(state)}
state = {**state, **creator_node(state)}
post = TextPostOutput.model_validate(state["text_post"])
# return post.model_dump() from your endpoint
```

Do not pass a real Gemini client from the route — nodes read `GEMINI_API_KEY`.
For unit tests, pass `model=...` into the node (see `tests/test_researcher_creator_flow.py`).

### See flow output locally

```bash
# mocked (prints Researcher + Creator results)
uv run pytest tests/test_researcher_creator_flow.py -s

# live Gemini (needs GEMINI_API_KEY in .env)
uv run python -c "
from dotenv import load_dotenv; load_dotenv()
from app.ai.graph import researcher_node, creator_node
import json
state = {
  'brief': 'Instagram post about Friday challah',
  'brand': {'tone': 'warm', 'audience': 'young parents', 'business_type': 'bakery'},
}
state = {**state, **researcher_node(state)}
print('RESEARCHER', json.dumps({k: state[k] for k in ('goal','audience','angles')}, indent=2, ensure_ascii=False))
state = {**state, **creator_node(state)}
print('CREATOR', json.dumps(state['text_post'], indent=2, ensure_ascii=False))
"
```


