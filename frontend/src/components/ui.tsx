import { Fragment, useEffect, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { useApp } from "../lib/app";
import { delta, statusKey } from "../lib/format";

export function StatusPill({ status }: { status: string | null | undefined }) {
  const { status: label } = useApp();
  return (
    <span className={`pill pill--${statusKey(status)}`}>
      <i aria-hidden />
      {label(status)}
    </span>
  );
}

/** Horizontal bar on a 0–150% scale with a 100% reference mark. */
export function ScoreBar({ value, compact = false }: { value: number | null | undefined; compact?: boolean }) {
  const v = value ?? 0;
  const w = Math.max(0, Math.min(150, v)) / 1.5;
  const cls = v >= 100 ? "is-good" : v >= 90 ? "is-mid" : "is-bad";
  return (
    <div className={`scorebar ${compact ? "scorebar--compact" : ""}`} role="img" aria-label={`${v}%`}>
      <div className={`scorebar__fill ${cls}`} style={{ inlineSize: `${w}%` }} />
      <div className="scorebar__ref" style={{ insetInlineStart: `${100 / 1.5}%` }} />
    </div>
  );
}

export function Delta({ value, unit }: { value: number | null | undefined; unit?: string }) {
  if (value === null || value === undefined) return <span className="delta">—</span>;
  const cls = value > 0.05 ? "delta--up" : value < -0.05 ? "delta--down" : "";
  return (
    <span className={`delta ${cls}`}>
      {delta(value)}
      {unit ? <small> {unit}</small> : null}
    </span>
  );
}

export function Section({ index, title, hint, aside, children, className = "", id }: { index?: string; title: string; hint?: string; aside?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section className={`section ${className}`} id={id}>
      <header className="section__head">
        <div>
          <h2>
            {index ? <span className="section__idx">{index}</span> : null}
            {title}
          </h2>
          {hint ? <p className="section__hint">{hint}</p> : null}
        </div>
        {aside ? <div className="section__aside">{aside}</div> : null}
      </header>
      {children}
    </section>
  );
}

export function Kpi({ label, value, sub, accent = false, to }: { label: string; value: ReactNode; sub?: ReactNode; accent?: boolean; to?: string }) {
  const body = (
    <>
      <div className="kpi__label">{label}</div>
      <div className="kpi__value">{value}</div>
      {sub ? <div className="kpi__sub">{sub}</div> : null}
      {to ? <span className="kpi__go" aria-hidden>→</span> : null}
    </>
  );
  const cls = `kpi ${accent ? "kpi--accent" : ""} ${to ? "kpi--link" : ""}`;
  if (to?.startsWith("#"))
    return (
      <a href={to} className={cls} onClick={(e) => { e.preventDefault(); document.getElementById(to.slice(1))?.scrollIntoView({ behavior: "smooth", block: "start" }); }}>
        {body}
      </a>
    );
  return to ? (
    <Link to={to} className={cls}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}

export function Loading({ rows = 3 }: { rows?: number }) {
  const { t } = useApp();
  return (
    <div className="loading" aria-busy="true" aria-label={t("loading")}>
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton" style={{ inlineSize: `${90 - i * 12}%` }} />
      ))}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useApp();
  return (
    <div className="state state--error" role="alert">
      <strong>{t("error_generic")}</strong>
      <p>{message}</p>
      {onRetry ? (
        <button className="btn btn--ghost" onClick={onRetry}>
          {t("retry")}
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="state">
      <strong>{title}</strong>
      {body ? <p>{body}</p> : null}
      {action}
    </div>
  );
}

export function NoData() {
  const { t, user } = useApp();
  return (
    <EmptyState
      title={t("no_data_title")}
      body={t("no_data_body")}
      action={user?.role === "admin" ? <Link className="btn" to="/import">{t("go_import")}</Link> : undefined}
    />
  );
}

export function Drawer({ open, onClose, children, title }: { open: boolean; onClose: () => void; children: ReactNode; title: string }) {
  const { t } = useApp();
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return createPortal(
    <div className="drawer" role="dialog" aria-modal="true" aria-label={title}>
      <div className="drawer__scrim" onClick={onClose} />
      <div className="drawer__panel">
        <div className="drawer__bar">
          <span className="eyebrow">{title}</span>
          <button className="btn btn--ghost btn--sm" onClick={onClose}>
            {t("close")} ✕
          </button>
        </div>
        {children}
      </div>
    </div>,
    document.body,
  );
}

/** Minimal, XSS-safe markdown renderer (bold, italic, inline code, bullets, numbered lists, paragraphs). */
export function Markdown({ text }: { text: string }) {
  const inline = (s: string, key: string): ReactNode[] => {
    const parts: ReactNode[] = [];
    const re = /(\*\*[^*]+\*\*|_[^_]+_|\*[^*]+\*|`[^`]+`)/g;
    let last = 0;
    let m: RegExpExecArray | null;
    let i = 0;
    while ((m = re.exec(s))) {
      if (m.index > last) parts.push(s.slice(last, m.index));
      const tok = m[0];
      const k = `${key}-${i++}`;
      if (tok.startsWith("**")) parts.push(<strong key={k}>{tok.slice(2, -2)}</strong>);
      else if (tok.startsWith("`")) parts.push(<code key={k}>{tok.slice(1, -1)}</code>);
      else parts.push(<em key={k}>{tok.slice(1, -1)}</em>);
      last = m.index + tok.length;
    }
    if (last < s.length) parts.push(s.slice(last));
    return parts;
  };
  const blocks: ReactNode[] = [];
  const lines = text.split("\n");
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*•]\s+/, ""));
      blocks.push(<ul key={i}>{items.map((it, j) => <li key={j}>{inline(it, `u${i}-${j}`)}</li>)}</ul>);
    } else if (/^\s*\d+[.)]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*\d+[.)]\s+/, ""));
      blocks.push(<ol key={i}>{items.map((it, j) => <li key={j}>{inline(it, `o${i}-${j}`)}</li>)}</ol>);
    } else if (/^#{1,4}\s+/.test(line)) {
      blocks.push(<h4 key={i}>{inline(line.replace(/^#{1,4}\s+/, ""), `h${i}`)}</h4>);
      i++;
    } else if (line.trim() === "") {
      i++;
    } else {
      const para: string[] = [];
      while (i < lines.length && lines[i].trim() !== "" && !/^\s*([-*•]|\d+[.)]|#{1,4})\s+/.test(lines[i])) para.push(lines[i++]);
      blocks.push(
        <p key={i}>
          {para.map((p, j) => (
            <Fragment key={j}>
              {j > 0 ? <br /> : null}
              {inline(p, `p${i}-${j}`)}
            </Fragment>
          ))}
        </p>,
      );
    }
  }
  return <div className="md">{blocks}</div>;
}

export function ModeBadge({ mode, model }: { mode: "live" | "demo"; model?: string | null }) {
  const { t } = useApp();
  return (
    <span className={`mode mode--${mode}`}>
      <i aria-hidden />
      {mode === "live" ? `${t("mode_live")}${model ? ` · ${model}` : ""}` : t("mode_demo")}
    </span>
  );
}
