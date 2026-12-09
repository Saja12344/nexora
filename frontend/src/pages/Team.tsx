import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Avatar, ErrorState, Loading, Progress } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { bump, useDataVersion } from "../lib/bus";
import { shortDate } from "../lib/format";
import type { MemberStats, Task, TeamSummary } from "../lib/types";

export default function TeamPage() {
  const { t, user, refreshMeta } = useApp();
  const v = useDataVersion();
  const { data, error, loading, reload } = useAsync(() => api.get<TeamSummary>("/api/summary"), [v]);
  const [adding, setAdding] = useState(false);
  const isLead = user?.role === "lead";

  if (loading && !data) return <Loading rows={6} />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;

  const remove = async (m: MemberStats) => {
    if (!window.confirm(t("confirm_remove"))) return;
    try {
      await api.del(`/api/members/${m.id}`);
      await refreshMeta();
      bump();
    } catch (e) {
      window.alert((e as Error).message);
    }
  };

  return (
    <div className="page team">
      <header className="page__head">
        <div>
          <h1>{t("team_title")}</h1>
          {!isLead ? <p className="lede">{t("members_note")}</p> : null}
        </div>
        {isLead ? (
          <button className="btn" onClick={() => setAdding((a) => !a)}>
            + {t("add_member")}
          </button>
        ) : null}
      </header>

      {adding ? <AddMember onDone={() => setAdding(false)} /> : null}

      <div className="members">
        {data.members.map((m) => (
          <article key={m.id} className="member">
            <header className="member__head">
              <Avatar name={m.name} />
              <div>
                <h2>{m.name}</h2>
                <div className="muted">
                  {m.title}
                  {m.role === "lead" ? ` · ${t("role_lead")}` : ""}
                </div>
              </div>
              <Link to={`/tasks?assignee=${m.id}`} className="member__all linkbtn">
                {t("tasks_count", { n: m.total })} →
              </Link>
            </header>
            <div className="member__progress">
              <Progress done={m.done} total={m.total} />
              <span className="small muted">
                {t("done_of", { done: m.done, total: m.total })}
                {m.overdue ? <span className="text-accent"> · {m.overdue} {t("overdue")}</span> : null}
              </span>
            </div>
            <Group label={t("working_on")} tasks={m.doing_tasks} empty={t("nothing_now")} />
            <Group label={t("up_next")} tasks={m.todo_tasks} />
            <Group label={t("finished")} tasks={m.done_tasks.slice(0, 4)} done />
            {isLead && m.id !== user?.id ? (
              <button className="linkbtn member__remove" onClick={() => remove(m)}>
                {t("remove")}
              </button>
            ) : null}
          </article>
        ))}
      </div>
    </div>
  );
}

function Group({ label, tasks, empty, done = false }: { label: string; tasks: Task[]; empty?: string; done?: boolean }) {
  const { lang, cat } = useApp();
  if (!tasks.length && !empty) return null;
  return (
    <div className="member__group">
      <div className="eyebrow">{label}</div>
      {tasks.length ? (
        <ul>
          {tasks.map((x) => (
            <li key={x.id}>
              <Link to={`?task=${x.id}`}>
                <span className={`dot dot--${x.category}`} title={cat(x.category)} aria-hidden />
                <span className={done ? "is-done" : x.overdue ? "text-accent" : ""}>{x.title}</span>
                <small className="muted">{done ? shortDate(x.completed_at, lang) : x.due_date ? shortDate(x.due_date, lang) : ""}</small>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted small">{empty}</p>
      )}
    </div>
  );
}

function AddMember({ onDone }: { onDone: () => void }) {
  const { t, refreshMeta } = useApp();
  const [form, setForm] = useState({ name: "", email: "", title: "", role: "member", password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const upd = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/api/members", { ...form, title: form.title || null });
      await refreshMeta();
      bump();
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <form className="addmember" onSubmit={submit}>
      <label className="field">
        <span>{t("name")}</span>
        <input value={form.name} onChange={upd("name")} required />
      </label>
      <label className="field">
        <span>{t("job_title")}</span>
        <input value={form.title} onChange={upd("title")} />
      </label>
      <label className="field">
        <span>{t("email")}</span>
        <input type="email" value={form.email} onChange={upd("email")} required dir="ltr" />
      </label>
      <label className="field">
        <span>{t("password")}</span>
        <input type="password" value={form.password} onChange={upd("password")} minLength={8} required dir="ltr" autoComplete="new-password" />
      </label>
      <label className="field">
        <span>{t("role")}</span>
        <select value={form.role} onChange={upd("role")}>
          <option value="member">{t("role_member")}</option>
          <option value="lead">{t("role_lead")}</option>
        </select>
      </label>
      <div className="addmember__actions">
        <button className="btn" disabled={busy}>
          {t("save")}
        </button>
        <button type="button" className="btn btn--ghost" onClick={onDone}>
          {t("cancel")}
        </button>
      </div>
      {error ? (
        <div className="form-error" role="alert">
          {error}
        </div>
      ) : null}
    </form>
  );
}
