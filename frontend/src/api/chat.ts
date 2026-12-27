import { ApiError, request } from "./client";
import { type Json, ReplyError, bool, list, num, oneOf, rec, str, strOrNull } from "./parse";

export type ChatSource = { label: string; link: string };

export type FieldValue = string | number | boolean | null;

export type ValueChange = { field: string; before: FieldValue; after: FieldValue };

export type UndoState = { available: boolean; reason: string | null };

export type ChatChange = {
  activityId: string;
  deviceId: string;
  deviceName: string | null;
  values: ValueChange[];
  undo: UndoState;
};

export type MatchDevice = { id: string; name: string | null; ipAddress: string | null };

/** `declined`: Neither was pressed in Discord, so nothing was changed (PRD-0002 R37). */
export type ChatMatches = { query: string; devices: MatchDevice[]; picked: string | null; declined: boolean };

/** The latest change made from the alert's buttons in Discord (PRD-0002 R52). */
export type AlertHandled = { activityId: string; at: string; text: string; undo: UndoState };

export type ChatAlert = {
  id: string;
  kind: string;
  deviceId: string | null;
  falseAlarmAt: string | null;
  handled: AlertHandled | null;
};

export type ChatMessage = {
  id: string;
  at: string;
  author: "outpost" | "chris";
  kind: string;
  /** Asked or answered in the Discord channel, or in chat in Outpost (PRD-0002 R38). */
  origin: "web" | "discord";
  text: string;
  sources: ChatSource[];
  changes: ChatChange[];
  matches: ChatMatches | null;
  alert: ChatAlert | null;
  /** The daily summary this message is (PRD-0002 R45); null for any other message. */
  summary: ChatSummary | null;
};

/** `title` is the summary's first words; `waiting` New devices give it a Review button. */
export type ChatSummary = { title: string; waiting: number };

function parseSummary(value: unknown): ChatSummary | null {
  if (value === null || value === undefined) return null;
  const o = rec(value, "summary");
  return { title: str(o, "title"), waiting: num(o, "waiting") };
}

/** Chat is turned off in Settings: the API answers 409 to everything in chat (R64). */
export function isChatOff(cause: unknown): boolean {
  return cause instanceof ApiError && cause.status === 409 && cause.message.startsWith("Chat is off");
}

function fieldValue(o: Json, key: string): FieldValue {
  const value = o[key];
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return value;
  }
  throw new ReplyError(key);
}

export function parseUndo(o: Json): UndoState {
  return { available: bool(o, "available"), reason: strOrNull(o, "reason") };
}

function parseChange(o: Json): ChatChange {
  return {
    activityId: str(o, "activity_id"),
    deviceId: str(o, "device_id"),
    deviceName: strOrNull(o, "device_name"),
    values: list(o, "values", (v) => ({ field: str(v, "field"), before: fieldValue(v, "before"), after: fieldValue(v, "after") })),
    undo: parseUndo(rec(o.undo, "undo")),
  };
}

function parseMatches(value: unknown): ChatMatches | null {
  if (value === null) return null;
  const o = rec(value, "matches");
  return {
    query: str(o, "query"),
    devices: list(o, "devices", (d) => ({ id: str(d, "id"), name: strOrNull(d, "name"), ipAddress: strOrNull(d, "ip_address") })),
    picked: strOrNull(o, "picked"),
    declined: o.declined === true,
  };
}

function parseAlert(value: unknown): ChatAlert | null {
  if (value === null) return null;
  const o = rec(value, "alert");
  return {
    id: str(o, "id"),
    kind: str(o, "kind"),
    deviceId: strOrNull(o, "device_id"),
    falseAlarmAt: strOrNull(o, "false_alarm_at"),
    handled: parseHandled(o.handled),
  };
}

function parseHandled(value: unknown): AlertHandled | null {
  if (value === null || value === undefined) return null;
  const o = rec(value, "handled");
  return {
    activityId: str(o, "activity_id"),
    at: str(o, "at"),
    text: str(o, "text"),
    undo: parseUndo(rec(o.undo, "undo")),
  };
}

function parseMessage(o: Json): ChatMessage {
  return {
    id: str(o, "id"),
    at: str(o, "at"),
    author: oneOf(o, "author", ["outpost", "chris"] as const),
    kind: str(o, "kind"),
    origin: oneOf(o, "origin", ["web", "discord"] as const),
    text: str(o, "text"),
    sources: list(o, "sources", (s) => ({ label: str(s, "label"), link: str(s, "link") })),
    changes: list(o, "changes", parseChange),
    matches: parseMatches(o.matches),
    alert: parseAlert(o.alert),
    summary: parseSummary(o.summary),
  };
}

export function parseMessages(body: unknown): ChatMessage[] {
  return list(rec(body, "messages"), "messages", parseMessage);
}

const BASE = "/api/v1/chat/messages";

export async function listMessages(): Promise<ChatMessage[]> {
  return parseMessages(await request("GET", BASE));
}

/** Ask a question or say what to change; returns the question and its answer. */
export async function sendMessage(text: string): Promise<ChatMessage[]> {
  return parseMessages(await request("POST", BASE, { text }));
}

/** Pick one of the devices a request matched (R48). */
export async function pickMatch(messageId: string, deviceId: string): Promise<ChatMessage[]> {
  return parseMessages(await request("POST", `${BASE}/${encodeURIComponent(messageId)}/pick`, { device_id: deviceId }));
}

/** Undo a change, from chat or from its Activity entry (R47, R65). */
export async function undoChange(activityId: string, source: "web" | "chat"): Promise<void> {
  await request("POST", `/api/v1/network/activity/${encodeURIComponent(activityId)}/undo`, { source });
}
