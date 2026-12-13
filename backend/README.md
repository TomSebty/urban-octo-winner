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


