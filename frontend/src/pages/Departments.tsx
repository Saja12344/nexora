import { useEffect, useState } from "react";
import { DeptBars } from "../components/charts";
import { Delta, ErrorState, Kpi, Loading, NoData, ScoreBar, Section, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { num, pct, periodLabel } from "../lib/format";
import type { DepartmentRow } from "../lib/types";

interface DeptResponse {
  period: string;
  departments: DepartmentRow[];
  comparison: {
    available: boolean;
    current: string;
    previous: string;
    organization?: { current: number; previous: number; change_pp: number };
    status_moves?: { improved_into_achieved: number; dropped_below_target: number };
  };
}

interface Contribution {
  goal_id: number;
  code: string;
  title: string;
  title_ar: string | null;
  rollup: string;
  unit: string;
  achievement: number | null;
  status: string | null;
  contributors: { employee_id: number; employee: string; goal: string; achievement: number | null; status: string | null; actual: number | null; target: number | null; share_of_actual_pct: number | null; weight_share_pct: number | null }[];
}

export default function DepartmentsPage() {
  const { t, period, meta, lang, deptName } = useApp();
  const [compare, setCompare] = useState<string>("");
  const [selected, setSelected] = useState<number | null>(null);
  const { data, error, loading, reload } = useAsync(
    () => api.get<DeptResponse>("/api/departments", { period, compare_to: compare }),
    [period, compare],
  );
  useEffect(() => {
    if (data && selected === null && data.departments.length) setSelected(data.departments[data.departments.length - 1].department_id);
  }, [data, selected]);

  if (meta && !meta.periods.length) return <NoData />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading && !data) return <Loading rows={6} />;
  if (!data) return null;
  const c = data.comparison;
  const ranked = data.departments.filter((d) => d.score !== null);
  const best = ranked[0];
  const worst = ranked[ranked.length - 1];

  return (
    <div className={`page ${loading ? "is-refreshing" : ""}`}>
      <header className="page__head">
        <div>
          <div className="eyebrow">
            {periodLabel(data.period, lang)} {c.available ? `· ${t("vs")} ${periodLabel(c.previous, lang)}` : ""}
          </div>
          <h1>{t("departments_title")}</h1>
        </div>
        <label className="field field--inline">
          <span>{t("compare_with")}</span>
          <select value={compare} onChange={(e) => setCompare(e.target.value)}>
            <option value="">{t("previous")} (auto)</option>
            {meta?.periods.filter((p) => p !== data.period).reverse().map((p) => (
              <option key={p} value={p}>
                {periodLabel(p, lang)}
              </option>
            ))}
          </select>
        </label>
      </header>

      {c.available && c.organization ? (
        <div className="kpis kpis--4">
          <Kpi label={t("organization")} value={pct(c.organization.current)} sub={<><Delta value={c.organization.change_pp} unit={t("pts")} /> {t("vs")} {periodLabel(c.previous, lang)}</>} accent />
          {best ? <Kpi label={t("high_performing")} value={deptName(best.name, best.name_ar)} sub={pct(best.score)} /> : null}
          {worst ? <Kpi label={t("biggest_gap")} value={deptName(worst.name, worst.name_ar)} sub={`${pct(worst.score)} · ${t("gap")} ${num(worst.gap_to_target_pp)} ${t("pts")}`} /> : null}
          <Kpi label={`${t("improved_into")} / ${t("dropped_below")}`} value={`${c.status_moves?.improved_into_achieved ?? 0} / ${c.status_moves?.dropped_below_target ?? 0}`} />
        </div>
      ) : null}

      <div className="grid grid--1-1">
        <Section index="01" title={t("dept_comparison")}>
          <DeptBars rows={data.departments.map((d) => ({ name: deptName(d.name, d.name_ar), score: d.score, compare: d.compare_score }))} />
        </Section>
        <Section index="02" title={t("rank")}>
          <table className="table table--interactive">
            <thead>
              <tr>
                <th className="num">#</th>
                <th>{t("department")}</th>
                <th className="num">{t("current")}</th>
                <th className="num">{t("change")}</th>
                <th className="num">{t("achievement_rate")}</th>
                <th className="num">{t("at_risk_people")}</th>
                <th>{t("status")}</th>
              </tr>
            </thead>
            <tbody>
              {data.departments.map((d) => (
                <tr key={d.department_id} className={selected === d.department_id ? "is-selected" : ""} onClick={() => setSelected(d.department_id)} tabIndex={0} onKeyDown={(e) => e.key === "Enter" && setSelected(d.department_id)}>
                  <td className="num mono">{d.rank}</td>
                  <td>
                    <strong>{deptName(d.name, d.name_ar)}</strong>
                    <div className="muted small">{d.employees} · {t("previous")} {pct(d.compare_score)}</div>
                  </td>
                  <td className="num mono strong">{pct(d.score)}</td>
                  <td className="num"><Delta value={d.change_pp} /></td>
                  <td className="num mono">{pct(d.achievement_rate, 0)}</td>
                  <td className="num mono">{d.employees_at_risk}</td>
                  <td><StatusPill status={d.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      </div>

      {selected !== null ? <Contributions deptId={selected} dept={data.departments.find((d) => d.department_id === selected)} /> : <p className="muted">{t("select_department")}</p>}
    </div>
  );
}

function Contributions({ deptId, dept }: { deptId: number; dept?: DepartmentRow }) {
  const { t, period, lang, deptName } = useApp();
  const { data, error, loading } = useAsync(() => api.get<{ goals: Contribution[] }>(`/api/departments/${deptId}/contributions`, { period }), [deptId, period]);
  return (
    <Section index="03" title={`${t("contributions")} — ${dept ? deptName(dept.name, dept.name_ar) : ""}`}>
      {error ? (
        <ErrorState message={error} />
      ) : loading || !data ? (
        <Loading />
      ) : (
        <div className="contrib">
          {data.goals.map((g) => (
            <article key={g.goal_id} className="contrib__goal">
              <header>
                <div>
                  <span className="mono muted small">{g.code}</span>
                  <h3>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</h3>
                  <span className="muted small">{g.rollup === "sum" ? `Σ ${g.unit}` : `avg · ${g.unit}`}</span>
                </div>
                <div className="contrib__score">
                  <span className="mono strong">{pct(g.achievement)}</span>
                  <StatusPill status={g.status} />
                </div>
              </header>
              <table className="table table--compact">
                <thead>
                  <tr>
                    <th>{t("contributors")}</th>
                    <th className="num">{t("actual")} / {t("target")}</th>
                    <th className="num">{t("share")}</th>
                    <th className="num">{t("achievement")}</th>
                    <th className="col-bar" aria-hidden />
                  </tr>
                </thead>
                <tbody>
                  {g.contributors.map((c) => (
                    <tr key={c.employee_id}>
                      <td>{c.employee}</td>
                      <td className="num mono">{num(c.actual)} / {num(c.target)}</td>
                      <td className="num mono">{pct(c.share_of_actual_pct ?? c.weight_share_pct, 0)}</td>
                      <td className="num mono">{pct(c.achievement)}</td>
                      <td className="col-bar"><ScoreBar value={c.achievement} compact /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </article>
          ))}
        </div>
      )}
    </Section>
  );
}
