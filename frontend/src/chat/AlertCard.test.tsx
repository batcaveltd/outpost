import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it } from "vitest";
import { AlertCard } from "./AlertCard";

afterEach(cleanup);

it("shows a test alert without device actions or a false-alarm button", () => {
  render(
    <MemoryRouter>
      <AlertCard
        text="Test alert. Outpost reached chat."
        alert={{ id: "a1", kind: "test", deviceId: null, falseAlarmAt: null }}
        onChanged={() => {}}
      />
    </MemoryRouter>,
  );

  expect(screen.getByText("Test alert.")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByRole("link")).toBeNull();
});

it("offers the false-alarm button on a Down alert", () => {
  render(
    <MemoryRouter>
      <AlertCard
        text="Office printer is down. It stopped answering at 6:49 PM."
        alert={{ id: "a2", kind: "down", deviceId: "d1", falseAlarmAt: null }}
        onChanged={() => {}}
      />
    </MemoryRouter>,
  );

  expect(screen.getByRole("button", { name: "False alarm" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open device" })).toBeTruthy();
});
