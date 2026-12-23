import { useEffect, useState } from "react";
import { type AlertTiming, getMeasures, type Measures as Figures, messageOf } from "../api";
import { MeasureTile } from "../components/MeasureTile";
import { duration, minutesSince, plural, seconds } from "../format";

function timingValue(timing: AlertTiming): string {
  return timing.medianSeconds === null ? "None" : seconds(timing.medianSeconds);
}

function timingReason(timing: AlertTiming, what: string, from: string): string {
  if (timing.medianSeconds === null) return `No ${what} alerts were sent.`;
  return `Middle value across ${plural(timing.alerts, `${what} alert`)}, counted from ${from}.`;
}

function noDataReason(periods: number): string {
  if (periods === 0) return "The monitor was never off or cut off from the router.";
  return `Across ${plural(periods, "period")} off or cut off from the router.`;
}

function waitingReason(oldest: string | null): string {
  if (oldest === null) return "No new devices are waiting.";
  return `Oldest has waited ${duration(minutesSince(oldest))}. Not recognized devices are not counted.`;
}

type View = { kind: "loading" } | { kind: "failed"; message: string } | { kind: "ready"; figures: Figures };

/** "How it is doing, last 30 days": the five figures on Settings (R60). */
export function Measures() {
  const [view, setView] = useState<View>({ kind: "loading" });

  useEffect(() => {
    let live = true;
    getMeasures()
      .then((figures) => live && setView({ kind: "ready", figures }))
      .catch((cause: unknown) => live && setView({ kind: "failed", message: messageOf(cause) }));
    return () => {
      live = false;
    };
  }, []);

  return (
    <section className="card" aria-labelledby="s-measures" aria-busy={view.kind === "loading"}>
      <h2 id="s-measures">How it is doing, last 30 days</h2>
      {view.kind === "loading" && <p className="muted">Loading the figures…</p>}
      {view.kind === "failed" && <p role="alert">The figures could not be loaded: {view.message}</p>}
      {view.kind === "ready" && (
        <>
          <div className="tiles five">
            <MeasureTile
              title="Time to a Down alert"
              value={timingValue(view.figures.downAlert)}
              reason={timingReason(view.figures.downAlert, "Down", "when the outage started")}
            />
            <MeasureTile
              title="Time to a new-device alert"
              value={timingValue(view.figures.newDeviceAlert)}
              reason={timingReason(view.figures.newDeviceAlert, "new-device", "when the device was first seen")}
            />
            <MeasureTile
              title="False alarms"
              value={`${view.figures.falseAlarms} of ${view.figures.alertsSent}`}
              reason="Alerts you marked as false alarms, out of alerts sent."
            />
            <MeasureTile
              title="Monitor had no data"
              value={`${view.figures.noDataMinutes} min`}
              reason={noDataReason(view.figures.noDataPeriods)}
            />
            <MeasureTile
              title="Waiting for review"
              value={String(view.figures.waitingForReview)}
              reason={waitingReason(view.figures.oldestWaitingSince)}
            />
          </div>
          <p className="small muted" style={{ marginTop: 10 }}>
            No targets are set yet. They are set after 30 days of real use.
          </p>
        </>
      )}
    </section>
  );
}
