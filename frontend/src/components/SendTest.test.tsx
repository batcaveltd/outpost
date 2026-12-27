import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SendTest } from "./SendTest";

const URL = "/api/v1/network/alerts/test";

const ALERT = {
  id: "8f0c3c39-0d0d-4f53-9a55-1f1f8f6e2a10",
  kind: "test",
  text: "Test alert.",
  changed_at: "2026-12-27T12:00:00Z",
  sent_at: "2026-12-27T12:00:00Z",
  delay_seconds: 0,
  reason_not_sent: null,
  channel_posted_at: null,
  channel_note: "Not posted: phone notifications are off in Settings.",
  combined_count: null,
  false_alarm_at: null,
};

type Result = { outcome: string; text: string };

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function stub(response: () => Promise<Response>) {
  const mock = vi.fn((url: string, _init?: RequestInit) =>
    url === URL ? response() : Promise.reject(new Error(`unexpected ${url}`)),
  );
  vi.stubGlobal("fetch", mock);
  return mock;
}

function sent(discord: Result, ntfy: Result) {
  return reply(201, { ...ALERT, results: { chat: { outcome: "sent", text: "sent" }, discord, ntfy } });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows one result each for chat, Discord and ntfy", async () => {
  const fetchMock = stub(async () =>
    sent({ outcome: "sent", text: "posted to # network" }, { outcome: "off", text: "off" }),
  );
  render(<SendTest />);

  fireEvent.click(screen.getByRole("button", { name: "Send test" }));

  expect((await screen.findByRole("status")).textContent).toBe(
    "Chat: sent. Discord: posted to # network. ntfy: off.",
  );
  expect(fetchMock.mock.calls[0]?.[1]?.method).toBe("POST");
});

it("says why Discord did not take the test message", async () => {
  stub(async () =>
    sent({ outcome: "failed", text: "not posted: Discord answered 403" }, { outcome: "sent", text: "sent" }),
  );
  render(<SendTest />);

  fireEvent.click(screen.getByRole("button", { name: "Send test" }));

  expect((await screen.findByRole("status")).textContent).toBe(
    "Chat: sent. Discord: not posted: Discord answered 403. ntfy: sent.",
  );
});

it("says Discord is not connected", async () => {
  stub(async () => sent({ outcome: "off", text: "not connected" }, { outcome: "off", text: "no topic URL set" }));
  render(<SendTest />);

  fireEvent.click(screen.getByRole("button", { name: "Send test" }));

  expect((await screen.findByRole("status")).textContent).toBe(
    "Chat: sent. Discord: not connected. ntfy: no topic URL set.",
  );
});

it("shows that it is sending until the reply arrives", async () => {
  stub(() => new Promise<Response>(() => {}));
  render(<SendTest />);

  fireEvent.click(screen.getByRole("button", { name: "Send test" }));

  const button = await screen.findByRole<HTMLButtonElement>("button", { name: "Sending…" });
  expect(button.disabled).toBe(true);
});

it("shows an error when the test alert cannot be sent", async () => {
  stub(async () => reply(500, { detail: "Internal Server Error" }));
  render(<SendTest />);

  fireEvent.click(screen.getByRole("button", { name: "Send test" }));

  expect((await screen.findByRole("alert")).textContent).toBe("The test alert was not sent: Internal Server Error");
});
