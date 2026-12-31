import { clock } from "../format";

export type Series = { name: string; colour: string; values: number[] };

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

/** A small line chart of values per time step (PRD-0005 R11, R12). */
export function LineChart({ title, times, series, format, top, timeLabel = clock }: Props) {
  const max = top ?? Math.max(1, ...series.flatMap((s) => s.values));
  const x = (i: number) => (times.length < 2 ? W / 2 : (i / (times.length - 1)) * W);
  const y = (value: number) => H - (value / max) * (H - 4);
  const first = times[0];
  const last = times[times.length - 1];
  const summary = series
    .map((s) =>
      format
        ? `${s.name}: latest ${format(s.values[s.values.length - 1] ?? 0)}`
        : `${s.name}: ${s.values.reduce((sum, v) => sum + v, 0).toLocaleString()}`,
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
            {series.map((s) => (
              <polyline
                key={s.name}
                points={s.values.map((v, i) => `${x(i)},${y(v)}`).join(" ")}
                fill="none"
                stroke={s.colour}
              />
            ))}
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
