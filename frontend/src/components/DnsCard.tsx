import { useState } from "react";
import { Link } from "react-router-dom";
import { type Dns, type DnsQuestion, messageOf, muteDns } from "../api";
import { clock, duration, minutesSince, sinceWhen } from "../format";
import { ago } from "./MonitorStatus";

const WORDS: Record<Dns["state"], { mark: string; text: string; tone: string }> = {
  waiting: { mark: "…", text: "Waiting for the first check", tone: "muted" },
  working: { mark: "✓", text: "Working", tone: "ok" },
  internet_failing: { mark: "!", text: "Internet names not working", tone: "warn" },
  not_answering: { mark: "✕", text: "Not answering", tone: "error" },
  no_data: { mark: "–", text: "No data", tone: "muted" },
};

function Answer({ question }: { question: DnsQuestion }) {
  if (question.milliseconds !== null) return <span className="tone-ok">✓ {question.milliseconds} ms</span>;
  if (question.failingSince === null) return <span className="muted">Not checked yet</span>;
  return <span className="tone-error">✕ No answer for {duration(minutesSince(question.failingSince))}</span>;
}

function Advice({ dns }: { dns: Dns }) {
  const device = dns.device && <Link to={`/devices/${dns.device.id}`}>{dns.device.name}</Link>;
  if (dns.state === "internet_failing") {
    return (
      <>
        The DNS server{device && <> ({device})</>} still answers. Check the internet connection or the DNS service it
        forwards to.
      </>
    );
  }
  if (!dns.device) return <>Check the DNS server.</>;
  return dns.device.answers ? (
    <>{device} still answers on the network, so its DNS service has probably stopped.</>
  ) : (
    <>{device} does not answer on the network either.</>
  );
}

/** DNS on Overview: one line while it works, the whole card while it fails (PRD-0003 R18 to R23). */
export function DnsCard({ dns, onChanged }: { dns: Dns; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const failing = dns.state === "internet_failing" || dns.state === "not_answering";
  const word = WORDS[dns.state];
  const state = (
    <span className={`tone-${word.tone}`}>
      {word.mark} {word.text}
    </span>
  );

  async function mute(minutes: number) {
    setBusy(true);
    setError(null);
    try {
      await muteDns(minutes);
      onChanged();
    } catch (cause: unknown) {
      setError(messageOf(cause));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      className={`card dns${dns.state === "not_answering" ? " alarm" : failing ? " flag" : ""}`}
      aria-labelledby="dns-title"
    >
      {failing ? (
        <div className="dns-line">
          <h2 id="dns-title">DNS</h2>
          {state}
        </div>
      ) : (
        <h2 id="dns-title" className="dns-head">
          <button type="button" className="dns-line" aria-expanded={open} onClick={() => setOpen(!open)}>
            <span>DNS</span>
            <span className="dns-state">
              {state}{" "}
              <span aria-hidden="true" className="muted">
                {open ? "▴" : "▾"}
              </span>
            </span>
          </button>
        </h2>
      )}
      {(failing || open) && (
        <div className="dns-detail">
          {failing && (
            <p className="muted">
              {dns.failingSince && <>Since {sinceWhen(dns.failingSince)}. </>}
              <Advice dns={dns} />
            </p>
          )}
          <dl>
            <div>
              <dt>The server itself</dt>
              <dd>
                <Answer question={dns.server} />
              </dd>
            </div>
            <div>
              <dt>Internet names</dt>
              <dd>
                <Answer question={dns.internet} />
              </dd>
            </div>
          </dl>
          <div className="actions">
            {dns.pageUrl !== null && (
              <a href={dns.pageUrl} target="_blank" rel="noreferrer">
                Open the DNS server’s page
              </a>
            )}
            {dns.mutedUntil !== null ? (
              <span className="small muted">
                Alerts muted until {clock(dns.mutedUntil)}.{" "}
                <button type="button" className="link" disabled={busy} onClick={() => void mute(0)}>
                  Unmute
                </button>
              </span>
            ) : (
              failing && (
                <button type="button" disabled={busy} onClick={() => void mute(60)}>
                  Mute alerts for 1 hour
                </button>
              )
            )}
            {dns.checkedAt !== null && (
              <span className="small muted push">
                Last checked {ago(Math.max(0, Math.round(minutesSince(dns.checkedAt) * 60)))}
              </span>
            )}
          </div>
          {error && <p role="alert">DNS alerts were not changed: {error}</p>}
        </div>
      )}
    </section>
  );
}
