import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./App";

function reply(status: number, body: unknown): Response {
  return new Response(body === null ? null : JSON.stringify(body), { status });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("asks for a password at first start and moves on once it is set", async () => {
  let passwordSet = false;
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url === "/api/v1/auth/password" && init?.method === "POST") {
      passwordSet = true;
      return reply(204, null);
    }
    return reply(200, { password_set: passwordSet, signed_in: passwordSet });
  });
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  fireEvent.change(await screen.findByLabelText("New password"), { target: { value: "long enough" } });
  fireEvent.change(screen.getByLabelText("Repeat password"), { target: { value: "long enough" } });
  fireEvent.click(screen.getByRole("button", { name: "Set password" }));

  // The overview's heading names the module, as in mock 01.
  expect(await screen.findByRole("heading", { name: "Network" })).toBeTruthy();
  const post = fetchMock.mock.calls.find(([url]) => url === "/api/v1/auth/password");
  expect(JSON.parse(String(post?.[1]?.body))).toEqual({ password: "long enough" });
});

it("refuses two different first passwords without calling the API", async () => {
  const fetchMock = vi.fn(async () => reply(200, { password_set: false, signed_in: false }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);

  fireEvent.change(await screen.findByLabelText("New password"), { target: { value: "long enough" } });
  fireEvent.change(screen.getByLabelText("Repeat password"), { target: { value: "long enough!" } });
  fireEvent.click(screen.getByRole("button", { name: "Set password" }));

  expect((await screen.findByRole("alert")).textContent).toBe("The two passwords are different.");
  expect(fetchMock).toHaveBeenCalledTimes(1);
});

it("signs in and shows the header", async () => {
  let signedIn = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/v1/auth/sign-in") {
        signedIn = true;
        return reply(204, null);
      }
      return reply(200, { password_set: true, signed_in: signedIn });
    }),
  );
  render(<App />);

  fireEvent.change(await screen.findByLabelText("Password"), { target: { value: "outpost-dev" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

  const header = await screen.findByRole("banner");
  expect(within(header).getByRole("link", { name: "Settings" })).toBeTruthy();
});

it("says so when the password is wrong", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) =>
      url === "/api/v1/auth/sign-in"
        ? reply(401, { detail: "Wrong password" })
        : reply(200, { password_set: true, signed_in: false }),
    ),
  );
  render(<App />);

  fireEvent.change(await screen.findByLabelText("Password"), { target: { value: "wrong" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

  expect((await screen.findByRole("alert")).textContent).toBe("That password is not right.");
});

it("says so when the API cannot be reached", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => reply(403, { detail: "This site answers only on the home network" })));
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain("This site answers only on the home network");
});
