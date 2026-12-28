import { isRecord, request } from "./client";

export type QuietHours = { start: string; end: string };

/** Which Discord messages mention the linked account (R14). */
export type DiscordMentions = { down: boolean; new_devices: boolean; up: boolean; daily_summary: boolean };

export type NetworkSettings = {
  network_range: string | null;
  check_interval_seconds: number;
  down_after_minutes: number;
  repeated_outage_limit: number;
  watch_new_devices: boolean;
  alert_on_not_recognized_rejoin: boolean;
  phone_notifications: boolean;
  ntfy_topic_url: string | null;
  quiet_hours: QuietHours | null;
  chat_enabled: boolean;
  retention_months: number;
  discord_alerts: boolean;
  discord_mentions: DiscordMentions;
  discord_show_addresses: boolean;
  /** The daily summary of the day before (PRD-0002 R42, R46), at this time: "08:00:00". */
  daily_summary_enabled: boolean;
  daily_summary_time: string;
};

export type SettingsRead = {
  values: NetworkSettings;
  changedAt: Partial<Record<keyof NetworkSettings, string | null>>;
};

const BAD = "Unexpected reply from /api/v1/network/settings";

function num(source: Record<string, unknown>, key: string): number {
  const value = source[key];
  if (typeof value !== "number") throw new Error(BAD);
  return value;
}

function bool(source: Record<string, unknown>, key: string): boolean {
  const value = source[key];
  if (typeof value !== "boolean") throw new Error(BAD);
  return value;
}

function str(source: Record<string, unknown>, key: string): string {
  const value = source[key];
  if (typeof value !== "string") throw new Error(BAD);
  return value;
}

function strOrNull(source: Record<string, unknown>, key: string): string | null {
  const value = source[key];
  if (value !== null && typeof value !== "string") throw new Error(BAD);
  return value;
}

function quietHours(value: unknown): QuietHours | null {
  if (value === null) return null;
  if (!isRecord(value) || typeof value.start !== "string" || typeof value.end !== "string") {
    throw new Error(BAD);
  }
  return { start: value.start, end: value.end };
}

function mentions(value: unknown): DiscordMentions {
  if (!isRecord(value)) throw new Error(BAD);
  return {
    down: bool(value, "down"),
    new_devices: bool(value, "new_devices"),
    up: bool(value, "up"),
    daily_summary: bool(value, "daily_summary"),
  };
}

export function parseSettings(body: unknown): SettingsRead {
  if (!isRecord(body) || !isRecord(body.values) || !isRecord(body.changed_at)) throw new Error(BAD);
  const v = body.values;
  const values: NetworkSettings = {
    network_range: strOrNull(v, "network_range"),
    check_interval_seconds: num(v, "check_interval_seconds"),
    down_after_minutes: num(v, "down_after_minutes"),
    repeated_outage_limit: num(v, "repeated_outage_limit"),
    watch_new_devices: bool(v, "watch_new_devices"),
    alert_on_not_recognized_rejoin: bool(v, "alert_on_not_recognized_rejoin"),
    phone_notifications: bool(v, "phone_notifications"),
    ntfy_topic_url: strOrNull(v, "ntfy_topic_url"),
    quiet_hours: quietHours(v.quiet_hours),
    chat_enabled: bool(v, "chat_enabled"),
    retention_months: num(v, "retention_months"),
    discord_alerts: bool(v, "discord_alerts"),
    discord_mentions: mentions(v.discord_mentions),
    discord_show_addresses: bool(v, "discord_show_addresses"),
    daily_summary_enabled: bool(v, "daily_summary_enabled"),
    daily_summary_time: str(v, "daily_summary_time"),
  };
  const changedAt: SettingsRead["changedAt"] = {};
  for (const key of Object.keys(values) as (keyof NetworkSettings)[]) {
    changedAt[key] = strOrNull(body.changed_at, key);
  }
  return { values, changedAt };
}

export async function getSettings(): Promise<SettingsRead> {
  return parseSettings(await request("GET", "/api/v1/network/settings"));
}

/** Any subset of the values. Values are `unknown` because the API, not the form, validates them. */
export type SettingsUpdate = Partial<Record<keyof NetworkSettings, unknown>>;

export async function saveSettings(update: SettingsUpdate): Promise<SettingsRead> {
  return parseSettings(await request("PUT", "/api/v1/network/settings", update));
}
