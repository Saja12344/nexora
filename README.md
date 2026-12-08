# NEXORA — Goal & Performance Intelligence

An AI-assisted platform for tracking organizational, departmental and individual
goals. **Every number is computed by a deterministic analytics engine**. The AI
analyst only explains numbers it receives from that engine, and every figure in
its answers is checked against them.

English and Arabic (full RTL) · Swiss editorial design · Admin / Manager / Executive roles.

> All employees, departments and figures in the sample data are fictional.

## Features

| | |
|---|---|
| Executive dashboard | Org goals, overall achievement, achieved / exceeded / below target, department comparison, monthly trend, goals at risk, anomalies |
| Employee analytics | Targets, actuals, achievement %, status, history; filter by department, status and period; detail drawer |
| Departments | Comparison, current vs previous period, top performers, gaps, how each person contributes to department goals |
| Goal alignment | Org → department → individual tree, unaligned goals, goals behind, goals with no contributors, dependencies |
| AI analyst | Questions in plain English or Arabic, answered with tool-grounded figures and a "verified" check |
| Reports | Executive summary, top departments and people, gaps, risks, AI insights, next steps; PDF export (EN / AR) |
| Data import | Excel / CSV upload, column mapping, validation (missing values, bad numbers, bad periods, duplicates…), preview, import |

## Quick start

Requirements: Python 3.11+, Node 20+.

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add ANTHROPIC_API_KEY to enable live AI (optional)
uvicorn app.main:app --reload --port 8000
```

The database is created and seeded with sample data on first start.

```bash
# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

For a single-server setup, run `npm run build` in `frontend/`; FastAPI then
serves `frontend/dist` at http://localhost:8000.

### Demo accounts

| Role | Email | Password |
|---|---|---|
| Admin | admin@nexora.demo | NexoraAdmin!26 |
| Executive | executive@nexora.demo | NexoraExec!26 |
| Manager (Sales) | sales.manager@nexora.demo | NexoraManager!26 |
| Manager (Marketing) | marketing.manager@nexora.demo | NexoraManager!26 |

Change or remove these accounts before using real data.

## AI: live mode and demo mode

* **Live**: set `ANTHROPIC_API_KEY` in `backend/.env` (never in the frontend
  or in git). The analyst uses Claude via the Anthropic SDK with a read-only
  analytics tool set. Model and effort are set with `NEXORA_AI_MODEL` and
  `NEXORA_AI_EFFORT`.
* **Demo**: with no key, answers are built from templates over the same real
  metrics and are always labelled **Demo mode**, both in the UI and in the API
  (`"mode": "demo"`). They are not presented as live AI analysis.

## Sample data

* `backend/sample_data/nexora_sample_performance.csv` / `.xlsx`: 612 clean records, 6 months.
* `backend/sample_data/nexora_sample_with_errors.csv`: Arabic and non-standard
  headers plus deliberate errors, for trying the import validation.
* Regenerate: `python -m app.seed --export sample_data`. Reset the DB: `python -m app.seed --force`.

## Tests

```bash
cd backend && pytest          # engine, API/RBAC, import validation, AI loop (mocked)
cd frontend && npm run build  # type-check + production build
```

## Configuration

See `backend/.env.example`. Main variables: `ANTHROPIC_API_KEY`,
`NEXORA_DATABASE_URL` (SQLite by default, any SQLAlchemy URL such as Postgres),
`NEXORA_SECRET_KEY` (set it in production), `NEXORA_CORS_ORIGINS`,
`NEXORA_MAX_UPLOAD_MB`, `NEXORA_PDF_FONT`.

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data model,
metric definitions, RBAC, and how the AI uses the analytics engine.

## Tech stack

FastAPI · SQLAlchemy 2 · pandas · Anthropic Python SDK · reportlab (+ arabic-reshaper, python-bidi) ·
React 19 · TypeScript · Vite · React Router · Recharts
