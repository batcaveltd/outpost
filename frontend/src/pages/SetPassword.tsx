import { type FormEvent, useState } from "react";
import { ApiError, messageOf, setFirstPassword } from "../api";
import { Logo } from "../components/Logo";

type Props = { onDone: () => void };

const MIN_LENGTH = 8;

/** First start: there is no account yet, so the first visitor on the home network sets the password. */
export function SetPassword({ onDone }: Props) {
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password.length < MIN_LENGTH) {
      setError(`Use at least ${MIN_LENGTH} characters.`);
      return;
    }
    if (password !== repeat) {
      setError("The two passwords are different.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await setFirstPassword(password);
      onDone();
    } catch (cause: unknown) {
      if (cause instanceof ApiError && cause.status === 409) {
        onDone(); // someone set it meanwhile; the app moves on to sign-in
        return;
      }
      setError(messageOf(cause));
      setBusy(false);
    }
  }

  return (
    <main className="gate">
      <form className="card" onSubmit={submit}>
        <Logo size={72} />
        <h1>Welcome to Outpost</h1>
        <p className="muted small">Choose the password you will sign in with. There is one account.</p>
        <div className="field" style={{ marginTop: 16 }}>
          <label htmlFor="new-password">New password</label>
          <input
            id="new-password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="repeat-password">Repeat password</label>
          <input
            id="repeat-password"
            type="password"
            autoComplete="new-password"
            value={repeat}
            onChange={(event) => setRepeat(event.target.value)}
            required
          />
        </div>
        {error && <p role="alert">{error}</p>}
        <button type="submit" className="primary" disabled={busy}>
          Set password
        </button>
      </form>
    </main>
  );
}
