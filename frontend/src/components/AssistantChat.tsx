import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { RagResponse } from "../api/types";
import { useAuth } from "../auth/AuthContext";

interface Message {
  role: "user" | "assistant";
  text: string;
  response?: RagResponse;
}

export function AssistantChat() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      text: "Hi! I can explain demo plans, coverage terms, applications, policies and claims.",
    },
  ]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const question = message.trim();
    if (!question || busy) return;
    setMessage("");
    setMessages((items) => [...items, { role: "user", text: question }]);
    setBusy(true);
    try {
      const response = await api.askAssistant(question);
      setMessages((items) => [
        ...items,
        { role: "assistant", text: response.answer, response },
      ]);
    } catch (error) {
      setMessages((items) => [
        ...items,
        {
          role: "assistant",
          text: error instanceof Error ? error.message : "The assistant could not answer right now.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className={`assistant ${open ? "assistant-open" : ""}`} aria-label="Insurance assistant">
      {open && (
        <section className="assistant-panel">
          <header className="assistant-header">
            <div>
              <span className="assistant-status" aria-hidden="true"></span>
              <strong>Harbor Assistant</strong>
              <small>{user ? `Signed in as ${user.display_name}` : "Public demo guidance"}</small>
            </div>
            <button className="assistant-close" type="button" aria-label="Close assistant" onClick={() => setOpen(false)}>×</button>
          </header>
          <div className="assistant-messages" aria-live="polite">
            {messages.map((item, index) => (
              <div key={index} className={`assistant-message assistant-message-${item.role}`}>
                <p>{item.text}</p>
                {item.response?.citations.length ? (
                  <details className="assistant-citations">
                    <summary>{item.response.citations.length} source{item.response.citations.length === 1 ? "" : "s"}</summary>
                    {item.response.citations.map((citation) => (
                      <div key={citation.source}>
                        <strong>{citation.source}</strong>
                        <p>{citation.text}</p>
                        {citation.source_url && (
                          <a href={citation.source_url} target="_blank" rel="noreferrer">Open source document</a>
                        )}
                      </div>
                    ))}
                  </details>
                ) : null}
                {item.role === "assistant" && item.response && (
                  <small className="assistant-disclaimer">{item.response.disclaimer}</small>
                )}
              </div>
            ))}
            {busy && <div className="assistant-message assistant-message-assistant"><p>Searching the demo knowledge base…</p></div>}
          </div>
          <form className="assistant-form" onSubmit={submit}>
            <label className="sr-only" htmlFor="assistant-question">Ask the insurance assistant</label>
            <input
              id="assistant-question"
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              placeholder="Ask about plans or claims…"
              maxLength={2000}
              disabled={busy}
            />
            <button type="submit" disabled={busy || message.trim().length < 2} aria-label="Send question">→</button>
          </form>
        </section>
      )}
      <button className="assistant-toggle" type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
        <span aria-hidden="true">{open ? "×" : "?"}</span>
        <span>{open ? "Close" : "Ask Harbor"}</span>
      </button>
    </aside>
  );
}
