import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ChatPage } from "./ChatPage";
import { ESP, KEEP_ENTRY, KEPT, bodyOf, history, keptChange, message, reply, stubFetch } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function renderPage() {
  render(
    <MemoryRouter>
      <ChatPage />
    </MemoryRouter>,
  );
}

const UNDO_URL = `/api/v1/network/activity/${KEEP_ENTRY}/undo`;

it("lists each value it changed, before and after, with Undo and the device", async () => {
  stubFetch(history([KEPT]));
  renderPage();

  const diff = await screen.findByRole("list", { name: "Changes to Garage sensor" });
  const rows = within(diff).getAllByRole("listitem").map((item) => item.textContent);
  expect(rows).toEqual(["Namenone to Garage sensor", "ReviewNew to Kept", "AlertsNot watched to Watched"]);
  expect(screen.getByRole("button", { name: "Undo" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open Garage sensor" }).getAttribute("href")).toBe(`/devices/${ESP}`);
});

it("undoes the change from chat", async () => {
  const fetchMock = stubFetch(history([KEPT]), (url) => (url === UNDO_URL ? reply(200, {}) : undefined));
  renderPage();

  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));

  await waitFor(() => expect(bodyOf(fetchMock, UNDO_URL)).toEqual({ source: "chat" }));
});

it("says why Undo is no longer available instead of offering it", async () => {
  const reason = "Undo is no longer available: the name changed again.";
  const changed = message({
    text: "Done. I changed Garage sensor:",
    changes: [keptChange({ available: false, reason })],
  });
  stubFetch(history([changed]));
  renderPage();

  expect(await screen.findByText(reason)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
});

it("shows why Undo was refused", async () => {
  stubFetch(history([KEPT]), (url) =>
    url === UNDO_URL ? reply(409, { detail: "Undo is no longer available: the device was removed." }) : undefined,
  );
  renderPage();

  fireEvent.click(await screen.findByRole("button", { name: "Undo" }));

  expect((await screen.findByRole("alert")).textContent).toBe("Undo is no longer available: the device was removed.");
});
