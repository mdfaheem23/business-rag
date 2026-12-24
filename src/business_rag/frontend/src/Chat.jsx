import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

const API_URL = import.meta.env.VITE_API_URL ?? "/api";
const GREETING = { role: "assistant", text: "Hello How Can I Help You ?" };
// One id per conversation, so the backend can remember what was said earlier in it
const newThreadId = () => Date.now().toString(36) + Math.random().toString(36).slice(2);

export default function Chat() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([GREETING]);
  const [threadId, setThreadId] = useState(newThreadId);
  const [sending, setSending] = useState(false);
  const navigate = useNavigate();
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const addMessage = (role, text) =>
    setMessages((prev) => [...prev, { role, text }]);

  const newChat = () => {
    setMessages([GREETING]);
    setThreadId(newThreadId());
  };

  const sendMessage = async () => {
    const text = message.trim();
    if (!text || sending) return;

    addMessage("user", text);
    setMessage("");
    setSending(true);

    try {
      const response = await fetch(`${API_URL}/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${localStorage.getItem("token")}`,
        },
        body: JSON.stringify({ message: text, thread_id: threadId }),
      });

      if (response.status === 401 || response.status === 403) {
        localStorage.removeItem("token");
        navigate("/");
        return;
      }

      if (response.status === 429) {
        throw new Error("You've reached the limit of 20 questions per hour. Please try again later.");
      }

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail ?? `Request failed (${response.status})`);
      }

      const data = await response.json();
      addMessage("assistant", data.message ?? data.answer ?? "No response received");
    } catch (error) {
      addMessage("assistant", error.message);
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter") {
      sendMessage();
    }
  };

  return (
    <div className="chat-page">
      <header className="chat-header">
        <span>Business RAG</span>
        <button type="button" className="new-chat" onClick={newChat} disabled={sending}>
          New chat
        </button>
      </header>

      <div className="chat-messages">
        <div className="chat-thread">
          {messages.map((m, i) => (
            <div key={i} className={`row ${m.role}`}>
              {m.role === "assistant" && <div className="avatar">AI</div>}
              {m.role === "assistant" ? (
                // Answers are Markdown (bold, lists, tables). react-markdown never runs raw HTML.
                <div className="bubble markdown">
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    components={{ a: (props) => <a {...props} target="_blank" rel="noreferrer" /> }}
                  >
                    {m.text}
                  </ReactMarkdown>
                </div>
              ) : (
                <div className="bubble">{m.text}</div>
              )}
            </div>
          ))}
          {sending && (
            <div className="row assistant">
              <div className="avatar">AI</div>
              <div className="bubble typing"><span /><span /><span /></div>
            </div>
          )}
          <div ref={endRef} />
        </div>
      </div>

      <div className="chat-footer">
        <div className="chat-input">
          <input
            type="text"
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Message Business RAG"
          />
          <button type="button" onClick={sendMessage}
                  disabled={sending || !message.trim()} aria-label="Send">↑</button>
        </div>
      </div>
    </div>
  );
}
