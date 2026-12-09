import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { DeptBars, StatusStack, TrendChart } from "../components/charts";
import { useOpenEmployee } from "../components/EmployeeDrawer";
import { Delta, ErrorState, Kpi, Loading, NoData, Section, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { delta, pct, periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import type { Dashboard, RiskGoal } from "../lib/types";

const NEEDS_ATTENTION = "At Risk,Below Target";
const MET_TARGET = "Exceeded,Achieved";

export default function OverviewPage() {
  const [showAllRisk, setShowAllRisk] = useState(false);
  const { t, period, lang, deptName, meta } = useApp();
  const navigate = useNavigate();
  const openEmployee = useOpenEmployee();
  const { data, error, loading, reload } = useAsync(() => api.get<Dashboard>("/api/dashboard", { period }), [period]);

  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading && !data) return <Loading rows={6} />;
  if (!data || data.empty) return <NoData />;

  const s = data.summary;
  const dist = s.status_distribution;
  const attention = (dist["At Risk"] ?? 0) + (dist["Below Target"] ?? 0);
  const ranked = data.departments.filter((d) => d.score !== null);
  const best = ranked[0];
  const worst = ranked[ranked.length - 1];
  const lowest = worst;
  const deptByName = (name: string | null | undefined) => meta?.departments.find((d) => d.name === name);
  const dn = (name: string | null | undefined) => deptName(name, deptByName(name)?.name_ar);
  const deptLink = (name: string | null | undefined) => {
    const d = deptByName(name);
    return d ? (
      <Link to={`/departments/${d.id}`} className="textlink">
        {dn(name)}
      </Link>
    ) : (
      <span>{dn(name)}</span>
    );
  };
  const openRisk = (g: RiskGoal) => {
    if (g.employee_id) openEmployee(g.employee_id);
    else if (g.department_id) navigate(`/departments/${g.department_id}`);
  };
  const risks = showAllRisk ? data.at_risk_goals : data.at_risk_goals.slice(0, 5);

  return (
    <div className={`page ${loading ? "is-refreshing" : ""}`}>
      <header className="page__head">
        <div>
          <div className="eyebrow">
            {meta?.scope === "Organization-wide" ? t("organization") : meta?.scope} · {periodLabel(s.period, lang)}
          </div>
          <h1>{t("overview_title")}</h1>
        </div>
        <Link to="/analyst" className="btn btn--ghost">
          {t("ask_ai")} →
        </Link>
      </header>

      {/* Plain-language summary: every number comes from the analytics engine. */}
      <section className="brief">
        <div className="brief__label">{t("in_short")}</div>
        <ul className="brief__list">
          <li>
            {t("sum_overall", { v: pct(s.overall_achievement), p: periodLabel(s.period, lang) })}
            {s.previous_period ? (
              <>
                {" "}(<span className={`delta ${(s.overall_change_pp ?? 0) > 0 ? "delta--up" : (s.overall_change_pp ?? 0) < 0 ? "delta--down" : ""}`}>{t("sum_change", { d: delta(s.overall_change_pp), prev: periodLabel(s.previous_period, lang) })}</span>).
              </>
            ) : (
              "."
            )}
          </li>
          <li>{t("sum_people", { a: s.employees_achieved, n: s.employees_measured, r: attention })}</li>
          {best && worst && best !== worst ? (
            <li>
              {t("sum_best")}{" "}
              {deptLink(best.name)} ({pct(best.score)}).{" "}
              {t("sum_worst")}{" "}
              {deptLink(worst.name)} ({pct(worst.score)}).
            </li>
          ) : null}
          {s.goals_at_risk_count ? <li>{t("sum_goals", { g: s.goals_at_risk_count })}</li> : null}
        </ul>
      </section>

      <div className="kpis kpis--4">
        <Kpi
          label={t("overall_achievement")}
          value={pct(s.overall_achievement)}
          sub={s.previous_period ? <><Delta value={s.overall_change_pp} unit={t("pts")} /> {t("vs")} {periodLabel(s.previous_period, lang)}</> : null}
          accent
        />
        <Kpi label={t("met_target")} value={<span className="text-pos">{s.employees_achieved}</span>} sub={t("of_employees", { n: s.employees_measured })} to={`/employees?status=${encodeURIComponent(MET_TARGET)}`} />
        <Kpi label={t("need_attention")} value={<span className={attention ? "text-accent" : ""}>{attention}</span>} sub={t("of_employees", { n: s.employees_measured })} to={`/employees?status=${encodeURIComponent(NEEDS_ATTENTION)}`} />
        <Kpi label={t("goals_at_risk")} value={s.goals_at_risk_count} sub={t("hint_risk")} to="#risk" />
      </div>

      <div className="grid grid--2-1">
        <Section title={t("dept_comparison")} hint={t("hint_depts")}>
          <DeptBars
            rows={data.departments.map((d) => ({ id: d.department_id, name: deptName(d.name, d.name_ar), score: d.score, compare: d.compare_score }))}
            onSelect={(id) => navigate(`/departments/${id}`)}
          />
          <ul className="deptlinks">
            {data.departments.map((d) => (
              <li key={d.department_id}>
                <Link to={`/departments/${d.department_id}`}>
                  <span>{deptName(d.name, d.name_ar)}</span>
                  <span className="mono">{pct(d.score)}</span>
                  <Delta value={d.change_pp} />
                  <span aria-hidden className="go">→</span>
                </Link>
              </li>
            ))}
          </ul>
        </Section>
        <Section title={t("status_distribution")} hint={t("hint_status")}>
          <StatusStack dist={dist} linkFor={(k) => `/employees?status=${encodeURIComponent(k)}`} />
          <p className="note mt">{t("status_meaning")}</p>
        </Section>
      </div>

      <div className="grid grid--2-1">
        <Section title={t("monthly_trend")} hint={t("hint_trend")}>
          <TrendChart
            key={s.period}
            series={data.trends.series}
            lines={[{ key: "organization", label: t("organization") }, ...data.trends.departments.map((d) => ({ key: d, label: dn(d) }))]}
            highlight={lowest?.name}
          />
        </Section>
        <Section id="risk" title={t("at_risk_title")} hint={t("hint_risk")} aside={<span className="muted mono">{data.at_risk_total}</span>}>
          {risks.length ? (
            <ul className="risklist">
              {risks.map((g) => (
                <li key={`${g.level}-${g.goal_id}-${g.employee ?? ""}`}>
                  <button className="risklist__btn" onClick={() => openRisk(g)}>
                    <span className="risklist__main">
                      <strong>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</strong>
                      <span className="muted small">
                        {t(`level_${g.level}` as TKey)} · {g.employee ?? dn(g.department)}
                      </span>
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
            <button className="linkbtn mt" onClick={() => setShowAllRisk((v) => !v)}>
              {showAllRisk ? t("show_less") : `${t("show_more")} (${data.at_risk_goals.length - 5})`}
            </button>
          ) : null}
        </Section>
      </div>

      <div className="grid grid--1-1">
        <Section title={t("movers_title")} hint={t("hint_movers")}>
          {data.movers.previous_period ? (
            <div className="movers">
              {(["improved", "declined"] as const).map((k) => (
                <div key={k}>
                  <div className="eyebrow">{t(k)}</div>
                  <ul className="personlist">
                    {data.movers[k].map((m) => (
                      <li key={m.employee_id}>
                        <button onClick={() => openEmployee(m.employee_id)}>
                          <span>
                            <strong>{m.name}</strong>
                            <span className="muted small personlist__sub">{dn(m.department)}</span>
                          </span>
                          <span className="mono">{pct(m.score)}</span>
                          <Delta value={m.change_pp} />
                        </button>
                      </li>
                    ))}
                    {!data.movers[k].length ? <li className="muted">{t("none")}</li> : null}
                  </ul>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
        </Section>
        <Section title={t("anomalies_title")} hint={t("hint_unusual")}>
          {data.anomalies.length ? (
            <ul className="personlist">
              {data.anomalies.map((a) => (
                <li key={a.employee_id}>
                  <button onClick={() => openEmployee(a.employee_id)}>
                    <span>
                      <strong>{a.name}</strong>
                      <span className="muted small personlist__sub">{dn(a.department)}</span>
                    </span>
                    <span className="mono">
                      {pct(a.previous_score)} → {pct(a.score)}
                    </span>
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
    </div>
  );
}
