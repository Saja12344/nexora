import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { useApp } from "../lib/app";
import { shortDate } from "../lib/format";
import type { MilestoneRow, MilestoneStatus, Timeline } from "../lib/types";

/* Charts keep a left-to-right time axis in both languages (time reads left → right on a
   calendar in Arabic UIs too); labels are in the UI language. Colours come from CSS tokens:
   done = --pos (green), reference lines = ink / secondary gray, deadline = --neg. */

const DAY = 86_400_000;
const toTime = (iso: string) => Date.parse(`${iso.slice(0, 10)}T00:00:00Z`);

function useWidth<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [w, setW] = useState(720);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(320, Math.round(e.contentRect.width))));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w] as const;
}

const niceMax = (v: number) => {
  const step = v <= 10 ? 2 : v <= 30 ? 5 : v <= 60 ? 10 : 20;
  return { max: Math.ceil((v * 1.08) / step) * step, step };
};

/** Burn-up: finished work and total scope over time, the pace needed, and where today's pace lands. */
export function BurnUp({ tl }: { tl: Timeline }) {
  const { t, lang } = useApp();
  const [ref, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const p = tl.project!;
  const height = 300;
  const m = { top: 28, right: 112, bottom: 34, left: 36 };
  const iw = width - m.left - m.right;
  const ih = height - m.top - m.bottom;

  const t0 = toTime(p.start_date);
  const tEnd = toTime(p.end_date);
  const tFc = tl.forecast_date ? toTime(tl.forecast_date) : null;
  const t1 = Math.max(tEnd, tFc ?? 0) + 2 * DAY;
  const total = tl.progress.total;
  const { max: yMax, step } = niceMax(Math.max(total, ...tl.burnup.map((d) => d.scope), 1));
  const x = (ts: number) => m.left + ((ts - t0) / (t1 - t0)) * iw;
  const y = (v: number) => m.top + ih - (v / yMax) * ih;

  const pts = tl.burnup.map((d) => ({ ...d, ts: toTime(d.date) }));
  const last = pts[pts.length - 1];
  const path = (key: "done" | "scope") => pts.map((d, i) => `${i ? "L" : "M"}${x(d.ts).toFixed(1)},${y(d[key]).toFixed(1)}`).join("");
  const area = pts.length ? `${path("done")}L${x(last.ts)},${y(0)}L${x(pts[0].ts)},${y(0)}Z` : "";
  const scopeEnd = Math.max(total, last?.scope ?? 0);

  // Month ticks
  const ticks = useMemo(() => {
    const out: number[] = [];
    const d = new Date(t0);
    d.setUTCDate(1);
    d.setUTCMonth(d.getUTCMonth() + 1);
    while (d.getTime() < t1) {
      out.push(d.getTime());
      d.setUTCMonth(d.getUTCMonth() + 1);
    }
    return out;
  }, [t0, t1]);
  const iso = (ts: number) => new Date(ts).toISOString().slice(0, 10);
  const hp = hover !== null ? pts[hover] : null;

  const onMove = (e: React.PointerEvent<SVGRectElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const ts = t0 + ((e.clientX - r.left) / r.width) * (t1 - t0);
    let best = 0;
    pts.forEach((d, i) => {
      if (Math.abs(d.ts - ts) < Math.abs(pts[best].ts - ts)) best = i;
    });
    setHover(ts <= last.ts + DAY ? best : null);
  };

  return (
    <figure className="chart" ref={ref}>
      <ul className="chart__legend" aria-hidden>
        <li><i className="k k--done" />{t("s_done")}</li>
        <li><i className="k k--scope" />{t("s_scope")}</li>
        <li><i className="k k--target" />{t("s_target")}</li>
        <li><i className="k k--forecast" />{t("s_forecast")}</li>
      </ul>
      <svg width={width} height={height} role="img" style={{ direction: "ltr" }}
        aria-label={`${t("burnup_title")}: ${tl.progress.done}/${tl.progress.total} ${t("s_done")}. ${t("forecast")}: ${tl.forecast_date ?? "—"}`}>
        {/* grid */}
        {Array.from({ length: yMax / step + 1 }, (_, i) => i * step).map((v) => (
          <g key={v}>
            <line x1={m.left} x2={m.left + iw} y1={y(v)} y2={y(v)} className="grid" />
            <text x={m.left - 8} y={y(v)} className="tick" textAnchor="end" dominantBaseline="middle">{v}</text>
          </g>
        ))}
        {ticks.map((ts) => (
          <text key={ts} x={x(ts)} y={m.top + ih + 22} className="tick" textAnchor="middle">
            {new Date(ts).toLocaleDateString(lang === "ar" ? "ar-SA-u-ca-gregory-nu-latn" : "en-GB", { month: "short", timeZone: "UTC" })}
          </text>
        ))}
        <line x1={m.left} x2={m.left + iw} y1={y(0)} y2={y(0)} className="axis" />

        {/* deadline + today */}
        <line x1={x(tEnd)} x2={x(tEnd)} y1={m.top - 10} y2={y(0)} className="marker marker--deadline" />
        <text x={x(tEnd)} y={m.top - 14} className="mlabel mlabel--deadline" textAnchor="middle">{t("deadline")} · {shortDate(p.end_date, lang)}</text>
        <line x1={x(toTime(tl.today))} x2={x(toTime(tl.today))} y1={m.top} y2={y(0)} className="marker" />
        <text x={x(toTime(tl.today))} y={y(0) + 12} className="mlabel" textAnchor="middle">{t("today")}</text>

        {/* needed pace: from 0 at the start to all tasks at the deadline */}
        <line x1={x(t0)} y1={y(0)} x2={x(tEnd)} y2={y(scopeEnd)} className="line line--target" />
        {/* scope */}
        <path d={path("scope")} className="line line--scope" />
        <line x1={x(last.ts)} x2={x(t1 - 2 * DAY)} y1={y(scopeEnd)} y2={y(scopeEnd)} className="line line--scope line--faint" />
        {/* done */}
        <path d={area} className="area--done" />
        <path d={path("done")} className="line line--done" />
        {/* forecast */}
        {tFc ? <line x1={x(last.ts)} y1={y(last.done)} x2={x(tFc)} y2={y(scopeEnd)} className="line line--forecast" /> : null}

        {/* end markers + direct labels */}
        <circle cx={x(last.ts)} cy={y(last.done)} r={5} className="dot dot--done" />
        <text x={x(last.ts) + 8} y={y(last.done) + 16} className="dlabel">{t("s_done")} {last.done}</text>
        <text x={x(t1 - 2 * DAY) + 6} y={y(scopeEnd)} className="dlabel" dominantBaseline="middle">{t("s_scope")} {scopeEnd}</text>
        {tFc ? (
          <>
            <circle cx={x(tFc)} cy={y(scopeEnd)} r={5} className={`dot ${tFc > tEnd ? "dot--late" : "dot--done"}`} />
            <text x={x(tFc) - 8} y={y(scopeEnd) + 20} className="dlabel dlabel--fc" textAnchor="end">
              {t("s_forecast")}: {shortDate(tl.forecast_date, lang)}
            </text>
          </>
        ) : null}

        {/* hover */}
        {hp ? (
          <g pointerEvents="none">
            <line x1={x(hp.ts)} x2={x(hp.ts)} y1={m.top} y2={y(0)} className="crosshair" />
            <circle cx={x(hp.ts)} cy={y(hp.done)} r={5} className="dot dot--done" />
          </g>
        ) : null}
        <rect x={m.left} y={m.top} width={iw} height={ih} fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
      </svg>
      {hp ? (
        <div className="tooltip" style={{ left: Math.min(x(hp.ts) + 12, width - 170), top: y(hp.done) - 10 }}>
          <strong>{shortDate(iso(hp.ts), lang)}</strong>
          <span><i className="k k--done" />{t("s_done")}: {hp.done}</span>
          <span><i className="k k--scope" />{t("s_scope")}: {hp.scope}</span>
        </div>
      ) : null}
      <details className="chart__table">
        <summary>{t("table_view")}</summary>
        <table className="table table--compact">
          <thead>
            <tr><th>{t("date")}</th><th className="num">{t("s_done")}</th><th className="num">{t("s_scope")}</th></tr>
          </thead>
          <tbody>
            {pts.filter((_, i) => i % 7 === 0 || i === pts.length - 1).map((d) => (
              <tr key={d.date}><td>{shortDate(d.date, lang)}</td><td className="num">{d.done}</td><td className="num">{d.scope}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}

const STATUS_ICON: Record<MilestoneStatus, string> = { done: "✓", on_track: "●", at_risk: "!", late: "!", upcoming: "○" };

export function MilestoneStatusTag({ status }: { status: MilestoneStatus }) {
  const { t } = useApp();
  return (
    <span className={`mstag mstag--${status}`}>
      <b aria-hidden>{STATUS_ICON[status]}</b>
      {t(`ms_${status}` as Parameters<typeof t>[0])}
    </span>
  );
}

/** Gantt-style milestone timeline over the programme's fixed duration. */
export function MilestoneTimeline({ tl, compact = false }: { tl: Timeline; compact?: boolean }) {
  const { t, lang } = useApp();
  const nav = useNavigate();
  const [tip, setTip] = useState<{ m: MilestoneRow; left: number } | null>(null);
  const p = tl.project;
  if (!p || !tl.milestones.length) return null;
  const t0 = toTime(p.start_date);
  const t1 = Math.max(toTime(p.end_date), ...tl.milestones.map((m) => toTime(m.due_date)));
  const pct = (iso: string) => ((toTime(iso) - t0) / (t1 - t0)) * 100;
  const todayPct = Math.max(0, Math.min(100, pct(tl.today)));

  const months: { label: string; at: number }[] = [];
  const d = new Date(t0);
  d.setUTCDate(1);
  d.setUTCMonth(d.getUTCMonth() + 1);
  while (d.getTime() < t1) {
    months.push({
      label: d.toLocaleDateString(lang === "ar" ? "ar-SA-u-ca-gregory-nu-latn" : "en-GB", { month: "short", timeZone: "UTC" }),
      at: ((d.getTime() - t0) / (t1 - t0)) * 100,
    });
    d.setUTCMonth(d.getUTCMonth() + 1);
  }

  return (
    <div className={`gantt ${compact ? "gantt--compact" : ""}`}>
      <div className="gantt__row gantt__row--axis" aria-hidden>
        <div className="gantt__label">
          <span className="muted small">
            {shortDate(p.start_date, lang)} → {shortDate(p.end_date, lang)} · {p.days_total} {lang === "ar" ? "يوم" : "days"}
          </span>
        </div>
        <div className="gantt__track gantt__track--axis" dir="ltr">
          {months.map((mo) => (
            <span key={mo.at} className="gantt__month" style={{ left: `${mo.at}%` }}>{mo.label}</span>
          ))}
          <span className="gantt__today-label" style={{ left: `${todayPct}%` }}>{t("today")}</span>
        </div>
      </div>
      {tl.milestones.map((m) => {
        const left = Math.max(0, pct(m.start_date));
        const width = Math.max(1.5, pct(m.due_date) - left);
        return (
          <button key={m.id} className={`gantt__row gantt__row--${m.status}`} onClick={() => nav(`/tasks?milestone=${m.id}`)}
            aria-label={`${m.title}: ${m.done}/${m.total} · ${t(`ms_${m.status}` as Parameters<typeof t>[0])} · ${shortDate(m.due_date, lang)}`}>
            <div className="gantt__label">
              <strong>{m.title}</strong>
              <span className="gantt__meta">
                <MilestoneStatusTag status={m.status} />
                <span className="muted">{t("done_of", { done: m.done, total: m.total })}</span>
              </span>
            </div>
            <div className="gantt__track" dir="ltr">
              <div className="gantt__grid" style={{ left: `${todayPct}%` }} />
              <div className="gantt__bar" style={{ left: `${left}%`, width: `${width}%` }}
                onPointerEnter={() => setTip({ m, left: left + width / 2 })} onPointerLeave={() => setTip(null)}>
                <div className="gantt__fill" style={{ width: `${m.done_pct}%` }} />
              </div>
              <span className="gantt__due" style={{ left: `${left + width}%` }}>{shortDate(m.due_date, lang)}</span>
              {tip?.m.id === m.id ? (
                <div className="tooltip tooltip--gantt" style={{ left: `${Math.min(tip.left, 70)}%` }} dir={lang === "ar" ? "rtl" : "ltr"}>
                  <strong>{m.title}</strong>
                  <span>{shortDate(m.start_date, lang)} → {shortDate(m.due_date, lang)}</span>
                  <span>{t("done_of", { done: m.done, total: m.total })} ({m.done_pct}%)</span>
                  {m.overdue ? <span className="text-accent">{m.overdue} {t("overdue")}</span> : null}
                </div>
              ) : null}
            </div>
          </button>
        );
      })}
    </div>
  );
}

/** Hero figure + time-vs-work bars: how far along we are and how much is left. */
export function GoalSummary({ tl, children }: { tl: Timeline; children?: ReactNode }) {
  const { t, lang } = useApp();
  const p = tl.project;
  if (!p) return null;
  const late = !p.on_track;
  return (
    <div className="goal">
      <div className="goal__main">
        <div className="eyebrow">{t("goal_label")}</div>
        <h2 className="goal__name">{p.name}</h2>
        {p.goal ? <p className="goal__text">{p.goal}</p> : null}
        <div className="goal__hero">
          <span className="goal__pct">{tl.progress.done_pct}%</span>
          <span className="goal__heroside">
            <span>{t("done_short")} · {tl.progress.done}/{tl.progress.total}</span>
            <strong>{t("tasks_left", { n: tl.progress.remaining })} · {p.days_left >= 0 ? t("days_left", { n: p.days_left }) : t("days_over", { n: -p.days_left })}</strong>
          </span>
        </div>
        <div className="vs">
          <div className="vs__row">
            <span>{t("time_used")}</span>
            <div className="vs__bar"><div className="vs__fill vs__fill--time" style={{ inlineSize: `${p.time_pct}%` }} /></div>
            <b>{p.time_pct}%</b>
          </div>
          <div className="vs__row">
            <span>{t("work_done")}</span>
            <div className="vs__bar"><div className="vs__fill" style={{ inlineSize: `${tl.progress.done_pct}%` }} /></div>
            <b>{tl.progress.done_pct}%</b>
          </div>
        </div>
      </div>
      <dl className="goal__facts">
        <div>
          <dt>{t("pace")}</dt>
          <dd>{t("pace_val", { v: tl.velocity.per_week, d: tl.velocity.window_days })}</dd>
        </div>
        <div>
          <dt>{t("needed")}</dt>
          <dd>{t("needed_val", { v: p.needed_per_week })}</dd>
        </div>
        <div className={late ? "is-late" : "is-ok"}>
          <dt>{t("forecast")}</dt>
          <dd>
            {tl.forecast_date ? shortDate(tl.forecast_date, lang) : t("no_forecast")}
            {tl.forecast_date ? <span className={`mstag mstag--${late ? "late" : "done"}`}><b aria-hidden>{late ? "!" : "✓"}</b>{late ? t("late_by", { n: p.forecast_gap_days ?? 0 }) : t("on_time")}</span> : null}
          </dd>
        </div>
        {children}
      </dl>
    </div>
  );
}
