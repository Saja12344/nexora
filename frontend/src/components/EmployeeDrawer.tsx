import { useCallback } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { num, pct, periodLabel } from "../lib/format";
import type { EmployeeDetail } from "../lib/types";
import { Sparkline, TrendChart } from "./charts";
import { Drawer, ErrorState, Loading, StatusPill } from "./ui";

/** Open an employee's detail panel from anywhere: it lives in the URL (?emp=ID), so it can be linked and closed with Back. */
export function useOpenEmployee() {
  const [params, setParams] = useSearchParams();
  return useCallback(
    (id: number) => {
      const next = new URLSearchParams(params);
      next.set("emp", String(id));
      setParams(next);
    },
    [params, setParams],
  );
}

/** Rendered once by the layout; shows the employee named in ?emp=. */
export function GlobalEmployeeDrawer() {
  const [params, setParams] = useSearchParams();
  const raw = params.get("emp");
  const id = raw && /^\d+$/.test(raw) ? Number(raw) : null;
  const close = () => {
    const next = new URLSearchParams(params);
    next.delete("emp");
    setParams(next);
  };
  return <EmployeeDrawer id={id} onClose={close} />;
}

export function EmployeeDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { t, period, lang, meta, deptName } = useApp();
  const { data, error, loading } = useAsync(
    () => (id ? api.get<EmployeeDetail>(`/api/employees/${id}`, { period }) : Promise.resolve(null)),
    [id, period],
  );
  const dept = data ? meta?.departments.find((d) => d.name === data.department) : undefined;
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
                <span className="mono">{data.code}</span> · {data.job_title} ·{" "}
                {dept ? (
                  <Link to={`/departments/${dept.id}`} className="linkbtn" onClick={onClose}>
                    {deptName(dept.name, dept.name_ar)}
                  </Link>
                ) : (
                  data.department
                )}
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
