import { clock, when } from "../format";

type Props = { since: string; now?: Date };

function sameDay(a: Date, b: Date): boolean {
  return a.toDateString() === b.toDateString();
}

/** The notice that Discord cannot be reached and since when (R50, mock 05). */
export function DiscordUnreachable({ since, now = new Date() }: Props) {
  const at = sameDay(new Date(since), now) ? clock(since) : when(since, now);
  return (
    <p className="notice warn" role="status">
      <b>Discord has not been reachable since {at}.</b> Alerts are being held for Discord. They still appear in chat
      here.
    </p>
  );
}
