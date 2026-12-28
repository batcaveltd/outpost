import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it } from "vitest";
import { parseMessages } from "../api/chat";
import { MessageItem } from "./MessageItem";
import { message } from "./testing";

afterEach(cleanup);

async function noop() {}

function renderItem(raw: Record<string, unknown>) {
  const [parsed] = parseMessages({ messages: [message(raw)] });
  render(
    <MemoryRouter>
      <ul>
        <MessageItem message={parsed} onChanged={() => {}} onPick={noop} onUndo={noop} />
      </ul>
    </MemoryRouter>,
  );
}

it("marks a question asked in Discord From Discord", () => {
  renderItem({ author: "chris", kind: "question", text: "has the printer done this before?", origin: "discord" });

  expect(screen.getByText("From Discord")).toBeTruthy();
  expect(screen.getByText(/^You, /)).toBeTruthy();
});

it("marks an answer given in Discord From Discord", () => {
  renderItem({ text: "Office printer has been down once.", origin: "discord" });

  expect(screen.getByText("From Discord")).toBeTruthy();
  expect(screen.getByText(/^Outpost, /)).toBeTruthy();
});

it("does not mark a message typed in Outpost", () => {
  renderItem({ author: "chris", kind: "question", text: "what is down?", origin: "web" });

  expect(screen.queryByText("From Discord")).toBeNull();
});

it("offers no choice once Neither was pressed in Discord", () => {
  renderItem({
    text: 'Two devices match "camera". Which one? I have not changed anything yet.',
    origin: "discord",
    matches: {
      query: "camera",
      devices: [
        { id: "77777777-7777-4777-8777-777777777771", name: "Front door camera", ip_address: "192.168.1.70" },
        { id: "77777777-7777-4777-8777-777777777772", name: "Driveway camera", ip_address: "192.168.1.71" },
      ],
      picked: null,
      declined: true,
    },
  });

  for (const button of screen.getAllByRole("button")) {
    expect((button as HTMLButtonElement).disabled).toBe(true);
  }
});
