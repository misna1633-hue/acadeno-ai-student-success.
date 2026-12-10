import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Icon } from "../icons";
import { AiNote } from "./Privacy";
import { RichText, useFetch } from "./ui";

/** Floating AI Assistant for students (bottom right). While chatting, the "My AI Plan" option shows the personalised plan inside the chat. */
export default function AssistantBot() {
  const { user } = useAuth();
  const sid = user.student_id;
  const [open, setOpen] = useState(false);
  const chat = useFetch(open && sid ? `/students/${sid}/chat` : null);
  const [msgs, setMsgs] = useState([]);
  const [suggest, setSuggest] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { if (chat.data && !msgs.length) { setMsgs(chat.data.messages); setSuggest(chat.data.suggestions.slice(0, 3)); } }, [chat.data]); // eslint-disable-line
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs, busy, open]);
  useEffect(() => { const h = (e) => e.key === "Escape" && setOpen(false); document.addEventListener("keydown", h); return () => document.removeEventListener("keydown", h); }, []);
  if (!sid) return null;

  const send = async (q) => {
    const message = (q ?? text).trim();
    if (!message || busy) return;
    setText(""); setBusy(true);
    setMsgs((m) => [...m, { role: "user", content: message }]);
    try {
      const out = await api.post(`/students/${sid}/assistant`, { message });
      setMsgs((m) => [...m, { role: "assistant", content: out.answer }]);
      setSuggest(out.suggestions.slice(0, 3));
    } catch (e) { setMsgs((m) => [...m, { role: "assistant", content: `Sorry, something went wrong: ${e.message}` }]); } finally { setBusy(false); }
  };

  const showPlan = async () => {
    if (busy) return;
    setBusy(true);
    setMsgs((m) => [...m, { role: "user", content: "Show my AI plan" }]);
    try {
      let plan = await api.get(`/students/${sid}/recommendations`);
      if (!plan) plan = await api.post(`/students/${sid}/recommendations`, {});
      setMsgs((m) => [...m, { role: "assistant", plan }]);
    } catch (e) { setMsgs((m) => [...m, { role: "assistant", content: `I couldn't build your plan yet: ${e.message}` }]); } finally { setBusy(false); }
  };

  return (
    <>
      {open && (
        <section className="bot" role="dialog" aria-label="AI Assistant">
          <header><span className="bot-ava"><Icon name="Sparkles" size={16} /></span><div><strong>AI Assistant</strong><small>Ask me anything about your learning</small></div>
            <button className="icon-btn" aria-label="Close assistant" onClick={() => setOpen(false)}><Icon name="X" size={16} /></button></header>
          <div className="bot-body" aria-live="polite">
            {!msgs.length && !chat.loading && <div className="bubble assistant">Hi! I can suggest what to learn next, which skills to improve, or a project to build.</div>}
            {msgs.map((m, i) => (
              <div key={i} className={`bubble ${m.role}`}>
                {m.plan ? (
                  <div className="bot-plan">
                    <strong>Your AI Plan</strong>
                    <p>{m.plan.summary}</p>
                    <ol>{m.plan.recommendations.filter((r) => r.audience !== "mentor").slice(0, 4).map((r, j) => <li key={j}><b>{r.title}</b><span>{r.action}</span><small>{r.timeframe}</small></li>)}</ol>
                  </div>
                ) : <RichText text={m.content} />}
              </div>
            ))}
            {busy && <div className="bubble assistant typing">Thinking…</div>}
            <div ref={end} />
          </div>
          <div className="bot-chips">
            <button className="chip btn-chip plan" onClick={showPlan} disabled={busy}><Icon name="ListChecks" size={13} /> My AI Plan</button>
            {suggest.map((s) => <button key={s} className="chip btn-chip" onClick={() => send(s)} disabled={busy}>{s}</button>)}
          </div>
          <AiNote className="in-bot" />
          <form className="bot-compose" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type your question…" maxLength={1000} aria-label="Your question" />
            <button className="btn primary" disabled={busy || !text.trim()} aria-label="Send"><Icon name="Send" size={15} /></button>
          </form>
        </section>
      )}
      <button className={`bot-fab ${open ? "open" : ""}`} onClick={() => setOpen(!open)} aria-label={open ? "Close AI Assistant" : "Open AI Assistant"} aria-expanded={open}>
        <Icon name={open ? "X" : "Sparkles"} size={22} /><span>AI Assistant</span>
      </button>
    </>
  );
}
