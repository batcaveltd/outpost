import { useState } from "react";
import { type ActivityEntry, type AlertInfo, markFalseAlarm, messageOf } from "../api";
import { clock, duration, plural } from "../format";

const AFTER: Record<string, string> = {
  down: "it counted as down",
  repeated: "it counted as down",
  up: "it came back",
  new_device: "it joined",
  rejoin: "it rejoined",
};

function delay(seconds: number): string {
  return seconds < 60 ? plural(seconds, "second") : duration(seconds / 60);
}

function sentLine(alert: AlertInfo, sentAt: string): string {
  const after = AFTER[alert.kind] ?? "the change";
  const lag = alert.delaySeconds === null ? "" : `, ${delay(alert.delaySeconds)} after ${after}`;
  return `Sent ${clock(sentAt)}${lag}.`;
}

type Props = { entry: ActivityEntry; onMarked: (alert: AlertInfo) => void };

/** What happened to an entry's alert: when it was sent and how long after the change, or why
 * none was sent (R58), with the False alarm action (R59). */
export function AlertCell({ entry, onMarked }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const alert = entry.alert;

  if (alert === null) {
    if (entry.summaryAt !== null) return <>One summary in chat at {clock(entry.summaryAt)}.</>;
    return <span className="muted">{entry.noAlert ?? "No alert"}</span>;
  }
  if (alert.sentAt === null) return <span className="muted">{alert.reasonNotSent}</span>;

  async function mark() {
    if (alert === null) return;
    setBusy(true);
    setError(null);
    try {
      onMarked(await markFalseAlarm(alert.id));
    } catch (cause: unknown) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {sentLine(alert, alert.sentAt)}{" "}
      {alert.falseAlarmAt !== null ? (
        <b>Marked a false alarm.</b>
      ) : (
        <button type="button" className="link" disabled={busy} onClick={mark}>
          False alarm
        </button>
      )}
      {alert.channelNote !== null && <div className="muted small">{alert.channelNote}</div>}
      {error !== null && <p role="alert">Not marked: {error}</p>}
    </>
  );
}
