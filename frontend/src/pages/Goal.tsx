import { useState, type FormEvent } from "react";
import { Insights } from "../components/AiPanels";
import { BurnUp, GoalSummary, MilestoneStatusTag, MilestoneTimeline } from "../components/charts";
import { ErrorState, Loading, Section } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { bump, useDataVersion } from "../lib/bus";
import { shortDate } from "../lib/format";
import type { MilestoneRow, Timeline } from "../lib/types";

export default function GoalPage() {
  const { t, user, lang, refreshMeta } = useApp();
  const v = useDataVersion();
  const { data, error, loading, reload } = useAsync(() => api.get<Timeline>("/api/timeline"), [v]);
  const [editProject, setEditProject] = useState(false);
  const [editMs, setEditMs] = useState<MilestoneRow | "new" | null>(null);
  const isLead = user?.role === "lead";

  if (loading && !data) return <Loading rows={8} />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;

  const saved = async () => {
    await refreshMeta();
    bump();
  };

  return (
    <div className="page goalpage">
      <header className="page__head">
        <div>
          <h1>{t("goal_title")}</h1>
        </div>
        {isLead ? (
          <div className="toolbar">
            <button className="btn btn--ghost" onClick={() => setEditProject((x) => !x)}>
              {t("edit_project")}
            </button>
            <button className="btn" onClick={() => setEditMs("new")}>
              + {t("add_milestone")}
            </button>
          </div>
        ) : null}
      </header>

      {editProject && data.project ? <ProjectForm tl={data} onDone={() => { setEditProject(false); void saved(); }} /> : null}
      {data.project ? <GoalSummary tl={data} /> : null}

      {data.project && data.burnup.length ? (
        <Section title={t("burnup_title")} hint={t("burnup_hint")}>
          <BurnUp tl={data} />
        </Section>
      ) : null}

      <Section title={t("milestones_title")} hint={t("milestones_hint")}>
        {editMs ? <MilestoneForm ms={editMs === "new" ? null : editMs} onDone={() => { setEditMs(null); void saved(); }} /> : null}
        <MilestoneTimeline tl={data} />
        <table className="table mstable">
          <thead>
            <tr>
              <th>{t("milestone")}</th>
              <th>{t("status")}</th>
              <th className="num">{t("work_done")}</th>
              <th className="num">{t("due")}</th>
              {isLead ? <th /> : null}
            </tr>
          </thead>
          <tbody>
            {data.milestones.map((m) => (
              <tr key={m.id}>
                <td>
                  <strong>{m.title}</strong>
                  {m.description ? <div className="muted small">{m.description}</div> : null}
                </td>
                <td><MilestoneStatusTag status={m.status} /></td>
                <td className="num">{m.done}/{m.total} ({m.done_pct}%)</td>
                <td className="num">{shortDate(m.due_date, lang)}</td>
                {isLead ? (
                  <td className="num">
                    <button className="linkbtn" onClick={() => setEditMs(m)}>{t("edit")}</button>
                  </td>
                ) : null}
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title={t("ai_insights")} hint={t("ai_insights_hint")}>
        <Insights />
      </Section>
    </div>
  );
}

function ProjectForm({ tl, onDone }: { tl: Timeline; onDone: () => void }) {
  const { t } = useApp();
  const p = tl.project!;
  const [f, setF] = useState({ name: p.name, goal: p.goal ?? "", start_date: p.start_date, end_date: p.end_date });
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.put("/api/project", f);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  return (
    <form className="addmember" onSubmit={submit}>
      <label className="field"><span>{t("project_name")}</span><input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
      <label className="field"><span>{t("start")}</span><input type="date" dir="ltr" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} required /></label>
      <label className="field"><span>{t("end")}</span><input type="date" dir="ltr" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} required /></label>
      <label className="field addmember__wide"><span>{t("goal_label")}</span><textarea rows={2} value={f.goal} onChange={(e) => setF({ ...f, goal: e.target.value })} /></label>
      <div className="addmember__actions">
        <button className="btn">{t("save")}</button>
        <button type="button" className="btn btn--ghost" onClick={onDone}>{t("cancel")}</button>
      </div>
      {error ? <div className="form-error">{error}</div> : null}
    </form>
  );
}

function MilestoneForm({ ms, onDone }: { ms: MilestoneRow | null; onDone: () => void }) {
  const { t } = useApp();
  const [f, setF] = useState({ title: ms?.title ?? "", description: ms?.description ?? "", due_date: ms?.due_date ?? "" });
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    try {
      if (ms) await api.put(`/api/milestones/${ms.id}`, f);
      else await api.post("/api/milestones", f);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    }
  };
  const remove = async () => {
    if (!ms || !window.confirm(t("confirm_delete"))) return;
    await api.del(`/api/milestones/${ms.id}`);
    onDone();
  };
  return (
    <form className="addmember" onSubmit={submit}>
      <label className="field"><span>{t("title")}</span><input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} required /></label>
      <label className="field"><span>{t("due")}</span><input type="date" dir="ltr" value={f.due_date} onChange={(e) => setF({ ...f, due_date: e.target.value })} required /></label>
      <label className="field addmember__wide"><span>{t("description")}</span><input value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
      <div className="addmember__actions">
        <button className="btn">{t("save")}</button>
        <button type="button" className="btn btn--ghost" onClick={onDone}>{t("cancel")}</button>
        {ms ? <button type="button" className="btn btn--ghost btn--danger" onClick={remove}>{t("delete")}</button> : null}
      </div>
      {error ? <div className="form-error">{error}</div> : null}
    </form>
  );
}
