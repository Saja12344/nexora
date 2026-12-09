import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api";
import { dictionaries, STATUS_LABELS, translate, type Lang, type TKey } from "./i18n";
import type { Meta, User } from "./types";

interface AppState {
  user: User | null;
  ready: boolean;
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: TKey, vars?: Record<string, string | number>) => string;
  list: (key: "login_points") => string[];
  status: (s: string | null | undefined) => string;
  period: string | null;
  setPeriod: (p: string | null) => void;
  meta: Meta | null;
  refreshMeta: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  deptName: (name: string | null | undefined, nameAr?: string | null) => string;
}

const Ctx = createContext<AppState | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem("nexora.lang") as Lang) || "en");
  const [period, setPeriod] = useState<string | null>(null);
  const [meta, setMeta] = useState<Meta | null>(null);

  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setMeta(null);
    setPeriod(null);
  }, []);

  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const refreshMeta = useCallback(async () => {
    const m = await api.get<Meta>("/api/meta");
    setMeta(m);
    setPeriod((p) => (p && m.periods.includes(p) ? p : m.latest_period));
  }, []);

  useEffect(() => {
    if (!tokenStore.get()) {
      setReady(true);
      return;
    }
    api
      .get<User>("/api/auth/me")
      .then(async (u) => {
        setUser(u);
        await refreshMeta();
      })
      .catch(() => tokenStore.clear())
      .finally(() => setReady(true));
  }, [refreshMeta]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
    localStorage.setItem("nexora.lang", lang);
  }, [lang]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await api.post<{ token: string; user: User }>("/api/auth/login", { email, password });
      tokenStore.set(res.token);
      setUser(res.user);
      await refreshMeta();
    },
    [refreshMeta],
  );

  const value = useMemo<AppState>(
    () => ({
      user,
      ready,
      lang,
      setLang: setLangState,
      t: (key, vars) => translate(lang, key, vars),
      list: (key) => dictionaries[lang][key] as unknown as string[],
      status: (s) => (s ? STATUS_LABELS[lang][s] ?? s : "—"),
      period,
      setPeriod,
      meta,
      refreshMeta,
      login,
      logout,
      deptName: (name, nameAr) => (lang === "ar" && nameAr ? nameAr : name ?? "—"),
    }),
    [user, ready, lang, period, meta, refreshMeta, login, logout],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Render children in another language (e.g. a report in its own language) without changing the UI language. */
export function LangScope({ lang, children }: { lang: Lang; children: ReactNode }) {
  const parent = useApp();
  const value = useMemo<AppState>(
    () => ({
      ...parent,
      lang,
      t: (key, vars) => translate(lang, key, vars),
      list: (key) => dictionaries[lang][key] as unknown as string[],
      status: (s) => (s ? STATUS_LABELS[lang][s] ?? s : "—"),
      deptName: (name, nameAr) => (lang === "ar" && nameAr ? nameAr : name ?? "—"),
    }),
    [parent, lang],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useApp outside provider");
  return v;
}

/** Fetch data with loading / error state; re-runs when deps change. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    fn()
      .then((d) => alive && setData(d))
      .catch((e: Error) => alive && setError(e.message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);
  return { data, error, loading, reload: () => setNonce((n) => n + 1), setData };
}
