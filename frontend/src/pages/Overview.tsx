import { useState } from "react";
import { Link } from "react-router-dom";
import { DeptBars, StatusStack, TrendChart } from "../components/charts";
import { Delta, ErrorState, Kpi, Loading, NoData, ScoreBar, Section, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { pct, periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import type { Dashboard } from "../lib/types";

export default function OverviewPage() {
  const [showAllRisk, setShowAllRisk] = useState(false);
  const { t, period, lang, deptName, meta } = useApp();
  const { data, error, loading, reload } = useAsync(() => api.get<Dashboard>("/api/dashboard", { period }), [period]);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading && !data) return <Loading rows={6} />;
  if (!data || data.empty) return <NoData />;
  const s = data.summary;
  const lowest = [...data.departments].filter((d) => d.score !== null).pop();

  return (
    <div className={`page ${loading ? "is-refreshing" : ""}`}>
      <header className="page__head">
        <div>
          <div className="eyebrow">{meta?.scope === "Organization-wide" ? t("organization") : meta?.scope} · {periodLabel(s.period, lang)}</div>
          <h1>{t("overview_title")}</h1>
        </div>
        <Link to="/analyst" className="btn">
          {t("ask_ai")} →
        </Link>
      </header>

      <div className="kpis">
        <Kpi
          label={t("overall_achievement")}
          value={pct(s.overall_achievement)}
          sub={
            s.previous_period ? (
              <>
                <Delta value={s.overall_change_pp} unit={t("pts")} /> {t("vs")} {periodLabel(s.previous_period, lang)}
              </>
            ) : null
          }
          accent
        />
        <Kpi label={t("total_goals")} value={s.total_goals} sub={`${s.goals_by_level.organization} · ${s.goals_by_level.department} · ${s.goals_by_level.individual} — ${t("org_dept_ind")}`} />
        <Kpi label={t("employees_achieved")} value={s.employees_achieved} sub={t("of_employees", { n: s.employees_measured })} />
        <Kpi label={t("employees_exceeded")} value={s.employees_exceeded} sub="≥ 105%" />
        <Kpi label={t("employees_below")} value={s.employees_below_target} sub="< 100%" />
        <Kpi label={t("goals_at_risk")} value={<span className={s.goals_at_risk_count ? "text-accent" : ""}>{s.goals_at_risk_count}</span>} sub={t("reason_below_threshold") + " / " + t("reason_declining_two_periods")} />
      </div>

      <div className="grid grid--2-1">
        <Section index="01" title={t("monthly_trend")}>
          <TrendChart
            series={data.trends.series}
            lines={[{ key: "organization", label: t("organization") }, ...data.trends.departments.map((d) => ({ key: d, label: deptName(d, meta?.departments.find((x) => x.name === d)?.name_ar) }))]}
            highlight={lowest?.name}
          />
        </Section>
        <Section index="02" title={t("status_distribution")}>
          <StatusStack dist={s.status_distribution} />
        </Section>
      </div>

      <div className="grid grid--1-1">
        <Section index="03" title={t("dept_comparison")} aside={<Link to="/departments" className="linkbtn">{t("view_all")} →</Link>}>
          <DeptBars rows={data.departments.map((d) => ({ name: deptName(d.name, d.name_ar), score: d.score, compare: d.compare_score }))} />
        </Section>
        <Section index="04" title={t("at_risk_title")} aside={<span className="muted mono">{data.at_risk_total}</span>}>
          {data.at_risk_goals.length ? (
            <ul className="risklist">
              {(showAllRisk ? data.at_risk_goals : data.at_risk_goals.slice(0, 5)).map((g) => (
                <li key={`${g.level}-${g.goal_id}`}>
                  <div className="risklist__main">
                    <span className="tag">{t(`level_${g.level}` as TKey)}</span>
                    <strong>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</strong>
                    <span className="muted">{g.employee ?? (g.department ? deptName(g.department, meta?.departments.find((d) => d.name === g.department)?.name_ar) : "")}</span>
                  </div>
                  <div className="risklist__meta">
                    <span className="mono">{pct(g.achievement)}</span>
                    <StatusPill status={g.status} />
                    {g.reasons.includes("declining_two_periods") ? <span className="tag tag--accent">↘ {t("reason_declining_two_periods")}</span> : null}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
          {data.at_risk_goals.length > 5 ? (
            <button className="linkbtn mt" onClick={() => setShowAllRisk((v) => !v)}>
              {showAllRisk ? t("show_less") : `${t("show_more")} (${data.at_risk_goals.length - 5})`}
            </button>
          ) : null}
        </Section>
      </div>

      <div className="grid grid--1-1">
        <Section index="05" title={t("movers_title")}>
          {data.movers.previous_period ? (
            <div className="movers">
              {(["improved", "declined"] as const).map((k) => (
                <div key={k}>
                  <div className="eyebrow">{t(k)}</div>
                  <table className="table table--compact">
                    <tbody>
                      {data.movers[k].map((m) => (
                        <tr key={m.employee_id}>
                          <td>
                            <strong>{m.name}</strong>
                            <div className="muted small">{deptName(m.department, meta?.departments.find((d) => d.name === m.department)?.name_ar)}</div>
                          </td>
                          <td className="num">{pct(m.score)}</td>
                          <td className="num">
                            <Delta value={m.change_pp} />
                          </td>
                        </tr>
                      ))}
                      {!data.movers[k].length ? (
                        <tr>
                          <td className="muted">{t("none")}</td>
                        </tr>
                      ) : null}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
        </Section>
        <Section index="06" title={t("anomalies_title")}>
          <p className="note">{t("anomalies_note")}</p>
          {data.anomalies.length ? (
            <ul className="anomalies">
              {data.anomalies.map((a) => (
                <li key={a.employee_id} className={a.direction === "drop" ? "is-drop" : "is-spike"}>
                  <div>
                    <strong>{a.name}</strong> <span className="muted">· {deptName(a.department, meta?.departments.find((d) => d.name === a.department)?.name_ar)}</span>
                  </div>
                  <div className="anomalies__fig">
                    <span className="mono">{pct(a.previous_score)} → {pct(a.score)}</span>
                    <Delta value={a.change_pp} unit={t("pts")} />
                    <span className="mono muted">z {a.z_score}</span>
                  </div>
                  <ScoreBar value={a.score} compact />
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
        </Section>
      </div>
    </div>
  );
}
