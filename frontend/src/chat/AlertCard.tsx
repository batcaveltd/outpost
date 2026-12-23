import { useState } from "react";
import { Link } from "react-router-dom";
import { type ChatAlert, markFalseAlarm, messageOf, muteDevice } from "../api";

type Props = { text: string; alert: ChatAlert | null; onChanged: () => void };

const MARK: Record<string, string> = { new_device: " newd", rejoin: " newd", up: " okd" };

/** An alert in chat (R42), with a link to the device and, for Down, the three actions (R53).
 * A test alert (R55) has no actions: it is about no device and cannot be a false alarm. */
export function AlertCard({ text, alert, onChanged }: Props) {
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

  return (
    <div className={`bubble alert${MARK[alert?.kind ?? ""] ?? ""}`}>
      <b>{head}</b>
      {rest}
      {alert && alert.kind !== "test" && (
        <div className="actions">
          {alert.kind === "new_device" ? (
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
      {note && !falseAlarm && (
        <p className="small muted" role="status">
          {note}
        </p>
      )}
      {problem && <p role="alert">{problem}</p>}
    </div>
  );
}
