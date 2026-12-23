import { type FormEvent, useState } from "react";
import { ApiError, changePassword, messageOf } from "../api";

export function ChangePassword() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setDone(false);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setDone(true);
    } catch (cause: unknown) {
      if (cause instanceof ApiError && cause.status === 403) setError("The current password is not right.");
      else if (cause instanceof ApiError && cause.status === 422) setError("Use at least 8 characters.");
      else setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} aria-label="Change password">
      <div className="field">
        <label htmlFor="current-password">Current password</label>
        <input
          id="current-password"
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
          required
        />
      </div>
      <div className="field">
        <label htmlFor="changed-password">New password</label>
        <input
          id="changed-password"
          type="password"
          autoComplete="new-password"
          value={next}
          onChange={(event) => setNext(event.target.value)}
          required
        />
      </div>
      {error && <p role="alert">{error}</p>}
      {done && <p role="status">Password changed. Other signed-in browsers were signed out.</p>}
      <button type="submit" disabled={busy}>
        Change password
      </button>
    </form>
  );
}
