import { clock } from "../format";

export type Series = { name: string; colour: string; values: (number | null)[] };

const W = 600;
const H = 160;

type Props = {
  title: string;
  times: string[];
  series: Series[];
  /** How a value reads. Without it the values are counts, and the summary adds them up. */
  format?: (value: number) => string;
  /** The top of the chart, when it should not follow the largest value. */
  top?: number;
  timeLabel?: (iso: string) => string;
};

const latest = (values: (number | null)[], format: (value: number) => string) => {
  const last = values[values.length - 1];
  return last == null ? "none" : format(last);
};

/** The runs of values with nothing missing, so that a gap is drawn as one. */
function stretches(values: (number | null)[]): [number, number][][] {
  const runs: [number, number][][] = [];
  let run: [number, number][] = [];
  values.forEach((v, i) => {
    if (v === null) {
      if (run.length > 0) runs.push(run);
      run = [];
    } else run.push([i, v]);
  });
  if (run.length > 0) runs.push(run);
  // One value alone has no length; a short flat line shows it.
  return runs.map((r) => (r.length === 1 && r[0] ? [r[0], [r[0][0] + 0.3, r[0][1]]] : r));
}

/** A small line chart of values per time step (PRD-0005 R11, R12). Null leaves a gap. */
export function LineChart({ title, times, series, format, top, timeLabel = clock }: Props) {
  const max = top ?? Math.max(1, ...series.flatMap((s) => s.values.map((v) => v ?? 0)));
  const x = (i: number) => (times.length < 2 ? W / 2 : (i / (times.length - 1)) * W);
  const y = (value: number) => H - (value / max) * (H - 4);
  const first = times[0];
  const last = times[times.length - 1];
  const summary = series
    .map((s) =>
      format
        ? `${s.name}: latest ${latest(s.values, format)}`
        : `${s.name}: ${s.values.reduce<number>((sum, v) => sum + (v ?? 0), 0).toLocaleString()}`,
    )
    .join(", ");
  return (
    <figure className="card chart">
      <figcaption className="title-row">
        <h3>{title}</h3>
        <span className="legend small muted push">
          {series.map((s) => (
            <span key={s.name}>
              <span className="swatch" style={{ background: s.colour }} /> {s.name}
            </span>
          ))}
        </span>
      </figcaption>
      {first === undefined || last === undefined ? (
        <p className="muted small">No history yet.</p>
      ) : (
        <>
          <span className="small muted">{format ? format(max) : max.toLocaleString()}</span>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={`${title}. ${summary}.`}>
            <line x1="0" x2={W} y1={H} y2={H} className="axis" />
            {series.flatMap((s) =>
              stretches(s.values).map((points) => (
                <polyline
                  key={`${s.name} ${points[0]?.[0]}`}
                  points={points.map(([i, v]) => `${x(i)},${y(v)}`).join(" ")}
                  fill="none"
                  stroke={s.colour}
                />
              )),
            )}
          </svg>
          <div className="times small muted">
            <span>{timeLabel(first)}</span>
            <span>{timeLabel(times[Math.floor(times.length / 2)] ?? first)}</span>
            <span>{timeLabel(last)}</span>
          </div>
        </>
      )}
    </figure>
  );
}
