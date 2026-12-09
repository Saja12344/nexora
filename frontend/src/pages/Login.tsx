import { useState, type FormEvent } from "react";
import { useApp } from "../lib/app";

const DEMO = [
  { email: "lead@nexora.demo", password: "NexoraLead!26", name: { ar: "نورة السالم", en: "Noura Alsalem" }, role: "role_lead" as const },
  { email: "fahad@nexora.demo", password: "NexoraTeam!26", name: { ar: "فهد العتيبي", en: "Fahad Alotaibi" }, role: "role_member" as const },
  { email: "khalid@nexora.demo", password: "NexoraTeam!26", name: { ar: "خالد الدوسري", en: "Khalid Aldosari" }, role: "role_member" as const },
];

export default function LoginPage() {
  const { login, t, list, lang, setLang } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <div className="login__editorial">
        <div className="login__grid" aria-hidden />
        <div className="eyebrow eyebrow--light">{t("brand_tag")}</div>
        <h1 className="login__word">
          NEX<span>O</span>RA
        </h1>
        <p className="login__lede">{t("login_lede")}</p>
        <ol className="login__points">
          {list("login_points").map((p, i) => (
            <li key={p}>
              <span>0{i + 1}</span>
              {p}
            </li>
          ))}
        </ol>
      </div>
      <div className="login__form">
        <button className="btn btn--ghost btn--sm lang-toggle login__lang" onClick={() => setLang(lang === "en" ? "ar" : "en")}>
          {t("language")}
        </button>
        <form onSubmit={submit} noValidate>
          <h2>{t("login_title")}</h2>
          <label className="field">
            <span>{t("email")}</span>
            <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required dir="ltr" />
          </label>
          <label className="field">
            <span>{t("password")}</span>
            <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required dir="ltr" />
          </label>
          {error ? (
            <div className="form-error" role="alert">
              {error}
            </div>
          ) : null}
          <button className="btn btn--block" disabled={busy || !email || !password}>
            {busy ? t("loading") : t("sign_in")}
          </button>
        </form>
        <div className="demo-accounts">
          <div className="eyebrow">{t("demo_accounts")}</div>
          {DEMO.map((d) => (
            <button
              key={d.email}
              className="demo-account"
              onClick={() => {
                setEmail(d.email);
                setPassword(d.password);
              }}
            >
              <strong>{d.name[lang]} · {t(d.role)}</strong>
              <span dir="ltr">{d.email}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
