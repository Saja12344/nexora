# NEXORA architecture

```
React (Vite, TS) ──/api──▶ FastAPI ──▶ SQLAlchemy ──▶ SQLite / Postgres
                              │
                              └─ AI assistant ──▶ Anthropic API (optional)
                                   └─ read-only tools over services/team.py
```

## Data model (`backend/app/models.py`)

| Table | Fields |
|---|---|
| `users` | name, email, title (e.g. "Front-end developer"), role `lead` \| `member`, password hash |
| `tasks` | title, description, category (`identity`, `research`, `writing`, `development`, `testing`, `other`), status (`todo`, `doing`, `done`), assignee, created_by, due_date, completed_at |
| `project` | name, goal, start_date, end_date (the programme's fixed duration) |
| `milestones` | title, description, due_date. Tasks link to one via `tasks.milestone_id` |
| `activity` | task, user, action (`created`, `assigned`, `status`, `edited`), from → to, timestamp |

Every write records an `activity` row, which drives the "latest activity"
feed and each task's history. `completed_at` is set when a task moves to
`done` and cleared when it leaves `done`.

## Summaries (`backend/app/services/team.py`)

All counts are plain deterministic queries:

* `total`, `todo`, `doing`, `done`, and `done_pct`.
* `overdue`: not done, and the due date is before today.
* `unassigned`: open tasks with no owner.
* `done_last_7_days`.
* Per area and per person, the same counts plus the person's in-progress,
  to-do and finished task lists.

## Timeline (`backend/app/services/timeline.py`)

* A milestone's window runs from the previous milestone's due date (or the programme start) to its own due date.
* Milestone status:
  * `done`: all of its tasks are done.
  * `late`: past due and not done.
  * `upcoming`: its window hasn't started.
  * `at_risk`: it has overdue tasks, or the share of its window used exceeds the share of work done by more than 25 points.
  * `on_track`: otherwise.
* Velocity is tasks finished in the last 14 days. Forecast = today + remaining ÷ velocity.
  `needed_per_week` = remaining ÷ weeks left.
* Burn-up: for each day from the start to today, the tasks that existed (scope) and the tasks finished.

## Risk signals (`backend/app/services/signals.py`)

These rules feed the AI suggestions and the assistant's `get_risks` tool:

* forecast after the deadline
* late or at-risk milestones
* overdue tasks
* unowned tasks that are due within 14 days or belong to the current milestone, with candidate owners
* members with at least 3 open tasks and at least 1.5× the team average (or at least 2 overdue)
* members with nothing in progress

## Permissions (`backend/app/routers/team_routes.py`)

| Action | Member | Lead |
|---|---|---|
| View everything | ✓ | ✓ |
| Create a task | for self or unassigned | for anyone |
| Update status, details or due date | own tasks only | any task |
| Assign | self or nobody | anyone |
| Claim an unassigned task | ✓ | ✓ |
| Delete a task, add or remove members | | ✓ |

Removing a member leaves their open tasks unassigned.

## API

| | |
|---|---|
| `POST /api/auth/login`, `GET /api/auth/me` | HMAC-signed bearer tokens; PBKDF2 password hashes |
| `GET /api/meta` | areas, statuses, members, AI mode |
| `GET /api/summary` | everything the home and team pages show |
| `GET /api/tasks?status=&category=&assignee=<id\|me\|none>&overdue=&q=` | task list |
| `GET/PATCH/DELETE /api/tasks/{id}`, `POST /api/tasks`, `POST /api/tasks/{id}/claim` | task CRUD |
| `GET /api/activity` | activity feed |
| `GET /api/timeline`, `PUT /api/project`, `POST/PUT/DELETE /api/milestones` | programme and milestones (editing is lead only) |
| `POST /api/ai/tasks/{id}/plan`, `POST /api/ai/suggest-task`, `GET /api/ai/insights` | AI coaching |
| `POST/DELETE /api/members` | team management (lead only) |
| `GET /api/ai/status`, `POST /api/ai/ask` | assistant |

## AI assistant (`backend/app/ai/`)

* `tools.py`: seven read-only tools:
  * `get_team_summary`, `list_tasks`, `get_member`, `get_recent_activity`
  * `get_timeline`, `get_risks`, `get_task`
* `coach.py`: task plans, new-task suggestions and insights. Each one builds a context pack,
  makes one structured-output call (JSON schema), then validates the result: owners must be
  real candidates, categories must be valid, and numbers must appear in the facts.
* `evals.py`: a labelled classification set, used to compare the rule baseline with the model.
* `analyst.py`: a manual tool-use loop on Claude (max 8 rounds). The system
  prompt forbids inventing tasks, people or numbers.
* `grounding.py`: extracts every number in the answer, ignoring dates, and
  checks it against the tool results. Unverified numbers are shown to the user.
* `providers.py`: an adapter for OpenAI-compatible APIs (Gemini, Groq, OpenRouter). It turns
  Messages-style requests (system, content blocks, `tool_use`/`tool_result`,
  `output_config.format`) into chat-completions requests, and turns the replies back. If a
  provider rejects `json_schema`, the request is retried with `json_object`, with the schema
  in the prompt.
* `quota.py`: per-person daily actions, plus server-wide request limits per minute and per day,
  held in memory. `routers/ai_routes._run` answers in demo mode, with a notice, when a limit is
  hit or the provider fails (`NEXORA_AI_FALLBACK_TO_DEMO`).
* `demo.py`: used when no API key is set. Intent matching (EN/AR) plus
  templated answers built from the same tools, always labelled demo mode.

## Frontend (`frontend/src/`)

* Pages: `Home`, `Goal` (goal, burn-up, milestones), `Tasks` (board), `Team`, `Assistant`, `Login`.
* `components/charts.tsx`: hand-written SVG/HTML charts with no chart library: the burn-up
  (with hover tooltip and table view), the milestone timeline, and the goal summary.
* `components/AiPanels.tsx`: insights, the task plan panel, and the floating assistant.
* `components/TaskDrawer.tsx`: the task panel and new-task form. It opens
  from the URL (`?task=<id>` or `?task=new`), so any task link anywhere opens
  it, and links can be shared.
* Board filters live in the URL (`/tasks?category=identity`, `?assignee=me`, `?overdue=1`).
* `lib/bus.ts`: a tiny "data changed" signal so every page refreshes after a write.
* `lib/i18n.ts`: the EN/AR dictionary. The layout uses CSS logical properties,
  so RTL mirrors without separate styles.
