import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";

const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:3000";

export default function Chat() {
  const [message, setMessage] = useState("");
  const [messages, setMessages] = useState([
    { role: "assistant", text: "Hello How Can I Help You ?" },
  ]);
  const [sending, setSending] = useState(false);
  const navigate = useNavigate();
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending]);

  const addMessage = (role, text) =>
    setMessages((prev) => [...prev, { role, text }]);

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
        body: JSON.stringify({ message: text }),
      });

      if (response.status === 401 || response.status === 403) {
        localStorage.removeItem("token");
        navigate("/");
        return;
      }

      if (!response.ok) {
        throw new Error(`Request failed (${response.status})`);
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
      <header className="chat-header">Business RAG</header>

      <div className="chat-messages">
        <div className="chat-thread">
          {messages.map((m, i) => (
            <div key={i} className={`row ${m.role}`}>
              {m.role === "assistant" && <div className="avatar">AI</div>}
              <div className="bubble">{m.text}</div>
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
