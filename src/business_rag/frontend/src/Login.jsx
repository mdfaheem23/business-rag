import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

const API_URL = import.meta.env.VITE_API_URL ?? "/api";

export default function Login() {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [demo, setDemo] = useState(null);
  const navigate = useNavigate();

  // Ask the backend whether a public demo account is available
  useEffect(() => {
    fetch(`${API_URL}/demo`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d?.enabled && setDemo(d))
      .catch(() => {});
  }, []);

  const useDemo = () => {
    setName(demo.name);
    setPassword(demo.password);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await fetch(`${API_URL}/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, password }),
      });
      if (res.status === 401) throw new Error("Wrong name or password");
      if (res.status === 429) throw new Error("Too many attempts. Wait a minute and try again.");
      if (!res.ok) throw new Error(`Request failed (${res.status})`);
      const { access_token } = await res.json();
      localStorage.setItem("token", access_token);
      navigate("/chat");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-page">
      <form className="login-form" onSubmit={handleSubmit}>
        <h1>Business RAG</h1>
        <label htmlFor="name">Enter your name</label>
        <input id="name" type="text" value={name} placeholder="Name e.g. John"
               onChange={(e) => setName(e.target.value)} required />
        <label htmlFor="password">Enter your password</label>
        <input id="password" type="password" value={password} placeholder="Enter password"
               onChange={(e) => setPassword(e.target.value)} required />
        <button type="submit" disabled={loading}>{loading ? "Signing in…" : "Enter"}</button>
        {error && <p className="error" role="alert">{error}</p>}
        {demo && (
          <div className="demo">
            <p>
              <strong>Try the demo</strong>
              <br />
              <code>{demo.name}</code> / <code>{demo.password}</code> ({demo.role.replace("_", " ")})
            </p>
            <button type="button" className="demo-button" onClick={useDemo}>
              Fill in demo login
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
