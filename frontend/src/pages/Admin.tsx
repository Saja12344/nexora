import { useState, type FormEvent } from "react";
import { ErrorState, Kpi, Loading, ModeBadge, Section } from "../components/ui";
import { api } from "../lib/api";
import { useApp, useAsync } from "../lib/app";
import type { TKey } from "../lib/i18n";
import type { User } from "../lib/types";

export default function AdminPage() {
  const { t, meta, refreshMeta, user: me, deptName } = useApp();
  const users = useAsync(() => api.get<User[]>("/api/admin/users"), []);
  const stats = useAsync(() => api.get<Record<string, number>>("/api/admin/stats"), []);
  const ai = useAsync(() => api.get<{ mode: string; model: string | null; reason: string | null }>("/api/ai/status"), []);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ email: "", name: "", role: "manager", department_id: "", password: "" });

  const action = async (path: string) => {
    if (!window.confirm(t("confirm"))) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await api.post<{ note: string }>(path);
      setMsg(r.note);
      stats.reload();
      users.reload();
      await refreshMeta();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const createUser = async (e: FormEvent) => {
    e.preventDefault();
    setErr(null);
    try {
      await api.post("/api/admin/users", { ...form, department_id: form.department_id ? Number(form.department_id) : null });
      setForm({ email: "", name: "", role: "manager", department_id: "", password: "" });
      users.reload();
      setMsg(t("done"));
    } catch (e2) {
      setErr((e2 as Error).message);
    }
  };

  const removeUser = async (id: number) => {
    if (!window.confirm(t("confirm"))) return;
    try {
      await api.del(`/api/admin/users/${id}`);
      users.reload();
    } catch (e) {
      setErr((e as Error).message);
    }
  };

  return (
    <div className="page">
      <header className="page__head">
        <h1>{t("admin_title")}</h1>
      </header>
      {err ? <ErrorState message={err} /> : null}
      {msg ? <div className="notice notice--ok">{msg}</div> : null}

      <div className="grid grid--1-1">
        <Section index="01" title={t("ai_status")}>
          {ai.data ? (
            <>
              <ModeBadge mode={ai.data.mode as "live" | "demo"} model={ai.data.model} />
              <p className="mt">{ai.data.mode === "live" ? t("ai_live_desc", { m: ai.data.model ?? "" }) : t("ai_demo_desc")}</p>
            </>
          ) : (
            <Loading />
          )}
        </Section>
        <Section index="02" title={t("db_totals")}>
          {stats.data ? (
            <div className="kpis kpis--4">
              <Kpi label={t("nav_departments")} value={stats.data.departments} />
              <Kpi label={t("nav_employees")} value={stats.data.employees} />
              <Kpi label={t("goals")} value={stats.data.goals} />
              <Kpi label={t("records")} value={stats.data.records} />
            </div>
          ) : (
            <Loading />
          )}
        </Section>
      </div>

      <Section index="03" title={t("data_mgmt")}>
        <div className="grid grid--1-1">
          <div className="danger">
            <strong>{t("reset_demo")}</strong>
            <p className="muted">{t("reset_demo_body")}</p>
            <button className="btn btn--ghost" disabled={busy} onClick={() => action("/api/admin/data/reset-demo")}>{t("reset_demo")}</button>
          </div>
          <div className="danger">
            <strong>{t("clear_perf")}</strong>
            <p className="muted">{t("clear_perf_body")}</p>
            <button className="btn btn--ghost" disabled={busy} onClick={() => action("/api/admin/data/clear-performance")}>{t("clear_perf")}</button>
          </div>
        </div>
      </Section>

      <Section index="04" title={t("users")}>
        {users.error ? (
          <ErrorState message={users.error} onRetry={users.reload} />
        ) : !users.data ? (
          <Loading />
        ) : (
          <table className="table table--compact">
            <thead>
              <tr>
                <th>{t("name")}</th>
                <th>{t("email")}</th>
                <th>{t("role")}</th>
                <th>{t("department")}</th>
                <th aria-hidden />
              </tr>
            </thead>
            <tbody>
              {users.data.map((u) => (
                <tr key={u.id}>
                  <td>{u.name}</td>
                  <td className="mono small" dir="ltr">{u.email}</td>
                  <td><span className="tag">{t(`role_${u.role}` as TKey)}</span></td>
                  <td>{u.department ?? "—"}</td>
                  <td className="num">{u.id !== me?.id ? <button className="linkbtn" onClick={() => removeUser(u.id)}>{t("delete")}</button> : null}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <form className="userform" onSubmit={createUser}>
          <div className="eyebrow">{t("add_user")}</div>
          <label className="field"><span>{t("name")}</span><input required minLength={2} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <label className="field"><span>{t("email")}</span><input required type="email" dir="ltr" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label className="field">
            <span>{t("role")}</span>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="admin">{t("role_admin")}</option>
              <option value="manager">{t("role_manager")}</option>
              <option value="executive">{t("role_executive")}</option>
            </select>
          </label>
          {form.role === "manager" ? (
            <label className="field">
              <span>{t("department")}</span>
              <select required value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
                <option value="">—</option>
                {meta?.departments.map((d) => (
                  <option key={d.id} value={d.id}>{deptName(d.name, d.name_ar)}</option>
                ))}
              </select>
            </label>
          ) : null}
          <label className="field"><span>{t("password")}</span><input required type="password" minLength={10} dir="ltr" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <button className="btn">{t("create")}</button>
        </form>
      </Section>
    </div>
  );
}
