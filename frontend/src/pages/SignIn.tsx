import { type FormEvent, useState } from "react";
import { ApiError, messageOf, signIn } from "../api";
import { Logo } from "../components/Logo";

type Props = { onSignedIn: () => void };

export function SignIn({ onSignedIn }: Props) {
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(password);
      onSignedIn();
    } catch (cause: unknown) {
      setError(cause instanceof ApiError && cause.status === 401 ? "That password is not right." : messageOf(cause));
      setBusy(false);
    }
  }

  return (
    <main className="gate">
      <form className="card" onSubmit={submit}>
        <Logo size={72} />
        <h1>Outpost</h1>
        <p className="muted small">Sign in to see your network.</p>
        <div className="field" style={{ marginTop: 16 }}>
          <label htmlFor="sign-in-password">Password</label>
          <input
            id="sign-in-password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </div>
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="primary" disabled={busy}>
          Sign in
        </button>
      </form>
    </main>
  );
}
