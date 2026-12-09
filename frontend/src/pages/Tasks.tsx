import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Avatar, ErrorState, Loading } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { useDataVersion } from "../lib/bus";
import { shortDate } from "../lib/format";
import type { Task, TaskStatus } from "../lib/types";

const COLUMNS: TaskStatus[] = ["todo", "doing", "done"];

export default function TasksPage() {
  const { t, meta, cat, status: statusLabel, user } = useApp();
  const [params, setParams] = useSearchParams();
  const v = useDataVersion();
  const category = params.get("category") ?? "";
  const assignee = params.get("assignee") ?? "";
  const overdue = params.get("overdue") === "1";
  const onlyStatus = params.get("status") as TaskStatus | null;
  const q = params.get("q") ?? "";
  const milestone = params.get("milestone") ?? "";
  const [search, setSearch] = useState(q);

  useEffect(() => {
    const id = setTimeout(() => {
      if (search.trim() !== q) set("q", search.trim());
    }, 300);
    return () => clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  const { data, error, loading, reload } = useAsync(
    () => api.get<Task[]>("/api/tasks", { category, assignee, overdue: overdue ? "true" : null, q, milestone }),
    [category, assignee, overdue, q, milestone, v],
  );

  function set(key: string, value: string | null) {
    const p = new URLSearchParams(params);
    if (value) p.set(key, value);
    else p.delete(key);
    p.delete("task");
    setParams(p, { replace: true });
  }

  const filtered = Boolean(category || assignee || overdue || onlyStatus || q || milestone);
  const cols = onlyStatus ? [onlyStatus] : COLUMNS;
  const newHref = (s: TaskStatus) => {
    const p = new URLSearchParams(params);
    p.set("task", "new");
    p.set("status", s);
    if (category) p.set("cat", category);
    if (milestone) p.set("ms", milestone);
    return `?${p.toString()}`;
  };

  return (
    <div className="page tasks">
      <header className="page__head">
        <div>
          <h1>{t("tasks_title")}</h1>
        </div>
        <Link className="btn" to={newHref("todo")}>
          + {t("new_task")}
        </Link>
      </header>

      <div className="filters">
        <div className="filters__people" role="group">
          <button className={`chip ${!assignee ? "is-on" : ""}`} onClick={() => set("assignee", null)}>
            {t("everyone")}
          </button>
          <button className={`chip ${assignee === "me" || assignee === String(user?.id) ? "is-on" : ""}`} onClick={() => set("assignee", "me")}>
            {t("my_tasks")}
          </button>
          <button className={`chip ${assignee === "none" ? "is-on" : ""}`} onClick={() => set("assignee", "none")}>
            {t("unassigned")}
          </button>
          <button className={`chip ${overdue ? "is-on chip--alert" : ""}`} onClick={() => set("overdue", overdue ? null : "1")}>
            {t("only_overdue")}
          </button>
        </div>
        <div className="filters__row">
          <select value={category} onChange={(e) => set("category", e.target.value || null)} aria-label={t("area")}>
            <option value="">{t("all_areas")}</option>
            {meta?.categories.map((c) => (
              <option key={c} value={c}>
                {cat(c)}
              </option>
            ))}
          </select>
          <select value={/^\d+$/.test(assignee) ? assignee : ""} onChange={(e) => set("assignee", e.target.value || null)} aria-label={t("owner")}>
            <option value="">{t("owner")}…</option>
            {meta?.members.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
          <select value={milestone} onChange={(e) => set("milestone", e.target.value || null)} aria-label={t("milestone")}>
            <option value="">{t("all_milestones")}</option>
            {meta?.milestones.map((m) => (
              <option key={m.id} value={m.id}>
                {m.title}
              </option>
            ))}
          </select>
          <input type="search" placeholder={t("search")} value={search} onChange={(e) => setSearch(e.target.value)} aria-label={t("search")} />
          {filtered ? (
            <button
              className="linkbtn"
              onClick={() => {
                setSearch("");
                setParams(new URLSearchParams(), { replace: true });
              }}
            >
              ✕ {t("everyone")}
            </button>
          ) : null}
        </div>
      </div>

      {loading && !data ? (
        <Loading rows={6} />
      ) : error || !data ? (
        <ErrorState message={error ?? ""} onRetry={reload} />
      ) : (
        <div className={`board board--${cols.length}`}>
          {cols.map((s) => {
            const items = data.filter((x) => x.status === s);
            return (
              <section key={s} className={`column column--${s}`}>
                <header className="column__head">
                  <h2>
                    <i aria-hidden />
                    {statusLabel(s)}
                    <span className="count">{items.length}</span>
                  </h2>
                  <Link to={newHref(s)} className="column__add" aria-label={`${t("new_task")} — ${statusLabel(s)}`}>
                    +
                  </Link>
                </header>
                <div className="column__list">
                  {items.length ? items.map((x) => <TaskCard key={x.id} task={x} />) : <p className="column__empty">{t("empty_column")}</p>}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

function TaskCard({ task }: { task: Task }) {
  const { t, lang, cat } = useApp();
  const [params] = useSearchParams();
  const p = new URLSearchParams(params);
  p.set("task", String(task.id));
  return (
    <Link to={`?${p.toString()}`} className={`card card--${task.status} ${task.overdue ? "card--late" : ""}`}>
      <span className={`cat cat--${task.category}`}>{cat(task.category)}</span>
      <strong className="card__title">{task.title}</strong>
      <div className="card__foot">
        <span className="person">
          <Avatar name={task.assignee} size="sm" />
          {task.assignee ?? <span className="muted">{t("no_owner")}</span>}
        </span>
        {task.status === "done" && task.completed_at ? (
          <span className="card__date good">✓ {shortDate(task.completed_at, lang)}</span>
        ) : task.due_date ? (
          <span className={`card__date ${task.overdue ? "text-accent" : ""}`}>{task.overdue ? `${t("overdue")} · ` : ""}{shortDate(task.due_date, lang)}</span>
        ) : null}
      </div>
    </Link>
  );
}
