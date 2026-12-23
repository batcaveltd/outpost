import { useState } from "react";
import { Link } from "react-router-dom";
import { type DownDevice, messageOf, muteDevice } from "../api";
import { clock, deviceName, duration, minutesSince, percent, plural } from "../format";
import { StateBadge } from "./StateBadge";

type Props = { device: DownDevice; onMuted: () => void };

/** One watched device that is Down now, with how long it has been down (R14). */
export function DownNowItem({ device, onMuted }: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function mute() {
    setBusy(true);
    setError(null);
    try {
      await muteDevice(device.id, 60);
      onMuted();
    } catch (cause: unknown) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="down-item">
      <p>
        <Link to={`/devices/${device.id}`} className="device-link">
          {deviceName(device.name)}
        </Link>{" "}
        <StateBadge state="down" />
      </p>
      {device.downSince && (
        <p>
          Down for {duration(minutesSince(device.downSince))}, since {clock(device.downSince)}.
        </p>
      )}
      <p className="muted small">
        It has been down {plural(device.outages7d, "time")} in the last 7 days. 7-day uptime is{" "}
        {percent(device.uptime7d)}.
      </p>
      <div className="actions">
        <Link to={`/devices/${device.id}`} className="button">
          Open device
        </Link>
        <button type="button" onClick={() => void mute()} disabled={busy}>
          Mute alerts for 1 hour
        </button>
      </div>
      {error && <p role="alert">The device was not muted: {error}</p>}
    </li>
  );
}
