import type { AddressDetail } from "../api";
import { shortDate, unknown, when } from "../format";
import { PrivateAddressNote } from "./PrivateAddressNote";

function ipHistory(address: AddressDetail): string {
  const [current, ...earlier] = address.ipHistory;
  if (current === undefined) return address.ipAddress;
  const since = `${current.ipAddress} since ${shortDate(current.firstSeenAt)}.`;
  if (earlier.length === 0) return `${since} No changes.`;
  return `${since} Before: ${earlier.map((h) => `${h.ipAddress} (${shortDate(h.firstSeenAt)})`).join(", ")}.`;
}

/** What the monitor records for each hardware address; Chris's name is never among it (R5, R37). */
export function MonitorSees({ addresses }: { addresses: AddressDetail[] }) {
  return (
    <section className="card" aria-label="What the monitor sees">
      <h2>What the monitor sees</h2>
      {addresses.map((address) => (
        <div key={address.hardwareAddress} className="address">
          {address.isPrivate && (
            <>
              <span className="tag">Private address</span>
              <PrivateAddressNote />
            </>
          )}
          <dl className="facts">
            <dt>IP address</dt>
            <dd className="mono">{address.ipAddress}</dd>
            {address.ssid !== null && (
              <>
                <dt>WiFi network</dt>
                <dd>{address.ssid}</dd>
              </>
            )}
            <dt>Hardware address</dt>
            <dd className="mono">{address.hardwareAddress}</dd>
            <dt>Maker</dt>
            <dd>
              {unknown(address.maker)} <span className="muted small">(from the hardware address)</span>
            </dd>
            <dt>Reports itself as</dt>
            <dd className={address.reportedName ? "mono" : undefined}>{unknown(address.reportedName)}</dd>
            <dt>First seen</dt>
            <dd>{when(address.firstSeenAt)}</dd>
            <dt>Last seen</dt>
            <dd>{when(address.lastSeenAt)}</dd>
            <dt>IP history</dt>
            <dd>{ipHistory(address)}</dd>
          </dl>
        </div>
      ))}
    </section>
  );
}
