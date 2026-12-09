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
| `POST/DELETE /api/members` | team management (lead only) |
| `GET /api/ai/status`, `POST /api/ai/ask` | assistant |

## AI assistant (`backend/app/ai/`)

* `tools.py`: four read-only tools: `get_team_summary`, `list_tasks`,
  `get_member` and `get_recent_activity`.
* `analyst.py`: a manual tool-use loop on Claude (max 8 rounds). The system
  prompt forbids inventing tasks, people or numbers.
* `grounding.py`: extracts every number in the answer, ignoring dates, and
  checks it against the tool results. Unverified numbers are shown to the user.
* `demo.py`: used when no API key is set. Intent matching (EN/AR) plus
  templated answers built from the same tools, always labelled demo mode.

## Frontend (`frontend/src/`)

* Pages: `Home`, `Tasks` (board), `Team`, `Assistant`, `Login`.
* `components/TaskDrawer.tsx`: the task panel and new-task form. It opens
  from the URL (`?task=<id>` or `?task=new`), so any task link anywhere opens
  it, and links can be shared.
* Board filters live in the URL (`/tasks?category=identity`, `?assignee=me`, `?overdue=1`).
* `lib/bus.ts`: a tiny "data changed" signal so every page refreshes after a write.
* `lib/i18n.ts`: the EN/AR dictionary. The layout uses CSS logical properties,
  so RTL mirrors without separate styles.
