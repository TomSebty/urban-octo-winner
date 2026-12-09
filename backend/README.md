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

## Run

```bash
uv run uvicorn app.main:app --reload
```

Check the database connection at <http://localhost:8000/health/db>.

## Test

```bash
uv run pytest
```

Tests use a temporary SQLite database, so Postgres doesn't need to be running.
