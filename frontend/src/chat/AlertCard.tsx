import { useState } from "react";
import { Link } from "react-router-dom";
import { type ChatAlert, markFalseAlarm, messageOf, muteDevice, muteDns } from "../api";
import { clock } from "../format";

type Props = {
  text: string;
  alert: ChatAlert | null;
  onChanged: () => void;
  /** Undo a change made from the alert's Discord buttons (PRD-0002 R52). */
  onUndo?: (activityId: string) => Promise<void>;
};

const MARK: Record<string, string> = { new_device: " newd", rejoin: " newd", up: " okd", dns_working: " okd" };

/** An alert in chat (R42), with a link to the device and, for Down, the three actions (R53).
 * An alert handled from Discord says what changed and when, with Undo (PRD-0002 R52).
 * A test alert (R55) has no actions: it is about no device and cannot be a false alarm. */
export function AlertCard({ text, alert, onChanged, onUndo }: Props) {
  const [note, setNote] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const split = text.indexOf(". ");
  const head = split === -1 ? text : text.slice(0, split + 1);
  const rest = split === -1 ? "" : text.slice(split + 1);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setProblem(null);
    try {
      await action();
      setNote(done);
      onChanged();
    } catch (cause: unknown) {
      setProblem(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  const deviceId = alert?.deviceId ?? null;
  const falseAlarm = alert?.falseAlarmAt !== null && alert?.falseAlarmAt !== undefined;
  const handled = alert?.handled ?? null;
  // A combined alert about no device is about DNS too (PRD-0003 R25).
  const aboutDns = alert !== null && (alert.kind.startsWith("dns_") || (alert.kind === "repeated" && deviceId === null));

  return (
    <div className={`bubble alert${MARK[alert?.kind ?? ""] ?? ""}`}>
      <b>{head}</b>
      {rest}
      {alert && alert.kind !== "test" && (
        <div className="actions">
          {aboutDns ? (
            <>
              <Link className="button" to="/">
                Open Overview
              </Link>
              {alert.kind !== "dns_working" && (
                <button type="button" disabled={busy} onClick={() => run(() => muteDns(60), "Muted for 1 hour.")}>
                  Mute 1 hour
                </button>
              )}
            </>
          ) : alert.kind === "new_device" ? (
            <Link className="button" to="/review">
              Review it
            </Link>
          ) : (
            deviceId && (
              <Link className="button" to={`/devices/${deviceId}`}>
                Open device
              </Link>
            )
          )}
          {alert.kind === "down" && deviceId && (
            <button type="button" disabled={busy} onClick={() => run(() => muteDevice(deviceId, 60), "Muted for 1 hour.")}>
              Mute 1 hour
            </button>
          )}
          {falseAlarm ? (
            <span className="muted small">Marked a false alarm.</span>
          ) : (
            <button
              type="button"
              className="link"
              disabled={busy}
              onClick={() => run(() => markFalseAlarm(alert.id), "Marked a false alarm.")}
            >
              False alarm
            </button>
          )}
        </div>
      )}
      {handled && (
        <p className="small muted handled">
          {handled.text} Changed from Discord at {clock(handled.at)}.{" "}
          {handled.undo.available && onUndo ? (
            <button
              type="button"
              className="link"
              disabled={busy}
              onClick={() => run(() => onUndo(handled.activityId), "Undone.")}
            >
              Undo
            </button>
          ) : (
            handled.undo.reason && handled.undo.reason !== "Undone." && <span>{handled.undo.reason}</span>
          )}
        </p>
      )}
      {note && !falseAlarm && (
        <p className="small muted" role="status">
          {note}
        </p>
      )}
      {problem && <p role="alert">{problem}</p>}
    </div>
  );
}
