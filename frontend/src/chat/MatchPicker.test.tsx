import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ChatPage } from "./ChatPage";
import { bodyOf, history, message, reply, stubFetch } from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const FRONT = "77777777-7777-4777-8777-777777777777";
const DRIVE = "88888888-8888-4888-8888-888888888888";

function matches(picked: string | null) {
  return message({
    id: "99999999-9999-4999-8999-999999999999",
    text: 'Two devices match "camera". Which one? I have not changed anything yet.',
    matches: {
      query: "camera",
      devices: [
        { id: FRONT, name: "Front door camera", ip_address: "192.168.1.61" },
        { id: DRIVE, name: "Driveway camera", ip_address: "192.168.1.62" },
      ],
      picked,
    },
  });
}

const PICK_URL = "/api/v1/chat/messages/99999999-9999-4999-8999-999999999999/pick";

function renderPage() {
  render(
    <MemoryRouter>
      <ChatPage />
    </MemoryRouter>,
  );
}

it("lists the matching devices and sends the one Chris picks", async () => {
  const fetchMock = stubFetch(history([matches(null)]), (url) =>
    url === PICK_URL ? reply(200, { messages: [] }) : undefined,
  );
  renderPage();

  const group = await screen.findByRole("group", { name: "Devices matching camera" });
  const buttons = within(group).getAllByRole("button").map((b) => b.textContent);
  expect(buttons).toEqual(["Front door camera, 192.168.1.61", "Driveway camera, 192.168.1.62"]);

  fireEvent.click(within(group).getByRole("button", { name: "Driveway camera, 192.168.1.62" }));

  await waitFor(() => expect(bodyOf(fetchMock, PICK_URL)).toEqual({ device_id: DRIVE }));
});

it("cannot be picked again once a device was picked", async () => {
  stubFetch(history([matches(DRIVE)]));
  renderPage();

  const group = await screen.findByRole("group", { name: "Devices matching camera" });
  for (const button of within(group).getAllByRole("button")) {
    expect((button as HTMLButtonElement).disabled).toBe(true);
  }
  expect(within(group).getByRole("button", { pressed: true }).textContent).toBe("Driveway camera, 192.168.1.62");
});
