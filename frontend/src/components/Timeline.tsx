import type { Segment, TimelineState } from "../api";
import { when } from "../format";

const WORDS: Record<TimelineState, string> = {
  up: "Up",
  down: "Down",
  online: "Online",
  away: "Away",
  no_data: "No data",
};

type Props = { segments: Segment[]; start: string; end: string };

/** The last 7 days as Up, Down and No data stretches (R17). Each stretch is named, not only coloured. */
export function Timeline({ segments, start, end }: Props) {
  const from = Date.parse(start);
  const span = Math.max(1, Date.parse(end) - from);
  const shown = [...new Set(segments.map((s) => s.state))];
  return (
    <div className="timeline">
      <div className="eyebrow">Last 7 days</div>
      <ol className="bar" aria-label="7-day timeline">
        {segments.map((segment) => {
          const left = ((Date.parse(segment.start) - from) / span) * 100;
          const width = ((Date.parse(segment.end) - Date.parse(segment.start)) / span) * 100;
          const label = `${WORDS[segment.state]} from ${when(segment.start)} to ${when(segment.end)}`;
          return (
            <li
              key={segment.start}
              className={`seg ${segment.state}`}
              style={{ left: `${left}%`, width: `${width}%` }}
              title={label}
              aria-label={label}
            />
          );
        })}
      </ol>
      <div className="legend small muted">
        {shown.length === 0 ? (
          <span>Nothing recorded in the last 7 days.</span>
        ) : (
          shown.map((state) => (
            <span key={state}>
              <span className={`swatch ${state}`} aria-hidden="true" /> {WORDS[state]}
            </span>
          ))
        )}
      </div>
    </div>
  );
}
