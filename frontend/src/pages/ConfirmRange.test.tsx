import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ConfirmRange } from "./ConfirmRange";

const WAITING = {
  status: "waiting_for_range",
  range_found: "192.168.1.0/24",
  network_range: null,
  check_interval_seconds: 60,
  last_check_finished_at: null,
  seconds_since_last_check: null,
};
const CONFIRMED = { ...WAITING, status: "checking", network_range: "192.168.1.0/24" };

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function renderPage(onConfirmed = () => {}) {
  render(
    <MemoryRouter initialEntries={["/range"]}>
      <Routes>
        <Route path="/range" element={<ConfirmRange onConfirmed={onConfirmed} />} />
        <Route path="/" element={<h1>Overview</h1>} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows the range the monitor found and says nothing is scanned until it is confirmed", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(200, WAITING)));
  renderPage();

  const input = (await screen.findByLabelText("Network range")) as HTMLInputElement;
  expect(input.value).toBe("192.168.1.0/24");
  const form = screen.getByRole("form", { name: "Confirm the network range" });
  expect(form.textContent).toContain("The monitor found 192.168.1.0/24 from its own address.");
  expect(form.textContent).toContain("Nothing is scanned until you confirm it.");
});

it("confirms a corrected range and returns to the overview", async () => {
  const onConfirmed = vi.fn();
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "POST" ? reply(200, { ...CONFIRMED, network_range: "192.168.2.0/24" }) : reply(200, WAITING),
  );
  vi.stubGlobal("fetch", fetchMock);
  renderPage(onConfirmed);

  fireEvent.change(await screen.findByLabelText("Network range"), { target: { value: "192.168.2.0/24" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm and start checking" }));

  expect(await screen.findByRole("heading", { name: "Overview" })).toBeTruthy();
  expect(onConfirmed).toHaveBeenCalledOnce();
  const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
  expect(post?.[0]).toBe("/api/v1/network/range/confirm");
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({ network_range: "192.168.2.0/24" });
});

it("lists the API's reason when the range is rejected", async () => {
  const onConfirmed = vi.fn();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? reply(422, {
            detail: [{ loc: ["body", "network_range"], msg: "Value error, The range must be between /16 and /30", type: "x" }],
          })
        : reply(200, WAITING),
    ),
  );
  renderPage(onConfirmed);

  fireEvent.change(await screen.findByLabelText("Network range"), { target: { value: "10.0.0.0/8" } });
  fireEvent.click(screen.getByRole("button", { name: "Confirm and start checking" }));

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("The range was not confirmed");
  expect(within(alert).getByText("network_range: Value error, The range must be between /16 and /30")).toBeTruthy();
  expect(onConfirmed).not.toHaveBeenCalled();
});

it("says where to change the range once it is confirmed", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(200, CONFIRMED)));
  renderPage();

  expect((await screen.findByText(/The monitor checks/)).textContent).toContain("192.168.1.0/24");
  expect(screen.getByRole("link", { name: "Settings" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Confirm and start checking" })).toBeNull();
});

it("shows an error when the monitor status cannot be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(500, { detail: "Internal Server Error" })));
  renderPage();
  expect((await screen.findByRole("alert")).textContent).toContain("Internal Server Error");
});

it("shows a loading state until the monitor status arrives", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  renderPage();
  expect(screen.getByRole("status").textContent).toBe("Loading…");
});
