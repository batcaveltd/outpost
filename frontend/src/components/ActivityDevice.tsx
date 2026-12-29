import { Link } from "react-router-dom";
import type { ActivityEntry } from "../api";
import { deviceName } from "../format";

/** The device an Activity entry is about, linked to its page; "Monitor" for No data. */
export function ActivityDevice({ entry }: { entry: ActivityEntry }) {
  if (entry.deviceId !== null) {
    return (
      <Link to={`/devices/${entry.deviceId}`} className="device-link">
        {deviceName(entry.deviceName)}
      </Link>
    );
  }
  return <span className="muted">{entry.kind === "no_data" ? "Monitor" : entry.kind.startsWith("dns_") ? "DNS" : ""}</span>;
}
