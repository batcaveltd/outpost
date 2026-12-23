import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Measures } from "./Measures";

const URL = "/api/v1/network/measures";

const FIGURES = {
  window_days: 30,
  since: "2026-11-20T12:00:00Z",
  down_alert: { median_seconds: 200, alerts: 16 },
  new_device_alert: { median_seconds: 41, alerts: 1 },
  false_alarms: 1,
  alerts_sent: 17,
  no_data: { minutes: 26, periods: 2 },
  review: { waiting: 2, oldest_since: "2026-12-17T12:00:00Z" },
};

const EMPTY = {
  ...FIGURES,
  down_alert: { median_seconds: null, alerts: 0 },
  new_device_alert: { median_seconds: null, alerts: 0 },
  false_alarms: 0,
  alerts_sent: 0,
  no_data: { minutes: 0, periods: 0 },
  review: { waiting: 0, oldest_since: null },
};

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function tile(title: string): HTMLElement {
  const heading = screen.getByRole("heading", { name: title });
  const found = heading.parentElement;
  if (found === null) throw new Error(`no tile for ${title}`);
  return found;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("shows a loading state until the figures arrive", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  render(<Measures />);

  expect(screen.getByRole("heading", { name: "How it is doing, last 30 days" })).toBeTruthy();
  expect(screen.getByText("Loading the figures…")).toBeTruthy();
  expect(screen.getByRole("region").getAttribute("aria-busy")).toBe("true");
});

it("shows the five figures", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-20T12:00:00Z"));
  const fetchMock = vi.fn(async (_url: string) => reply(200, FIGURES));
  vi.stubGlobal("fetch", fetchMock);
  render(<Measures />);

  await screen.findByRole("heading", { name: "Time to a Down alert" });

  expect(fetchMock.mock.calls[0]?.[0]).toBe(URL);
  expect(within(tile("Time to a Down alert")).getByText("3 min 20 s")).toBeTruthy();
  expect(
    within(tile("Time to a Down alert")).getByText(
      "Middle value across 16 Down alerts, counted from when the outage started.",
    ),
  ).toBeTruthy();
  expect(within(tile("Time to a new-device alert")).getByText("41 s")).toBeTruthy();
  expect(within(tile("False alarms")).getByText("1 of 17")).toBeTruthy();
  expect(within(tile("Monitor had no data")).getByText("26 min")).toBeTruthy();
  expect(within(tile("Waiting for review")).getByText("2")).toBeTruthy();
  expect(
    within(tile("Waiting for review")).getByText(
      "Oldest has waited 3 days. Not recognized devices are not counted.",
    ),
  ).toBeTruthy();
});

it("says when nothing has happened yet", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(200, EMPTY)));
  render(<Measures />);

  await screen.findByRole("heading", { name: "Time to a Down alert" });

  expect(within(tile("Time to a Down alert")).getByText("No Down alerts were sent.")).toBeTruthy();
  expect(within(tile("Time to a new-device alert")).getByText("No new-device alerts were sent.")).toBeTruthy();
  expect(within(tile("False alarms")).getByText("0 of 0")).toBeTruthy();
  expect(within(tile("Waiting for review")).getByText("No new devices are waiting.")).toBeTruthy();
});

it("shows an error when the figures cannot be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(500, { detail: "Internal Server Error" })));
  render(<Measures />);

  expect((await screen.findByRole("alert")).textContent).toBe(
    "The figures could not be loaded: Internal Server Error",
  );
});
