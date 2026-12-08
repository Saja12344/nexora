import { useRef, useState, type DragEvent } from "react";
import { ErrorState, Kpi, Section } from "../components/ui";
import { api, downloadBlob } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import type { ImportPreview } from "../lib/types";

type Step = 0 | 1 | 2 | 3;

export default function ImportPage() {
  const { t, refreshMeta, lang } = useApp();
  const [step, setStep] = useState<Step>(0);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string | null>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [skipInvalid, setSkipInvalid] = useState(true);
  const [onlyErrors, setOnlyErrors] = useState(false);
  const [result, setResult] = useState<{ created: number; updated: number; skipped: number } | null>(null);
  const [drag, setDrag] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const batches = useAsync(() => api.get<{ id: number; filename: string; created_at: string; rows_total: number; created: number; updated: number; skipped: number }[]>("/api/admin/import/batches"), []);

  const run = async <T,>(fn: () => Promise<T>) => {
    setBusy(true);
    setErr(null);
    try {
      return await fn();
    } catch (e) {
      setErr((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const upload = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await run(() => api.post<ImportPreview>("/api/admin/import/upload", fd));
    if (res) {
      setPreview(res);
      setMapping(res.mapping);
      setStep(1);
    }
  };

  const validate = async () => {
    if (!preview) return;
    const res = await run(() => api.post<ImportPreview>("/api/admin/import/validate", { token: preview.token, mapping }));
    if (res) {
      setPreview(res);
      setStep(2);
    }
  };

  const commit = async () => {
    if (!preview) return;
    const res = await run(() => api.post<{ created: number; updated: number; skipped: number }>("/api/admin/import/commit", { token: preview.token, mapping, skip_invalid: skipInvalid }));
    if (res) {
      setResult(res);
      setStep(3);
      batches.reload();
      await refreshMeta();
    }
  };

  const reset = () => {
    setStep(0);
    setPreview(null);
    setResult(null);
    setErr(null);
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDrag(false);
    const f = e.dataTransfer.files?.[0];
    if (f) void upload(f);
  };

  const steps = [t("step_upload"), t("step_map"), t("step_validate"), t("step_done")];
  const s = preview?.summary;
  const used = new Set(Object.values(mapping).filter(Boolean));
  const issues = (preview?.issues ?? []).filter((i) => !onlyErrors || i.severity === "error");

  return (
    <div className="page">
      <header className="page__head">
        <div>
          <div className="eyebrow">Excel · CSV</div>
          <h1>{t("import_title")}</h1>
        </div>
      </header>

      <ol className="stepper">
        {steps.map((label, i) => (
          <li key={label} className={i === step ? "is-current" : i < step ? "is-done" : ""}>
            <span className="mono">0{i + 1}</span>
            {label}
          </li>
        ))}
      </ol>

      {err ? <ErrorState message={err} /> : null}

      {step === 0 ? (
        <div className="grid grid--2-1">
          <div
            className={`dropzone ${drag ? "is-drag" : ""} ${busy ? "is-busy" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDrag(true);
            }}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
            onClick={() => inputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
          >
            <input ref={inputRef} type="file" accept=".csv,.xlsx,.xls" hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
            <div className="dropzone__icon" aria-hidden>↑</div>
            <strong>{busy ? t("loading") : t("drop_file")}</strong>
            <span className="muted">{t("file_hint")}</span>
          </div>
          <Section title={t("sample_files")}>
            <ul className="plain downloads">
              <li><button className="linkbtn" onClick={() => downloadBlob("/api/admin/import/samples/performance-xlsx", "nexora_sample_performance.xlsx")}>↓ {t("sample_full")}</button></li>
              <li><button className="linkbtn" onClick={() => downloadBlob("/api/admin/import/samples/performance-csv", "nexora_sample_performance.csv")}>↓ {t("sample_csv")}</button></li>
              <li><button className="linkbtn" onClick={() => downloadBlob("/api/admin/import/samples/errors-csv", "nexora_sample_with_errors.csv")}>↓ {t("sample_errors")}</button></li>
              <li><button className="linkbtn" onClick={() => downloadBlob("/api/admin/import/template", "nexora_import_template.csv")}>↓ {t("template")}</button></li>
            </ul>
          </Section>
        </div>
      ) : null}

      {step === 1 && preview ? (
        <Section index="02" title={`${t("step_map")} — ${preview.filename}`} aside={<button className="btn" onClick={validate} disabled={busy}>{busy ? t("loading") : `${t("revalidate")} →`}</button>}>
          <table className="table table--compact mapping">
            <thead>
              <tr>
                <th>{t("system_field")}</th>
                <th>{t("source_column")}</th>
                <th>{t("preview_rows")}</th>
              </tr>
            </thead>
            <tbody>
              {preview.fields.map((f) => (
                <tr key={f.key} className={f.required && !mapping[f.key] ? "is-missing" : ""}>
                  <td>
                    <strong>{f.label}</strong> {f.required ? <span className="tag tag--accent">{t("required")}</span> : null}
                    <div className="mono small muted">{f.key}</div>
                  </td>
                  <td>
                    <select value={mapping[f.key] ?? ""} onChange={(e) => setMapping((m) => ({ ...m, [f.key]: e.target.value || null }))}>
                      <option value="">{t("not_mapped")}</option>
                      {preview.columns.map((c) => (
                        <option key={c} value={c} disabled={used.has(c) && mapping[f.key] !== c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="mono small muted">
                    {mapping[f.key] ? preview.raw_preview.slice(0, 3).map((r) => r[mapping[f.key]!]).join(" · ") : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      ) : null}

      {step === 2 && preview && s ? (
        <>
          <div className="kpis kpis--6">
            <Kpi label={t("rows_total")} value={s.total_rows} />
            <Kpi label={t("rows_valid")} value={s.valid_rows} />
            <Kpi label={t("rows_invalid")} value={<span className={s.invalid_rows ? "text-accent" : ""}>{s.invalid_rows}</span>} />
            <Kpi label={t("will_create")} value={s.will_create} />
            <Kpi label={t("will_update")} value={s.will_update} />
            <Kpi label={`${t("duplicates")} / ${t("missing")}`} value={`${s.duplicates} / ${s.missing_values}`} />
          </div>
          <Section
            index="03"
            title={`${t("issues")} — ${s.errors} ${t("errors").toLowerCase()} · ${s.warnings} ${t("warnings").toLowerCase()}`}
            aside={
              <div className="seg-toggle">
                <button className={!onlyErrors ? "is-on" : ""} onClick={() => setOnlyErrors(false)}>{t("all_issues")}</button>
                <button className={onlyErrors ? "is-on" : ""} onClick={() => setOnlyErrors(true)}>{t("only_errors")}</button>
              </div>
            }
          >
            {issues.length ? (
              <div className="table-wrap table-wrap--scroll">
                <table className="table table--compact">
                  <thead>
                    <tr>
                      <th className="num">{t("row")}</th>
                      <th>{t("field")}</th>
                      <th>{t("status")}</th>
                      <th>{t("message")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {issues.map((i, k) => (
                      <tr key={k}>
                        <td className="num mono">{i.row ?? "—"}</td>
                        <td className="mono small">{i.column ?? i.field}</td>
                        <td><span className={`tag ${i.severity === "error" ? "tag--accent" : ""}`}>{i.severity}</span></td>
                        <td>{i.message}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="muted">{t("no_issues")}</p>
            )}
          </Section>
          <Section index="04" title={t("preview_rows")}>
            <div className="table-wrap table-wrap--scroll">
              <table className="table table--compact">
                <thead>
                  <tr>
                    {["row", "employee_id", "employee_name", "department", "goal_name", "period", "target", "actual", "action"].map((h) => (
                      <th key={h} className="mono small">{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.preview.map((r) => (
                    <tr key={r.row} className={r.valid ? "" : "is-invalid"}>
                      {["row", "employee_id", "employee_name", "department", "goal_name", "period", "target", "actual", "action"].map((h) => (
                        <td key={h} className={["row", "target", "actual"].includes(h) ? "num mono" : ""}>
                          {r[h] === null || r[h] === undefined ? "—" : String(r[h])}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Section>
          <div className="commitbar">
            <button className="btn btn--ghost" onClick={() => setStep(1)}>← {t("step_map")}</button>
            <label className="check">
              <input type="checkbox" checked={skipInvalid} onChange={(e) => setSkipInvalid(e.target.checked)} />
              {t("skip_invalid")}
            </label>
            <button className="btn" onClick={commit} disabled={busy || !s.valid_rows || (!skipInvalid && s.errors > 0)}>
              {busy ? t("loading") : t("import_now", { n: s.valid_rows })}
            </button>
          </div>
        </>
      ) : null}

      {step === 3 && result ? (
        <Section title={t("import_done")}>
          <div className="kpis kpis--4">
            <Kpi label={t("created")} value={result.created} accent />
            <Kpi label={t("updated")} value={result.updated} />
            <Kpi label={t("skipped")} value={result.skipped} />
          </div>
          <button className="btn" onClick={reset}>{t("start_over")}</button>
        </Section>
      ) : null}

      <Section title={t("history_imports")}>
        {batches.data?.length ? (
          <table className="table table--compact">
            <thead>
              <tr>
                <th>{t("file")}</th>
                <th>{t("date")}</th>
                <th className="num">{t("rows_total")}</th>
                <th className="num">{t("created")}</th>
                <th className="num">{t("updated")}</th>
                <th className="num">{t("skipped")}</th>
              </tr>
            </thead>
            <tbody>
              {batches.data.map((b) => (
                <tr key={b.id}>
                  <td>{b.filename}</td>
                  <td className="mono small">{new Date(b.created_at).toLocaleString(lang === "ar" ? "ar-SA-u-nu-latn" : "en-GB")}</td>
                  <td className="num mono">{b.rows_total}</td>
                  <td className="num mono">{b.created}</td>
                  <td className="num mono">{b.updated}</td>
                  <td className="num mono">{b.skipped}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">{t("none")}</p>
        )}
      </Section>
    </div>
  );
}
