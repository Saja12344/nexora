import { useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { bump, setAssistantOpen } from "../lib/bus";
import { shortDate } from "../lib/format";
import type { Category, Task, TaskDetail, TaskStatus, TaskSuggestion } from "../lib/types";
import { ActivityList } from "./Activity";
import { PlanPanel } from "./AiPanels";
import { Avatar, Drawer, ErrorState, Loading, StatusTag } from "./ui";

/** Opens from the URL: ?task=<id> shows a task, ?task=new opens the new-task form (optional &cat=&status=). */
export function TaskDrawerHost() {
  const [params, setParams] = useSearchParams();
  const { t } = useApp();
  const id = params.get("task");
  const close = () => {
    const p = new URLSearchParams(params);
    p.delete("task");
    setParams(p, { replace: true });
  };
  const open = (taskId: number) => {
    const p = new URLSearchParams(params);
    p.set("task", String(taskId));
    setParams(p, { replace: true });
  };
  if (!id) return null;
  return (
    <Drawer open onClose={close} title={id === "new" ? t("new_task") : t("task")}>
      {id === "new" ? (
        <TaskForm
          initialCategory={(params.get("cat") as Category) || undefined}
          initialStatus={(params.get("status") as TaskStatus) || undefined}
          initialMilestone={Number(params.get("ms")) || undefined}
          onDone={(task) => open(task.id)}
          onCancel={close}
        />
      ) : (
        <TaskView key={id} id={Number(id)} onDeleted={close} />
      )}
    </Drawer>
  );
}

function TaskView({ id, onDeleted }: { id: number; onDeleted: () => void }) {
  const { t, lang, user, meta, status: statusLabel, cat } = useApp();
  const { data, error, loading, setData, reload } = useAsync(() => api.get<TaskDetail>(`/api/tasks/${id}`), [id]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  if (loading && !data) return <Loading rows={5} />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;

  const isLead = user?.role === "lead";
  const canEdit = isLead || data.assignee_id === user?.id;

  const run = async (fn: () => Promise<TaskDetail | void>) => {
    setBusy(true);
    setActionError(null);
    try {
      const res = await fn();
      if (res) setData(res);
      bump();
    } catch (e) {
      setActionError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const patch = (body: Record<string, unknown>) => run(() => api.patch<TaskDetail>(`/api/tasks/${id}`, body));

  if (editing)
    return (
      <TaskForm
        task={data}
        onCancel={() => setEditing(false)}
        onDone={(task) => {
          setData(task as TaskDetail);
          setEditing(false);
          reload();
        }}
      />
    );

  return (
    <div className="taskview">
      <div className="taskview__tags">
        <span className={`cat cat--${data.category}`}>{cat(data.category)}</span>
        <StatusTag status={data.status} />
        {data.overdue ? <span className="tag tag--late">{t("overdue")}</span> : null}
      </div>
      <h2 className="taskview__title">{data.title}</h2>
      {data.description ? <p className="taskview__desc">{data.description}</p> : null}

      <dl className="facts">
        <div>
          <dt>{t("owner")}</dt>
          <dd>
            {isLead ? (
              <select value={data.assignee_id ?? ""} disabled={busy} onChange={(e) => patch({ assignee_id: e.target.value ? Number(e.target.value) : null })}>
                <option value="">{t("no_owner")}</option>
                {meta?.members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            ) : data.assignee ? (
              <span className="person">
                <Avatar name={data.assignee} size="sm" />
                {data.assignee}
              </span>
            ) : (
              <span className="muted">{t("no_owner")}</span>
            )}
            {!data.assignee_id && !isLead ? (
              <button className="btn btn--sm" disabled={busy} onClick={() => run(() => api.post<TaskDetail>(`/api/tasks/${id}/claim`))}>
                {t("take_it")}
              </button>
            ) : null}
          </dd>
        </div>
        <div>
          <dt>{t("milestone")}</dt>
          <dd>{meta?.milestones.find((m) => m.id === data.milestone_id)?.title ?? <span className="muted">{t("no_milestone")}</span>}</dd>
        </div>
        <div>
          <dt>{t("due")}</dt>
          <dd className={data.overdue ? "text-accent" : ""}>{data.due_date ? shortDate(data.due_date, lang) : t("no_due")}</dd>
        </div>
      </dl>

      <div className="taskview__block">
        <div className="eyebrow">{canEdit ? t("move_to") : t("status")}</div>
        <div className="segmented" role="group" aria-label={t("status")}>
          {(["todo", "doing", "done"] as TaskStatus[]).map((s) => (
            <button key={s} className={`segmented__btn segmented__btn--${s} ${data.status === s ? "is-on" : ""}`} disabled={!canEdit || busy || data.status === s} onClick={() => patch({ status: s })} aria-pressed={data.status === s}>
              {statusLabel(s)}
            </button>
          ))}
        </div>
        {!canEdit ? <p className="hint">{t("read_only_note")}</p> : null}
      </div>

      {actionError ? (
        <div className="form-error" role="alert">
          {actionError}
        </div>
      ) : null}

      {canEdit ? (
        <div className="taskview__actions">
          <button className="btn btn--ghost btn--sm" onClick={() => setEditing(true)}>
            ✎ {t("edit")}
          </button>
          {isLead ? (
            <button
              className="btn btn--ghost btn--sm btn--danger"
              disabled={busy}
              onClick={() => {
                if (window.confirm(t("confirm_delete"))) void run(() => api.del<void>(`/api/tasks/${id}`)).then(onDeleted);
              }}
            >
              {t("delete")}
            </button>
          ) : null}
        </div>
      ) : null}

      <div className="taskview__block">
        <PlanPanel key={data.id} task={data} onChanged={reload} />
        <button className="linkbtn askai" onClick={() => setAssistantOpen(true)}>
          ✦ {t("ask_ai")} →
        </button>
      </div>

      <div className="taskview__block">
        <div className="eyebrow">{t("history")}</div>
        <ActivityList items={data.activity} withTask={false} />
      </div>
    </div>
  );
}

function TaskForm({ task, initialCategory, initialStatus, initialMilestone, onDone, onCancel }: { task?: Task; initialCategory?: Category; initialStatus?: TaskStatus; initialMilestone?: number; onDone: (t: Task) => void; onCancel: () => void }) {
  const { t, user, meta, cat, status: statusLabel, lang } = useApp();
  const isLead = user?.role === "lead";
  const [title, setTitle] = useState(task?.title ?? "");
  const [description, setDescription] = useState(task?.description ?? "");
  const [category, setCategory] = useState<Category>(task?.category ?? initialCategory ?? "development");
  const [status, setStatus] = useState<TaskStatus>(task?.status ?? initialStatus ?? "todo");
  const [assignee, setAssignee] = useState<string>(task ? String(task.assignee_id ?? "") : isLead ? "" : String(user?.id ?? ""));
  const [due, setDue] = useState(task?.due_date ?? "");
  const [milestone, setMilestone] = useState<string>(String(task?.milestone_id ?? initialMilestone ?? ""));
  const [suggestion, setSuggestion] = useState<TaskSuggestion | null>(null);
  const [suggesting, setSuggesting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const owners = isLead ? meta?.members ?? [] : meta?.members.filter((m) => m.id === user?.id) ?? [];

  const suggest = async () => {
    if (title.trim().length < 3 || suggesting) return;
    setSuggesting(true);
    try {
      const r = await api.post<TaskSuggestion>("/api/ai/suggest-task", { title: title.trim(), description: description.trim() || null, lang });
      setSuggestion(r);
      setCategory(r.category);
      if (r.milestone_id) setMilestone(String(r.milestone_id));
      if (r.assignee_id && (isLead || r.assignee_id === user?.id)) setAssignee(String(r.assignee_id));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSuggesting(false);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = {
      title: title.trim(),
      description: description.trim() || null,
      category,
      due_date: due || null,
      milestone_id: milestone ? Number(milestone) : null,
      ...(task ? {} : { status, assignee_id: assignee ? Number(assignee) : null }),
    };
    try {
      const res = task ? await api.patch<Task>(`/api/tasks/${task.id}`, body) : await api.post<Task>("/api/tasks", body);
      bump();
      onDone(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="taskform" onSubmit={submit}>
      <label className="field">
        <span>{t("title")}</span>
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required autoFocus />
      </label>
      {!task ? (
        <div className="smartsuggest">
          <button type="button" className="btn btn--ai btn--sm" onClick={suggest} disabled={suggesting || title.trim().length < 3}>
            ✦ {suggesting ? t("loading") : t("ai_suggest")}
          </button>
          {suggestion ? (
            <span className="small">
              <span className={`mode mode--${suggestion.mode}`}><i aria-hidden />{suggestion.mode === "live" ? t("mode_live") : t("mode_demo")}</span>{" "}
              {suggestion.reason}
              {suggestion.limited && suggestion.notice ? <span className="muted"> — {suggestion.notice}</span> : null}
            </span>
          ) : (
            <span className="muted small">{t("ai_suggest_hint")}</span>
          )}
        </div>
      ) : null}
      <label className="field">
        <span>{t("area")}</span>
        <select value={category} onChange={(e) => setCategory(e.target.value as Category)}>
          {meta?.categories.map((c) => (
            <option key={c} value={c}>
              {cat(c)}
            </option>
          ))}
        </select>
      </label>
      {!task ? (
        <div className="taskform__row">
          <label className="field">
            <span>{t("owner")}</span>
            <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
              <option value="">{t("no_owner")}</option>
              {owners.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>{t("status")}</span>
            <select value={status} onChange={(e) => setStatus(e.target.value as TaskStatus)}>
              {(["todo", "doing", "done"] as TaskStatus[]).map((s) => (
                <option key={s} value={s}>
                  {statusLabel(s)}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
      <label className="field">
        <span>{t("milestone")}</span>
        <select value={milestone} onChange={(e) => setMilestone(e.target.value)}>
          <option value="">{t("no_milestone")}</option>
          {meta?.milestones.map((m) => (
            <option key={m.id} value={m.id}>
              {m.title}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>{t("due")}</span>
        <input type="date" value={due} onChange={(e) => setDue(e.target.value)} dir="ltr" />
      </label>
      <label className="field">
        <span>{t("description")}</span>
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={4} maxLength={4000} />
      </label>
      {error ? (
        <div className="form-error" role="alert">
          {error}
        </div>
      ) : null}
      <div className="taskform__actions">
        <button className="btn" disabled={busy || title.trim().length < 2}>
          {t("save")}
        </button>
        <button type="button" className="btn btn--ghost" onClick={onCancel}>
          {t("cancel")}
        </button>
      </div>
    </form>
  );
}
