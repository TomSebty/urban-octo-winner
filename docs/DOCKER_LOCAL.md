# Run BrandVoice locally with Docker

Use this when you want Postgres and the API in containers, and the Next.js UI on your machine (hot reload).

## What you need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine + Compose)
- Node.js 20+ and npm (for the frontend)
- A [Gemini API key](https://aistudio.google.com/apikey) in your environment

## 1. Configure env

From the repo root, copy and fill in secrets:

```bash
cp backend/.env.example backend/.env
```

Set at least:

```env
GEMINI_API_KEY=your-key
JWT_SECRET=at-least-32-random-characters-here
```

Compose loads `GEMINI_API_KEY` and `JWT_SECRET` from `backend/.env`. If the API was started before the key was filled in, recreate it: `docker compose -f docker-compose.app.yml up -d --force-recreate api`.

## 2. Start database + API

```bash
cd infra
docker compose -f docker-compose.app.yml up -d --build
```

- Postgres: `localhost:5432` (user/password/db: `app` / `app` / `app`)
- API: [http://localhost:8000](http://localhost:8000) — health at `/health`, Swagger at `/docs`

Migrations run on API startup (`alembic upgrade head`).

## 3. Seed demo data (once)

The API container already ran migrations. Seed and embed from **WSL**, using a Linux venv in your home directory. Do not run `uv` against `backend/.venv` from WSL: that folder is the Windows venv (`Scripts/`), and uv will try to delete it.

```bash
wsl -d Ubuntu-20.04
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/brandvoice-backend"
cd "/mnt/f/Some Scripts/urban-octo-winner/backend"
uv sync --python 3.11 --extra dev
uv run python -m scripts.seed_demo
uv run python -m app.cli embed-posts 1
```

Keep `UV_PROJECT_ENVIRONMENT` set in that WSL shell for later `uv run` commands.

Demo logins (see `backend/.env.example`): `owner@demo.brandvoice` / `demo-pass-123`.

## 4. Start the frontend

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

## End-to-end flow in the UI

1. **Login** as the demo owner.
2. **פרופיל המותג** (`/brand`): set tone/audience, upload past posts (CSV/Excel) — embeddings run in the background on the API.
3. **יצירת תוכן** (`/new-post`): pick format (text / carousel / image / reel), enter a brief, generate. You see critic notes, banned-word warnings, and a link to the draft.
4. **ספריית התוכן** → open a post → **AI edit** quick actions, then **שליחה לאישור** if you are the author.

More AI detail: [`AI.md`](AI.md).

## Postgres only (API on host)

If you prefer running `uvicorn` locally:

```bash
cd infra
docker compose up -d    # db only (docker-compose.yml)
cd ../backend
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/brandvoice-backend"
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Then start the frontend as in step 4.

## Stop and reset

```bash
cd infra
docker compose -f docker-compose.app.yml down      # keep data
docker compose -f docker-compose.app.yml down -v   # wipe Postgres volume
```