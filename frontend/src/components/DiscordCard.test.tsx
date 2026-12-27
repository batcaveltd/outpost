import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { clock } from "../format";
import { DiscordCard } from "./DiscordCard";

const URL = "/api/v1/network/discord";
const HOME = { id: "111", name: "Home" };
const CABIN = { id: "112", name: "Cabin" };
const NETWORK = { id: "211", name: "network" };
const GENERAL = { id: "212", name: "general" };
const CHRIS = { id: "411", name: "chris" };

const NOT_CONNECTED = {
  status: "not_connected",
  secret_saved_at: null,
  server: null,
  channel: null,
  account: null,
  link_code: null,
  web_url: null,
  connected_at: null,
  last_delivered_at: null,
  unreachable_since: null,
};
const SECRET_SAVED = { ...NOT_CONNECTED, secret_saved_at: "2026-12-14T10:00:00Z" };
const CHOSEN = {
  ...SECRET_SAVED,
  server: HOME,
  channel: NETWORK,
  web_url: "http://localhost:3000",
  link_code: "K7F-Q2M",
};
const CONNECTED = {
  ...CHOSEN,
  status: "connected",
  account: CHRIS,
  link_code: null,
  connected_at: "2026-12-14T10:05:00Z",
  last_delivered_at: "2026-12-20T16:50:00Z",
};

