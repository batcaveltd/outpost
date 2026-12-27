import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { ChatPage } from "./ChatPage";
import { PROMPT } from "./Composer";
import { CHAT_OFF, DOWN, PRINTER, bodyOf, history, message, reply, stubFetch } from "./testing";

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

const QUESTION = message({ author: "chris", kind: "question", text: "what is down?" });
const ANSWER = message({
  text: "Office printer is down.",
  sources: [
    { label: "the record for Office printer", link: `/devices/${PRINTER}` },
    { label: "the 7:01 PM check of 24 devices", link: "/activity?kind=monitor" },
  ],
});

it("shows the history with the Down alert's actions as a full page", async () => {
  stubFetch(history([DOWN]));
  renderPage();

  expect(await screen.findByRole("button", { name: "Mute 1 hour" })).toBeTruthy();
  expect(screen.getByRole("main", { name: "Chat" })).toBeTruthy();
});

const SUMMARY_TEXT =
  "Yesterday, Tuesday December 22. 13 of 13 watched devices are up now. 1 outage: Office printer, " +
  "6:49 PM to 9:26 PM, 2 hours 37 minutes. 2 devices are waiting for review; the oldest has waited 4 days.";

it("shows the daily summary with its Review button while new devices wait", async () => {
  stubFetch(
    history([
      message({
        kind: "daily_summary",
        text: SUMMARY_TEXT,
        summary: { title: "Yesterday, Tuesday December 22", waiting: 2 },
      }),
    ]),
  );
  renderPage();

  const review = await screen.findByRole("link", { name: "Review 2 devices" });
  expect(review.getAttribute("href")).toBe("/review");
  const title = screen.getByText("Yesterday, Tuesday December 22");
  expect(title.tagName).toBe("B");
  expect(title.parentElement?.textContent).toBe(`${SUMMARY_TEXT}Review 2 devices`);
});

it("shows a summary with no Review button when no new device waits", async () => {
  const text = "Yesterday, Thursday December 17: all quiet. 12 of 12 watched devices are up now.";
  stubFetch(
    history([
      message({ kind: "daily_summary", text, summary: { title: "Yesterday, Thursday December 17: all quiet.", waiting: 0 } }),
    ]),
  );
  renderPage();

  expect(await screen.findByText("Yesterday, Thursday December 17: all quiet.")).toBeTruthy();
  expect(screen.queryByRole("link", { name: /^Review/ })).toBeNull();
});

it("sends a question and shows the answer with the records it came from", async () => {
  let messages: unknown[] = [DOWN];
  const fetchMock = stubFetch((url, init) => {
    if (url !== "/api/v1/chat/messages") return undefined;
    if (init?.method === "POST") {
      messages = [DOWN, QUESTION, ANSWER];
      return reply(200, { messages: [QUESTION, ANSWER] });
    }
    return reply(200, { messages });
  });
  renderPage();

  fireEvent.change(await screen.findByLabelText(PROMPT), { target: { value: "what is down?" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect(await screen.findByText("Office printer is down.")).toBeTruthy();
  expect(screen.getByText(/From:/)).toBeTruthy();
  expect(screen.getByText(/^You, /)).toBeTruthy();
  expect(screen.getByRole("link", { name: "the record for Office printer" }).getAttribute("href")).toBe(
    `/devices/${PRINTER}`,
  );
  expect(bodyOf(fetchMock, "/api/v1/chat/messages")).toEqual({ text: "what is down?" });
  await waitFor(() => expect((screen.getByLabelText(PROMPT) as HTMLInputElement).value).toBe(""));
});

it("says so when the model cannot be reached, and keeps the question", async () => {
  stubFetch(history([DOWN]), (url, init) =>
    url === "/api/v1/chat/messages" && init?.method === "POST"
      ? reply(503, { detail: "Chat is unavailable: the chat model could not be reached. Everything else works." })
      : undefined,
  );
  renderPage();

  fireEvent.change(await screen.findByLabelText(PROMPT), { target: { value: "what is down?" } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));

  expect((await screen.findByRole("alert")).textContent).toMatch(/could not be reached/);
  expect((screen.getByLabelText(PROMPT) as HTMLInputElement).value).toBe("what is down?");
});

it("shows questions and answers from Discord in the one history, marked From Discord", async () => {
  const fromDiscord = message({
    author: "chris",
    kind: "question",
    text: "has the printer done this before?",
    origin: "discord",
  });
  const answered = message({ text: "Office printer has been down once.", origin: "discord" });
  stubFetch(history([DOWN, fromDiscord, answered, QUESTION]));
  renderPage();

  expect(await screen.findByText("has the printer done this before?")).toBeTruthy();
  expect(screen.getAllByText("From Discord")).toHaveLength(2);
  const typedHere = screen.getByText("what is down?").closest("li");
  expect(typedHere?.textContent).not.toMatch(/From Discord/);
});

it("says chat is off and offers no composer when it is", async () => {
  stubFetch(() => CHAT_OFF);
  renderPage();

  expect(await screen.findByText(/Chat is off\./)).toBeTruthy();
  expect(screen.getByRole("link", { name: "Settings" }).getAttribute("href")).toBe("/settings");
  expect(screen.queryByLabelText(PROMPT)).toBeNull();
});
