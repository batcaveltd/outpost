import { type UndoState, parseUndo } from "./chat";
import { request } from "./client";
import { type Json, bool, list, num, numOrNull, oneOf, rec, str, strOrNull } from "./parse";

export const ACTIVITY_FILTERS = ["all", "state", "new", "changes", "monitor", "discord", "dns"] as const;
export type ActivityFilter = (typeof ACTIVITY_FILTERS)[number];

export type AlertInfo = {
  id: string;
  kind: string;
  text: string;
  changedAt: string;
  sentAt: string | null;
  delaySeconds: number | null;
  reasonNotSent: string | null;
  channelPostedAt: string | null;
  channelNote: string | null;
  combinedCount: number | null;
  falseAlarmAt: string | null;
  /** What happened to it in Discord (PRD-0002 R53); null when nothing was queued for it. */
  discord: DiscordOutcome | null;
};

export const DISCORD_STATUSES = ["pending", "posted", "held", "caught_up", "not_posted"] as const;

export type DiscordOutcome = {
  status: (typeof DISCORD_STATUSES)[number];
  /** When it was posted; when caught up, when the catch-up that listed it was posted. */
  postedAt: string | null;
  silent: boolean;
  mentioned: boolean;
  /** Posted as a reply to the outage's Down message. */
  reply: boolean;
  /** When the Down message was edited because the device came back. */
  editedAt: string | null;
  note: string | null;
};

function parseDiscordOutcome(value: unknown): DiscordOutcome | null {
  if (value === null || value === undefined) return null;
  const o = rec(value, "discord");
  return {
    status: oneOf(o, "status", DISCORD_STATUSES),
    postedAt: strOrNull(o, "posted_at"),
    silent: bool(o, "silent"),
    mentioned: bool(o, "mentioned"),
    reply: bool(o, "reply"),
    editedAt: strOrNull(o, "edited_at"),
    note: strOrNull(o, "note"),
  };
}

export type ActivityEntry = {
  id: string;
  at: string;
  kind: string;
  deviceId: string | null;
  deviceName: string | null;
  detail: string;
  source: "monitor" | "web" | "chat" | "discord";
  /** The state a state change moved to, when there is one. */
  state: string | null;
  alert: AlertInfo | null;
  summaryAt: string | null;
  noAlert: string | null;
  /** For a change Chris made: whether Undo is offered, or why not (R65). */
  undo: UndoState | null;
  /** For a daily summary: what became of it in Discord (PRD-0002 R54, R58). */
  dailySummary: SummaryOutcome | null;
};

export const SUMMARY_STATUSES = ["pending", "held", "posted", "posted_late", "not_posted"] as const;

export type SummaryOutcome = {
  status: (typeof SUMMARY_STATUSES)[number];
  dueAt: string;
  postedAt: string | null;
  silent: boolean;
  mentioned: boolean;
  note: string | null;
};

function parseSummaryOutcome(value: unknown): SummaryOutcome | null {
  if (value === null || value === undefined) return null;
  const o = rec(value, "daily_summary");
  return {
    status: oneOf(o, "status", SUMMARY_STATUSES),
    dueAt: str(o, "due_at"),
    postedAt: strOrNull(o, "posted_at"),
    silent: bool(o, "silent"),
    mentioned: bool(o, "mentioned"),
    note: strOrNull(o, "note"),
  };
}

/** `dns`: whether the DNS check is on, and so whether its filter is offered (PRD-0003 R28). */
export type ActivityPage = { entries: ActivityEntry[]; total: number; hasMore: boolean; dns: boolean };

function parseAlert(o: Json): AlertInfo {
  return {
    id: str(o, "id"),
    kind: str(o, "kind"),
    text: str(o, "text"),
    changedAt: str(o, "changed_at"),
    sentAt: strOrNull(o, "sent_at"),
    delaySeconds: numOrNull(o, "delay_seconds"),
    reasonNotSent: strOrNull(o, "reason_not_sent"),
    channelPostedAt: strOrNull(o, "channel_posted_at"),
    channelNote: strOrNull(o, "channel_note"),
    combinedCount: numOrNull(o, "combined_count"),
    falseAlarmAt: strOrNull(o, "false_alarm_at"),
    discord: parseDiscordOutcome(o.discord),
  };
}

function sourceOf(o: Json): ActivityEntry["source"] {
  const value = str(o, "source");
  return value === "web" || value === "chat" || value === "discord" ? value : "monitor";
}

function stateOf(o: Json): string | null {
  const after = o.after;
  if (after === null || after === undefined) return null;
  const state = rec(after, "after").state;
  return typeof state === "string" ? state : null;
}

function parseEntry(o: Json): ActivityEntry {
  return {
    id: str(o, "id"),
    at: str(o, "at"),
    kind: str(o, "kind"),
    deviceId: strOrNull(o, "device_id"),
    deviceName: strOrNull(o, "device_name"),
    detail: str(o, "detail"),
    source: sourceOf(o),
    state: stateOf(o),
    alert: o.alert === null ? null : parseAlert(rec(o.alert, "alert")),
    summaryAt: strOrNull(o, "summary_at"),
    noAlert: strOrNull(o, "no_alert"),
    undo: o.undo === null || o.undo === undefined ? null : parseUndo(rec(o.undo, "undo")),
    dailySummary: parseSummaryOutcome(o.daily_summary),
  };
}

export function parseActivityPage(body: unknown): ActivityPage {
  const o = rec(body, "activity");
  return { entries: list(o, "entries", parseEntry), total: num(o, "total"), hasMore: bool(o, "has_more"), dns: o.dns === true };
}

const BASE = "/api/v1/network";
export const ACTIVITY_PAGE_SIZE = 50;

export async function listActivity(
  filter: ActivityFilter = "all",
  deviceId: string | null = null,
  offset = 0,
): Promise<ActivityPage> {
  const params = new URLSearchParams();
  if (filter !== "all") params.set("kind", filter);
  if (deviceId !== null) params.set("device", deviceId);
  params.set("limit", String(ACTIVITY_PAGE_SIZE));
  if (offset > 0) params.set("offset", String(offset));
  return parseActivityPage(await request("GET", `${BASE}/activity?${params.toString()}`));
}

/** What Send test did at one destination: `text` follows the destination's name. */
export type TestDestination = { outcome: "sent" | "off" | "failed"; text: string };

export type TestAlert = AlertInfo & {
  results: { chat: TestDestination; discord: TestDestination; ntfy: TestDestination };
};

function destination(o: Json): TestDestination {
  return { outcome: oneOf(o, "outcome", ["sent", "off", "failed"] as const), text: str(o, "text") };
}

/** Send test (R55, R18): a test alert in chat, at ntfy and in the Discord channel. */
export async function sendTestAlert(): Promise<TestAlert> {
  const o = rec(await request("POST", `${BASE}/alerts/test`), "alert");
  const results = rec(o.results, "results");
  return {
    ...parseAlert(o),
    results: {
      chat: destination(rec(results.chat, "chat")),
      discord: destination(rec(results.discord, "discord")),
      ntfy: destination(rec(results.ntfy, "ntfy")),
    },
  };
}

/** Mark a sent alert a false alarm (R59). */
export async function markFalseAlarm(alertId: string): Promise<AlertInfo> {
  const body = await request("POST", `${BASE}/alerts/${encodeURIComponent(alertId)}/false-alarm`);
  return parseAlert(rec(body, "alert"));
}
