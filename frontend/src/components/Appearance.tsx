import { useState } from "react";
import { isLight, setLight } from "../theme";

/** Applies at once and is kept in this browser, so it is not part of the settings form. */
export function Appearance() {
  const [light, setLightState] = useState(isLight);

  function change(next: boolean) {
    setLight(next);
    setLightState(next);
  }

  return (
    <section className="card" aria-labelledby="s-appearance">
      <h2 id="s-appearance">Appearance</h2>
      <label className="toggle">
        <input type="checkbox" checked={light} onChange={(e) => change(e.target.checked)} />
        Light mode
      </label>
      <p className="small muted">Off: Outpost is dark. This changes right away, and only in this browser.</p>
    </section>
  );
}
