import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

type Msg = { role: "user" | "assistant"; content: string };

function threadId() {
  return `anonymous:react-ui`;
}

export function ChatPage() {
  const location = useLocation();
  const seed = (location.state as { seed?: string } | null)?.seed;
  const [input, setInput] = useState(seed || "");
  const [messages, setMessages] = useState<Msg[]>([]);
  const [busy, setBusy] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (seed) setInput(seed);
  }, [seed]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [messages]);

  async function send() {
    const text = input.trim();
    if (!text || busy) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", content: text }]);
    setBusy(true);
    let assistant = "";
    setMessages((m) => [...m, { role: "assistant", content: "" }]);
    try {
      const res = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: "react-ui",
          message: text,
          user_id: "anonymous",
        }),
      });
      if (!res.ok || !res.body) throw new Error(`chat stream ${res.status}`);
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const block of parts) {
          const line = block.split("\n").find((l) => l.startsWith("data:"));
          if (!line) continue;
          const raw = line.slice(5).trim();
          if (!raw) continue;
          try {
            const ev = JSON.parse(raw) as { type?: string; text?: string; content?: string };
            if (ev.type === "answer" || ev.type === "token" || ev.type === "evidence") {
              assistant += ev.text || ev.content || "";
              const snap = assistant;
              setMessages((m) => {
                const copy = [...m];
                copy[copy.length - 1] = { role: "assistant", content: snap };
                return copy;
              });
            }
            if (ev.type === "error") {
              assistant += ev.text || "error";
            }
          } catch {
            /* ignore partial */
          }
        }
      }
      if (!assistant) {
        setMessages((m) => {
          const copy = [...m];
          copy[copy.length - 1] = {
            role: "assistant",
            content: "(no answer events — check LLM/MCP config)",
          };
          return copy;
        });
      }
    } catch (e) {
      setMessages((m) => {
        const copy = [...m];
        copy[copy.length - 1] = {
          role: "assistant",
          content: e instanceof Error ? e.message : String(e),
        };
        return copy;
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat-layout">
      <div className="page-kicker">
        Thread <code className="mono">{threadId()}</code>
      </div>
      <div className="chat-log" ref={logRef}>
        {!messages.length && (
          <div className="hint">Ask about pods, apps, or failures in your watch namespaces.</div>
        )}
        {messages.map((m, i) => (
          <div className="chat-msg" key={i}>
            <div className="role">{m.role}</div>
            <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>
          </div>
        ))}
      </div>
      <div className="chat-input-row">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          placeholder="Ask about cluster state…"
          disabled={busy}
        />
        <button type="button" className="btn primary" onClick={() => void send()} disabled={busy}>
          Send
        </button>
      </div>
    </div>
  );
}
