import { Link } from "react-router-dom";
import type { ChatSummary } from "../api";

type Props = { text: string; summary: ChatSummary | null };

/** The daily summary in chat (PRD-0002 R45, mock 07): its first words in bold, and a Review
 * button while New devices wait. */
export function SummaryCard({ text, summary }: Props) {
  const title = summary !== null && text.startsWith(summary.title) ? summary.title : null;
  const rest = title === null ? text : text.slice(title.length);
  const waiting = summary?.waiting ?? 0;
  return (
    <div className="bubble">
      {title !== null && <b>{title}</b>}
      {rest}
      {waiting > 0 && (
        <div className="actions">
          <Link className="button" to="/review">
            {waiting === 1 ? "Review 1 device" : `Review ${waiting} devices`}
          </Link>
        </div>
      )}
    </div>
  );
}
