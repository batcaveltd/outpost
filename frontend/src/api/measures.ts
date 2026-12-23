import { request } from "./client";
import { type Json, num, numOrNull, rec, strOrNull } from "./parse";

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
};

function timing(o: Json): AlertTiming {
  return { medianSeconds: numOrNull(o, "median_seconds"), alerts: num(o, "alerts") };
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
  };
}

export async function getMeasures(): Promise<Measures> {
  return parseMeasures(await request("GET", "/api/v1/network/measures"));
}
