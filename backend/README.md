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
uv run pytest
```

## AI graph

Agent code lives under `app/ai/` (HTTP stays separate). Copy `.env.example` to `.env` and set `GEMINI_API_KEY` when calling Gemini; importing/building the graph stub does not require a key.
