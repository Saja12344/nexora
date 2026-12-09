# NEXORA — Team Task Tracker

A simple tracker for a tech team: **who finished the identity work, who did the
research, who wrote the content, who is coding, what is left, and who owns it.**

English and Arabic (full RTL) · Swiss editorial design · team lead / member roles.

> The demo team and its tasks are fictional.

## What's in it

| Page | What it shows |
|---|---|
| Goal & milestones | The programme goal and fixed duration, % done vs % of time used, a burn-up chart (finished work, needed pace, forecast finish), a milestone timeline (Gantt) with status, and AI suggestions |
| Home | Goal progress, AI suggestions, the milestone timeline, a one-line summary, progress per area (identity, research, writing, development, testing), who is working on what, overdue tasks, tasks with no owner, latest activity |
| Tasks | A three-column board (to do / in progress / done) with filters for area, person, "my tasks", "no owner" and "overdue". Click a card to open it |
| Task panel | Change status, owner, milestone, due date and details, with the task's full history. **✦ Suggest how to solve it** gives steps, subtasks (add them with one click), risks, a definition of done and a suggested owner |
| New task | **✦ Smart suggest** fills area, owner and milestone from the title |
| Team | A card for each person: what they're on, what's next, what they finished. The team lead can add or remove members |
| Assistant | Ask about the team in plain words ("Will we hit the goal on time?"). Available on every page, it knows which page and task you're looking at and suggests follow-up questions |

Everything is clickable: an area opens its tasks, a person opens their tasks,
and a task anywhere opens its panel.

### Who can do what

* **Member**: updates their own tasks, creates tasks for themselves, and takes
  ("claims") tasks that have no owner.
* **Team lead**: everything. Assigns any task to anyone, deletes tasks, and
  manages members.

## Quick start

Requirements: Python 3.11+, Node 20+.

```bash
# 1. Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # add ANTHROPIC_API_KEY to enable live AI (optional)
uvicorn app.main:app --reload --port 8000
```

On first start the database is created and seeded with the demo team.
Run `python -m app.seed --force` to reset it.

```bash
# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173 (proxies /api to :8000)
```

For a single-server setup, run `npm run build` in `frontend/`. FastAPI then
serves `frontend/dist` at http://localhost:8000.

> Upgrading from the earlier "performance intelligence" version? The data
> model changed. Delete `backend/nexora.db` once so the new demo team is
> seeded.

### Demo accounts

| Who | Email | Password |
|---|---|---|
| Noura (team lead) | lead@nexora.demo | NexoraLead!26 |
| Fahad (identity & UI design) | fahad@nexora.demo | NexoraTeam!26 |
| Reem (UX research) | reem@nexora.demo | NexoraTeam!26 |
| Omar (content) | omar@nexora.demo | NexoraTeam!26 |
| Khalid (front-end) | khalid@nexora.demo | NexoraTeam!26 |
| Lama (back-end) | lama@nexora.demo | NexoraTeam!26 |

Change or remove these accounts before using real data.

## AI design (what to look at)

The rule throughout: **numbers and facts come from deterministic code; the model reasons and
writes, and its output is checked before anyone sees it.**

| Capability | How it works | Where |
|---|---|---|
| Assistant with tool use | Manual tool-use loop with 7 read-only tools (summary, tasks, member, timeline, risks, task context, activity). The model never touches the database | `ai/analyst.py`, `ai/tools.py` |
| Hallucination guard | Every number in an answer is checked against the tool results. Unverified numbers are shown to the user | `ai/grounding.py` |
| Context awareness | Page and open task are sent with each question, verified server-side, so "this task" works | `analyst._resolve_context` |
| Task plans | Structured outputs (JSON schema): steps, subtasks, risks, done-when, owner. A suggested owner must be a real candidate from the context pack, or it is dropped | `ai/coach.py: plan_task` |
| Classification | New-task area/owner/milestone via a schema with `enum`s built from live data (the model cannot answer outside the team or milestone list) | `coach.suggest_task` |
| Proactive insights | Rules detect risks (late forecast, late/at-risk milestones, overdue, unowned work, overload). The model only words the advice; any advice with numbers not in the facts falls back to the deterministic wording. Results are cached per fact set | `services/signals.py`, `coach.insights` |
| Forecasting | Velocity over the last 14 days → forecast finish date vs deadline, needed tasks per week, burn-up series | `services/timeline.py` |
| Evaluation | A labelled set (EN/AR, including titles with no keywords) compares the rule baseline with the model: `python -m app.ai.evals` (baseline) or `--live` | `ai/evals.py` |
| Tests without a key | The live paths are tested with a mocked client: tool loop, invented-owner rejection, invented-number fallback | `tests/` |

## AI assistant: live mode and demo mode

* **Live**: set `ANTHROPIC_API_KEY` in `backend/.env`. Never put it in the
  frontend or in git. The assistant uses Claude through the Anthropic SDK with
  read-only tools over the task data. Every number in an answer is checked
  against what those tools returned.
* **Demo**: with no key, answers are built from templates over the same real
  task data. They are always labelled **Demo mode** in the UI and in the API
  (`"mode": "demo"`).

## Tests

```bash
cd backend && pytest          # API, permissions, timeline, AI features (mocked live + demo), eval baseline
cd frontend && npm run build  # type-check + production build
```

## Configuration

See `backend/.env.example`. The main variables are:

* `ANTHROPIC_API_KEY`
* `NEXORA_DATABASE_URL`: SQLite by default, or any SQLAlchemy URL.
* `NEXORA_SECRET_KEY`: set this in production.
* `NEXORA_CORS_ORIGINS`

## Tech stack

FastAPI · SQLAlchemy 2 · Anthropic Python SDK · React 19 · TypeScript · Vite · React Router

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for details.
