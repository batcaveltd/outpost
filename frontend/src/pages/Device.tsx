import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { type DeviceDetail, getDevice, messageOf, muteDevice } from "../api";
import { DeviceSettingsForm } from "../components/DeviceSettingsForm";
import { MonitorSees } from "../components/MonitorSees";
import { OutageTable } from "../components/OutageTable";
import { RemoveDevice } from "../components/RemoveDevice";
import { StateBadge } from "../components/StateBadge";
import { Timeline } from "../components/Timeline";
import { UptimePanel } from "../components/UptimePanel";
import { clock, deviceName, duration, minutesSince } from "../format";

/** One device: uptime, timeline, outages, what the monitor sees, and Chris's settings (mock 02). */
export function Device() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const [device, setDevice] = useState<DeviceDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    getDevice(id)
      .then(setDevice)
      .catch((cause: unknown) => setError(messageOf(cause)));
  }, [id]);

  useEffect(load, [load]);

  async function mute(minutes: number) {
    setActionError(null);
    try {
      setDevice(await muteDevice(id, minutes));
    } catch (cause: unknown) {
      setActionError(messageOf(cause));
    }
  }

  const crumbs = (
    <nav className="small" aria-label="Breadcrumb">
      <Link to="/devices">Devices</Link>
      {device && <> / {deviceName(device.name)}</>}
    </nav>
  );

  if (error) {
    return (
      <main className="narrow">
        {crumbs}
        <p role="alert">The device could not be loaded: {error}</p>
      </main>
    );
  }
  if (!device) {
    return (
      <main className="narrow">
        {crumbs}
        <p className="muted" role="status">
          Loading…
        </p>
      </main>
    );
  }

  const name = deviceName(device.name);
  const down = device.state === "down";
  return (
    <main className="narrow">
      {crumbs}
      <div className="title-row">
        <h1>{name}</h1>
        <StateBadge state={down || device.reviewState === "kept" ? device.state : device.reviewState} />
        {down && device.stateSince && (
          <span className="muted">
            Down for {duration(minutesSince(device.stateSince))}, since {clock(device.stateSince)}.
          </span>
        )}
        <span className="actions push">
          {!device.mutedUntil && (
            <button type="button" onClick={() => void mute(60)}>
              Mute alerts for 1 hour
            </button>
          )}
          <RemoveDevice id={device.id} name={name} onRemoved={() => navigate("/devices")} />
        </span>
      </div>
      {actionError && <p role="alert">The change was not saved: {actionError}</p>}
      <section className="card" aria-label="Uptime">
        <h2>Uptime</h2>
        {device.uptime ? (
          <UptimePanel uptime={device.uptime} stillDown={down} />
        ) : (
          <p className="muted">Uptime is shown for watched devices only. Watch this device to see it.</p>
        )}
        <Timeline segments={device.timeline} start={device.timelineStart} end={device.timelineEnd} />
      </section>
      <div className="row">
        <OutageTable outages={device.outages} />
        <MonitorSees addresses={device.addresses} />
      </div>
      <DeviceSettingsForm key={device.id} device={device} onSaved={setDevice} onUnmute={() => void mute(0)} />
    </main>
  );
}
