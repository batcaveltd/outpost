import { type FormEvent, useState } from "react";

export const PROMPT = "Ask about your network, or say what to change";

type Props = { sending: boolean; onSend: (text: string) => Promise<boolean> };

/** Where Chris types a question or a command. */
export function Composer({ sending, onSend }: Props) {
  const [text, setText] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = text.trim();
    if (trimmed === "") return;
    if (await onSend(trimmed)) setText("");
  }

  return (
    <form className="composer" onSubmit={submit}>
      <input
        type="text"
        aria-label={PROMPT}
        placeholder={PROMPT}
        value={text}
        maxLength={2000}
        onChange={(event) => setText(event.target.value)}
      />
      <button type="submit" className="primary" disabled={sending || text.trim() === ""}>
        Send
      </button>
    </form>
  );
}
