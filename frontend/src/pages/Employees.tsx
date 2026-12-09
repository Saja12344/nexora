import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useOpenEmployee } from "../components/EmployeeDrawer";
import { Delta, EmptyState, ErrorState, Loading, NoData, ScoreBar, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { pct, periodLabel } from "../lib/format";
import type { EmployeeRow } from "../lib/types";

export default function EmployeesPage() {
  const { t, period, meta, status: statusLabel, deptName, lang } = useApp();
  const [params, setParams] = useSearchParams();
  const [dept, setDept] = useState<string>(params.get("department") ?? "");
  const [status, setStatus] = useState<string>(params.get("status") ?? "");
  const openEmployee = useOpenEmployee();
  const setSelected = (id: number) => openEmployee(id);
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");

  useEffect(() => {
    const next = new URLSearchParams(params);
    if (dept) next.set("department", dept); else next.delete("department");
    if (status) next.set("status", status); else next.delete("status");
    if (next.toString() !== params.toString()) setParams(next, { replace: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dept, status]);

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
            <option value="Exceeded,Achieved">{t("met_target")}</option>
            <option value="At Risk,Below Target">{t("need_attention")}</option>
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
    </div>
  );
}
