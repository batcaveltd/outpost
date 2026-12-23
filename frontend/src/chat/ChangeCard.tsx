import { useState } from "react";
import { Link } from "react-router-dom";
import type { ChatChange } from "../api";
import { deviceName } from "../format";
import { fieldLabel, fieldValue } from "./values";

type Props = { change: ChatChange; onUndo: (activityId: string) => Promise<void> };

/** A change made from chat: each value before and after, Undo, and the device (R47, R65). */
export function ChangeCard({ change, onUndo }: Props) {
  const [busy, setBusy] = useState(false);

  async function undo() {
    setBusy(true);
    try {
      await onUndo(change.activityId);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="change">
      <ul className="diff" aria-label={`Changes to ${deviceName(change.deviceName)}`}>
        {change.values.map((value) => (
          <li key={value.field}>
            <span className="muted">{fieldLabel(value.field)}</span>
            <span>
              <s>{fieldValue(value.field, value.before)}</s> to <b>{fieldValue(value.field, value.after)}</b>
            </span>
          </li>
        ))}
      </ul>
      <div className="actions">
        {change.undo.available ? (
          <button type="button" disabled={busy} onClick={undo}>
            Undo
          </button>
        ) : (
          change.undo.reason && <span className="muted small">{change.undo.reason}</span>
        )}
        <Link to={`/devices/${change.deviceId}`}>Open {deviceName(change.deviceName)}</Link>
      </div>
    </div>
  );
}
