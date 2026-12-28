import { useEffect, useState } from "react";
import {
  disconnectDiscord,
  type DiscordNamed,
  type DiscordState,
  getDiscord,
  getDiscordChannels,
  linkDiscordAccount,
  messageOf,
  saveDiscordConnection,
  saveDiscordSecret,
} from "../api";
import { shortDate, when } from "../format";
import { DiscordUnreachable } from "./DiscordUnreachable";

type View = { kind: "loading" } | { kind: "failed"; message: string } | { kind: "ready"; state: DiscordState };
type Mode = "view" | "channel" | "replace";

/**
 * The Discord card on Settings (R1 to R3, R6, mock 05). Not connected, it walks through three
 * steps: check the secret, pick the server and channel, then post a one-time code in the
 * channel and press Link. Connected, it shows the connection with Change, Replace and Disconnect.
 */
export function DiscordCard() {
  const [view, setView] = useState<View>({ kind: "loading" });
  const [mode, setMode] = useState<Mode>("view");
  const [secret, setSecret] = useState("");
  const [servers, setServers] = useState<DiscordNamed[] | null>(null);
  const [serverId, setServerId] = useState("");
  const [channels, setChannels] = useState<DiscordNamed[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getDiscord()
      .then((state) => live && setView({ kind: "ready", state }))
      .catch((cause: unknown) => live && setView({ kind: "failed", message: messageOf(cause) }));
    return () => {
      live = false;
    };
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (cause: unknown) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  function show(state: DiscordState) {
    setView({ kind: "ready", state });
  }

  /** Pick the channel; the reply carries a new code for Link. */
  async function chooseChannel(server: string, channel: string) {
    show(await saveDiscordConnection(server, channel, window.location.origin));
    setMode("view");
  }

  /** Load a server's channels. While connecting, a server with one channel picks it. */
  async function chooseServer(id: string, connecting: boolean) {
    setServerId(id);
    setChannels(null);
    if (id === "") return;
    const found = await getDiscordChannels(id);
    setChannels(found);
    if (connecting && found.length === 1) await chooseChannel(id, found[0].id);
  }

  const checkSecret = () =>
    run(async () => {
      const saved = await saveDiscordSecret(secret.trim());
      setSecret("");
      show(saved.state);
      setServers(saved.servers);
      setMode("view");
      if (saved.state.status !== "connected" && saved.servers.length === 1) {
        await chooseServer(saved.servers[0].id, true);
      }
    });

  const link = () => run(async () => show(await linkDiscordAccount()));

  const disconnect = () =>
    run(async () => {
      await disconnectDiscord();
      setServers(null);
      setChannels(null);
      setServerId("");
      setMode("view");
      show(await getDiscord());
    });

  if (view.kind === "loading") {
    return (
      <section className="card" aria-labelledby="s-discord" aria-busy="true">
        <h2 id="s-discord">Discord</h2>
        <p className="muted">Loading the Discord connection…</p>
      </section>
    );
  }
  if (view.kind === "failed") {
    return (
      <section className="card" aria-labelledby="s-discord">
        <h2 id="s-discord">Discord</h2>
        <p role="alert">The Discord connection could not be loaded: {view.message}</p>
      </section>
    );
  }

  const state = view.state;
  const errorLine = error && <p role="alert">{error}</p>;

  const channelPicker = (server: string) => (
    <select
      aria-label="Channel"
      value={state.channel !== null && state.server?.id === server ? state.channel.id : ""}
      disabled={busy || channels === null}
      onChange={(e) => {
        const channel = e.target.value;
        if (channel !== "") void run(() => chooseChannel(server, channel));
      }}
    >
      <option value="">{channels === null ? "Loading channels…" : "Choose a channel"}</option>
      {channels?.map((c) => (
        <option key={c.id} value={c.id}>
          # {c.name}
        </option>
      ))}
    </select>
  );

  const linkStep = state.linkCode !== null && state.channel !== null && (
    <div className="field">
      <span className="small">
        Post this code in # {state.channel.name}, then press Link: <b className="mono">{state.linkCode}</b>
      </span>
      <button type="button" disabled={busy} onClick={link}>
        Link
      </button>
    </div>
  );

  const secretInput = (label: string) => (
    <input
      type="password"
      aria-label={label}
      autoComplete="off"
      placeholder="Paste it here. Stored on this machine, not shown again."
      value={secret}
      onChange={(e) => setSecret(e.target.value)}
    />
  );

  if (state.status === "connected" && state.server && state.channel && state.account) {
    const server = state.server;
    return (
      <section className="card" aria-labelledby="s-discord">
        <div className="title-row">
          <h2 id="s-discord">Discord</h2>
          <span className="badge connected">Connected</span>
          {state.connectedAt && <span className="small muted">since {shortDate(state.connectedAt)}</span>}
        </div>
        {state.unreachableSince !== null && <DiscordUnreachable since={state.unreachableSince} />}
        <dl className="facts">
          <dt>Server</dt>
          <dd>{server.name}</dd>
          <dt>Channel</dt>
          <dd>
            # {state.channel.name}{" "}
            <button
              type="button"
              className="link"
              aria-label="Change channel"
              disabled={busy}
              onClick={() => {
                setMode("channel");
                void run(() => chooseServer(server.id, false));
              }}
            >
              Change
            </button>
            {mode === "channel" && <div>{channelPicker(server.id)}</div>}
          </dd>
          <dt>Your account</dt>
          <dd>
            {state.account.name}{" "}
            <button
              type="button"
              className="link"
              aria-label="Change account"
              disabled={busy}
              onClick={() => {
                const channel = state.channel;
                if (channel) void run(() => chooseChannel(server.id, channel.id));
              }}
            >
              Change
            </button>
            <div className="small muted">Only this Discord account can press buttons or chat.</div>
            {linkStep}
          </dd>
          <dt>Connection secret</dt>
          <dd>
            Saved {state.secretSavedAt ? shortDate(state.secretSavedAt) : ""}. Hidden.{" "}
            <button type="button" className="link" disabled={busy} onClick={() => setMode("replace")}>
              Replace
            </button>
            {mode === "replace" && (
              <div className="field">
                {secretInput("New connection secret")}
                <div className="actions">
                  <button type="button" disabled={busy || secret.trim() === ""} onClick={checkSecret}>
                    Save secret
                  </button>
                  <button
                    type="button"
                    className="link"
                    onClick={() => {
                      setSecret("");
                      setMode("view");
                    }}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            )}
          </dd>
          <dt>Last message</dt>
          <dd>{state.lastDeliveredAt ? `Delivered ${when(state.lastDeliveredAt)}` : "Nothing delivered yet"}</dd>
        </dl>
        <p className="small muted">
          Outpost posts and reads in this one channel only. It sends no direct messages. This site still answers only on
          the home network.
        </p>
        {errorLine}
        <button type="button" disabled={busy} onClick={disconnect}>
          Disconnect
        </button>
      </section>
    );
  }

  let step2;
  if (servers !== null) {
    step2 = (
      <>
        <select
          aria-label="Server"
          value={serverId}
          disabled={busy}
          onChange={(e) => {
            const id = e.target.value;
            void run(() => chooseServer(id, true));
          }}
        >
          <option value="">Choose a server</option>
          {servers.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
        {serverId !== "" && channelPicker(serverId)}
      </>
    );
  } else if (state.server && state.channel) {
    step2 = (
      <span>
        {state.server.name}, # {state.channel.name}
      </span>
    );
  } else {
    step2 = (
      <span className="small muted">
        {state.secretSavedAt ? "Check the secret again to pick a server." : "Pick after step 1"}
      </span>
    );
  }

  return (
    <section className="card" aria-labelledby="s-discord">
      <div className="title-row">
        <h2 id="s-discord">Discord</h2>
        <span className="badge not_connected">Not connected</span>
      </div>
      <p className="notice small">Nothing is posted to Discord. Alerts reach chat and ntfy as before.</p>
      <div className="steps">
        <div className="field">
          <span className="label">1. Connection secret</span>
          {state.secretSavedAt && (
            <span className="small muted">Saved {shortDate(state.secretSavedAt)}. Hidden.</span>
          )}
          {secretInput("Connection secret")}
          <button type="button" disabled={busy || secret.trim() === ""} onClick={checkSecret}>
            Check secret
          </button>
        </div>
        <div className="field">
          <span className="label">2. Server and channel</span>
          {step2}
        </div>
        <div className="field">
          <span className="label">3. Your Discord account</span>
          {linkStep || <span className="small muted">Pick after step 2</span>}
        </div>
      </div>
      {errorLine}
    </section>
  );
}
