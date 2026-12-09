import { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { bump, setAssistantOpen, useAssistantOpen, useDataVersion } from "../lib/bus";
import type { InsightsResponse, PlanResponse, Task, TaskDetail } from "../lib/types";
import { AssistantChat } from "./AssistantChat";
import { ErrorState, Loading, ModeBadge } from "./ui";

const SEV_ICON = { high: "!", medium: "!", low: "i" } as const;

/** Proactive suggestions: rule-detected risks, worded by the AI (or demo templates). */
export function Insights({ limit }: { limit?: number }) {
  const { t, lang } = useApp();
  const v = useDataVersion();
  const { data, error, loading, reload } = useAsync(() => api.get<InsightsResponse>("/api/ai/insights", { lang }), [lang, v]);
  if (loading && !data) return <Loading rows={3} />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;
  const items = limit ? data.insights.slice(0, limit) : data.insights;
  return (
    <div className="insights-box">
      <div className="insights-box__meta">
        <ModeBadge mode={data.mode} model={data.model} />
      </div>
      {data.limited && data.notice ? <div className="notice">{data.notice}</div> : null}
      {items.length ? (
        <ul className="insights">
          {items.map((i) => (
            <li key={i.id} className={`insight insight--${i.severity}`}>
              <span className="insight__icon" aria-hidden>{SEV_ICON[i.severity]}</span>
              <div>
                <strong>{i.title}</strong>
                <p>{i.advice}</p>
              </div>
              {i.href ? (
                <Link to={i.href} className="linkbtn insight__go">
                  {t("view")} →
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{t("all_clear")}</p>
      )}
    </div>
  );
}

/** "Suggest how to solve it" inside the task panel. */
export function PlanPanel({ task, onChanged }: { task: TaskDetail; onChanged: () => void }) {
  const { t, lang, user, cat } = useApp();
  const [res, setRes] = useState<PlanResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<Set<number>>(new Set());
  const [added, setAdded] = useState<number | null>(null);
  const isLead = user?.role === "lead";

  const run = async () => {
    setBusy(true);
    setError(null);
    setAdded(null);
    try {
      const r = await api.post<PlanResponse>(`/api/ai/tasks/${task.id}/plan?lang=${lang}`);
      setRes(r);
      setPicked(new Set(r.plan.subtasks.map((_, i) => i)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const addSubtasks = async () => {
    if (!res) return;
    setBusy(true);
    try {
      const owner = isLead ? task.assignee_id : task.assignee_id === user?.id ? user?.id : null;
      const chosen = res.plan.subtasks.filter((_, i) => picked.has(i));
      for (const s of chosen) {
        await api.post<Task>("/api/tasks", {
          title: s.title.slice(0, 200),
          category: s.category,
          assignee_id: owner ?? null,
          milestone_id: task.milestone_id,
          due_date: task.due_date,
        });
      }
      setAdded(chosen.length);
      bump();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const assign = async (id: number) => {
    setBusy(true);
    try {
      await api.patch(`/api/tasks/${task.id}`, { assignee_id: id });
      bump();
      onChanged();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!res)
    return (
      <div className="aiplan aiplan--idle">
        <button className="btn btn--ai" onClick={run} disabled={busy}>
          ✦ {busy ? t("ai_plan_loading") : t("ai_plan")}
        </button>
        {error ? <div className="form-error">{error}</div> : null}
      </div>
    );

  const p = res.plan;
  return (
    <div className="aiplan">
      <div className="aiplan__head">
        <strong>✦ {t("ai_plan_title")}</strong>
        <ModeBadge mode={res.mode} model={res.model} />
      </div>
      {res.notice ? <div className="notice">{res.notice}</div> : null}
      <p className="aiplan__summary">{p.summary}</p>
      <div className="eyebrow">{t("ai_steps")}</div>
      <ol className="aiplan__steps">
        {p.steps.map((s, i) => (
          <li key={i}>
            <strong>{s.title}</strong> — {s.detail}
          </li>
        ))}
      </ol>
      {p.subtasks.length ? (
        <>
          <div className="eyebrow">{t("ai_subtasks")}</div>
          <ul className="aiplan__subs">
            {p.subtasks.map((s, i) => (
              <li key={i}>
                <label className="check">
                  <input
                    type="checkbox"
                    checked={picked.has(i)}
                    onChange={() =>
                      setPicked((prev) => {
                        const n = new Set(prev);
                        if (n.has(i)) n.delete(i);
                        else n.add(i);
                        return n;
                      })
                    }
                  />
                  <span>{s.title}</span>
                  <span className={`cat cat--${s.category}`}>{cat(s.category)}</span>
                </label>
              </li>
            ))}
          </ul>
          {added !== null ? (
            <p className="good small">✓ {t("ai_added", { n: added })}</p>
          ) : (
            <button className="btn btn--sm btn--ghost" onClick={addSubtasks} disabled={busy || !picked.size}>
              + {t("ai_add_subtasks", { n: picked.size })}
            </button>
          )}
        </>
      ) : null}
      <div className="aiplan__cols">
        <div>
          <div className="eyebrow">{t("ai_risks")}</div>
          <ul>{p.risks.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </div>
        <div>
          <div className="eyebrow">{t("ai_done_when")}</div>
          <ul>{p.done_when.map((r, i) => <li key={i}>{r}</li>)}</ul>
        </div>
      </div>
      {p.suggested_owner && !task.assignee_id ? (
        <div className="aiplan__owner">
          <div>
            <div className="eyebrow">{t("ai_owner")}</div>
            <strong>{p.suggested_owner}</strong> <span className="muted small">{p.owner_reason}</span>
            <div className="muted small">✓ {t("ai_validated")}</div>
          </div>
          {isLead && p.suggested_owner_id ? (
            <button className="btn btn--sm" onClick={() => assign(p.suggested_owner_id!)} disabled={busy}>
              {t("ai_assign")}
            </button>
          ) : null}
        </div>
      ) : null}
      {error ? <div className="form-error">{error}</div> : null}
    </div>
  );
}

const PAGE_OF: Record<string, string> = { "/": "home", "/tasks": "tasks", "/team": "team", "/goal": "timeline", "/assistant": "assistant" };

/** Floating assistant available on every page; knows the page and the open task. */
export function FloatingAssistant() {
  const { t } = useApp();
  const open = useAssistantOpen();
  const loc = useLocation();
  const [params] = useSearchParams();
  const taskId = Number(params.get("task")) || null;
  const [task, setTask] = useState<{ id: number; title: string } | null>(null);

  useEffect(() => {
    if (!taskId) {
      setTask(null);
      return;
    }
    let alive = true;
    api
      .get<Task>(`/api/tasks/${taskId}`)
      .then((x) => alive && setTask({ id: x.id, title: x.title }))
      .catch(() => alive && setTask(null));
    return () => {
      alive = false;
    };
  }, [taskId]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && setAssistantOpen(false);
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  if (loc.pathname === "/assistant") return null;
  return (
    <>
      {!open ? (
        params.get("task") ? null : <button className="fab" onClick={() => setAssistantOpen(true)}>
          ✦ {t("ask_ai")}
        </button>
      ) : (
        <aside className="assist" aria-label={t("assistant_title")}>
          <div className="assist__bar">
            <strong>✦ {t("assistant_title")}</strong>
            <button className="btn btn--ghost btn--sm" onClick={() => setAssistantOpen(false)}>
              {t("close")} ✕
            </button>
          </div>
          <AssistantChat compact context={{ page: PAGE_OF[loc.pathname] ?? "home", task }} />
        </aside>
      )}
    </>
  );
}
