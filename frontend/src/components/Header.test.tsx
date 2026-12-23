import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import { Header } from "./Header";

afterEach(cleanup);

function renderAt(path: string, onSignOut = () => {}) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Header onSignOut={onSignOut} />
    </MemoryRouter>,
  );
}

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
  expect(links.map((link) => link.textContent)).toEqual(["Overview", "Settings"]);
});

it("marks the current page", () => {
  renderAt("/settings");
  expect(screen.getByRole("link", { name: "Settings" }).className).toBe("on");
  expect(screen.getByRole("link", { name: "Overview" }).className).toBe("");
});

it("signs out", () => {
  const onSignOut = vi.fn();
  renderAt("/", onSignOut);
  fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
  expect(onSignOut).toHaveBeenCalledOnce();
});
