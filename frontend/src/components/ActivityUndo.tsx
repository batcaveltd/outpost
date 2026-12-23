import { useState } from "react";
import { type ActivityEntry, messageOf, undoChange } from "../api";

type Props = { entry: ActivityEntry; onUndone: () => void };

/** Undo on a change's Activity entry, or why it is no longer offered (R47, R65). */
export function ActivityUndo({ entry, onUndone }: Props) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  if (entry.undo === null) return null;
  if (!entry.undo.available) {
    return entry.undo.reason ? <div className="muted small">{entry.undo.reason}</div> : null;
  }

  async function undo() {
    setBusy(true);
    setProblem(null);
    try {
      await undoChange(entry.id, "web");
      onUndone();
    } catch (cause: unknown) {
      setProblem(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <button type="button" className="link" disabled={busy} onClick={undo}>
        Undo
      </button>
      {problem && <p role="alert">{problem}</p>}
    </div>
  );
}
