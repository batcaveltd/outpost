import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { ActivityEntry, AlertInfo, DiscordOutcome } from "../api";
import { clock } from "../format";
import { AlertCell } from "./AlertCell";

const POSTED_AT = "2026-12-23T16:50:06Z";

const POSTED: DiscordOutcome = {
  status: "posted",
  postedAt: POSTED_AT,
  silent: false,
  mentioned: false,
  reply: false,
  editedAt: null,
  note: null,
};

function alert(discord: DiscordOutcome | null): AlertInfo {
  return {
    id: "a1",
    kind: "down",
    text: "Office printer is down. It stopped answering at 4:47 PM.",
    changedAt: "2026-12-23T16:50:00Z",
    sentAt: "2026-12-23T16:50:06Z",
    delaySeconds: 6,
    reasonNotSent: null,
    channelPostedAt: null,
    channelNote: null,
    combinedCount: null,
    falseAlarmAt: null,
    discord,
  };
}

function entry(discord: DiscordOutcome | null): ActivityEntry {
  return {
    id: "e1",
    at: "2026-12-23T16:47:00Z",
    kind: "state_changed",
    deviceId: "d1",
    deviceName: "Office printer",
    detail: "Stopped answering.",
    source: "monitor",
    state: "down",
    alert: alert(discord),
    summaryAt: null,
    noAlert: null,
    undo: null,
    dailySummary: null,
  };
}

function cellText(discord: DiscordOutcome | null): string {
  const { container } = render(<AlertCell entry={entry(discord)} onMarked={() => {}} />);
  return container.textContent ?? "";
}

afterEach(cleanup);

it("says when the alert was posted to Discord and that it mentioned you", () => {
  const text = cellText({ ...POSTED, mentioned: true });
  expect(text).toContain(`Posted to Discord ${clock(POSTED_AT)}. Mentioned you.`);
  expect(screen.getByRole("button", { name: "False alarm" })).toBeTruthy();
});

it("says the alert was posted without a notification in quiet hours", () => {
  expect(cellText({ ...POSTED, silent: true })).toContain(
    `Posted to Discord ${clock(POSTED_AT)} without a notification: quiet hours.`,
  );
});

it("says an Up alert was posted as a reply and the Down message was edited", () => {
  expect(cellText({ ...POSTED, reply: true })).toContain("as a reply to the Down message.");
  cleanup();
  expect(cellText({ ...POSTED, editedAt: "2026-12-23T17:07:00Z" })).toContain(
    `Its message was edited at ${clock("2026-12-23T17:07:00Z")} when it came back.`,
  );
});

it("says the alert is held for Discord", () => {
  expect(cellText({ ...POSTED, status: "held", postedAt: null })).toContain(
    "Held for Discord, which cannot be reached.",
  );
});

it("says which catch-up message listed a held alert", () => {
  expect(cellText({ ...POSTED, status: "caught_up", postedAt: "2026-12-23T18:40:00Z" })).toContain(
    `Held for Discord. Listed in the catch-up message posted ${clock("2026-12-23T18:40:00Z")}.`,
  );
});

it("says why the alert was not posted to Discord", () => {
  expect(
    cellText({ ...POSTED, status: "not_posted", postedAt: null, note: "Not posted: Discord answered 403." }),
  ).toContain("Not posted to Discord: Discord answered 403.");
});

it("says nothing about Discord when nothing was queued for it", () => {
  expect(cellText(null)).not.toContain("Discord");
});
