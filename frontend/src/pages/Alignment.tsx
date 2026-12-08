import { useState } from "react";
import { ErrorState, Kpi, Loading, NoData, ScoreBar, Section, StatusPill } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import { pct, periodLabel } from "../lib/format";
import type { AlignNode, Alignment } from "../lib/types";

export default function AlignmentPage() {
  const { t, period, lang, meta } = useApp();
  const { data, error, loading, reload } = useAsync(() => api.get<Alignment>("/api/alignment", { period }), [period]);
  if (meta && !meta.periods.length) return <NoData />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  if (loading && !data) return <Loading rows={8} />;
  if (!data) return null;
  const risky = data.dependencies.filter((d) => d.risk);

  return (
    <div className={`page ${loading ? "is-refreshing" : ""}`}>
      <header className="page__head">
        <div>
          <div className="eyebrow">{periodLabel(data.period, lang)}</div>
          <h1>{t("alignment_title")}</h1>
        </div>
      </header>

      <div className="kpis kpis--4">
        <Kpi label={t("alignment_rate")} value={pct(data.alignment_rate)} accent />
        <Kpi label={t("unaligned_goals")} value={data.unaligned_goals.length} />
        <Kpi label={t("behind_goals")} value={<span className={data.department_goals_behind.length ? "text-accent" : ""}>{data.department_goals_behind.length}</span>} />
        <Kpi label={t("upstream_risk")} value={<span className={risky.length ? "text-accent" : ""}>{risky.length}</span>} sub={`${data.dependencies.length} ${t("dependencies").toLowerCase()}`} />
      </div>

      <Section index="01" title={`${t("level_organization")} → ${t("level_department")} → ${t("level_individual")}`}>
        <div className="tree">
          <div className="tree__cols" aria-hidden>
            <span>{t("level_organization")}</span>
            <span>{t("level_department")}</span>
            <span>{t("level_individual")}</span>
          </div>
          {data.tree.map((org) => (
            <OrgNode key={org.goal_id} node={org} />
          ))}
        </div>
      </Section>

      <div className="grid grid--1-1">
        <Section index="02" title={t("dependencies")}>
          <ul className="deps">
            {data.dependencies.map((d) => (
              <li key={`${d.goal_id}-${d.depends_on_goal_id}`} className={d.risk ? "is-risk" : ""}>
                <div className="deps__row">
                  <div className="deps__node">
                    <span className="mono small muted">{d.goal_code} · {d.goal_department}</span>
                    <strong>{d.goal}</strong>
                    <span className="mono small">{pct(d.goal_achievement)}</span>
                  </div>
                  <div className="deps__arrow">
                    <span>{t("depends_on")}</span>
                    <svg width="64" height="10" aria-hidden className="flip-rtl">
                      <line x1="0" y1="5" x2="58" y2="5" stroke="currentColor" />
                      <path d="M58 1 L64 5 L58 9" fill="none" stroke="currentColor" />
                    </svg>
                  </div>
                  <div className="deps__node">
                    <span className="mono small muted">{d.depends_on_code} · {d.depends_on_department}</span>
                    <strong>{d.depends_on}</strong>
                    <span className="deps__status">
                      <span className="mono small">{pct(d.upstream_achievement)}</span> <StatusPill status={d.upstream_status} />
                    </span>
                  </div>
                </div>
                {d.note ? <div className="muted small">{d.note}</div> : null}
              </li>
            ))}
          </ul>
        </Section>
        <Section index="03" title={t("unaligned_goals")}>
          <table className="table table--compact">
            <tbody>
              {data.unaligned_goals.map((g) => (
                <tr key={g.goal_id}>
                  <td>
                    <strong>{g.title}</strong>
                    <div className="muted small">
                      <span className="mono">{g.code}</span> · {g.level} · {g.owner ?? g.department}
                    </div>
                  </td>
                  <td className="num mono">{pct(g.achievement)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="eyebrow mt">{t("no_contributors")}</div>
          {data.department_goals_without_contributors.length ? (
            <ul className="plain">
              {data.department_goals_without_contributors.map((g) => (
                <li key={g.goal_id}>
                  <span className="mono small muted">{g.code}</span> {g.title} <span className="muted">· {g.department}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">{t("none")}</p>
          )}
          <div className="eyebrow mt">{t("behind_goals")}</div>
          {data.department_goals_behind.length ? (
            <ul className="plain">
              {data.department_goals_behind.map((g) => (
                <li key={g.goal_id}>
                  {g.title} <span className="muted">· {g.department}</span> <span className="mono">{pct(g.achievement)}</span> <StatusPill status={g.status} />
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

function NodeLabel({ node }: { node: AlignNode }) {
  const { lang } = useApp();
  return (
    <div className="tnode__label">
      <span className="mono small muted">{node.code}</span>
      <strong>{lang === "ar" && node.title_ar ? node.title_ar : node.title}</strong>
      {node.department && node.level === "department" ? <span className="muted small">{node.department}</span> : null}
    </div>
  );
}

function NodeScore({ node }: { node: AlignNode }) {
  return (
    <div className="tnode__score">
      <span className="mono">{pct(node.achievement)}</span>
      <ScoreBar value={node.achievement} compact />
      <StatusPill status={node.status} />
    </div>
  );
}

function OrgNode({ node }: { node: AlignNode }) {
  return (
    <div className="tree__org">
      <div className="tnode tnode--org">
        <NodeLabel node={node} />
        <NodeScore node={node} />
      </div>
      <div className="tree__children">
        {node.children.map((d) => (
          <DeptNode key={d.goal_id} node={d} />
        ))}
      </div>
    </div>
  );
}

function DeptNode({ node }: { node: AlignNode }) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  const atRisk = node.children.filter((c) => c.status === "At Risk" || c.status === "Below Target").length;
  return (
    <div className="tree__dept">
      <div className="tnode tnode--dept">
        <NodeLabel node={node} />
        <NodeScore node={node} />
        <button className="tnode__toggle" onClick={() => setOpen((o) => !o)} aria-expanded={open} disabled={!node.children.length}>
          <span className="mono">{node.children.length}</span> {t("individual_goals")}
          {atRisk ? <span className="text-accent"> · {atRisk} ⚑</span> : null}
          {node.children.length ? <span className="muted"> {open ? t("collapse") : t("expand")}</span> : null}
        </button>
      </div>
      {open ? (
        <div className="tree__inds">
          {node.children.map((i) => (
            <div key={i.goal_id} className="tnode tnode--ind">
              <div className="tnode__label">
                <strong>{i.owner}</strong>
                <span className="muted small">{i.title}</span>
              </div>
              <NodeScore node={i} />
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
