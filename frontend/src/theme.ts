/** Dark is the default. Light is used only when it was chosen in Settings, and only in that browser. */
const KEY = "outpost-theme";

export function isLight(): boolean {
  try {
    return localStorage.getItem(KEY) === "light";
  } catch {
    return false; // storage is blocked in this browser
  }
}

/** Colour the page as chosen. Called once before the app is drawn. */
export function applyTheme(light = isLight()): void {
  const scheme = light ? "light" : "dark";
  document.documentElement.dataset.theme = scheme;
  document.querySelector('meta[name="color-scheme"]')?.setAttribute("content", scheme);
}

export function setLight(light: boolean): void {
  applyTheme(light);
  try {
    if (light) localStorage.setItem(KEY, "light");
    else localStorage.removeItem(KEY);
  } catch {
    // The choice then lasts until the page is reloaded.
  }
}
