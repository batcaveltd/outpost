import { useState } from "react";
import { messageOf, sendTestAlert, type TestAlert } from "../api";

type State =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; note: string }
  | { kind: "failed"; message: string };

/** "Chat: sent. Discord: posted to # network. ntfy: off." (mock 05). */
function resultLine(results: TestAlert["results"]): string {
  return `Chat: ${results.chat.text}. Discord: ${results.discord.text}. ntfy: ${results.ntfy.text}.`;
}

/** Send test (R55, R18): a test alert to chat, ntfy and the Discord channel, with the result at each. */
export function SendTest() {
  const [state, setState] = useState<State>({ kind: "idle" });

  async function send() {
    setState({ kind: "sending" });
    try {
      const alert = await sendTestAlert();
      setState({ kind: "sent", note: resultLine(alert.results) });
    } catch (cause: unknown) {
      setState({ kind: "failed", message: messageOf(cause) });
    }
  }

  return (
    <div className="field">
      <span className="label">Send a test alert</span>
      <button type="button" style={{ alignSelf: "flex-start" }} disabled={state.kind === "sending"} onClick={send}>
        {state.kind === "sending" ? "Sending…" : "Send test"}
      </button>
      {state.kind === "sent" && (
        <span className="small" role="status">
          {state.note}
        </span>
      )}
      {state.kind === "failed" && (
        <span className="small" role="alert">
          The test alert was not sent: {state.message}
        </span>
      )}
    </div>
  );
}
