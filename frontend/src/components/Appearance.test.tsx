import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { applyTheme } from "../theme";
import { Appearance } from "./Appearance";

const theme = () => document.documentElement.dataset.theme;
const toggle = () => screen.getByLabelText("Light mode") as HTMLInputElement;

// jsdom's storage depends on the Node version, so the tests bring their own.
beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => kept.set(key, value),
    removeItem: (key: string) => kept.delete(key),
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("is dark until light mode is chosen", () => {
  applyTheme();
  render(<Appearance />);
  expect(theme()).toBe("dark");
  expect(toggle().checked).toBe(false);
});

it("turns light at once and stays light on the next visit", () => {
  render(<Appearance />);
  fireEvent.click(toggle());
  expect(theme()).toBe("light");
  cleanup();
  applyTheme();
  render(<Appearance />);
  expect(theme()).toBe("light");
  expect(toggle().checked).toBe(true);
});

it("goes back to dark when it is turned off", () => {
  render(<Appearance />);
  fireEvent.click(toggle());
  fireEvent.click(toggle());
  applyTheme();
  expect(theme()).toBe("dark");
});

it("stays dark when the browser blocks storage", () => {
  vi.stubGlobal("localStorage", {
    getItem: () => {
      throw new Error("blocked");
    },
  });
  applyTheme();
  expect(theme()).toBe("dark");
});
