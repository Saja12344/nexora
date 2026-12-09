import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api";
import { dictionaries, translate, type Lang, type TKey } from "./i18n";
import type { Meta, User } from "./types";

interface AppState {
  user: User | null;
  ready: boolean;
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: TKey, vars?: Record<string, string | number>) => string;
  list: (key: "login_points") => string[];
  status: (s: string | null | undefined) => string;
  cat: (c: string | null | undefined) => string;
  meta: Meta | null;
  refreshMeta: () => Promise<void>;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
}

const helpers = (lang: Lang) => ({
  lang,
  t: (key: TKey, vars?: Record<string, string | number>) => translate(lang, key, vars),
  list: (key: "login_points") => dictionaries[lang][key] as unknown as string[],
  status: (s: string | null | undefined) => (s ? translate(lang, `status_${s}` as TKey) : "—"),
  cat: (c: string | null | undefined) => (c ? translate(lang, `cat_${c}` as TKey) : "—"),
});

const Ctx = createContext<AppState | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [lang, setLangState] = useState<Lang>(() => (localStorage.getItem("nexora.lang") as Lang) || "en");
  const [meta, setMeta] = useState<Meta | null>(null);

  const logout = useCallback(() => {
    tokenStore.clear();
    setUser(null);
    setMeta(null);
  }, []);

  useEffect(() => setUnauthorizedHandler(logout), [logout]);

  const refreshMeta = useCallback(async () => {
    const m = await api.get<Meta>("/api/meta");
    setMeta(m);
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
      ...helpers(lang),
      setLang: setLangState,
      meta,
      refreshMeta,
      login,
      logout,
    }),
    [user, ready, lang, meta, refreshMeta, login, logout],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

/** Render children in another language (e.g. a report in its own language) without changing the UI language. */
export function LangScope({ lang, children }: { lang: Lang; children: ReactNode }) {
  const parent = useApp();
  const value = useMemo<AppState>(
    () => ({
      ...parent,
      ...helpers(lang),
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
