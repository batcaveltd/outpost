import { request } from "./client";
import type { HealthSpan } from "./health";
import { bool, list, num, numOrNull, numsOrNull, oneOf, rec, str, strings, strOrNull } from "./parse";

/** The WAN module's page (PRD-0007). */

export const WAN_STATES = [
  "waiting",
  "working",
  "silent",
  "poor",
  "internet_down",
  "router_unreachable",
  "no_data",
] as const;
export type WanState = (typeof WAN_STATES)[number];

export type WanRouter = {
  port: string;
  readAt: string | null;
  uptime: number | null;
  errors: number | null;
  traffic: { at: string; received: number; sent: number }[];
  failingSince: string | null;
  note: string | null;
};

export type Wan = {
  enabled: boolean;
  state: WanState;
  since: string | null;
  checkedAt: string | null;
  note: string | null;
  targets: { address: string; isRouter: boolean; ms: number | null; loss: number }[];
  times: string[];
  pings: { address: string; isRouter: boolean; ms: (number | null)[]; loss: (number | null)[] }[];
  speedHours: number | null;
  speedRunning: boolean;
  speedNote: string | null;
  speeds: { at: string; down: number; up: number }[];
  /** Null while the router's figures are not set up. */
  router: WanRouter | null;
  events: { kind: WanState; startedAt: string; endedAt: string | null }[];
};

function router(value: unknown): WanRouter | null {
  if (value === null) return null;
  const o = rec(value, "router");
  return {
    port: str(o, "port"),
    readAt: strOrNull(o, "read_at"),
    uptime: numOrNull(o, "uptime"),
    errors: numOrNull(o, "errors"),
    traffic: list(o, "traffic", (t) => ({ at: str(t, "at"), received: num(t, "received"), sent: num(t, "sent") })),
    failingSince: strOrNull(o, "failing_since"),
    note: strOrNull(o, "note"),
  };
}

export function parseWan(body: unknown): Wan {
  const o = rec(body, "WAN");
  return {
    enabled: bool(o, "enabled"),
    state: oneOf(o, "state", WAN_STATES),
    since: strOrNull(o, "since"),
    checkedAt: strOrNull(o, "checked_at"),
    note: strOrNull(o, "note"),
    targets: list(o, "targets", (t) => ({
      address: str(t, "address"),
      isRouter: bool(t, "is_router"),
      ms: numOrNull(t, "ms"),
      loss: num(t, "loss"),
    })),
    times: strings(o, "times"),
    pings: list(o, "pings", (p) => ({
      address: str(p, "address"),
      isRouter: bool(p, "is_router"),
      ms: numsOrNull(p, "ms"),
      loss: numsOrNull(p, "loss"),
    })),
    speedHours: numOrNull(o, "speed_hours"),
    speedRunning: bool(o, "speed_running"),
    speedNote: strOrNull(o, "speed_note"),
    speeds: list(o, "speeds", (s) => ({ at: str(s, "at"), down: num(s, "down_mbps"), up: num(s, "up_mbps") })),
    router: router(o.router),
    events: list(o, "events", (e) => ({
      kind: oneOf(e, "kind", WAN_STATES),
      startedAt: str(e, "started_at"),
      endedAt: strOrNull(e, "ended_at"),
    })),
  };
}

export async function getWan(span: HealthSpan): Promise<Wan> {
  return parseWan(await request("GET", `/api/v1/network/wan?span=${span}`));
}

/** Ask for a speed test now (R5). The monitor runs it. */
export async function startSpeedTest(): Promise<void> {
  await request("POST", "/api/v1/network/wan/speed-test");
}
