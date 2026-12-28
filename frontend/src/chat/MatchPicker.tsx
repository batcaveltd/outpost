import { useState } from "react";
import type { ChatMatches } from "../api";
import { deviceName } from "../format";

type Props = { matches: ChatMatches; onPick: (deviceId: string) => Promise<void> };

/** The devices a request matched; nothing changes until Chris picks one (R48). */
export function MatchPicker({ matches, onPick }: Props) {
  const [busy, setBusy] = useState(false);

  async function pick(deviceId: string) {
    setBusy(true);
    try {
      await onPick(deviceId);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="actions" role="group" aria-label={`Devices matching ${matches.query}`}>
      {matches.devices.map((device) => {
        const label = [deviceName(device.name), device.ipAddress].filter(Boolean).join(", ");
        return (
          <button
            key={device.id}
            type="button"
            disabled={busy || matches.picked !== null || matches.declined}
            aria-pressed={matches.picked === device.id}
            onClick={() => pick(device.id)}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}
