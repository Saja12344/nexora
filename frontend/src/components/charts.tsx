import { useState } from "react";
import { Link } from "react-router-dom";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useApp } from "../lib/app";
import { pct, shortPeriod, statusKey } from "../lib/format";

export const INK = "#171717";
export const NEG = "#A32D2D"; // below target / needs attention
export const POS = "#2D6A4F"; // met or exceeded target
/** One rule everywhere: green at/above target, grey just below, red when it needs attention. */
export function scoreColor(v: number | null | undefined): string {
  if (v === null || v === undefined) return "#D6D6D2";
  return v >= 100 ? POS : v >= 90 ? "#8E8E8A" : NEG;
}
export const MUTED = "#8E8E8A";
const FONT = { fontFamily: "Inter Tight, IBM Plex Sans Arabic, system-ui, sans-serif", fontSize: 11.5, fill: MUTED };

const tooltipStyle = {
  contentStyle: { background: "#fff", border: "1px solid #E2E2DE", borderRadius: 0, fontSize: 12, boxShadow: "none" },
  labelStyle: { fontWeight: 600, color: INK },
  itemStyle: { padding: 0 },
};

export function TrendChart({
  series,
  lines,
  highlight,
  height = 280,
}: {
  series: Record<string, number | string | null>[];
  lines: { key: string; label: string }[];
  highlight?: string;
  height?: number;
}) {
  const { lang } = useApp();
  const rtl = lang === "ar";
  // Showing every department at full strength is hard to read: the organization line is always
  // drawn, one department is in focus (the weakest by default), and the rest sit quietly behind.
  const [focus, setFocus] = useState<string | undefined>(highlight);
  const orgKey = lines[0]?.key;
  const lineColor = (key: string) => {
    if (key === orgKey) return INK;
    const last = [...series].reverse().map((r) => r[key]).find((v) => typeof v === "number") as number | undefined;
    return last !== undefined && last >= 100 ? POS : NEG;
  };
  return (
    <div className="trend">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="#EDEDEA" />
          <XAxis dataKey="period" tickFormatter={(p: string) => shortPeriod(p, lang)} tick={FONT} axisLine={{ stroke: "#D6D6D2" }} tickLine={false} reversed={rtl} />
          <YAxis domain={["dataMin - 5", "dataMax + 5"]} tickFormatter={(v: number) => `${Math.round(v)}`} tick={FONT} axisLine={false} tickLine={false} width={36} orientation={rtl ? "right" : "left"} />
          <ReferenceLine y={100} stroke="#B9B9B5" strokeDasharray="3 4" />
          <Tooltip {...tooltipStyle} formatter={(v) => pct(Number(v))} labelFormatter={(p) => shortPeriod(String(p), lang)} />
          {lines.map((l) => {
            const isOrg = l.key === orgKey;
            const isFocus = l.key === focus;
            if (!isOrg && !isFocus) {
              return <Line key={l.key} dataKey={l.key} name={l.label} type="linear" stroke="#E4E4E0" strokeWidth={1} dot={false} activeDot={false} isAnimationActive={false} connectNulls />;
            }
            const color = lineColor(l.key);
            return (
              <Line key={l.key} dataKey={l.key} name={l.label} type="linear" stroke={color} strokeWidth={2.2}
                dot={{ r: 3, strokeWidth: 0, fill: color }} activeDot={{ r: 4 }} isAnimationActive={false} connectNulls />
            );
          })}
        </LineChart>
      </ResponsiveContainer>
      <div className="trend__legend" role="group">
        {lines.map((l) => {
          const isOrg = l.key === orgKey;
          const on = isOrg || l.key === focus;
          return (
            <button
              key={l.key}
              type="button"
              className={`trend__key ${on ? "is-on" : ""} ${isOrg ? "is-org" : ""}`}
              aria-pressed={on}
              disabled={isOrg}
              onClick={() => setFocus(l.key === focus ? undefined : l.key)}
            >
              <i aria-hidden style={on ? { background: lineColor(l.key) } : undefined} />
              {l.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function DeptBars({ rows, height, onSelect }: { rows: { id?: number; name: string; score: number | null; compare?: number | null }[]; height?: number; onSelect?: (id: number) => void }) {
  const { lang, t } = useApp();
  const rtl = lang === "ar";
  const h = height ?? Math.max(180, rows.length * 44 + 40);
  const hasCompare = rows.some((r) => r.compare !== undefined && r.compare !== null);
  // Clicking a bar opens that department (the row carries its id).
  const pick = (bar: unknown) => {
    const row = (bar as { payload?: { id?: number } } | undefined)?.payload;
    if (onSelect && row?.id !== undefined) onSelect(row.id);
  };
  return (
    <ResponsiveContainer width="100%" height={h}>
      <BarChart
        data={rows}
        layout="vertical"
        margin={{ top: 4, right: 24, left: 8, bottom: 4 }}
        barCategoryGap={10}
        style={onSelect ? { cursor: "pointer" } : undefined}
      >
        <CartesianGrid horizontal={false} stroke="#EDEDEA" />
        <XAxis type="number" domain={[0, (max: number) => Math.max(120, Math.ceil(max / 10) * 10)]} tick={FONT} axisLine={{ stroke: "#D6D6D2" }} tickLine={false} reversed={rtl} />
        <YAxis type="category" dataKey="name" width={130} tick={{ ...FONT, fill: INK, fontFamily: "inherit", fontSize: 12 }} axisLine={false} tickLine={false} orientation={rtl ? "right" : "left"} />
        <ReferenceLine x={100} stroke="#B9B9B5" strokeDasharray="3 4" label={{ value: "100", position: "top", ...FONT }} />
        <Tooltip {...tooltipStyle} formatter={(v) => pct(Number(v))} cursor={{ fill: "rgba(23,23,23,0.04)" }} />
        {hasCompare ? <Bar dataKey="compare" name={t("previous")} fill="#E2E2DE" isAnimationActive={false} barSize={8} onClick={pick} /> : null}
        <Bar dataKey="score" name={t("current")} isAnimationActive={false} barSize={hasCompare ? 12 : 16} onClick={pick}>
          {rows.map((r) => (
            <Cell key={r.name} fill={scoreColor(r.score)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function StatusStack({ dist, linkFor }: { dist: Record<string, number>; linkFor?: (status: string) => string }) {
  const { status } = useApp();
  const order = ["Exceeded", "Achieved", "On Track", "At Risk", "Below Target"];
  const total = order.reduce((s, k) => s + (dist[k] ?? 0), 0) || 1;
  return (
    <div className="stack">
      <div className="stack__bar">
        {order.map((k) =>
          dist[k] ? <div key={k} className={`stack__seg seg--${statusKey(k)}`} style={{ flexGrow: dist[k] }} title={`${status(k)}: ${dist[k]}`} /> : null,
        )}
      </div>
      <ul className="stack__legend">
        {order.map((k) => (
          <li key={k}>
            {linkFor ? (
              <Link to={linkFor(k)} className="stack__row">
                <i className={`seg--${statusKey(k)}`} />
                <span>{status(k)}</span>
                <strong>{dist[k] ?? 0}</strong>
                <small>{Math.round(((dist[k] ?? 0) / total) * 100)}%</small>
              </Link>
            ) : (
              <div className="stack__row">
                <i className={`seg--${statusKey(k)}`} />
                <span>{status(k)}</span>
                <strong>{dist[k] ?? 0}</strong>
                <small>{Math.round(((dist[k] ?? 0) / total) * 100)}%</small>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Sparkline({ values, width = 96, height = 26 }: { values: (number | null)[]; width?: number; height?: number }) {
  const v = values.filter((x): x is number => x !== null);
  if (v.length < 2) return <span className="muted">—</span>;
  const min = Math.min(...v, 90);
  const max = Math.max(...v, 110);
  const step = width / (values.length - 1);
  const y = (x: number) => height - ((x - min) / (max - min)) * height;
  const pts = values.map((x, i) => (x === null ? null : `${i * step},${y(x)}`)).filter(Boolean).join(" ");
  const last = v[v.length - 1];
  return (
    <svg width={width} height={height} className="spark" aria-hidden>
      <line x1={0} x2={width} y1={y(100)} y2={y(100)} stroke="#CFCFCB" strokeDasharray="2 3" />
      <polyline points={pts} fill="none" stroke={INK} strokeWidth={1.4} />
      <circle cx={(values.length - 1) * step} cy={y(last)} r={2.5} fill={scoreColor(last)} />
    </svg>
  );
}
