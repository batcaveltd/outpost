import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../App";
import { ChatPanel } from "./ChatPanel";
import {
  CHAT_OFF,
  DOWN,
  DOWN_ALERT,
  FIRST_SCAN,
  PRINTER,
  bodyOf,
  devicePage,
  history,
  reply,
  stubFetch,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

function renderPanel() {
  render(
    <MemoryRouter>
      <ChatPanel />
    </MemoryRouter>,
  );
}

it("shows a Down alert with its three actions", async () => {
  stubFetch(history([DOWN]));
  renderPanel();

  const panel = await screen.findByRole("complementary", { name: "Chat" });
  await within(panel).findByText("Office printer is down.");
  expect(within(panel).getByRole("link", { name: "Open device" }).getAttribute("href")).toBe(`/devices/${PRINTER}`);
  expect(within(panel).getByRole("button", { name: "Mute 1 hour" })).toBeTruthy();
  expect(within(panel).getByRole("button", { name: "False alarm" })).toBeTruthy();
  expect(within(panel).getByRole("link", { name: "Open full page" }).getAttribute("href")).toBe("/chat");
});

it("mutes the device for an hour from the alert", async () => {
  const fetchMock = stubFetch(history([DOWN]), (url) =>
    url === `/api/v1/network/devices/${PRINTER}/mute`
      ? reply(200, devicePage(PRINTER, new Date(Date.now() + 3_600_000).toISOString()))
      : undefined,
  );
  renderPanel();

  fireEvent.click(await screen.findByRole("button", { name: "Mute 1 hour" }));

  expect(await screen.findByText("Muted for 1 hour.")).toBeTruthy();
  expect(bodyOf(fetchMock, `/api/v1/network/devices/${PRINTER}/mute`)).toEqual({ minutes: 60 });
});

it("marks the alert a false alarm", async () => {
  const fetchMock = stubFetch(history([DOWN]), (url) =>
    url === `/api/v1/network/alerts/${DOWN_ALERT}/false-alarm` ? reply(200, {}) : undefined,
  );
  renderPanel();

  fireEvent.click(await screen.findByRole("button", { name: "False alarm" }));

  await waitFor(() =>
    expect(fetchMock.mock.calls.some(([url]) => url === `/api/v1/network/alerts/${DOWN_ALERT}/false-alarm`)).toBe(true),
  );
});

it("states the first scan's count with a way to Review", async () => {
  stubFetch(history([FIRST_SCAN]));
  renderPanel();

  expect(await screen.findByText(/The first scan found 14 devices\. None of them raised an alert\./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Review them" }).getAttribute("href")).toBe("/review");
});

it("is hidden when chat is off", async () => {
  const fetchMock = stubFetch(() => CHAT_OFF);
  renderPanel();

  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  await waitFor(() => expect(screen.queryByRole("complementary", { name: "Chat" })).toBeNull());
});

it("shows loading, empty and error states", async () => {
  stubFetch(() => reply(500, { detail: "Database unreachable" }));
  renderPanel();
  expect(screen.getByRole("status").textContent).toBe("Loading…");
  expect((await screen.findByRole("alert")).textContent).toBe("Chat could not be loaded: Database unreachable");

  cleanup();
  stubFetch(history([]));
  renderPanel();
  expect(await screen.findByText("No messages yet. Alerts appear here as they are sent.")).toBeTruthy();
});

const SCREENS: Array<[string, string]> = [
  ["/", "Overview"],
  [`/devices/${PRINTER}`, "Device"],
  ["/review", "Review"],
];

it.each(SCREENS)("appears beside the %s screen (%s)", async (path) => {
  window.history.pushState({}, "", path);
  stubFetch(
    (url) => (url === "/api/v1/auth/state" ? reply(200, { password_set: true, signed_in: true }) : undefined),
    history([DOWN]),
  );
  render(<App />);

  const panel = await screen.findByRole("complementary", { name: "Chat" });
  expect(await within(panel).findByText("Office printer is down.")).toBeTruthy();
});

it("is not beside the other screens", async () => {
  window.history.pushState({}, "", "/activity");
  const fetchMock = stubFetch(
    (url) => (url === "/api/v1/auth/state" ? reply(200, { password_set: true, signed_in: true }) : undefined),
    history([DOWN]),
  );
  render(<App />);

  expect(await screen.findByRole("heading", { name: /Activity/ })).toBeTruthy();
  await waitFor(() => expect(fetchMock).toHaveBeenCalled());
  expect(screen.queryByRole("complementary", { name: "Chat" })).toBeNull();
});
