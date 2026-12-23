import type { Outage } from "../api";
import { duration, when } from "../format";
import { StateBadge } from "./StateBadge";

/** Each outage in the last 30 days with start, end and length (R17). */
export function OutageTable({ outages }: { outages: Outage[] }) {
  return (
    <section className="card" aria-label="Outages">
      <h2>Outages</h2>
      {outages.length === 0 ? (
        <p className="muted">No outages in the last 30 days.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Went down</th>
              <th>Came back</th>
              <th className="num">Length</th>
            </tr>
          </thead>
          <tbody>
            {outages.map((outage) => (
              <tr key={outage.startedAt}>
                <td>{when(outage.startedAt)}</td>
                <td>{outage.endedAt ? when(outage.endedAt) : <StateBadge state="still_down" />}</td>
                <td className="num">
                  {duration(outage.minutes)}
                  {outage.endedAt ? "" : " so far"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="muted small">An outage starts at the first missed check.</p>
    </section>
  );
}
