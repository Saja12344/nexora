import { NavLink, Outlet } from "react-router-dom";
import { useApp } from "../lib/app";
import type { TKey } from "../lib/i18n";
import { FloatingAssistant } from "./AiPanels";
import { TaskDrawerHost } from "./TaskDrawer";
import { Avatar, ModeBadge } from "./ui";

const NAV: { to: string; key: TKey }[] = [
  { to: "/", key: "nav_home" },
  { to: "/goal", key: "nav_goal" },
  { to: "/tasks", key: "nav_tasks" },
  { to: "/team", key: "nav_team" },
  { to: "/assistant", key: "nav_assistant" },
];

export function Layout() {
  const { user, t, lang, setLang, logout, meta } = useApp();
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
          <div className="nav__group">
            {NAV.map((i) => (
              <NavLink key={i.to} to={i.to} end={i.to === "/"} className={({ isActive }) => `nav__item ${isActive ? "is-active" : ""}`}>
                {t(i.key)}
              </NavLink>
            ))}
          </div>
        </nav>
        <div className="sidebar__foot">
          {meta ? <ModeBadge mode={meta.ai.mode} model={meta.ai.model} /> : null}
          <div className="who">
            <Avatar name={user?.name} size="sm" />
            <div>
              <div className="who__name">{user?.name}</div>
              <div className="who__meta">{user ? (user.role === "lead" ? t("role_lead") : user.title ?? t("role_member")) : ""}</div>
            </div>
          </div>
          <button className="linkbtn" onClick={logout}>
            {t("sign_out")}
          </button>
        </div>
      </aside>
      <div className="main">
        <div className="topbar">
          <div className="topbar__left" />
          <button className="btn btn--ghost btn--sm lang-toggle" onClick={() => setLang(lang === "en" ? "ar" : "en")} lang={lang === "en" ? "ar" : "en"}>
            {t("language")}
          </button>
        </div>
        <main className="content">
          <Outlet />
          <TaskDrawerHost />
          <FloatingAssistant />
        </main>
      </div>
    </div>
  );
}
