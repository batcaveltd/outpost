import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { type AuthState, getAuthState, messageOf, signOut } from "./api";
import { Header } from "./components/Header";
import { Overview } from "./pages/Overview";
import { SetPassword } from "./pages/SetPassword";
import { Settings } from "./pages/Settings";
import { SignIn } from "./pages/SignIn";

export function App() {
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    getAuthState()
      .then(setAuth)
      .catch((cause: unknown) => setError(messageOf(cause)));
  }, []);

  useEffect(load, [load]);

  async function handleSignOut() {
    try {
      await signOut();
    } finally {
      load();
    }
  }

  if (error) {
    return (
      <main className="gate">
        <p role="alert">Outpost is not reachable: {error}</p>
        <button type="button" onClick={load}>
          Try again
        </button>
      </main>
    );
  }
  if (!auth) {
    return (
      <main className="gate">
        <p className="muted" role="status">
          Loading…
        </p>
      </main>
    );
  }
  if (!auth.passwordSet) return <SetPassword onDone={load} />;
  if (!auth.signedIn) return <SignIn onSignedIn={load} />;

  return (
    <BrowserRouter>
      <Header onSignOut={handleSignOut} />
      <Routes>
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Overview />} />
      </Routes>
    </BrowserRouter>
  );
}
