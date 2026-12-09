import { Link, useSearchParams } from "react-router-dom";
import { useApp } from "../lib/app";
import { ago } from "../lib/format";
import type { ActivityItem } from "../lib/types";
import { Avatar } from "./ui";

export function useActivityText() {
  const { t, status } = useApp();
  // U+2068/U+2069 isolate names and titles so Arabic data reads correctly inside English sentences.
  const iso = (s: string) => `\u2068${s}\u2069`;
  return (a: ActivityItem, withTask = true) => {
    const vars = { user: iso(a.user ?? "—"), task: withTask ? iso(a.task ?? "—") : "", to: iso(a.to ?? "") };
    let s: string;
    if (a.action === "status") s = t("act_status", { ...vars, to: status(a.to) });
    else if (a.action === "assigned") s = a.to ? t("act_assigned", vars) : t("act_unassigned", vars);
    else if (a.action === "created") s = t("act_created", vars);
    else s = t("act_edited", vars);
    return withTask ? s : s.replace(/\s*[«“][\u2068\u2069]*[»”]/, "");
  };
}

/** Activity feed; each row opens its task. */
export function ActivityList({ items, withTask = true }: { items: ActivityItem[]; withTask?: boolean }) {
  const { lang } = useApp();
  const text = useActivityText();
  const [params] = useSearchParams();
  const href = (id: number) => {
    const p = new URLSearchParams(params);
    p.set("task", String(id));
    return `?${p.toString()}`;
  };
  return (
    <ul className="feed">
      {items.map((a) => (
        <li key={a.id} className={`feed__item feed__item--${a.action === "status" ? a.to : a.action}`}>
          <Avatar name={a.user} size="sm" />
          <div className="feed__body">
            {withTask ? (
              <Link to={href(a.task_id)} className="feed__text">
                {text(a)}
              </Link>
            ) : (
              <span className="feed__text">{text(a, false)}</span>
            )}
            <time className="feed__time">{ago(a.at, lang)}</time>
          </div>
        </li>
      ))}
    </ul>
  );
}
