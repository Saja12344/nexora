# NEXORA — Architecture

## 1. Principle: numbers are computed, words are generated

```
 Excel / CSV ──► Import service ──► Database (SQLite / Postgres)
  (validate, map, preview)               │
                                         ▼
                           Analytics engine (pandas, deterministic)
                           every %, count, rank, status, trend
                                         │
              ┌──────────────────────────┼──────────────────────────┐
              ▼                          ▼                          ▼
      REST analytics API          AI tool layer (12 tools)     Report builder
      (dashboards, tables)        validated JSON packets        (packet + PDF)
              │                          │                          │
              │                   LLM (Claude) — reads tool         │
              │                   results only, writes prose        │
              │                          │                          │
              │                   Grounding check: every number     │
              │                   in the answer is matched back     │
              │                   to a tool result                  │
              ▼                          ▼                          ▼
                         React UI (EN / AR, RTL, role-aware)
```

* The LLM never sees the database and never computes. It calls read-only
  analytics tools (`app/ai/tools.py`) that return already-computed metrics
  for the caller's **scope** (a manager only ever receives their department).
* After the answer is written, `app/ai/grounding.py` extracts every number
  and checks it against the numbers returned by the tools (plus the fixed
  status thresholds). The UI shows "verified" or lists unverified figures.
* Report insights use structured outputs (JSON schema) so they slot into
  fixed report sections; the numeric sections of the report come from the
  engine, not the model.
* **Demo mode** (no `ANTHROPIC_API_KEY`, or `NEXORA_AI_FORCE_DEMO=true`):
  answers are templated from the same tool results and are always labelled
  `mode: "demo"` with a visible notice. They are never presented as live AI.

## 2. Components

| Layer | Path | Responsibility |
|---|---|---|
| Config | `backend/app/config.py` | Env-var settings, `.env` loader, API key handling |
| Auth / RBAC | `backend/app/auth.py` | PBKDF2 passwords, HMAC-signed tokens, `Scope`, role guards |
| Data model | `backend/app/models.py` | SQLAlchemy models (below) |
| Analytics | `backend/app/analytics/engine.py` | All metric definitions and calculations |
| Import | `backend/app/services/importer.py` | Parse CSV/XLSX, column mapping (EN/AR synonyms), validation, upsert |
| Reports | `backend/app/services/reports.py` | Report packet + bilingual PDF (reportlab, Arabic shaping + bidi) |
| AI | `backend/app/ai/` | `tools.py` (tool schemas + executor), `analyst.py` (Claude tool loop, structured insights), `grounding.py`, `demo.py` |
| API | `backend/app/routers/` | auth, analytics, ai, reports, admin (import, users, data) |
| UI | `frontend/src/` | React 19 + Vite + Recharts; pages per feature; `lib/i18n.ts` EN/AR |

## 3. Data model

```
Department (code, name, name_ar)
Employee   (code, name, job_title, department_id)
Goal       (code, title, title_ar, level: organization|department|individual,
            department_id, owner_employee_id, parent_id → Goal,
            unit, weight, direction: higher|lower, rollup: sum|average)
GoalDependency (goal_id → depends_on_id)
PerformanceRecord (goal_id, employee_id?, period YYYY-MM, target, actual,
                   source, import_batch_id)   unique(goal_id, period)
ImportBatch (filename, counts, created_by, created_at)
User   (email, name, role: admin|manager|executive, department_id?)
Report (period, lang, scope, ai_mode, payload JSON)
```

Alignment is the `parent_id` chain: individual → department → organization.
A goal with no parent (below organization level) is **unaligned**.

## 4. Metric definitions (deterministic)

* **Achievement %** — `actual / target × 100` for higher-is-better goals,
  `target / actual × 100` for lower-is-better goals. Capped at 150 when
  aggregated so one outlier cannot dominate.
* **Employee score** — weight-averaged achievement of their individual goals.
* **Department goal** — roll-up of contributing individual records
  (sum of targets/actuals, or average, per the goal's `rollup`).
* **Organization goal** — weight-averaged achievement of its department goals.
* **Status** — ≥105 Exceeded · ≥100 Achieved · ≥90 On Track · ≥75 At Risk · otherwise Below Target.
* **Goal at risk** — status At Risk / Below Target, or declining two periods in
  a row by ≥3 pp in total while below 100%.
* **Anomaly** — period-over-period change whose z-score across employees is
  |z| ≥ 2 and whose size is ≥ 15 pp.
* **Gaps** — goals furthest below target, ranked by shortfall.

## 5. Roles

| Role | Sees | Can do |
|---|---|---|
| Executive | Whole organization | Dashboards, AI analyst, reports |
| Manager | Own department only (enforced in every query and AI tool) | Same, scoped |
| Admin | Whole organization | Everything + import, users, data reset |

## 6. AI request flow

1. `POST /api/ai/ask` with a question and period.
2. Backend builds a toolbox bound to the user's scope and calls Claude with the
   system prompt (use tool numbers only; explain only with evidence; say when
   data is insufficient) and the 12 tool definitions.
3. Manual tool loop (≤ 8 rounds); each tool call runs the analytics engine.
4. Final text → grounding check → response with `mode`, `tools_used`,
   `grounding` and the answer. API errors return HTTP 502 with a clear message
   instead of a fabricated answer.
