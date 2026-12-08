import { useEffect, useState } from "react";
import { Sparkline, TrendChart } from "../components/charts";
import { Delta, Drawer, EmptyState, ErrorState, Loading, NoData, ScoreBar, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { num, pct, periodLabel } from "../lib/format";
import type { EmployeeDetail, EmployeeRow } from "../lib/types";

export default function EmployeesPage() {
  const { t, period, meta, status: statusLabel, deptName, lang } = useApp();
  const [dept, setDept] = useState<string>("");
  const [status, setStatus] = useState<string>("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number | null>(null);

  useEffect(() => {
    const h = setTimeout(() => setQ(search.trim()), 250);
    return () => clearTimeout(h);
  }, [search]);

  const { data, error, loading, reload } = useAsync(
    () => api.get<{ period: string; employees: EmployeeRow[] }>("/api/employees", { period, department_id: dept, status, search: q }),
    [period, dept, status, q],
  );
  const singleDept = (meta?.departments.length ?? 0) <= 1;

  if (meta && !meta.periods.length) return <NoData />;

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <div className="eyebrow">{periodLabel(period, lang)}</div>
          <h1>{t("employees_title")}</h1>
        </div>
      </header>

      <div className="filters">
        {!singleDept ? (
          <label className="field field--inline">
            <span>{t("department")}</span>
            <select value={dept} onChange={(e) => setDept(e.target.value)}>
              <option value="">{t("all_departments")}</option>
              {meta?.departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {deptName(d.name, d.name_ar)}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <label className="field field--inline">
          <span>{t("status")}</span>
          <select value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">{t("all_statuses")}</option>
            {meta?.statuses.map((s) => (
              <option key={s} value={s}>
                {statusLabel(s)}
              </option>
            ))}
          </select>
        </label>
        <label className="field field--inline field--grow">
          <span className="sr-only">{t("search_employee")}</span>
          <input type="search" placeholder={t("search_employee")} value={search} onChange={(e) => setSearch(e.target.value)} />
        </label>
        <span className="muted mono">{data ? t("results", { n: data.employees.length }) : ""}</span>
      </div>

      {error ? (
        <ErrorState message={error} onRetry={reload} />
      ) : loading && !data ? (
        <Loading rows={8} />
      ) : !data?.employees.length ? (
        <EmptyState title={t("no_match")} />
      ) : (
        <div className={`table-wrap ${loading ? "is-refreshing" : ""}`}>
          <table className="table table--interactive">
            <thead>
              <tr>
                <th>{t("employee")}</th>
                <th>{t("department")}</th>
                <th className="num">{t("score")}</th>
                <th className="col-bar" aria-hidden />
                <th className="num">{t("change")}</th>
                <th>{t("status")}</th>
                <th className="num">{t("goals_met")}</th>
              </tr>
            </thead>
            <tbody>
              {data.employees.map((e) => (
                <tr key={e.employee_id} onClick={() => setSelected(e.employee_id)} tabIndex={0} onKeyDown={(ev) => ev.key === "Enter" && setSelected(e.employee_id)}>
                  <td>
                    <strong>{e.name}</strong>
                    <div className="muted small mono">
                      {e.code} · {e.job_title}
                    </div>
                  </td>
                  <td>{deptName(e.department, meta?.departments.find((d) => d.id === e.department_id)?.name_ar)}</td>
                  <td className="num mono strong">{pct(e.score)}</td>
                  <td className="col-bar">
                    <ScoreBar value={e.score} />
                  </td>
                  <td className="num">
                    <Delta value={e.change_pp} />
                  </td>
                  <td>
                    <StatusPill status={e.status} />
                  </td>
                  <td className="num mono">
                    {e.goals_met}/{e.goals}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <EmployeeDrawer id={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

function EmployeeDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { t, period, lang } = useApp();
  const { data, error, loading } = useAsync(
    () => (id ? api.get<EmployeeDetail>(`/api/employees/${id}`, { period }) : Promise.resolve(null)),
    [id, period],
  );
  return (
    <Drawer open={id !== null} onClose={onClose} title={t("employee")}>
      {error ? (
        <ErrorState message={error} />
      ) : loading || !data ? (
        <Loading rows={6} />
      ) : (
        <div className="detail">
          <div className="detail__head">
            <div>
              <h2>{data.name}</h2>
              <div className="muted">
                <span className="mono">{data.code}</span> · {data.job_title} · {data.department}
              </div>
            </div>
            <div className="detail__score">
              <div className="kpi__value">{pct(data.score)}</div>
              <StatusPill status={data.status} />
            </div>
          </div>
          <div className="eyebrow">{t("history")}</div>
          <TrendChart series={data.history.map((h) => ({ period: h.period, score: h.score }))} lines={[{ key: "score", label: t("score") }]} height={200} />
          <div className="eyebrow">
            {t("goals")} · {periodLabel(data.period, lang)}
          </div>
          <table className="table table--compact">
            <thead>
              <tr>
                <th>{t("goal")}</th>
                <th className="num">{t("target")}</th>
                <th className="num">{t("actual")}</th>
                <th className="num">{t("achievement")}</th>
                <th>{t("status")}</th>
                <th aria-hidden />
              </tr>
            </thead>
            <tbody>
              {data.goals.map((g) => (
                <tr key={g.goal_id}>
                  <td>
                    <strong>{lang === "ar" && g.title_ar ? g.title_ar : g.title}</strong>
                    <div className="muted small">
                      {t("weight")} {g.weight} · {g.unit}
                      {g.direction === "lower" ? ` · ${t("lower_better")}` : ""} ·{" "}
                      {g.parent_goal ? `${t("contributes_to")}: ${g.parent_goal}` : <span className="text-accent">{t("unaligned")}</span>}
                    </div>
                  </td>
                  <td className="num mono">{num(g.target)}</td>
                  <td className="num mono">{num(g.actual)}</td>
                  <td className="num mono strong">{pct(g.achievement)}</td>
                  <td>
                    <StatusPill status={g.status} />
                  </td>
                  <td>
                    <Sparkline values={g.history.map((h) => h.achievement)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Drawer>
  );
}
