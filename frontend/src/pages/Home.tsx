import { Link } from "react-router-dom";
import { ActivityList } from "../components/Activity";
import { Insights } from "../components/AiPanels";
import { GoalSummary, MilestoneTimeline } from "../components/charts";
import { Avatar, ErrorState, Loading, Progress, Section } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { bump, useDataVersion } from "../lib/bus";
import { shortDate } from "../lib/format";
import type { Task, TeamSummary, Timeline } from "../lib/types";

export default function HomePage() {
  const { t, lang, cat, user } = useApp();
  const v = useDataVersion();
  const { data, error, loading, reload } = useAsync(() => api.get<TeamSummary>("/api/summary"), [v]);
  const tl = useAsync(() => api.get<Timeline>("/api/timeline"), [v]);

  if (loading && !data) return <Loading rows={6} />;
  if (error || !data) return <ErrorState message={error ?? ""} onRetry={reload} />;

  const tot = data.totals;
  return (
    <div className="page home">
      <header className="page__head">
        <div>
          <div className="eyebrow">{shortDate(data.today, lang)}</div>
          <h1>{t("home_title")}</h1>
        </div>
        <Link className="btn" to="?task=new">
          + {t("new_task")}
        </Link>
      </header>

      {tl.data?.project ? (
        <Link to="/goal" className="goal-link" aria-label={t("see_goal")}>
          <GoalSummary tl={tl.data} />
        </Link>
      ) : null}

      <div className="split split--ai">
        <Section title={`✦ ${t("ai_insights")}`} hint={t("ai_insights_hint")}>
          <Insights limit={4} />
        </Section>
        {tl.data?.milestones.length ? (
          <Section title={t("milestones_title")} aside={<Link to="/goal" className="linkbtn">{t("see_goal")} →</Link>}>
            <MilestoneTimeline tl={tl.data} compact />
          </Section>
        ) : null}
      </div>

      <section className="brief">
        <div className="eyebrow">{t("in_short")}</div>
        <p className="brief__lead">{t("sum_tasks", { done: tot.done, total: tot.total, pct: tot.done_pct, doing: tot.doing, todo: tot.todo })}</p>
        <div className="brief__chips">
          <Link to="/tasks?overdue=1" className={`chip chip--link ${tot.overdue ? "chip--alert" : ""}`}>
            {t("sum_late", { n: tot.overdue })} →
          </Link>
          <Link to="/tasks?assignee=none" className="chip chip--link">
            {t("sum_free", { n: data.unassigned })} →
          </Link>
          <Link to="/tasks?status=done" className="chip chip--link chip--good">
            {t("sum_week", { n: data.done_last_7_days })} →
          </Link>
        </div>
      </section>

      <Section title={t("progress_by_area")} hint={t("progress_hint")}>
        <div className="areas">
          {data.categories
            .filter((c) => c.total > 0)
            .map((c) => (
              <Link key={c.category} to={`/tasks?category=${c.category}`} className={`area area--${c.category}`}>
                <div className="area__head">
                  <strong>{cat(c.category)}</strong>
                  <span className="area__pct">{c.done_pct}%</span>
                </div>
                <Progress done={c.done} total={c.total} />
                <div className="area__meta">
                  {t("done_of", { done: c.done, total: c.total })}
                  {c.doing ? ` · ${c.doing} ${t("status_doing")}` : ""}
                  {c.overdue ? <span className="text-accent"> · {c.overdue} {t("overdue")}</span> : null}
                </div>
              </Link>
            ))}
        </div>
      </Section>

      <Section title={t("who_does_what")} hint={t("who_hint")}>
        <div className="people">
          {data.members.map((m) => (
            <Link key={m.id} to={`/tasks?assignee=${m.id}`} className="person-row">
              <Avatar name={m.name} />
              <div className="person-row__who">
                <strong>{m.name}</strong>
                <span className="muted">{m.title}</span>
              </div>
              <div className="person-row__now">
                <span className="eyebrow">{t("working_on")}</span>
                {m.doing_tasks.length ? <span>{m.doing_tasks.map((x, i) => <span key={x.id}>{i ? (lang === "ar" ? "، " : ", ") : ""}<bdi>{x.title}</bdi></span>)}</span> : <span className="muted">{t("nothing_now")}</span>}
              </div>
              <div className="person-row__count">
                <span className="good">{m.done}</span>
                <small>
                  {" / "}
                  {m.total}
                </small>
                <div className="muted small">{t("status_done")}</div>
              </div>
            </Link>
          ))}
        </div>
      </Section>

      <div className="split">
        <Section title={t("needs_attention")}>
          <h3 className="subhead">
            {t("overdue")} <span className="count">{data.overdue_tasks.length}</span>
          </h3>
          <TaskLines tasks={data.overdue_tasks} />
          <h3 className="subhead">
            {t("no_owner")} <span className="count">{data.unassigned_tasks.length}</span>
          </h3>
          <TaskLines tasks={data.unassigned_tasks} claim={user?.role !== "lead"} />
        </Section>
        <Section title={t("recent")} aside={<Link to="/tasks" className="linkbtn">{t("nav_tasks")} →</Link>}>
          <ActivityList items={data.activity} />
        </Section>
      </div>
    </div>
  );
}

function TaskLines({ tasks, claim = false }: { tasks: Task[]; claim?: boolean }) {
  const { t, lang, cat } = useApp();
  if (!tasks.length) return <p className="muted small">{t("all_clear")}</p>;
  return (
    <ul className="lines">
      {tasks.map((x) => (
        <li key={x.id}>
          <Link to={`?task=${x.id}`} className="lines__main">
            <span className={`dot dot--${x.category}`} aria-hidden />
            <span>
              <strong><bdi>{x.title}</bdi></strong>
              <span className="muted small">
                {" · "}
                {cat(x.category)}
                {x.assignee ? <> · <bdi>{x.assignee}</bdi></> : null}
                {x.due_date ? <> · <bdi>{shortDate(x.due_date, lang)}</bdi></> : null}
              </span>
            </span>
          </Link>
          {claim && !x.assignee_id ? (
            <button
              className="btn btn--sm btn--ghost"
              onClick={async () => {
                await api.post(`/api/tasks/${x.id}/claim`);
                bump();
              }}
            >
              {t("take_it")}
            </button>
          ) : null}
        </li>
      ))}
    </ul>
  );
}
