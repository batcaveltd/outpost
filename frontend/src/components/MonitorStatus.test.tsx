import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { MonitorStatus, ago } from "./MonitorStatus";

type Body = Record<string, unknown>;

const CHECKING: Body = {
  status: "checking",
  range_found: "192.168.1.0/24",
  network_range: "192.168.1.0/24",
  check_interval_seconds: 60,
  last_check_finished_at: "2026-12-23T18:59:48Z",
  seconds_since_last_check: 12,
};

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderWith(body: Body, status = 200) {
  const fetchMock = vi.fn(async () => reply(status, body));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <MemoryRouter>
      <MonitorStatus />
    </MemoryRouter>,
  );
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("states that it is checking, how often, and how long ago the last check finished", async () => {
  const fetchMock = renderWith(CHECKING);
  expect(await screen.findByText("Checking every 60 seconds. Last check 12 seconds ago.")).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith("/api/v1/network/monitor", expect.objectContaining({ method: "GET" }));
});

it("states that it is waiting for the range to be confirmed, with a link to confirm it", async () => {
  renderWith({ ...CHECKING, status: "waiting_for_range", network_range: null, last_check_finished_at: null, seconds_since_last_check: null });
  expect(await screen.findByText("Waiting for the network range to be confirmed.")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Confirm the range" }).getAttribute("href")).toBe("/range");
  expect(screen.queryByText(/Checking every/)).toBeNull();
});

it("says when no check has finished yet", async () => {
  renderWith({ ...CHECKING, last_check_finished_at: null, seconds_since_last_check: null });
  expect(await screen.findByText("Checking every 60 seconds. No check has finished yet.")).toBeTruthy();
});

it("states that it is not checking when the monitor has stopped", async () => {
  renderWith({ ...CHECKING, status: "not_checking", seconds_since_last_check: 7200 });
  expect(await screen.findByText("Not checking. Last check 2 hours ago.")).toBeTruthy();
});

it("says so when the status cannot be read", async () => {
  renderWith({ detail: "Internal Server Error" }, 500);
  expect((await screen.findByRole("alert")).textContent).toBe("Monitor status is not available.");
});

it("shows a loading state until the status arrives", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  render(
    <MemoryRouter>
      <MonitorStatus />
    </MemoryRouter>,
  );
  expect(screen.getByText("Reading the monitor status…")).toBeTruthy();
});

it("words the time since the last check in the largest whole unit", () => {
  expect(ago(1)).toBe("1 second ago");
  expect(ago(59)).toBe("59 seconds ago");
  expect(ago(60)).toBe("1 minute ago");
  expect(ago(3599)).toBe("59 minutes ago");
  expect(ago(3600)).toBe("1 hour ago");
  expect(ago(3 * 86400)).toBe("3 days ago");
});
