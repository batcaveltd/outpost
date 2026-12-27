import { request } from "./client";
import { type Json, list, oneOf, rec, str, strOrNull } from "./parse";

export type DiscordNamed = { id: string; name: string };

/** The Discord connection as the card shows it (R2). The secret itself never comes back (R3). */
export type DiscordState = {
  status: "not_connected" | "connected";
  secretSavedAt: string | null;
  server: DiscordNamed | null;
  channel: DiscordNamed | null;
  account: DiscordNamed | null;
  /** The code to post in the channel before pressing Link, while one is waiting. */
  linkCode: string | null;
  webUrl: string | null;
  connectedAt: string | null;
  lastDeliveredAt: string | null;
  /** Since when Discord has not been reachable (R50); null while it is. */
  unreachableSince: string | null;
};

const BASE = "/api/v1/network/discord";

function named(o: Json): DiscordNamed {
  return { id: str(o, "id"), name: str(o, "name") };
}

function namedOrNull(value: unknown, what: string): DiscordNamed | null {
  return value === null ? null : named(rec(value, what));
}

export function parseDiscordState(body: unknown): DiscordState {
  const o = rec(body, "discord");
  return {
    status: oneOf(o, "status", ["not_connected", "connected"] as const),
    secretSavedAt: strOrNull(o, "secret_saved_at"),
    server: namedOrNull(o.server, "server"),
    channel: namedOrNull(o.channel, "channel"),
    account: namedOrNull(o.account, "account"),
    linkCode: strOrNull(o, "link_code"),
    webUrl: strOrNull(o, "web_url"),
    connectedAt: strOrNull(o, "connected_at"),
    lastDeliveredAt: strOrNull(o, "last_delivered_at"),
    unreachableSince: o.unreachable_since === undefined ? null : strOrNull(o, "unreachable_since"),
  };
}

export async function getDiscord(): Promise<DiscordState> {
  return parseDiscordState(await request("GET", BASE));
}

/** Step 1: Discord checks the secret; the reply lists the servers the bot is in. */
export async function saveDiscordSecret(secret: string): Promise<{ state: DiscordState; servers: DiscordNamed[] }> {
  const o = rec(await request("PUT", `${BASE}/secret`, { secret }), "secret");
  return { state: parseDiscordState(o.state), servers: list(o, "servers", named) };
}

export async function getDiscordChannels(serverId: string): Promise<DiscordNamed[]> {
  const o = rec(await request("GET", `${BASE}/servers/${encodeURIComponent(serverId)}/channels`), "channels");
  return list(o, "channels", named);
}

/** Step 2: the server and channel, with the page's origin for Open in Outpost links. Issues a new code. */
export async function saveDiscordConnection(serverId: string, channelId: string, webUrl: string): Promise<DiscordState> {
  return parseDiscordState(
    await request("PUT", `${BASE}/connection`, { server_id: serverId, channel_id: channelId, web_url: webUrl }),
  );
}

/** Step 3: link the account that posted the code in the channel. */
export async function linkDiscordAccount(): Promise<DiscordState> {
  return parseDiscordState(await request("POST", `${BASE}/link`));
}

export async function disconnectDiscord(): Promise<void> {
  await request("DELETE", BASE);
}
