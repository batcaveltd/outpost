import { useState } from "react";
import { messageOf, sendTestAlert } from "../api";

type State =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "sent"; note: string }
  | { kind: "failed"; message: string };

/** Send test (R55): a test alert to chat and to the notification channel, with what happened. */
export function SendTest() {
  const [state, setState] = useState<State>({ kind: "idle" });

  async function send() {
    setState({ kind: "sending" });
    try {
      const alert = await sendTestAlert();
      const note =
        alert.channelPostedAt !== null
          ? "Test alert sent to chat and to your phone."
          : `Test alert sent to chat. ${alert.channelNote ?? "It was not posted to your phone."}`;
      setState({ kind: "sent", note });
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
