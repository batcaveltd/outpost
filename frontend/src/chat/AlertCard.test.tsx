import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, expect, it, vi } from "vitest";
import type { AlertHandled } from "../api";
import { clock } from "../format";
import { AlertCard } from "./AlertCard";

afterEach(cleanup);

const KEPT_AT = "2026-12-23T10:16:00Z";

function handled(undo: { available: boolean; reason: string | null }): AlertHandled {
  return { activityId: "e1", at: KEPT_AT, text: "Kept as Porch light plug, not watched.", undo };
}

it("shows a test alert without device actions or a false-alarm button", () => {
  render(
    <MemoryRouter>
      <AlertCard
        text="Test alert. Outpost reached chat."
        alert={{ id: "a1", kind: "test", deviceId: null, falseAlarmAt: null, handled: null }}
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
        alert={{ id: "a2", kind: "down", deviceId: "d1", falseAlarmAt: null, handled: null }}
        onChanged={() => {}}
      />
    </MemoryRouter>,
  );

  expect(screen.getByRole("button", { name: "False alarm" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Open device" })).toBeTruthy();
  expect(screen.queryByText(/Changed from Discord/)).toBeNull();
});

it("says an alert was handled from Discord, and when, with Undo", async () => {
  const onUndo = vi.fn(async () => {});
  const onChanged = vi.fn();
  render(
    <MemoryRouter>
      <AlertCard
        text="A new device joined. Maker: TP-Link. It reports itself as HS103, at 192.168.1.88."
        alert={{
          id: "a3",
          kind: "new_device",
          deviceId: "d2",
          falseAlarmAt: null,
          handled: handled({ available: true, reason: null }),
        }}
        onChanged={onChanged}
        onUndo={onUndo}
      />
    </MemoryRouter>,
  );

  expect(
    screen.getByText(`Kept as Porch light plug, not watched. Changed from Discord at ${clock(KEPT_AT)}.`, {
      exact: false,
    }),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Undo" }));

  await waitFor(() => expect(onUndo).toHaveBeenCalledWith("e1"));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
});

it("says why Undo is no longer available on an alert handled from Discord", () => {
  const reason = "Undo is no longer available: the review state changed again.";
  render(
    <MemoryRouter>
      <AlertCard
        text="A new device joined."
        alert={{
          id: "a4",
          kind: "new_device",
          deviceId: "d2",
          falseAlarmAt: null,
          handled: handled({ available: false, reason }),
        }}
        onChanged={() => {}}
        onUndo={async () => {}}
      />
    </MemoryRouter>,
  );

  expect(screen.getByText(reason)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Undo" })).toBeNull();
});
