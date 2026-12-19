import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff, RotateCcw } from "lucide-react";
import { message, request, type DemoCredentials, type State } from "./api";

interface LoginProps {
  demo: DemoCredentials;
  mode: State["mode"];
  onLogin: (review: State) => void;
}

export default function Login({ demo, mode, onLogin }: LoginProps) {
  const [email, setEmail] = useState(demo.email);
  const [password, setPassword] = useState(demo.password);
  const [visible, setVisible] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  function restore() {
    setEmail(demo.email);
    setPassword(demo.password);
    setError("");
  }

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    // Keep accidentally autofilled personal credentials in the browser.
    if (
      email.trim().toLowerCase() !== demo.email ||
      password !== demo.password
    ) {
      setError("Use the demo email and password below, or select Fill in.");
      return;
    }
    setPending(true);
    setError("");
    try {
      const response = await request("login", demo);
      onLogin(await response.json());
    } catch (e) {
      setError(message(e));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="login">
      <div className="login-intro">
        <div className="login-brand">
          <img src="/mark.svg" width="44" height="44" alt="" />
          Yearline
        </div>
        <h1>
          Your year, <em>in focus.</em>
        </h1>
        <p>
          Explore the moments that shaped your year and decide what to change
          next.
        </p>
      </div>
      <section className="login-panel" aria-labelledby="login-title">
        <h2 id="login-title">Sign in</h2>
        <p>Use the demo details below. Each browser gets its own review.</p>
        <form onSubmit={signIn} autoComplete="off">
          <label htmlFor="demo-email">Email</label>
          <input
            id="demo-email"
            type="email"
            autoComplete="off"
            required
            maxLength={128}
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
          <label htmlFor="demo-password">Password</label>
          <div className="password-input">
            <input
              id="demo-password"
              type={visible ? "text" : "password"}
              autoComplete="off"
              required
              maxLength={64}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            <button
              type="button"
              className="link"
              aria-label={visible ? "Hide password" : "Show password"}
              onClick={() => setVisible(!visible)}
            >
              {visible ? <EyeOff /> : <Eye />}
            </button>
          </div>
          {error && <p role="alert">{error}</p>}
          <button className="login-submit" disabled={pending} type="submit">
            {pending ? "Signing in…" : "Sign in"} <ArrowRight />
          </button>
        </form>
        <div className="demo-access">
          <div className="spread">
            <h3>Demo credentials</h3>
            <button type="button" className="link" onClick={restore}>
              <RotateCcw /> Fill in
            </button>
          </div>
          <dl>
            <dt>Email</dt>
            <dd>{demo.email}</dd>
            <dt>Password</dt>
            <dd>{demo.password}</dd>
          </dl>
        </div>
        <p className="muted">
          {mode === "gemini"
            ? "Analysis powered by Google Gemini"
            : "Offline demo with local analysis"}
        </p>
      </section>
    </main>
  );
}
