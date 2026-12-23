---
type: Playbook
title: Running in production
description: How do I run outpost on the home Linux machine from infra/compose.prod.yaml, get its alerts on my phone through ntfy, and check by hand that the monitor's live ARP scan sees the network?
tags: [playbook, production, docker, ntfy, monitor]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T16:00:00Z' }
status: draft
stale_after: '2027-06-30T00:00:00Z'
---

# Start, update, stop, back up

`docs/running-in-docker.md` is the procedure: host needs, the `infra/.env` values, starting
with `docker compose -f infra/compose.prod.yaml up -d --build --wait`, pulling the model,
the first-start password (production never sets `DEV_SEED`), logs, updating, stopping, and
`pg_dump` backups. How the production stack differs from dev is under Services in
[architecture](../architecture.md).

# Get alerts on the phone

Alerts reach the phone as an HTTPS POST to an ntfy topic (PLAN-0001 Q2). Anyone who knows
the topic name can read it, so pick one nobody would guess.

1. Install the ntfy app (iOS App Store or Google Play) and choose **Subscribe to topic**.
2. Enter a long random topic name, such as the output of `openssl rand -hex 12`, on the
   default server `ntfy.sh`.
3. In outpost Settings, set **ntfy topic URL** to `https://ntfy.sh/<topic>`, leave **A
   notification on my phone** on, and save.
4. Press **Send test**. The confirmation reads "Test alert sent to chat and to your phone."
   and the phone shows "Test alert". Any other confirmation states why it was not posted
   (no topic set, notifications off, or the channel's answer).

Quiet hours (Settings) keep alerts in chat and hold the phone notification; the first check
after they end posts one summary of the held alerts. Send test ignores quiet hours.

# Check the live scan by hand

The tests never run `arp-scan` against a real network (PLAN-0001 Risks). After the first
start on the Linux host:

1. `docker compose -f infra/compose.prod.yaml logs monitor` shows `started; range found
   192.168.x.0/24` with the LAN's range. "range found nothing" means the container did not
   see the host's routes: check `network_mode: host`.
2. Confirm the range in the browser, wait one check interval (60 s by default), and open
   Devices. The router and the machines you know should be listed with makers.
3. If the log shows `arp-scan` permission errors, the container lacks `NET_RAW` or the image
   lost the file capability on `arp-scan` (backend `Dockerfile`).
4. Unplug a watched device: after the down-after time (3 minutes by default) a Down alert
   should reach chat and the phone within about 4 minutes of unplugging (PRD Success
   metrics). The Settings figure "Time to a Down alert" records it.
5. Count devices whose "Reports itself as" reads Unknown. Many means the router gives no
   reverse DNS names, which is when an mDNS listener is worth adding (PLAN-0001 Q5).

# Related

- [outpost architecture](../architecture.md)
- [Chat and the local model](chat-and-the-local-model.md)
- [Local development](local-development.md)
