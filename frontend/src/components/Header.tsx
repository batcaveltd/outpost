import { useState } from "react";
import { NavLink } from "react-router-dom";
import { DiscordUnreachable } from "./DiscordUnreachable";
import { Logo } from "./Logo";
import { MonitorStatus } from "./MonitorStatus";

type Props = { onSignOut: () => void; monitorRefresh?: number };

const linkClass = ({ isActive }: { isActive: boolean }) => (isActive ? "on" : "");

/** The app header. Network is the only module in release 1 (R63); the label does not open a list.
 * Under it, a notice while Discord cannot be reached (PRD-0002 R50). */
export function Header({ onSignOut, monitorRefresh = 0 }: Props) {
  const [unreachableSince, setUnreachableSince] = useState<string | null>(null);
  return (
    <>
      <header className="top">
        <span className="brand">
          <Logo size={26} />
          Outpost
        </span>
        <span className="module">
          Module: <b>Network</b>
        </span>
        <nav className="main" aria-label="Network">
          <NavLink to="/" end className={linkClass}>
            Overview
          </NavLink>
          <NavLink to="/devices" className={linkClass}>
            Devices
          </NavLink>
          <NavLink to="/review" className={linkClass}>
            Review
          </NavLink>
          <NavLink to="/chat" className={linkClass}>
            Chat
          </NavLink>
          <NavLink to="/activity" className={linkClass}>
            Activity
          </NavLink>
          <NavLink to="/settings" className={linkClass}>
            Settings
          </NavLink>
        </nav>
        <span className="header-end">
          <MonitorStatus
            refresh={monitorRefresh}
            onStatus={(status) => setUnreachableSince(status.discordUnreachableSince)}
          />
          <button type="button" onClick={onSignOut}>
            Sign out
          </button>
        </span>
      </header>
      {unreachableSince !== null && (
        <div className="under-header">
          <DiscordUnreachable since={unreachableSince} />
        </div>
      )}
    </>
  );
}
