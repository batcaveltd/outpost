import { NavLink } from "react-router-dom";

type Props = { onSignOut: () => void };

const linkClass = ({ isActive }: { isActive: boolean }) => (isActive ? "on" : "");

/** The app header. Network is the only module in release 1 (R63); the label does not open a list. */
export function Header({ onSignOut }: Props) {
  return (
    <header className="top">
      <span className="brand">Outpost</span>
      <span className="module">
        Module: <b>Network</b>
      </span>
      <nav className="main" aria-label="Network">
        <NavLink to="/" end className={linkClass}>
          Overview
        </NavLink>
        <NavLink to="/settings" className={linkClass}>
          Settings
        </NavLink>
      </nav>
      <span className="header-end">
        <button type="button" onClick={onSignOut}>
          Sign out
        </button>
      </span>
    </header>
  );
}
