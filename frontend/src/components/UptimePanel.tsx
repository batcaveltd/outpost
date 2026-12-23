import type { UptimeWindow } from "../api";
import { percent, plural } from "../format";

const TITLES: Record<UptimeWindow["window"], string> = {
  "24h": "Last 24 hours",
  "7d": "Last 7 days",
  "30d": "Last 30 days",
};

function reasons(window: UptimeWindow, stillDown: boolean): string {
  const down =
    window.outages === 0
      ? "No outages."
      : `Down ${plural(window.minutesDown, "minute")} in ${plural(window.outages, "outage")}${stillDown ? ", still going" : ""}.`;
  const noData =
    window.minutesNoData > 0 ? ` ${plural(window.minutesNoData, "minute")} left out as No data.` : "";
  return down + noData;
}

type Props = { uptime: UptimeWindow[]; stillDown: boolean };

/** Uptime for 24 hours, 7 days and 30 days, each with its reasons (R16). */
export function UptimePanel({ uptime, stillDown }: Props) {
  return (
    <div className="uptime">
      {uptime.map((window) => (
        <div key={window.window}>
          <div className="eyebrow">{TITLES[window.window]}</div>
          <div className="figure">{percent(window.percent)}</div>
          <p className="muted small">{reasons(window, stillDown)}</p>
        </div>
      ))}
    </div>
  );
}
