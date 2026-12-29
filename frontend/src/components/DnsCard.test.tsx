import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { Dns } from "../api";
import { DnsCard } from "./DnsCard";

const minutesAgo = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString();

const WORKING: Dns = {
  state: "working",
  failingSince: null,
  checkedAt: minutesAgo(0.5),
  server: { milliseconds: 4, failingSince: null },
  internet: { milliseconds: 18, failingSince: null },
  device: { id: "pi", name: "pi", answers: true },
  pageUrl: "http://192.168.1.53/admin",
  mutedUntil: null,
};
const SILENT: Dns = {
  ...WORKING,
  state: "not_answering",
  failingSince: minutesAgo(5),
  server: { milliseconds: null, failingSince: minutesAgo(5) },
  internet: { milliseconds: null, failingSince: minutesAgo(5) },
};

function show(dns: Dns, onChanged = () => {}) {
  render(
    <MemoryRouter>
      <DnsCard dns={dns} onChanged={onChanged} />
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("is one line while DNS works, and opens and closes", () => {
  show(WORKING);
  const line = screen.getByRole("button", { name: /DNS.*Working/ });
  expect(line.getAttribute("aria-expanded")).toBe("false");
  expect(screen.queryByText("Internet names")).toBeNull();

  fireEvent.click(line);
  expect(line.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getByText("✓ 4 ms")).toBeTruthy();
  expect(screen.getByText("✓ 18 ms")).toBeTruthy();
  expect(screen.getByRole("link", { name: /DNS server’s page/ }).getAttribute("href")).toBe(WORKING.pageUrl);

  fireEvent.click(line);
  expect(screen.queryByText("Internet names")).toBeNull();
});

it("is always open while the server does not answer, and says what to check", () => {
  show(SILENT);

  expect(screen.queryByRole("button", { name: /^DNS/ })).toBeNull();
  expect(screen.getByText(/Not answering/)).toBeTruthy();
  expect(screen.getAllByText("✕ No answer for 5 minutes")).toHaveLength(2);
  expect(screen.getByText(/so its DNS service has probably stopped/).textContent).toContain("pi still answers");
});

it("points at the internet when only internet names fail", () => {
  show({ ...SILENT, state: "internet_failing", server: WORKING.server });

  expect(screen.getByText(/Internet names not working/)).toBeTruthy();
  expect(screen.getByText(/Check the internet connection/)).toBeTruthy();
});

it("says when the server's device is gone too, or not known", () => {
  show({ ...SILENT, device: { id: "pi", name: "pi", answers: false } });
  expect(screen.getByText(/does not answer on the network either/)).toBeTruthy();
  cleanup();
  show({ ...SILENT, device: null });
  expect(screen.getByText(/Check the DNS server\./)).toBeTruthy();
});

it("mutes and unmutes its alerts", async () => {
  const fetch = vi.fn(async () => new Response("null", { status: 200 }));
  vi.stubGlobal("fetch", fetch);
  const changed = vi.fn();
  show(SILENT, changed);
  fireEvent.click(screen.getByRole("button", { name: "Mute alerts for 1 hour" }));
  await vi.waitFor(() => expect(changed).toHaveBeenCalled());
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1/network/dns/mute",
    expect.objectContaining({ body: JSON.stringify({ minutes: 60 }) }),
  );
  cleanup();

  show({ ...SILENT, mutedUntil: minutesAgo(-60) });
  expect(screen.getByRole("button", { name: "Unmute" })).toBeTruthy();
});
