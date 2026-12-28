# Project

To run the full app locally (API, database, and UI), follow [`docs/DOCKER_LOCAL.md`](docs/DOCKER_LOCAL.md). You only need to add a Gemini API key.

## Local database (Postgres 16 + pgvector)

The database runs in Docker using the compose file at [`infra/docker-compose.yml`](infra/docker-compose.yml).

Start it (from the repo root):

```bash
docker compose -f infra/docker-compose.yml up -d
```

Or from inside `infra/`:

```bash
cd infra
docker compose up -d
```

Default connection settings:

| Setting  | Value       |
| -------- | ----------- |
| Host     | `localhost` |
| Port     | `5432`      |
| User     | `app`       |
| Password | `app`       |
| Database | `app`       |

Connection string: `postgresql://app:app@localhost:5432/app`

These are development defaults only. Override any of them with the environment variables `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, and `POSTGRES_PORT`, either in your shell or in an `infra/.env` file.

Data persists in the named volume `pgdata`. Useful commands:

```bash
docker compose -f infra/docker-compose.yml ps        # status / health
docker compose -f infra/docker-compose.yml down      # stop (keeps data)
docker compose -f infra/docker-compose.yml down -v   # stop and delete all data
```

The image ships the pgvector extension, but it must be enabled once per database:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

## Ideas

- An app to manage a gym. Users can sign into classes, there are trainers, manager

- ATS system: HR, hiring manager, applicant. Use LLM API

- Election app

- Pre-Doctor Symptom & Incident Tracker
Roles & Permissions: Patient logs symptoms, timeline, and photos; Clinician views exported read-only medical timeline reports; System Admin manages data retention and audit logs.
External API: OpenAI / Claude API (summarizes unstructured logs into structured clinical notes) or Cloudinary / AWS S3 (secure symptom image storage).

- "מה אני שווה?": משתמשים משתפים שכר בצורה אנונימית לפי תפקיד, ניסיון ואזור, וכך מתכוננים למשא ומתן.

- יומן רכב: מתעדים תדלוקים, טיפולים ותקלות, ומקבלים התראה על טסט, ביטוח וטיפול הבא. מחשב גם כמה הרכב באמת עולה לכם בחודש.