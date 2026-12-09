import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { useApp } from "../lib/app";
import type { TKey } from "../lib/i18n";
import type { AiAnswer, AiStatus } from "../lib/types";
import { ErrorState, Markdown, ModeBadge } from "./ui";

interface Msg {
  role: "user" | "assistant";
  content: string;
  meta?: AiAnswer;
  error?: string;
}

export interface ChatContext {
  page: string;
  task?: { id: number; title: string } | null;
}

const STORE = "nexora.team-chat";
const SUGGESTIONS: TKey[] = ["q6", "q7", "q2", "q3", "q4", "q8"];

/** The assistant conversation. Sends the page and open task as context so "this task" works. */
export function AssistantChat({ context, compact = false }: { context: ChatContext; compact?: boolean }) {
  const { t, lang } = useApp();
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
  const [status, setStatus] = useState<AiStatus | null>(null);
  const refreshStatus = () => api.get<AiStatus>("/api/ai/status").then(setStatus).catch(() => setStatus(null));

  useEffect(() => {
    void refreshStatus();
  }, []);

  useEffect(() => {
    sessionStorage.setItem(STORE, JSON.stringify(messages.slice(-30)));
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const ask = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    const history = messages.filter((m) => !m.error).map((m) => ({ role: m.role, content: m.content }));
    setMessages((m) => [...m, { role: "user", content: q }]);
    setInput("");
    setBusy(true);
    try {
      const res = await api.post<AiAnswer>("/api/ai/ask", {
        question: q,
        history,
        lang,
        context: { page: context.page, task_id: context.task?.id ?? null },
      });
      setMessages((m) => [...m, { role: "assistant", content: res.answer, meta: res }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: "", error: (e as Error).message }]);
    } finally {
      setBusy(false);
      void refreshStatus();
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void ask(input);
  };

  const lastFollowUps = [...messages].reverse().find((m) => m.meta?.follow_ups?.length)?.meta?.follow_ups ?? [];
  const contextual = context.task
    ? [lang === "ar" ? "كيف أحل هذه المهمة؟" : "How should I approach this task?", t("q7"), t("q6")]
    : SUGGESTIONS.map((k) => t(k));

  return (
    <div className={`chatbox ${compact ? "chatbox--compact" : ""}`}>
      <div className="chatbox__bar">
        {context.task ? (
          <span className="ctxchip">✦ {t("context_task", { t: context.task.title })}</span>
        ) : null}
        {status?.mode === "live" && status.usage.user_daily_limit ? (
          <span className="muted small">
            {t("ai_left", { n: status.usage.user_remaining_today ?? 0, m: status.usage.user_daily_limit })}
          </span>
        ) : null}
        {messages.length ? (
          <button className="linkbtn" onClick={() => setMessages([])}>
            {t("clear_chat")}
          </button>
        ) : null}
      </div>
      <div className="chat">
        {!messages.length ? (
          <div className="chat__empty">
            <div className="eyebrow">{t("suggestions")}</div>
            <div className="suggestions">
              {contextual.map((q, i) => (
                <button key={q} className="suggestion" onClick={() => ask(q)}>
                  <span className="mono">0{i + 1}</span>
                  {q}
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

      {messages.length && lastFollowUps.length ? (
        <div className="suggestions suggestions--inline">
          <span className="eyebrow">{t("follow_ups")}</span>
          {lastFollowUps.map((q) => (
            <button key={q} className="chip" onClick={() => ask(q)} disabled={busy}>
              {q}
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
        {g.numbers_checked || !g.grounded ? (
          <span className={`grounding ${g.grounded ? "is-ok" : "is-warn"}`}>
            {g.grounded ? `✓ ${t("grounded_ok", { v: g.numbers_verified, c: g.numbers_checked })}` : `⚠ ${t("grounded_warn", { list: g.unverified.join(", ") })}`}
          </span>
        ) : null}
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
                  <pre>
                    {JSON.stringify(e.result, null, 1).slice(0, 2400)}
                    {JSON.stringify(e.result).length > 2400 ? "\n…" : ""}
                  </pre>
                </li>
              ))}
            </ol>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
