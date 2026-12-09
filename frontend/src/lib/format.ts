import type { Lang } from "./i18n";

/** "12 Dec" / "12 ديسمبر" from YYYY-MM-DD (no time zone shifts). */
export const shortDate = (iso: string | null | undefined, lang: Lang) => {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString(lang === "ar" ? "ar-SA-u-ca-gregory-nu-latn" : "en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
};

/** "3 days ago" style, from an ISO timestamp (server time is UTC). */
export const ago = (iso: string, lang: Lang) => {
  const then = new Date(iso.endsWith("Z") ? iso : `${iso}Z`).getTime();
  const mins = Math.round((Date.now() - then) / 60000);
  const rtf = new Intl.RelativeTimeFormat(lang === "ar" ? "ar-u-nu-latn" : "en", { numeric: "auto" });
  if (Math.abs(mins) < 60) return rtf.format(-mins, "minute");
  const hours = Math.round(mins / 60);
  if (Math.abs(hours) < 24) return rtf.format(-hours, "hour");
  return rtf.format(-Math.round(hours / 24), "day");
};

export const initials = (name: string) =>
  /[\u0600-\u06FF]/.test(name)
    ? name.trim()[0] ?? "?" // Arabic letters don't read well as two-letter initials
    : name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join("");
