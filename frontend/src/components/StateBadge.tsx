import type { DeviceState, ReviewState } from "../api";

type Props = { state: DeviceState | ReviewState | "still_down" };

const BADGES: Record<Props["state"], { mark: string; word: string }> = {
  up: { mark: "●", word: "Up" },
  down: { mark: "▼", word: "Down" },
  still_down: { mark: "▼", word: "Still down" },
  online: { mark: "○", word: "Online" },
  away: { mark: "□", word: "Away" },
  new: { mark: "◆", word: "New" },
  not_recognized: { mark: "?", word: "Not recognized" },
  kept: { mark: "✓", word: "Kept" },
};

/** A state as a word with a mark, never colour alone (D11). */
export function StateBadge({ state }: Props) {
  const badge = BADGES[state];
  return (
    <span className={`badge ${state}`}>
      <span aria-hidden="true">{badge.mark}</span> {badge.word}
    </span>
  );
}
