import { request } from "./client";
import { type Json, num, numOrNull, rec, str, strOrNull } from "./parse";

export type AlertTiming = { medianSeconds: number | null; alerts: number };

/** The five figures on Settings for the last 30 days (R60). */
export type Measures = {
  windowDays: number;
  downAlert: AlertTiming;
  newDeviceAlert: AlertTiming;
  falseAlarms: number;
  alertsSent: number;
  noDataMinutes: number;
  noDataPeriods: number;
  /** New devices only: Not recognized devices have been reviewed. */
  waitingForReview: number;
  oldestWaitingSince: string | null;
  /** The four Discord figures (PRD-0002 R56); null while Discord is not connected. */
  discord: DiscordFigures | null;
};

export type DiscordFigures = {
  /** The start of the window: 30 days ago, or when Discord was connected if later. */
  since: string;
  alertsPosted: AlertTiming;
  alertsHeld: number;
  catchUps: number;
  longestUnreachable: { seconds: number; startedAt: string; endedAt: string | null } | null;
  alertsHandled: number;
};

function timing(o: Json): AlertTiming {
  return { medianSeconds: numOrNull(o, "median_seconds"), alerts: num(o, "alerts") };
}

function discordFigures(value: unknown): DiscordFigures | null {
  if (value === null || value === undefined) return null;
  const o = rec(value, "discord");
  const longest = o.longest_unreachable;
  let longestUnreachable: DiscordFigures["longestUnreachable"] = null;
  if (longest !== null && longest !== undefined) {
    const l = rec(longest, "longest_unreachable");
    longestUnreachable = { seconds: num(l, "seconds"), startedAt: str(l, "started_at"), endedAt: strOrNull(l, "ended_at") };
  }
  return {
    since: str(o, "since"),
    alertsPosted: timing(rec(o.alerts_posted, "alerts_posted")),
    alertsHeld: num(o, "alerts_held"),
    catchUps: num(o, "catch_ups"),
    longestUnreachable,
    alertsHandled: num(o, "alerts_handled"),
  };
}

export function parseMeasures(body: unknown): Measures {
  const o = rec(body, "measures");
  const noData = rec(o.no_data, "no_data");
  const review = rec(o.review, "review");
  return {
    windowDays: num(o, "window_days"),
    downAlert: timing(rec(o.down_alert, "down_alert")),
    newDeviceAlert: timing(rec(o.new_device_alert, "new_device_alert")),
    falseAlarms: num(o, "false_alarms"),
    alertsSent: num(o, "alerts_sent"),
    noDataMinutes: num(noData, "minutes"),
    noDataPeriods: num(noData, "periods"),
    waitingForReview: num(review, "waiting"),
    oldestWaitingSince: strOrNull(review, "oldest_since"),
    discord: discordFigures(o.discord),
  };
}

export async function getMeasures(): Promise<Measures> {
  return parseMeasures(await request("GET", "/api/v1/network/measures"));
}
