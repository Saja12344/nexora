import { useEffect, useRef, useState, type FormEvent } from "react";
import { ErrorState, Markdown, ModeBadge, NoData } from "../components/ui";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import { periodLabel } from "../lib/format";
import type { TKey } from "../lib/i18n";
import type { AiAnswer } from "../lib/types";

interface Msg {
  role: "user" | "assistant";
  content: string;
  meta?: AiAnswer;
  error?: string;
}

const SUGGESTIONS: TKey[] = ["q1", "q2", "q3", "q4", "q5", "q6"];
const STORE = "nexora.chat";

export default function AnalystPage() {
  const { t, lang, period, meta } = useApp();
  const [messages, setMessages] = useState<Msg[]>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(STORE) || "[]");
    } catch {
      return [];
    }
  });
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    sessionStorage.setItem(STORE, JSON.stringify(messages.slice(-30)));
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  if (meta && !meta.periods.length) return <NoData />;

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    const history = messages.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [...m, { role: "user", content: q }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api.post<AiAnswer>("/api/ai/ask", { question: q, history, lang, period });
      setMessages((m) => [...m, { role: "assistant", content: res.answer, meta: res }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: "", error: (e as Error).message }]);
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void ask(input);
  };

  return (
    <div className="page analyst">
      <header className="page__head">
        <div>
          <div className="eyebrow">
            {periodLabel(period, lang)} · {meta?.scope}
          </div>
          <h1>{t("analyst_title")}</h1>
          <p className="lede">{t("analyst_lede")}</p>
        </div>
        <div className="analyst__head-actions">
          {meta ? <ModeBadge mode={meta.ai.mode} model={meta.ai.model} /> : null}
          {messages.length ? (
            <button className="linkbtn" onClick={() => setMessages([])}>
              {t("clear_chat")}
            </button>
          ) : null}
        </div>
      </header>

      <div className="chat">
        {!messages.length ? (
          <div className="chat__empty">
            <div className="eyebrow">{t("suggestions")}</div>
            <div className="suggestions">
              {SUGGESTIONS.map((k, i) => (
                <button key={k} className="suggestion" onClick={() => ask(t(k))}>
                  <span className="mono">0{i + 1}</span>
                  {t(k)}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {messages.map((m, i) =>
          m.role === "user" ? (
            <div key={i} className="msg msg--user">
              <div className="msg__body">{m.content}</div>
            </div>
          ) : m.error ? (
            <div key={i} className="msg msg--ai">
              <ErrorState message={m.error} />
            </div>
          ) : (
            <AnswerBlock key={i} answer={m.meta!} />
          ),
        )}
        {busy ? (
          <div className="msg msg--ai">
            <div className="thinking">
              <span className="thinking__dots" aria-hidden>
                <i />
                <i />
                <i />
              </span>
              {t("thinking")}
            </div>
          </div>
        ) : null}
        <div ref={endRef} />
      </div>

      {messages.length ? (
        <div className="suggestions suggestions--inline">
          {SUGGESTIONS.slice(0, 4).map((k) => (
            <button key={k} className="chip" onClick={() => ask(t(k))} disabled={busy}>
              {t(k)}
            </button>
          ))}
        </div>
      ) : null}

      <form className="composer" onSubmit={submit}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={t("ask_placeholder")} maxLength={1000} aria-label={t("ask_placeholder")} />
        <button className="btn" disabled={busy || input.trim().length < 2}>
          {t("send")}
        </button>
      </form>
    </div>
  );
}

function AnswerBlock({ answer }: { answer: AiAnswer }) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);
  const g = answer.grounding;
  return (
    <div className="msg msg--ai">
      <div className="msg__meta">
        <ModeBadge mode={answer.mode} model={answer.model} />
        <span className={`grounding ${g.grounded ? "is-ok" : "is-warn"}`}>
          {g.grounded ? `✓ ${t("grounded_ok", { v: g.numbers_verified, c: g.numbers_checked })}` : `⚠ ${t("grounded_warn", { list: g.unverified.join(", ") })}`}
        </span>
      </div>
      {answer.notice ? <div className="notice">{answer.notice}</div> : null}
      <div className="msg__body">
        <Markdown text={answer.answer} />
      </div>
      {answer.evidence.length ? (
        <div className="evidence">
          <button className="linkbtn" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "▾" : "▸"} {t("evidence")} · {t("tool_calls", { n: answer.evidence.length })}
          </button>
          {open ? (
            <ol>
              {answer.evidence.map((e, i) => (
                <li key={i}>
                  <code>
                    {e.tool}({Object.entries(e.input || {}).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ")})
                  </code>
                  {e.error ? <span className="text-accent"> error</span> : null}
                  <pre>{JSON.stringify(e.result, null, 1).slice(0, 2400)}{JSON.stringify(e.result).length > 2400 ? "\n…" : ""}</pre>
                </li>
              ))}
            </ol>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
