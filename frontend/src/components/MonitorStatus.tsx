import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { type MonitorStatus as Status, getMonitorStatus, messageOf } from "../api";

const POLL_MS = 10_000;

type Props = {
  /** Change it to fetch again at once, e.g. after the range is confirmed. */
  refresh?: number;
  /** Called with each status read, so the header can show what else it reports. */
  onStatus?: (status: Status) => void;
};

function plural(count: number, unit: string): string {
  return `${count} ${unit}${count === 1 ? "" : "s"}`;
}

export function ago(seconds: number): string {
  if (seconds < 60) return `${plural(seconds, "second")} ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${plural(minutes, "minute")} ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${plural(hours, "hour")} ago`;
  return `${plural(Math.floor(hours / 24), "day")} ago`;
}

function lastCheck(status: Status): string {
  return status.secondsSinceLastCheck === null
    ? "No check has finished yet."
    : `Last check ${ago(status.secondsSinceLastCheck)}.`;
}

/** The header's statement of whether the monitor is checking (R9). */
export function MonitorStatus({ refresh = 0, onStatus }: Props) {
  const [status, setStatus] = useState<Status | null>(null);
  const [error, setError] = useState<string | null>(null);
  const report = useRef(onStatus);
  report.current = onStatus;

  useEffect(() => {
    let live = true;
    const load = () =>
      getMonitorStatus()
        .then((next) => {
          if (!live) return;
          setStatus(next);
          setError(null);
          report.current?.(next);
        })
        .catch((cause: unknown) => {
          if (live) setError(messageOf(cause));
        });
    void load();
    const timer = setInterval(() => void load(), POLL_MS);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [refresh]);

  if (error && !status) {
    return (
      <span className="monitor" role="alert" title={error}>
        Monitor status is not available.
      </span>
    );
  }
  if (!status) {
    return <span className="monitor muted">Reading the monitor status…</span>;
  }
  if (status.status === "waiting_for_range") {
    return (
      <span className="monitor">
        <b className="mark warn" aria-hidden="true">
          ◆
        </b>{" "}
        <span>Waiting for the network range to be confirmed.</span> <Link to="/range">Confirm the range</Link>
      </span>
    );
  }
  if (status.status === "checking") {
    return (
      <span className="monitor">
        <b className="mark ok" aria-hidden="true">
          ●
        </b>{" "}
        <span>
          Checking every {plural(status.checkIntervalSeconds, "second")}. {lastCheck(status)}
        </span>
      </span>
    );
  }
  return (
    <span className="monitor">
      <b className="mark" aria-hidden="true">
        ○
      </b>{" "}
      <span>Not checking. {lastCheck(status)}</span>
    </span>
  );
}
