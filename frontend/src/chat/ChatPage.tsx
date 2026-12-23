import { ChatView } from "./ChatView";
import { useChat } from "./useChat";

/** Chat as a full page that fits a phone screen (R41, mock 04). */
export function ChatPage() {
  const chat = useChat();
  return (
    <main className="chatpage" aria-label="Chat">
      <ChatView chat={chat} />
    </main>
  );
}
