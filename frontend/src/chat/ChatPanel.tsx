import { Link } from "react-router-dom";
import { ChatView } from "./ChatView";
import { useChat } from "./useChat";

/** Chat beside the Overview, Device and Review screens (R41). Hidden while chat is off (R64). */
export function ChatPanel() {
  const chat = useChat();
  if (chat.state.status === "off") return null;
  return (
    <aside className="chat" aria-label="Chat">
      <div className="chathead">
        <span>Chat</span>
        <Link to="/chat" className="small">
          Open full page
        </Link>
      </div>
      <ChatView chat={chat} />
    </aside>
  );
}
