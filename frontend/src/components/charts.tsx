import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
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
export const ACCENT = "#F15A29";
export const MUTED = "#8E8E8A";
const GREYS = ["#171717", "#5B5B58", "#8E8E8A", "#B4B4B0", "#3A3A38", "#A3A39F", "#6E6E6B", "#C9C9C5"];
const FONT = { fontFamily: "IBM Plex Mono, IBM Plex Sans Arabic, ui-monospace, monospace", fontSize: 11, fill: MUTED };

const tooltipStyle = {
  contentStyle: { background: "#fff", border: `1px solid ${INK}`, borderRadius: 0, fontSize: 12, boxShadow: "none" },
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
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="#E4E4E0" />
        <XAxis dataKey="period" tickFormatter={(p: string) => shortPeriod(p, lang)} tick={FONT} axisLine={{ stroke: INK }} tickLine={false} reversed={rtl} />
        <YAxis domain={["dataMin - 5", "dataMax + 5"]} tickFormatter={(v: number) => `${Math.round(v)}`} tick={FONT} axisLine={false} tickLine={false} width={36} orientation={rtl ? "right" : "left"} />
        <ReferenceLine y={100} stroke={INK} strokeDasharray="2 4" />
        <Tooltip {...tooltipStyle} formatter={(v) => pct(Number(v))} labelFormatter={(p) => shortPeriod(String(p), lang)} />
        <Legend wrapperStyle={{ fontSize: 12, paddingTop: 8 }} iconType="plainline" />
        {lines.map((l, i) => {
          const isOrg = i === 0;
          const isHi = l.key === highlight;
          return (
            <Line
              key={l.key}
              dataKey={l.key}
              name={l.label}
              type="linear"
              stroke={isHi ? ACCENT : isOrg ? INK : GREYS[(i % (GREYS.length - 2)) + 2]}
              strokeWidth={isOrg || isHi ? 2.5 : 1.2}
              strokeDasharray={isOrg || isHi ? undefined : "0"}
              dot={isOrg || isHi ? { r: 3, strokeWidth: 0, fill: isHi ? ACCENT : INK } : false}
              activeDot={{ r: 4 }}
              isAnimationActive={false}
              connectNulls
            />
          );
        })}
      </LineChart>
    </ResponsiveContainer>
  );
}

export function DeptBars({ rows, height }: { rows: { name: string; score: number | null; compare?: number | null }[]; height?: number }) {
  const { lang, t } = useApp();
  const rtl = lang === "ar";
  const h = height ?? Math.max(180, rows.length * 44 + 40);
  const hasCompare = rows.some((r) => r.compare !== undefined && r.compare !== null);
  return (
    <ResponsiveContainer width="100%" height={h}>
      <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 4 }} barCategoryGap={10}>
        <CartesianGrid horizontal={false} stroke="#E4E4E0" />
        <XAxis type="number" domain={[0, (max: number) => Math.max(120, Math.ceil(max / 10) * 10)]} tick={FONT} axisLine={{ stroke: INK }} tickLine={false} reversed={rtl} />
        <YAxis type="category" dataKey="name" width={130} tick={{ ...FONT, fill: INK, fontFamily: "inherit", fontSize: 12 }} axisLine={false} tickLine={false} orientation={rtl ? "right" : "left"} />
        <ReferenceLine x={100} stroke={INK} strokeDasharray="2 4" label={{ value: "100", position: "top", ...FONT }} />
        <Tooltip {...tooltipStyle} formatter={(v) => pct(Number(v))} cursor={{ fill: "rgba(23,23,23,0.04)" }} />
        {hasCompare ? <Bar dataKey="compare" name={t("previous")} fill="#D6D6D2" isAnimationActive={false} barSize={8} /> : null}
        <Bar dataKey="score" name={t("current")} isAnimationActive={false} barSize={hasCompare ? 12 : 16}>
          {rows.map((r) => (
            <Cell key={r.name} fill={(r.score ?? 0) < 90 ? ACCENT : INK} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export function StatusStack({ dist }: { dist: Record<string, number> }) {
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
            <i className={`seg--${statusKey(k)}`} />
            <span>{status(k)}</span>
            <strong>{dist[k] ?? 0}</strong>
            <small>{Math.round(((dist[k] ?? 0) / total) * 100)}%</small>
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
      <circle cx={(values.length - 1) * step} cy={y(last)} r={2.5} fill={last < 90 ? ACCENT : INK} />
    </svg>
  );
}
