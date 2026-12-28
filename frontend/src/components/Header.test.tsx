import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { clock } from "../format";
import { Header } from "./Header";

// The header's monitor status fetches; these tests are about the rest of the header.
beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderAt(path: string, onSignOut = () => {}) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Header onSignOut={onSignOut} />
    </MemoryRouter>,
  );
}

it("shows the logo beside the name, without announcing the name twice", () => {
  renderAt("/");
  const brand = screen.getByText("Outpost");
  const logo = brand.querySelector("img");
  expect(logo?.getAttribute("src")).toBe("/icon-192.png");
  expect(logo?.getAttribute("alt")).toBe("");
});

it("names Network as the current module", () => {
  renderAt("/");
  const header = screen.getByRole("banner");
  const modules = within(header).getAllByText((_, element) =>
    Boolean(element?.classList.contains("module")),
  );
  expect(modules).toHaveLength(1);
  expect(modules[0]?.textContent).toBe("Module: Network");
});

it("lists no other module", () => {
  renderAt("/");
  const header = screen.getByRole("banner");
  expect(header.textContent?.match(/Module:/g)).toHaveLength(1);
  // The module label is plain text, not a control that opens a list of modules.
  expect(within(header).queryByRole("button", { name: /module/i })).toBeNull();
  expect(within(header).queryByRole("listbox")).toBeNull();
  const links = within(screen.getByRole("navigation", { name: "Network" })).getAllByRole("link");
  expect(links.map((link) => link.textContent)).toEqual(["Overview", "Devices", "Review", "Chat", "Activity", "Settings"]);
});

it("marks the current page", () => {
  renderAt("/settings");
  expect(screen.getByRole("link", { name: "Settings" }).className).toBe("on");
  expect(screen.getByRole("link", { name: "Overview" }).className).toBe("");
});

function monitorReply(discordUnreachableSince: string | null) {
  const body = {
    status: "checking",
    range_found: "192.168.1.0/24",
    network_range: "192.168.1.0/24",
    check_interval_seconds: 60,
    last_check_finished_at: "2026-12-23T18:59:48Z",
    seconds_since_last_check: 12,
    discord_unreachable_since: discordUnreachableSince,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } })),
  );
}

it("says under the header that Discord is not reachable and since when", async () => {
  const since = new Date();
  since.setHours(13, 5, 0, 0);
  monitorReply(since.toISOString());
  renderAt("/");
  const notice = await screen.findByRole("status");
  expect(notice.textContent).toBe(
    `Discord has not been reachable since ${clock(since.toISOString())}. Alerts are being held for Discord. They still appear in chat here.`,
  );
  // Under the header, not inside it.
  expect(within(screen.getByRole("banner")).queryByRole("status")).toBeNull();
});

it("shows no Discord notice while Discord can be reached", async () => {
  monitorReply(null);
  renderAt("/");
  expect(await screen.findByText(/Checking every 60 seconds/)).toBeTruthy();
  expect(screen.queryByRole("status")).toBeNull();
});

it("signs out", () => {
  const onSignOut = vi.fn();
  renderAt("/", onSignOut);
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(onSignOut).toHaveBeenCalledOnce();
});
