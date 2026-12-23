import { useState } from "react";
import { messageOf, removeDevice } from "../api";

type Props = { id: string; name: string; onRemoved: () => void };

/** Remove a device after Chris confirms (R40). */
export function RemoveDevice({ id, name, onRemoved }: Props) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await removeDevice(id);
      onRemoved();
    } catch (cause: unknown) {
      setError(messageOf(cause));
      setBusy(false);
    }
  }

  if (!asking) {
    return (
      <button type="button" onClick={() => setAsking(true)}>
        Remove device
      </button>
    );
  }
  return (
    <div className="confirm" role="group" aria-label="Confirm removal">
      <p>
        Remove {name}? Its history is deleted and cannot be brought back. If its hardware address appears again, it
        is treated as New.
      </p>
      <div className="actions">
        <button type="button" className="danger" onClick={() => void remove()} disabled={busy}>
          Remove {name}
        </button>
        <button type="button" onClick={() => setAsking(false)} disabled={busy}>
          Cancel
        </button>
      </div>
      {error && <p role="alert">The device was not removed: {error}</p>}
    </div>
  );
}
