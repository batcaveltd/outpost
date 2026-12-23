import type { ReactNode } from "react";
import { ChatPanel } from "./ChatPanel";

/** A working screen with the chat panel beside it; the screen alone when chat is off. */
export function WithChat({ children }: { children: ReactNode }) {
  return (
    <div className="shell">
      {children}
      <ChatPanel />
    </div>
  );
}
