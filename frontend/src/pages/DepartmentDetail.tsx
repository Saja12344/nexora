import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { StatusStack, TrendChart } from "../components/charts";
import { useOpenEmployee } from "../components/EmployeeDrawer";
import { Delta, EmptyState, ErrorState, Kpi, Loading, NoData, ScoreBar, Section, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { delta, pct, periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import type { Anomaly, DepartmentRow, EmployeeRow, RiskGoal } from "../lib/types";
import { Contributions } from "./Departments";

interface Profile {
  period: string;
  department: DepartmentRow & { department_goals: { goal_id: number; code: string; title: string; title_ar: string | null; achievement: number | null; status: string | null; unit: string; target: number | null; actual: number | null }[] };
  departments_count: number;
  trend: { period: string; department: number | null; organization: number | null }[];
  employees: EmployeeRow[];
  status_distribution: Record<string, number>;
  at_risk_goals: RiskGoal[];
  anomalies: Anomaly[];
}

export default function DepartmentDetailPage() {
  const { id } = useParams();
  const deptId = Number(id);
  const { t, period, lang, deptName, meta } = useApp();
  const openEmployee = useOpenEmployee();
  const [allRisk, setAllRisk] = useState(false);
  const { data, error, loading, reload } = useAsync(() => api.get<Profile>(`/api/departments/${deptId}`, { period }), [deptId, period]);

  if (meta && !meta.periods.length) return <NoData />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading && !data) return <Loading rows={8} />;
  if (!data) return null;

  const d = data.department;
  const name = deptName(d.name, d.name_ar);
  const attention = (data.status_distribution["At Risk"] ?? 0) + (data.status_distribution["Below Target"] ?? 0);
  const others = meta?.departments.filter((x) => x.id !== deptId) ?? [];

  return (
    <div className={`page ${loading ? "is-refreshing" : ""}`}>
      <nav className="crumbs" aria-label="breadcrumb">
        <Link to="/departments">{t("all_departments_link")}</Link>
        <span aria-hidden>/</span>
        <span>{name}</span>
      </nav>
      <header className="page__head">
        <div>
          <div className="eyebrow">{periodLabel(data.period, lang)}</div>
          <h1>{name}</h1>
        </div>
        <StatusPill status={d.status} />
      </header>

      <section className="brief">
        <div className="brief__label">{t("in_short")}</div>
        <p className="brief__text">
          {t("dept_summary", {
            d: name,
            v: pct(d.score),
            p: periodLabel(data.period, lang),
            c: delta(d.change_pp),
            a: d.employees_achieved,
            n: d.employees,
          })}
        </p>
      </section>

      <div className="kpis kpis--4">
        <Kpi label={t("score")} value={pct(d.score)} sub={<Delta value={d.change_pp} unit={t("pts")} />} accent />
        <Kpi label={t("dept_rank")} value={t("rank_of", { r: d.rank, n: data.departments_count })} />
        <Kpi label={t("met_target")} value={<span className="text-pos">{d.employees_achieved}</span>} sub={t("of_employees", { n: d.employees })} to={`/employees?department=${deptId}&status=${encodeURIComponent("Exceeded,Achieved")}`} />
        <Kpi label={t("need_attention")} value={<span className={attention ? "text-accent" : ""}>{attention}</span>} sub={t("of_employees", { n: d.employees })} to={`/employees?department=${deptId}&status=${encodeURIComponent("At Risk,Below Target")}`} />
      </div>

      <div className="grid grid--2-1">
        <Section title={t("dept_trend")}>
          <TrendChart
            series={data.trend.map((r) => ({ period: r.period, organization: r.organization, department: r.department }))}
            lines={[{ key: "organization", label: t("organization") }, { key: "department", label: name }]}
            highlight="department"
          />
        </Section>
        <Section title={t("status_distribution")} hint={t("hint_status")}>
          <StatusStack dist={data.status_distribution} linkFor={(k) => `/employees?department=${deptId}&status=${encodeURIComponent(k)}`} />
        </Section>
      </div>

      <Section title={t("dept_goals")} hint={t("hint_dept_goals")}>
        <table className="table">
          <thead>
            <tr>
              <th>{t("goal")}</th>
              <th className="num">{t("achievement")}</th>
              <th className="col-bar" aria-hidden />
              <th>{t("status")}</th>
            </tr>
          </thead>
          <tbody>
            {d.department_goals.map((g) => (
              <tr key={g.goal_id}>
                <td>
                  <strong>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</strong>
                </td>
                <td className="num mono strong">{pct(g.achievement)}</td>
                <td className="col-bar"><ScoreBar value={g.achievement} /></td>
                <td><StatusPill status={g.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title={t("employees_title")} hint={t("hint_people")} aside={<span className="muted mono">{data.employees.length}</span>}>
        {data.employees.length ? (
          <div className="table-wrap">
            <table className="table table--interactive">
              <thead>
                <tr>
                  <th>{t("employee")}</th>
                  <th className="num">{t("score")}</th>
                  <th className="col-bar" aria-hidden />
                  <th className="num">{t("change")}</th>
                  <th>{t("status")}</th>
                  <th className="num">{t("goals_met")}</th>
                </tr>
              </thead>
              <tbody>
                {data.employees.map((e) => (
                  <tr key={e.employee_id} onClick={() => openEmployee(e.employee_id)} tabIndex={0} onKeyDown={(ev) => ev.key === "Enter" && openEmployee(e.employee_id)}>
                    <td>
                      <strong>{e.name}</strong>
                      <div className="muted small">{e.job_title}</div>
                    </td>
                    <td className="num mono strong">{pct(e.score)}</td>
                    <td className="col-bar"><ScoreBar value={e.score} /></td>
                    <td className="num"><Delta value={e.change_pp} /></td>
                    <td><StatusPill status={e.status} /></td>
                    <td className="num mono">{e.goals_met}/{e.goals}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState title={t("no_match")} />
        )}
      </Section>

      <div className="grid grid--1-1">
        <Section title={t("at_risk_title")} hint={t("hint_risk")}>
          {data.at_risk_goals.length ? (
            <ul className="risklist">
              {(allRisk ? data.at_risk_goals : data.at_risk_goals.slice(0, 5)).map((g) => (
                <li key={`${g.level}-${g.goal_id}-${g.employee ?? ""}`}>
                  <button className="risklist__btn" onClick={() => g.employee_id && openEmployee(g.employee_id)} disabled={!g.employee_id}>
                    <span className="risklist__main">
                      <strong>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</strong>
                      <span className="muted small">{t(`level_${g.level}` as TKey)}{g.employee ? ` · ${g.employee}` : ""}</span>
                    </span>
                    <span className="risklist__meta">
                      <span className="mono">{pct(g.achievement)}</span>
                      <StatusPill status={g.status} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
          {data.at_risk_goals.length > 5 ? (
            <button className="linkbtn mt" onClick={() => setAllRisk((v) => !v)}>
              {allRisk ? t("show_less") : `${t("show_more")} (${data.at_risk_goals.length - 5})`}
            </button>
          ) : null}
        </Section>
        <Section title={t("anomalies_title")} hint={t("hint_unusual")}>
          {data.anomalies.length ? (
            <ul className="personlist">
              {data.anomalies.map((a) => (
                <li key={a.employee_id}>
                  <button onClick={() => openEmployee(a.employee_id)}>
                    <span><strong>{a.name}</strong></span>
                    <span className="mono">{pct(a.previous_score)} → {pct(a.score)}</span>
                    <Delta value={a.change_pp} unit={t("pts")} />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
        </Section>
      </div>

      <Contributions deptId={deptId} dept={d} />

      {others.length ? (
        <nav className="otherdepts">
          <span className="muted small">{t("all_departments_link")}:</span>
          {others.map((o) => (
            <Link key={o.id} to={`/departments/${o.id}`} className="chip">
              {deptName(o.name, o.name_ar)}
            </Link>
          ))}
        </nav>
      ) : null}
    </div>
  );
}
