import { useState } from "react";
import { EmptyState, ErrorState, Kpi, Loading, ModeBadge, NoData, ScoreBar, Section, StatusPill, Delta } from "../components/ui";
import { api, downloadBlob } from "../lib/api";
import { LangScope, useApp, useAsync } from "../lib/app";
import { num, pct, periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import type { ReportListItem, ReportPayload } from "../lib/types";

export default function ReportsPage() {
  const { t, period, lang, meta } = useApp();
  const [reportLang, setReportLang] = useState<"en" | "ar">(lang);
  const [report, setReport] = useState<ReportPayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pdfBusy, setPdfBusy] = useState(false);
  const list = useAsync(() => api.get<ReportListItem[]>("/api/reports"), []);

  if (meta && !meta.periods.length) return <NoData />;

  const generate = async (target: "en" | "ar" = reportLang) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<ReportPayload>("/api/reports", { period, lang: target });
      setReport(r);
      list.reload();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const open = async (id: number) => {
    setErr(null);
    try {
      const r = await api.get<ReportPayload>(`/api/reports/${id}`);
      setReport(r);
      setReportLang(r.lang);
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  const pdf = async () => {
    if (!report) return;
    setPdfBusy(true);
    try {
      await downloadBlob(`/api/reports/${report.id}/pdf`, `nexora-report-${report.period}-${report.lang}-${report.id}.pdf`);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setPdfBusy(false);
    }
  };

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <div className="eyebrow">{periodLabel(period, lang)} · {meta?.scope}</div>
          <h1>{t("reports_title")}</h1>
        </div>
        <div className="toolbar">
          <label className="field field--inline">
            <span>{t("report_language")}</span>
            <select
              value={reportLang}
              onChange={(e) => {
                const next = e.target.value as "en" | "ar";
                setReportLang(next);
                // A report is written in one language: switching regenerates it, so the view and PDF always match.
                if (report && report.lang !== next) void generate(next);
              }}
            >
              <option value="en">English</option>
              <option value="ar">العربية</option>
            </select>
          </label>
          <button className="btn" onClick={() => generate()} disabled={busy}>
            {busy ? t("generating") : t("generate")}
          </button>
        </div>
      </header>
      {err ? <ErrorState message={err} /> : null}

      <div className="grid grid--3-1">
        <div>
          {busy ? <Loading rows={8} /> : report ? (
            <LangScope lang={report.lang}>
              <ReportView r={report} onPdf={pdf} pdfBusy={pdfBusy} />
            </LangScope>
          ) : <EmptyState title={t("generate")} body={t("analyst_lede")} />}
        </div>
        <Section title={t("previous_reports")}>
          {list.error ? (
            <ErrorState message={list.error} onRetry={list.reload} />
          ) : list.loading && !list.data ? (
            <Loading />
          ) : !list.data?.length ? (
            <p className="muted">{t("no_reports")}</p>
          ) : (
            <ul className="reportlist">
              {list.data.map((r) => (
                <li key={r.id} className={report?.id === r.id ? "is-selected" : ""}>
                  <button onClick={() => open(r.id)}>
                    <strong>{periodLabel(r.period, lang)}</strong>
                    <span className="muted small">
                      #{r.id} · {r.lang.toUpperCase()} · {r.ai_mode} · {new Date(r.created_at).toLocaleString(lang === "ar" ? "ar-SA-u-nu-latn" : "en-GB")}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </div>
  );
}

function ReportView({ r, onPdf, pdfBusy }: { r: ReportPayload; onPdf: () => void; pdfBusy: boolean }) {
  const { t, lang, deptName } = useApp();
  const m = r.metrics;
  const s = m.summary;
  const ai = r.ai;
  // Render the report body in the report's language and direction.
  const dir = r.lang === "ar" ? "rtl" : "ltr";
  const arDept = new Map(m.departments.map((d) => [d.name, d.name_ar]));
  const dn = (name: string | null | undefined) => deptName(name, name ? arDept.get(name) : null);
  return (
    <article className="report" dir={dir} lang={r.lang}>
      <header className="report__head">
        <div>
          <div className="eyebrow">
            NEXORA ·{" "}
            {lang !== "ar"
              ? m.scope
              : m.scope === "Organization-wide"
                ? "المؤسسة كاملة"
                : m.scope.startsWith("Department: ")
                  ? `القسم: ${dn(m.scope.slice("Department: ".length))}`
                  : m.scope}
          </div>
          <h2>{periodLabel(m.period, r.lang)}</h2>
          <div className="muted small">
            {t("generated_at")} {new Date(r.created_at).toLocaleString(lang === "ar" ? "ar-SA-u-nu-latn" : "en-GB")} · #{r.id}
          </div>
        </div>
        <button className="btn" onClick={onPdf} disabled={pdfBusy}>
          {pdfBusy ? t("loading") : `↓ ${t("download_pdf")}`}
        </button>
      </header>

      <div className="kpis kpis--5">
        <Kpi label={t("overall_achievement")} value={pct(s.overall_achievement)} sub={<Delta value={s.overall_change_pp} unit={t("pts")} />} accent />
        <Kpi label={t("employees_achieved")} value={s.employees_achieved} sub={t("of_employees", { n: s.employees_measured })} />
        <Kpi label={t("employees_exceeded")} value={s.employees_exceeded} />
        <Kpi label={t("employees_below")} value={s.employees_below_target} />
        <Kpi label={t("goals_at_risk")} value={s.goals_at_risk_count} />
      </div>

      <Section index="01" title={t("exec_summary")} aside={<ModeBadge mode={ai.mode} model={ai.model} />}>
        {ai.notice ? <div className="notice">{ai.notice}</div> : null}
        <p className="report__summary">{ai.executive_summary}</p>
      </Section>

      <Section index="02" title={t("top_departments")}>
        <table className="table table--compact">
          <thead>
            <tr>
              <th className="num">#</th>
              <th>{t("department")}</th>
              <th className="num">{t("score")}</th>
              <th className="col-bar" aria-hidden />
              <th className="num">{t("change")}</th>
              <th className="num">{t("achievement_rate")}</th>
            </tr>
          </thead>
          <tbody>
            {m.departments.map((d) => (
              <tr key={d.department_id}>
                <td className="num mono">{d.rank}</td>
                <td>{deptName(d.name, d.name_ar)}</td>
                <td className="num mono strong">{pct(d.score)}</td>
                <td className="col-bar"><ScoreBar value={d.score} compact /></td>
                <td className="num"><Delta value={d.change_pp} /></td>
                <td className="num mono">{pct(d.achievement_rate, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <div className="grid grid--1-1">
        <Section index="03" title={`${t("achievers")} (${m.achievers.length})`}>
          <ul className="achievers">
            {m.achievers.map((a) => (
              <li key={a.name}>
                <span>{a.name} <span className="muted small">· {dn(a.department)}</span></span>
                <span className="mono">{pct(a.score)}</span>
                <StatusPill status={a.status} />
              </li>
            ))}
          </ul>
        </Section>
        <Section index="04" title={t("perf_gaps")}>
          <table className="table table--compact">
            <thead>
              <tr>
                <th>{t("goal")}</th>
                <th className="num">{t("actual")} / {t("target")}</th>
                <th className="num">{t("achievement")}</th>
              </tr>
            </thead>
            <tbody>
              {m.gaps.goals.map((g, i) => (
                <tr key={i}>
                  <td>
                    {lang === "ar" && g.title_ar ? g.title_ar : g.title}
                    <div className="muted small">{g.employee} · {dn(g.department)}</div>
                  </td>
                  <td className="num mono">{num(g.actual)} / {num(g.target)} <span className="muted">{g.unit}</span></td>
                  <td className="num mono">{pct(g.achievement)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      </div>

      <Section index="05" title={t("at_risk_title")}>
        <table className="table table--compact">
          <tbody>
            {m.at_risk_goals.map((g, i) => (
              <tr key={i}>
                <td>
                  <span className="tag">{t(`level_${g.level}` as TKey)}</span> {lang === "ar" && g.title_ar ? g.title_ar : g.title}
                  <div className="muted small">{g.employee ?? dn(g.department) ?? ""}</div>
                </td>
                <td className="num mono">{pct(g.achievement)}</td>
                <td><StatusPill status={g.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section index="06" title={t("insights")} aside={<span className={`grounding ${ai.grounding.grounded ? "is-ok" : "is-warn"}`}>{ai.grounding.grounded ? `✓ ${t("grounded_ok", { v: ai.grounding.numbers_verified, c: ai.grounding.numbers_checked })}` : `⚠ ${t("grounded_warn", { list: ai.grounding.unverified.join(", ") })}`}</span>}>
        <div className="insights">
          {ai.insights.map((i, k) => (
            <div key={k} className={`insight insight--${i.severity}`}>
              <h3>{i.title}</h3>
              <p>{i.detail}</p>
              <div className="insight__evidence">
                <span className="eyebrow">{t("evidence")}</span> {i.evidence}
              </div>
            </div>
          ))}
        </div>
      </Section>

      <Section index="07" title={t("next_steps")}>
        <ol className="recs">
          {ai.recommendations.map((rec, k) => (
            <li key={k}>
              <div>
                <strong>{rec.action}</strong>
                <p className="muted">{rec.rationale}</p>
              </div>
              <div className="recs__meta">
                <span className="small">{t("owner")}: {rec.owner}</span>
                <span className={`tag ${rec.priority === "high" ? "tag--accent" : ""}`}>{t(`priority_${rec.priority}` as TKey)}</span>
              </div>
            </li>
          ))}
        </ol>
        {ai.data_limitations.length ? (
          <>
            <div className="eyebrow mt">{t("limitations")}</div>
            <ul className="plain">
              {ai.data_limitations.map((l, i) => (
                <li key={i} className="muted">{l}</li>
              ))}
            </ul>
          </>
        ) : null}
      </Section>
    </article>
  );
}
