import { useCallback, useEffect, useState } from "react";
import {
  type ChatMessage,
  isChatOff,
  listMessages,
  messageOf,
  pickMatch,
  sendMessage,
  undoChange,
} from "../api";

export const POLL_MS = 5000;

export type ChatState =
  | { status: "loading" }
  | { status: "off" }
  | { status: "error"; error: string }
  | { status: "ready"; messages: ChatMessage[] };

export type Chat = {
  state: ChatState;
  /** Why the last question or action failed, such as the model being unreachable (R50). */
  problem: string | null;
  sending: boolean;
  send: (text: string) => Promise<boolean>;
  pick: (messageId: string, deviceId: string) => Promise<void>;
  undo: (activityId: string) => Promise<void>;
  reload: () => void;
};

/** Chat's history, polled so alerts appear as they are sent (R42), and its actions. */
export function useChat(): Chat {
  const [state, setState] = useState<ChatState>({ status: "loading" });
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const reload = useCallback(() => {
    listMessages()
      .then((messages) => setState({ status: "ready", messages }))
      .catch((cause: unknown) =>
        setState(isChatOff(cause) ? { status: "off" } : { status: "error", error: messageOf(cause) }),
      );
  }, []);

  useEffect(() => {
    reload();
    const timer = window.setInterval(reload, POLL_MS);
    return () => window.clearInterval(timer);
  }, [reload]);

  const act = useCallback(
    async (action: () => Promise<unknown>): Promise<boolean> => {
      setProblem(null);
      try {
        await action();
        return true;
      } catch (cause: unknown) {
        if (isChatOff(cause)) setState({ status: "off" });
        else setProblem(messageOf(cause));
        return false;
      } finally {
        reload();
      }
    },
    [reload],
  );

  const send = useCallback(
    async (text: string) => {
      setSending(true);
      try {
        return await act(() => sendMessage(text));
      } finally {
        setSending(false);
      }
    },
    [act],
  );

  const pick = useCallback(
    async (messageId: string, deviceId: string) => {
      await act(() => pickMatch(messageId, deviceId));
    },
    [act],
  );

  const undo = useCallback(
    async (activityId: string) => {
      await act(() => undoChange(activityId, "chat"));
    },
    [act],
  );

  return { state, problem, sending, send, pick, undo, reload };
}
