import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { Composer } from "./Composer";
import { MessageItem } from "./MessageItem";
import type { Chat } from "./useChat";

/** The history and the composer, shared by the panel and the full page. */
export function ChatView({ chat }: { chat: Chat }) {
  const end = useRef<HTMLDivElement>(null);
  const count = chat.state.status === "ready" ? chat.state.messages.length : 0;

  useEffect(() => {
    end.current?.scrollIntoView?.({ block: "end" });
  }, [count]);

  const { state } = chat;
  if (state.status === "off") {
    return (
      <div className="msgs">
        <p className="muted">
          Chat is off. Turn it on in <Link to="/settings">Settings</Link>. Every other screen works without it.
        </p>
      </div>
    );
  }
  return (
    <>
      <div className="msgs">
        {state.status === "loading" ? (
          <p className="muted" role="status">
            Loading…
          </p>
        ) : state.status === "error" ? (
          <p role="alert">Chat could not be loaded: {state.error}</p>
        ) : state.messages.length === 0 ? (
          <p className="muted">No messages yet. Alerts appear here as they are sent.</p>
        ) : (
          <ol className="thread" aria-label="Chat messages">
            {state.messages.map((message) => (
              <MessageItem
                key={message.id}
                message={message}
                onChanged={chat.reload}
                onPick={chat.pick}
                onUndo={chat.undo}
              />
            ))}
          </ol>
        )}
        {chat.sending && (
          <p className="muted small" role="status">
            Looking at the records…
          </p>
        )}
        {chat.problem && <p role="alert">{chat.problem}</p>}
        <div ref={end} />
      </div>
      <Composer sending={chat.sending} onSend={chat.send} />
    </>
  );
}
