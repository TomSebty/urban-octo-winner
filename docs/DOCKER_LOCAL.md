# Run BrandVoice locally

Use this to run the full app on your machine: Postgres + API in Docker, Next.js on the host.

You only need to add a Gemini API key. Everything else has a local default.

## What you need

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine + Compose)
- Node.js 20+ and npm
- A [Gemini API key](https://aistudio.google.com/apikey)

## 1. Create the env files

From the repo root.

**Windows PowerShell**

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
```

**macOS / Linux / Git Bash**

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Open `backend/.env` and set:

```env
GEMINI_API_KEY=your-key
```

Leave `JWT_SECRET` empty for local Docker. The API container fills in a local-only default.

## 2. Start Postgres and the API

```bash
cd infra
docker compose -f docker-compose.app.yml up -d --build
```

Wait until these work:

- API health: http://localhost:8000/health
- Swagger: http://localhost:8000/docs

The API container runs database migrations on startup.

If you add or change `GEMINI_API_KEY` after the API is already running:

```bash
docker compose -f docker-compose.app.yml up -d --force-recreate api
```

## 3. Load demo data

Run these from any terminal. They execute inside the API container, so you do not need Python on the host.

```bash
docker exec brandvoice-api python -m scripts.seed_demo
docker exec brandvoice-api python -m app.cli embed-posts 1
```

Demo logins (English keyboard):

- Owner: `owner@demo.brandvoice` / `demo-pass-123`
- Creator: `creator@demo.brandvoice` / `demo-pass-123`

## 4. Start the UI

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:3000 and log in as the demo owner.

## Use the app

1. **פרופיל המותג** (`/brand`): confirm tone/audience. You can upload more past posts; they are embedded in the background.
2. **יצירת תוכן** (`/new-post`): pick text / carousel / image / reel, write a brief, generate.
3. Open the post from **ספריית התוכן**. Use the AI edit buttons if you want, then submit for approval if you are logged in as the creator.

If generate fails, wait a few seconds and retry. Gemini sometimes returns 503 when the model is busy.

## If something fails

| What you see | What to do |
|---|---|
| Docker build fails | Start Docker Desktop and run the compose command from `infra/` |
| Port 5432, 8000, or 3000 is in use | Stop the other process using that port |
| Login fails | Confirm the API is up at http://localhost:8000/health |
| Generate fails immediately | Set `GEMINI_API_KEY` in `backend/.env`, then recreate the API (step 2) |
| UI cannot reach the API | `frontend/.env.local` must contain `NEXT_PUBLIC_API_URL=http://localhost:8000` |

## Stop

```bash
cd infra
docker compose -f docker-compose.app.yml down
```

To wipe the local database as well:

```bash
docker compose -f docker-compose.app.yml down -v
```
