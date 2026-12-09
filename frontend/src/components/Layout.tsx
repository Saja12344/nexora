import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useApp } from "../lib/app";
import { periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import { GlobalEmployeeDrawer } from "./EmployeeDrawer";
import { ModeBadge } from "./ui";

const NAV: { section: TKey; items: { to: string; key: TKey; roles?: string[] }[] }[] = [
  {
    section: "section_analytics",
    items: [
      { to: "/", key: "nav_overview" },
      { to: "/employees", key: "nav_employees" },
      { to: "/departments", key: "nav_departments" },
      { to: "/alignment", key: "nav_alignment" },
    ],
  },
  {
    section: "section_intelligence",
    items: [
      { to: "/analyst", key: "nav_analyst" },
      { to: "/reports", key: "nav_reports" },
    ],
  },
  {
    section: "section_admin",
    items: [
      { to: "/import", key: "nav_import", roles: ["admin"] },
      { to: "/admin", key: "nav_admin", roles: ["admin"] },
    ],
  },
];

const PERIOD_PAGES = ["/", "/employees", "/departments", "/alignment", "/analyst", "/reports"];

export function Layout() {
  const { user, t, lang, setLang, logout, meta, period, setPeriod } = useApp();
  const loc = useLocation();
  const showPeriod = (PERIOD_PAGES.includes(loc.pathname) || loc.pathname.startsWith("/departments/")) && (meta?.periods.length ?? 0) > 0;
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand__mark" aria-hidden />
          <div>
            <div className="brand__name">NEXORA</div>
            <div className="brand__tag">{t("brand_tag")}</div>
          </div>
        </div>
        <nav>
          {NAV.map((group) => {
            const items = group.items.filter((i) => !i.roles || (user && i.roles.includes(user.role)));
            if (!items.length) return null;
            return (
              <div key={group.section} className="nav__group">
                <div className="nav__section">{t(group.section)}</div>
                {items.map((i) => (
                  <NavLink key={i.to} to={i.to} end={i.to === "/"} className={({ isActive }) => `nav__item ${isActive ? "is-active" : ""}`}>
                    {t(i.key)}
                  </NavLink>
                ))}
              </div>
            );
          })}
        </nav>
        <div className="sidebar__foot">
          {meta ? <ModeBadge mode={meta.ai.mode} model={meta.ai.model} /> : null}
          <div className="who">
            <div className="who__name">{user?.name}</div>
            <div className="who__meta">
              {user ? t(`role_${user.role}` as TKey) : ""}
              {meta ? ` · ${meta.scope === "Organization-wide" ? (lang === "ar" ? "المؤسسة كاملة" : meta.scope) : user?.department ?? meta.scope}` : ""}
            </div>
          </div>
          <button className="linkbtn" onClick={logout}>
            {t("sign_out")}
          </button>
        </div>
      </aside>
      <div className="main">
        <div className="topbar">
          <div className="topbar__left">
            {showPeriod ? (
              <label className="field field--inline">
                <span>{t("period")}</span>
                <select value={period ?? ""} onChange={(e) => setPeriod(e.target.value)}>
                  {[...(meta?.periods ?? [])].reverse().map((p) => (
                    <option key={p} value={p}>
                      {periodLabel(p, lang)}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
          </div>
          <button className="btn btn--ghost btn--sm lang-toggle" onClick={() => setLang(lang === "en" ? "ar" : "en")} lang={lang === "en" ? "ar" : "en"}>
            {t("language")}
          </button>
        </div>
        <main className="content">
          <Outlet />
          <GlobalEmployeeDrawer />
        </main>
      </div>
    </div>
  );
}
