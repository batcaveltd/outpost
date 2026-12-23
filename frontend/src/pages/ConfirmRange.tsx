import { type FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, type MonitorStatus, confirmRange, getMonitorStatus, messageOf } from "../api";

type Props = { onConfirmed: () => void };

/** First run: show the range the monitor found and scan nothing until Chris confirms it (R1). */
export function ConfirmRange({ onConfirmed }: Props) {
  const navigate = useNavigate();
  const [status, setStatus] = useState<MonitorStatus | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [range, setRange] = useState("");
  const [saving, setSaving] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);

  useEffect(() => {
    getMonitorStatus()
      .then((next) => {
        setStatus(next);
        setRange(next.rangeFound ?? "");
      })
      .catch((cause: unknown) => setLoadError(messageOf(cause)));
  }, []);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setProblems([]);
    try {
      await confirmRange(range.trim());
      onConfirmed();
      navigate("/");
    } catch (cause: unknown) {
      setProblems(cause instanceof ApiError && cause.messages.length > 0 ? cause.messages : [messageOf(cause)]);
    } finally {
      setSaving(false);
    }
  }

  if (loadError) {
    return (
      <main className="narrow">
        <h1>Network range</h1>
        <p role="alert">The monitor status could not be loaded: {loadError}</p>
      </main>
    );
  }
  if (!status) {
    return (
      <main className="narrow">
        <h1>Network range</h1>
        <p className="muted" role="status">
          Loading…
        </p>
      </main>
    );
  }
  if (status.status !== "waiting_for_range") {
    return (
      <main className="narrow">
        <h1>Network range</h1>
        <div className="card">
          <p>
            The monitor checks <span className="mono">{status.networkRange}</span>. To change it, use{" "}
            <Link to="/settings">Settings</Link>.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="narrow">
      <h1>Confirm your network range</h1>
      <form className="card" aria-label="Confirm the network range" onSubmit={handleSubmit}>
        <p>
          {status.rangeFound ? (
            <>
              The monitor found <span className="mono">{status.rangeFound}</span> from its own address.
            </>
          ) : (
            <>The monitor has not reported its address yet. Type the range your devices are on.</>
          )}{" "}
          Nothing is scanned until you confirm it. The first scan records every device it finds and sends no
          alerts.
        </p>
        <div className="field" style={{ marginTop: 12 }}>
          <label htmlFor="network-range">Network range</label>
          <input
            id="network-range"
            type="text"
            value={range}
            placeholder="192.168.1.0/24"
            onChange={(event) => setRange(event.target.value)}
          />
        </div>
        {problems.length > 0 && (
          <div role="alert">
            The range was not confirmed:
            <ul>
              {problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ul>
          </div>
        )}
        <button type="submit" className="primary" disabled={saving}>
          Confirm and start checking
        </button>
      </form>
    </main>
  );
}
