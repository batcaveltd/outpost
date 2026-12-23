import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { NetworkSettings } from "../api";
import { Settings } from "./Settings";

const DEFAULTS: NetworkSettings = {
  network_range: null,
  check_interval_seconds: 60,
  down_after_minutes: 3,
  repeated_outage_limit: 3,
  watch_new_devices: false,
  alert_on_not_recognized_rejoin: true,
  phone_notifications: true,
  ntfy_topic_url: null,
  quiet_hours: null,
  chat_enabled: true,
  retention_months: 12,
};

const NEVER_CHANGED = Object.fromEntries(Object.keys(DEFAULTS).map((key) => [key, null]));

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function read(values: Partial<NetworkSettings> = {}) {
  return { values: { ...DEFAULTS, ...values }, changed_at: NEVER_CHANGED };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("shows a loading state until the settings arrive", () => {
  vi.stubGlobal("fetch", vi.fn(() => new Promise<Response>(() => {})));
  render(<Settings />);
  expect(screen.getByRole("status").textContent).toBe("Loading settings…");
  expect(screen.queryByRole("button", { name: "Save settings" })).toBeNull();
});

it("shows an error when the settings cannot be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(500, { detail: "Internal Server Error" })));
  render(<Settings />);
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Settings could not be loaded");
  expect(alert.textContent).toContain("Internal Server Error");
});

it("shows every setting with its value", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(200, read({ quiet_hours: { start: "23:00:00", end: "07:00:00" } }))));
  render(<Settings />);
  expect(((await screen.findByLabelText("Keep history for")) as HTMLInputElement).value).toBe("12");
  expect((screen.getByLabelText("Check every") as HTMLInputElement).value).toBe("60");
  expect((screen.getByLabelText("Down after") as HTMLInputElement).value).toBe("3");
  expect((screen.getByLabelText("Repeated outages") as HTMLInputElement).value).toBe("3");
  expect((screen.getByLabelText("Network range") as HTMLInputElement).value).toBe("");
  expect((screen.getByLabelText("Watch new devices before I name them") as HTMLInputElement).checked).toBe(false);
  expect(
    (screen.getByLabelText("Alert me each time a device I did not recognize rejoins") as HTMLInputElement).checked,
  ).toBe(true);
  expect((screen.getByLabelText("A notification on my phone") as HTMLInputElement).checked).toBe(true);
  expect((screen.getByLabelText("Chat is on") as HTMLInputElement).checked).toBe(true);
  expect((screen.getByLabelText("Quiet hours") as HTMLInputElement).checked).toBe(true);
  expect((screen.getByLabelText("From") as HTMLInputElement).value).toBe("23:00");
  expect((screen.getByLabelText("to") as HTMLInputElement).value).toBe("07:00");
});

it("saves a change and says it was saved", async () => {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "PUT" ? reply(200, read({ retention_months: 6 })) : reply(200, read()),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Settings />);

  fireEvent.change(await screen.findByLabelText("Keep history for"), { target: { value: "6" } });
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

  expect((await screen.findByRole("status")).textContent).toBe("Settings saved.");
  const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(put?.[0]).toBe("/api/v1/network/settings");
  const body: unknown = JSON.parse(String(put?.[1]?.body));
  expect(body).toEqual({ ...DEFAULTS, retention_months: 6 });
  expect((screen.getByLabelText("Keep history for") as HTMLInputElement).value).toBe("6");
});

it("lists the API's reasons when a value is rejected", async () => {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "PUT"
      ? reply(422, {
          detail: [
            { loc: ["body", "retention_months"], msg: "Input should be greater than or equal to 1", type: "x" },
          ],
        })
      : reply(200, read()),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Settings />);

  fireEvent.change(await screen.findByLabelText("Keep history for"), { target: { value: "0" } });
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain("Settings were not saved");
  expect(within(alert).getByText("retention_months: Input should be greater than or equal to 1")).toBeTruthy();
  expect(screen.queryByText("Settings saved.")).toBeNull();
});

it("sends a blank number as typed so the API can name the field", async () => {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    init?.method === "PUT" ? reply(422, { detail: [] }) : reply(200, read()),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Settings />);

  fireEvent.change(await screen.findByLabelText("Down after"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));

  await screen.findByRole("alert");
  const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
  const body: unknown = JSON.parse(String(put?.[1]?.body));
  expect(body).toMatchObject({ down_after_minutes: "" });
});

it("changes the password from Settings", async () => {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) =>
    url === "/api/v1/auth/password" && init?.method === "PUT" ? new Response(null, { status: 204 }) : reply(200, read()),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<Settings />);

  const form = await screen.findByRole("form", { name: "Change password" });
  fireEvent.change(within(form).getByLabelText("Current password"), { target: { value: "old password" } });
  fireEvent.change(within(form).getByLabelText("New password"), { target: { value: "new password!" } });
  fireEvent.click(within(form).getByRole("button", { name: "Change password" }));

  expect((await within(form).findByRole("status")).textContent).toContain("Password changed.");
  const put = fetchMock.mock.calls.find(([url]) => url === "/api/v1/auth/password");
  expect(JSON.parse(String(put?.[1]?.body))).toEqual({
    current_password: "old password",
    new_password: "new password!",
  });
});

it("says so when the current password is wrong", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url === "/api/v1/auth/password" ? reply(403, { detail: "The current password is wrong" }) : reply(200, read()),
    ),
  );
  render(<Settings />);

  const form = await screen.findByRole("form", { name: "Change password" });
  fireEvent.change(within(form).getByLabelText("Current password"), { target: { value: "nope" } });
  fireEvent.change(within(form).getByLabelText("New password"), { target: { value: "new password!" } });
  fireEvent.click(within(form).getByRole("button", { name: "Change password" }));

  expect((await within(form).findByRole("alert")).textContent).toBe("The current password is not right.");
});
