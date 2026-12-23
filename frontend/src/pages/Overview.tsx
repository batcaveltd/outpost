import { Link } from "react-router-dom";

/** Placeholder until devices are recorded (work orders B and C). */
export function Overview() {
  return (
    <main className="narrow">
      <h1>Overview</h1>
      <div className="card">
        <p>No devices yet.</p>
        <p className="muted small">
          Check the values in <Link to="/settings">Settings</Link>.
        </p>
      </div>
    </main>
  );
}