function reply(status: number, body: unknown): Response {
  if (body === null) return new Response(null, { status });
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Route = (body: unknown) => Response;

/** Stub `fetch` with one answer per "METHOD path"; anything else is a test error. */
function stubFetch(routes: Record<string, Route>) {
  const mock = vi.fn(async (url: string, init?: RequestInit) => {
    const key = `${init?.method ?? "GET"} ${url}`;
    const route = routes[key];
    if (!route) throw new Error(`Unexpected request: ${key}`);
    return route(init?.body ? JSON.parse(String(init.body)) : undefined);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

function bodiesOf(mock: ReturnType<typeof stubFetch>, key: string): unknown[] {
  return mock.mock.calls
    .filter(([url, init]) => `${init?.method ?? "GET"} ${url}` === key)
    .map(([, init]) => JSON.parse(String(init?.body)));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows a loading state until the connection arrives", () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise<Response>(() => {})),
  );
  render(<DiscordCard />);
  expect(screen.getByText("Loading the Discord connection…")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

it("shows an error when the connection cannot be loaded", async () => {
  stubFetch({ [`GET ${URL}`]: () => reply(500, { detail: "Internal Server Error" }) });
  render(<DiscordCard />);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe("The Discord connection could not be loaded: Internal Server Error");
});

it("shows the three steps while not connected", async () => {
  stubFetch({ [`GET ${URL}`]: () => reply(200, NOT_CONNECTED) });
  render(<DiscordCard />);

  expect(await screen.findByText("Not connected")).toBeTruthy();
  expect(screen.getByText("Nothing is posted to Discord. Alerts reach chat and ntfy as before.")).toBeTruthy();
  expect(screen.getByText("1. Connection secret")).toBeTruthy();
  expect(screen.getByText("2. Server and channel")).toBeTruthy();
  expect(screen.getByText("3. Your Discord account")).toBeTruthy();
  expect(screen.getByText("Pick after step 1")).toBeTruthy();
  expect(screen.getByText("Pick after step 2")).toBeTruthy();
  const check = screen.getByRole("button", { name: "Check secret" }) as HTMLButtonElement;
  expect(check.disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Connection secret"), { target: { value: "token" } });
  expect(check.disabled).toBe(false);
  expect(screen.queryByRole("button", { name: "Disconnect" })).toBeNull();
});

it("connects in three steps: the secret, the only server and channel, then a code and Link", async () => {
  const mock = stubFetch({
    [`GET ${URL}`]: () => reply(200, NOT_CONNECTED),
    [`PUT ${URL}/secret`]: () => reply(200, { state: SECRET_SAVED, servers: [HOME] }),
    [`GET ${URL}/servers/111/channels`]: () => reply(200, { channels: [NETWORK] }),
    [`PUT ${URL}/connection`]: () => reply(200, CHOSEN),
    [`POST ${URL}/link`]: () => reply(200, CONNECTED),
  });
  render(<DiscordCard />);

  fireEvent.change(await screen.findByLabelText("Connection secret"), { target: { value: "  bot-token  " } });
  fireEvent.click(screen.getByRole("button", { name: "Check secret" }));

  expect(await screen.findByText("K7F-Q2M")).toBeTruthy();
  expect(screen.getByText(/Post this code in # network, then press Link/)).toBeTruthy();
  expect(bodiesOf(mock, `PUT ${URL}/secret`)).toEqual([{ secret: "bot-token" }]);
  expect(bodiesOf(mock, `PUT ${URL}/connection`)).toEqual([
    { server_id: "111", channel_id: "211", web_url: window.location.origin },
  ]);
  // The secret is not kept in the form once saved.
  expect((screen.getByLabelText("Connection secret") as HTMLInputElement).value).toBe("");

  fireEvent.click(screen.getByRole("button", { name: "Link" }));

  expect(await screen.findByText("Connected")).toBeTruthy();
  expect(screen.getByText("Only this Discord account can press buttons or chat.")).toBeTruthy();
});

it("lets the owner pick the server and channel when the bot is in several", async () => {
  const mock = stubFetch({
    [`GET ${URL}`]: () => reply(200, NOT_CONNECTED),
    [`PUT ${URL}/secret`]: () => reply(200, { state: SECRET_SAVED, servers: [HOME, CABIN] }),
    [`GET ${URL}/servers/111/channels`]: () => reply(200, { channels: [GENERAL, NETWORK] }),
    [`PUT ${URL}/connection`]: () => reply(200, CHOSEN),
  });
  render(<DiscordCard />);

  fireEvent.change(await screen.findByLabelText("Connection secret"), { target: { value: "bot-token" } });
  fireEvent.click(screen.getByRole("button", { name: "Check secret" }));
  fireEvent.change(await screen.findByLabelText("Server"), { target: { value: "111" } });
  const channel = await screen.findByRole("option", { name: "# network" });
  fireEvent.change(channel.closest("select") as HTMLSelectElement, { target: { value: "211" } });

  expect(await screen.findByRole("button", { name: "Link" })).toBeTruthy();
  expect(bodiesOf(mock, `PUT ${URL}/connection`)).toEqual([
    { server_id: "111", channel_id: "211", web_url: window.location.origin },
  ]);
});

it("says so when Discord rejects the secret", async () => {
  stubFetch({
    [`GET ${URL}`]: () => reply(200, NOT_CONNECTED),
    [`PUT ${URL}/secret`]: () => reply(422, { detail: "Discord did not accept this secret" }),
  });
  render(<DiscordCard />);

  fireEvent.change(await screen.findByLabelText("Connection secret"), { target: { value: "wrong" } });
  fireEvent.click(screen.getByRole("button", { name: "Check secret" }));

  expect((await screen.findByRole("alert")).textContent).toBe("Discord did not accept this secret");
  expect(screen.getByText("Pick after step 1")).toBeTruthy();
});

it("says why Link did not find the code", async () => {
  const detail = "No recent message in #network holds the code K7F-Q2M. Post it there, then Link.";
  stubFetch({
    [`GET ${URL}`]: () => reply(200, CHOSEN),
    [`POST ${URL}/link`]: () => reply(409, { detail }),
  });
  render(<DiscordCard />);

  fireEvent.click(await screen.findByRole("button", { name: "Link" }));

  expect((await screen.findByRole("alert")).textContent).toBe(detail);
});

it("shows the connection with Change, Replace and Disconnect once connected", async () => {
  stubFetch({ [`GET ${URL}`]: () => reply(200, CONNECTED) });
  const { container } = render(<DiscordCard />);

  expect(await screen.findByText("Connected")).toBeTruthy();
  const facts = container.querySelector("dl") as HTMLElement;
  expect(within(facts).getByText("Home")).toBeTruthy();
  expect(within(facts).getByText(/# network/)).toBeTruthy();
  expect(within(facts).getByText(/chris/)).toBeTruthy();
  expect(within(facts).getByText(/Saved .+\. Hidden\./)).toBeTruthy();
  expect(within(facts).getByText(/^Delivered /)).toBeTruthy();
  expect(screen.getByText(/^since /)).toBeTruthy();
  for (const name of ["Change channel", "Change account", "Replace", "Disconnect"]) {
    expect(screen.getByRole("button", { name })).toBeTruthy();
  }
  expect(screen.queryByLabelText("Connection secret")).toBeNull();
});

it("says Discord is not reachable and since when while a period is open", async () => {
  const since = new Date();
  since.setHours(13, 5, 0, 0);
  stubFetch({ [`GET ${URL}`]: () => reply(200, { ...CONNECTED, unreachable_since: since.toISOString() }) });
  render(<DiscordCard />);
  const notice = await screen.findByRole("status");
  expect(notice.textContent).toContain(`Discord has not been reachable since ${clock(since.toISOString())}.`);
  expect(notice.textContent).toContain("Alerts are being held for Discord.");
});

it("shows no unreachable notice while Discord can be reached", async () => {
  stubFetch({ [`GET ${URL}`]: () => reply(200, CONNECTED) });
  render(<DiscordCard />);
  expect(await screen.findByText("Connected")).toBeTruthy();
  expect(screen.queryByRole("status")).toBeNull();
});

it("says nothing was delivered yet before the first message", async () => {
  stubFetch({ [`GET ${URL}`]: () => reply(200, { ...CONNECTED, last_delivered_at: null }) });
  render(<DiscordCard />);
  expect(await screen.findByText("Nothing delivered yet")).toBeTruthy();
});

it("disconnects and reads Not connected", async () => {
  let connected = true;
  const mock = stubFetch({
    [`GET ${URL}`]: () => reply(200, connected ? CONNECTED : NOT_CONNECTED),
    [`DELETE ${URL}`]: () => {
      connected = false;
      return reply(204, null);
    },
  });
  render(<DiscordCard />);

  fireEvent.click(await screen.findByRole("button", { name: "Disconnect" }));

  expect(await screen.findByText("Not connected")).toBeTruthy();
  expect(mock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(true);
});

it("replaces the secret", async () => {
  const mock = stubFetch({
    [`GET ${URL}`]: () => reply(200, CONNECTED),
    [`PUT ${URL}/secret`]: () => reply(200, { state: CONNECTED, servers: [HOME] }),
  });
  render(<DiscordCard />);

  fireEvent.click(await screen.findByRole("button", { name: "Replace" }));
  fireEvent.change(screen.getByLabelText("New connection secret"), { target: { value: "new-token" } });
  fireEvent.click(screen.getByRole("button", { name: "Save secret" }));

  await vi.waitFor(() => expect(screen.queryByLabelText("New connection secret")).toBeNull());
  expect(bodiesOf(mock, `PUT ${URL}/secret`)).toEqual([{ secret: "new-token" }]);
  expect(screen.getByText("Connected")).toBeTruthy();
});

it("changes the channel in the same server", async () => {
  const mock = stubFetch({
    [`GET ${URL}`]: () => reply(200, CONNECTED),
    [`GET ${URL}/servers/111/channels`]: () => reply(200, { channels: [GENERAL, NETWORK] }),
    [`PUT ${URL}/connection`]: () => reply(200, { ...CONNECTED, channel: GENERAL }),
  });
  render(<DiscordCard />);

  fireEvent.click(await screen.findByRole("button", { name: "Change channel" }));
  await screen.findByRole("option", { name: "# general" });
  fireEvent.change(screen.getByLabelText("Channel"), { target: { value: "212" } });

  expect(await screen.findByText(/# general/)).toBeTruthy();
  expect(bodiesOf(mock, `PUT ${URL}/connection`)).toEqual([
    { server_id: "111", channel_id: "212", web_url: window.location.origin },
  ]);
});

it("changes the linked account with a new code and Link", async () => {
  stubFetch({
    [`GET ${URL}`]: () => reply(200, CONNECTED),
    [`PUT ${URL}/connection`]: () => reply(200, { ...CONNECTED, link_code: "P3X-9QD" }),
  });
  render(<DiscordCard />);

  fireEvent.click(await screen.findByRole("button", { name: "Change account" }));

  expect(await screen.findByText("P3X-9QD")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Link" })).toBeTruthy();
});
