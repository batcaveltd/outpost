---
type: Implementation Plan
id: PLAN-0001
title: 'Outpost network monitor: release 1'
status: approved
prd: PRD-0001
created: '2026-12-23T01:35:01Z'
revisions:
- at: '2026-12-23T01:39:10Z'
  by: claude-code/claude-fable-5-2
  note: Initial draft
- at: '2026-12-23T01:48:45Z'
  by: human:chrisantenesse
  note: Folded the answers from the discussion into the plan (revision drafted by claude-fable-5-2)
- at: '2026-12-23T03:12:54Z'
  by: human:chrisantenesse
  note: Folded the answers from the discussion into the plan (revision drafted by claude-fable-5-2)
- at: '2026-12-23T13:19:22Z'
  by: human:chrisantenesse
  note: Chose Qwen served by Ollama as the local chat model and fixed work order E's demo fill step (revision
    drafted by claude-fable-5-2)
- at: '2026-12-23T13:22:30Z'
  by: human:chrisantenesse
  note: Moved Ollama into compose so the whole application runs in Docker, and added the Docker documentation
    task to work order F (revision drafted by claude-fable-5-2)
approved:
  by: human:chrisantenesse
  at: '2026-12-23T13:23:25Z'
  digest: ec6634d2ccb89b76
verified:
- by: human:chrisantenesse
  at: '2026-12-23T13:23:25Z'
materialized:
  A: WO-0001
  B: WO-0002
  C: WO-0003
  D: WO-0004
  E: WO-0005
  F: WO-0006
work_orders:
- key: A
  title: Scaffold the stack with sign-in, settings and the app shell
  requirements:
  - R62
  - R63
  - R66
  summary: Stand up the db, api, web and monitor services with one password account, the home-network
    guard, stored settings and the header.
  acceptance:
  - id: AC1
    text: The API answers `/healthz` with 200 only when it can query Postgres.
    verify: curl -fsS http://localhost:8000/healthz
  - id: AC2
    text: A versioned route called without a session returns 401.
    verify: curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/v1/network/settings | grep
      -qx 401
  - id: AC3
    text: The password can be set once at first start, is stored only as a hash, signs Chris in, and can
      be changed from Settings.
    verify: docker compose exec -T api uv run pytest tests/test_auth.py -q
  - id: AC4
    text: A request from an address outside the allowed networks gets 403 on every route except `/healthz`.
    verify: docker compose exec -T api uv run pytest tests/test_home_network_only.py -q
  - id: AC5
    text: Every setting in Configuration reads back its default, saves a valid change with its change
      time, and rejects an invalid value with 422.
    verify: docker compose exec -T api uv run pytest tests/network/test_settings.py -q
  - id: AC6
    text: The header names Network as the current module, lists no other module, and the Settings screen
      renders loading, error and saved states.
    verify: docker compose exec -T web npx vitest run src/components/Header.test.tsx src/pages/Settings.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - expect: 'Module: Network'
  - click: Settings
  - expect: Keep history for
- key: B
  title: Run checks and record devices, states and No data
  requirements:
  - R1
  - R4
  - R5
  - R7
  - R8
  - R9
  - R10
  - R13
  - R19
  - R20
  - R29
  - R32
  - R33
  - R38
  summary: The monitor service scans the confirmed range at the check interval and writes devices, addresses,
    state periods, No data periods and activity.
  acceptance:
  - id: AC1
    text: Nothing is scanned until the range is confirmed, and the first scan after that records every
      device found, unwatched unless the watch-new setting is on.
    verify: docker compose exec -T api uv run pytest tests/network/test_first_run.py -q
  - id: AC2
    text: A hardware address that answers from a new IP stays the same device with an IP-change activity
      entry, and two hardware addresses are never joined into one device.
    verify: docker compose exec -T api uv run pytest tests/network/test_identity.py -q
  - id: AC3
    text: A watched device turns Down only at the first check more than its down-after time after its
      last answer, with the outage starting at the first missed check, and an unwatched device turns Away
      at its first missed check.
    verify: docker compose exec -T api uv run pytest tests/network/test_states.py -q
  - id: AC4
    text: A check where the router does not answer, and a gap in the monitor heartbeat, each produce one
      No data period and change no device state.
    verify: docker compose exec -T api uv run pytest tests/network/test_no_data.py -q
  - id: AC5
    text: The scanner turns ARP replies into hardware address, IP, maker and private-address flag, and
      counts a device that answers ARP but not ping as answering.
    verify: docker compose exec -T api uv run pytest tests/network/test_scanner.py -q
  - id: AC6
    text: The header states that the monitor is waiting for the range, or that it is checking and how
      long ago the last check finished.
    verify: docker compose exec -T web npx vitest run src/components/MonitorStatus.test.tsx src/pages/ConfirmRange.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - expect: Checking every 60 seconds
- key: C
  title: Build the Overview, Devices, Device and Review screens
  requirements:
  - R3
  - R6
  - R14
  - R15
  - R16
  - R17
  - R18
  - R24
  - R25
  - R26
  - R27
  - R28
  - R30
  - R34
  - R35
  - R36
  - R37
  - R40
  summary: Chris can see every device and its uptime, edit and remove devices, and keep, merge or flag
    devices in Review.
  acceptance:
  - id: AC1
    text: The device list returns the R34 columns, filters by Watched, Down, Away, New and Not recognized,
      and searches by name, IP and hardware address.
    verify: docker compose exec -T api uv run pytest tests/network/test_devices_api.py -q
  - id: AC2
    text: Uptime for 24 hours, 7 days and 30 days leaves No data minutes out, reports minutes down and
      outage count, and is absent for unwatched devices.
    verify: docker compose exec -T api uv run pytest tests/network/test_uptime.py -q
  - id: AC3
    text: Review keeps one or several devices only with a name, merges a hardware address into an existing
      device keeping that device's history, and keeps a Not recognized device listed with its times on
      the network.
    verify: docker compose exec -T api uv run pytest tests/network/test_review.py -q
  - id: AC4
    text: A device edit saves name, notes, watched and down-after, a later check never replaces the typed
      name, and a removed device's hardware address comes back as New.
    verify: docker compose exec -T api uv run pytest tests/network/test_device_changes.py -q
  - id: AC5
    text: The Overview shows the four counts and lists Down devices first with time down, and shows loading,
      empty and error states.
    verify: docker compose exec -T web npx vitest run src/pages/Overview.test.tsx src/pages/Devices.test.tsx
  - id: AC6
    text: The Device and Review screens show “Unknown” for a missing maker or reported name, the “Private
      address” label, the 7-day timeline and the outage list.
    verify: docker compose exec -T web npx vitest run src/pages/Device.test.tsx src/pages/Review.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - expect: watched devices are up
  - click: Office printer
  - expect: Last 7 days
  - click: Review
  - expect: Private address
- key: D
  title: Send alerts and show Activity
  requirements:
  - R11
  - R12
  - R21
  - R22
  - R23
  - R31
  - R39
  - R51
  - R52
  - R56
  - R57
  - R58
  - R59
  summary: State changes and new devices raise alerts to chat messages and the notification channel under
    the mute, repeat and restart rules, and Activity shows what happened to each.
  acceptance:
  - id: AC1
    text: A Down transition sends one Down alert and the next answer sends one Up alert stating the outage
      length, each stored as a chat message and posted to the notification channel.
    verify: docker compose exec -T api uv run pytest tests/network/test_alerts.py -q
  - id: AC2
    text: A new hardware address after the first scan sends an alert with maker, reported name and IP,
      and a Not recognized device alerts on return only after a gap longer than its down-after time and
      only while the setting is on.
    verify: docker compose exec -T api uv run pytest tests/network/test_new_device_alerts.py -q
  - id: AC3
    text: The outage that passes the repeated-outage limit sends one combined alert with the count, and
      no Up or Down alert follows until the trailing 60 minutes is back at the limit.
    verify: docker compose exec -T api uv run pytest tests/network/test_repeated_outages.py -q
  - id: AC4
    text: A muted device's changes send nothing to chat or the channel and their activity entries read
      “No alert. Muted until <time>.”
    verify: docker compose exec -T api uv run pytest tests/network/test_mute.py -q
  - id: AC5
    text: After a heartbeat gap the monitor sends no alert for changes during the gap and stores one chat
      summary that is not posted to the channel.
    verify: docker compose exec -T api uv run pytest tests/network/test_restart.py -q
  - id: AC6
    text: Activity lists entries newest first, filters by kind and device, shows each change's source
      and each alert's send time and delay or the reason none was sent, and marks an alert a false alarm.
    verify: docker compose exec -T api uv run pytest tests/network/test_activity_api.py -q && docker compose
      exec -T web npx vitest run src/pages/Activity.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - click: Activity
  - expect: Counted as down
  - click: Your changes
  - expect: Changed in web
- key: E
  title: Add chat with sourced answers, device changes and Undo
  requirements:
  - R2
  - R41
  - R42
  - R43
  - R44
  - R45
  - R46
  - R47
  - R48
  - R49
  - R50
  - R53
  - R64
  - R65
  summary: Chat shows alerts with their actions, answers questions from the records with links to them,
    changes per-device values with Undo, and can be turned off without affecting the rest.
  acceptance:
  - id: AC1
    text: An answer links only to records a read tool returned in that turn, and a turn that returned
      no records replies that it cannot answer.
    verify: docker compose exec -T api uv run pytest tests/chat/test_answers.py -q
  - id: AC2
    text: A change from chat lists each value before and after and is recorded with source chat, and a
      request that matches several devices lists them and changes nothing.
    verify: docker compose exec -T api uv run pytest tests/chat/test_commands.py -q
  - id: AC3
    text: Undo from chat or Activity restores every listed value and is recorded, and it is refused with
      a stated reason once a value was changed again or the device removed.
    verify: docker compose exec -T api uv run pytest tests/network/test_undo.py -q
  - id: AC4
    text: Chat has no tool that removes a device or changes a setting and answers such a request with
      the screen where Chris can do it.
    verify: docker compose exec -T api uv run pytest tests/chat/test_limits.py -q
  - id: AC5
    text: With chat off or the model unreachable, questions return 409 or 503, every other route works,
      alerts still reach the channel, and alerts stored meanwhile appear in history with their original
      time.
    verify: docker compose exec -T api uv run pytest tests/chat/test_chat_off.py tests/chat/test_first_scan_message.py
      -q
  - id: AC6
    text: The chat panel appears on Overview, Device and Review and as a full page, shows a Down alert's
      three actions and the first-scan count, and is hidden when chat is off.
    verify: docker compose exec -T web npx vitest run src/chat
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - expect: Office printer is down.
  - fill:
      field: Ask about your network, or say what to change
      value: what is down?
  - click: Send
  - expect:
      text: 'From:'
      within: 60
  - click: Open full page
  - expect: Mute 1 hour
- key: F
  title: Add quiet hours, the test alert, the measures, retention and the production stack
  requirements:
  - R54
  - R55
  - R60
  - R61
  summary: Settings gains quiet hours behaviour, Send test and the five 30-day figures, old records are
    deleted, and a production compose file starts the monitor with its host.
  acceptance:
  - id: AC1
    text: An alert inside quiet hours is stored in chat and not posted, and the first check after quiet
      hours end posts one summary.
    verify: docker compose exec -T api uv run pytest tests/network/test_quiet_hours.py -q
  - id: AC2
    text: Send test stores a test alert in chat and posts it to the notification channel.
    verify: docker compose exec -T api uv run pytest tests/network/test_send_test.py -q
  - id: AC3
    text: The measures endpoint returns the five R60 figures, with Not recognized devices left out of
      the waiting count.
    verify: docker compose exec -T api uv run pytest tests/network/test_measures.py -q
  - id: AC4
    text: Retention deletes history older than the setting and keeps open periods, devices, addresses
      and settings.
    verify: docker compose exec -T api uv run pytest tests/network/test_retention.py -q
  - id: AC5
    text: The Settings screen shows the five figures and confirms a sent test alert.
    verify: docker compose exec -T web npx vitest run src/pages/Settings.test.tsx src/pages/Measures.test.tsx
  - id: AC6
    text: The production compose file restarts every service with the host, runs the monitor on the host
      network, and never sets `DEV_SEED`.
    verify: 'grep -q "restart: unless-stopped" infra/compose.prod.yaml && grep -q "network_mode: host"
      infra/compose.prod.yaml && ! grep -q DEV_SEED infra/compose.prod.yaml'
  - id: AC7
    text: '`docs/running-in-docker.md` tells Chris how to start, update and stop the whole application
      in Docker from the production compose file, including pulling the Qwen model.'
    verify: test -s docs/running-in-docker.md && grep -q "compose.prod.yaml" docs/running-in-docker.md
      && grep -q "ollama pull" docs/running-in-docker.md
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - click: Settings
  - expect: How it is doing, last 30 days
  - click: Send test
  - expect: Test alert sent
---

# Approach

The repository holds only `factory.toml`, `okf/` and the planning folders, and is not yet a git repository. Work order A builds the standard scaffold.

The whole application runs in Docker. Four compose services from work order A: `db`, `api`, `web`, and `monitor`; work order E adds a fifth, `ollama`. `monitor` runs the backend image with a different command (`python -m app.network.monitor`). Nothing is installed on the host except Docker.

- **Finding devices.** The monitor runs `arp-scan` over the confirmed range once per check. ARP answers when ping is blocked (R8), sends nothing else (R33), and sweeps a /24 in seconds. Maker comes from the OUI file `arp-scan` ships. Reported name comes from a reverse DNS lookup on the gateway only. A private address is one with the locally-administered bit set.
- **Check logic.** `run_check(session, scan, now)` is a plain function. The loop passes the clock in, so tests never wait.
- **Off time.** The monitor writes a heartbeat each check. A gap at start becomes a No data period (R20). No ARP reply from the gateway becomes one too (R19).
- **Scanner in development.** `SCANNER=fake` reads `backend/dev/fake_network.json`. Docker on macOS cannot see hardware addresses, so the real scanner runs only on a Linux host (Q1).
- **Dev seed.** With `DEV_SEED=true`, set in `compose.yaml` only, the stack seeds the mock devices and history and the fixed dev password `outpost-dev`. The seed is idempotent. `outpost-dev` is a dev fixture, not a secret, and no real credential goes in a committed file.
- **Alerts.** One `send_alert` function applies mute, repeat, restart and quiet-hours rules, writes the chat message, and posts to the channel through a `Notifier` interface. The channel is an HTTPS POST to an ntfy topic URL held in settings; Chris installs the ntfy app and subscribes to the topic.
- **Chat.** Qwen, run on the home machine by Ollama (Q3) and called with tools over Ollama's HTTP API with `httpx`, so device names, addresses and activity stay on the machine. Ollama is the `ollama` compose service, with a named volume for the model and no published port. `CHAT_MODEL_URL` (default `http://ollama:11434`) and `CHAT_MODEL` (default `qwen3:8b`) pick the server and the model. Read tools return record ids; the server builds the “From:” line from those ids, not from model text. Write tools call the same service functions as the web routes. The panel polls for new messages.
- **Module boundary.** Network code lives in `backend/app/network/` and its tables carry the `network_` prefix. Accounts and chat are shared.

New dependencies: `argon2-cffi`, `httpx`, `react-router-dom`, and the `arp-scan` system package.

# Data model changes

All tables are new, with `uuid` keys and `timestamptz` instants.

| Table | Holds | Invariants |
| --- | --- | --- |
| `accounts`, `sessions` | Password hash; session tokens | At most one account (unique constant column) |
| `network_settings` | Key, JSON value, `changed_at` | Key primary key |
| `network_monitor_state` | Heartbeat, last check finished, range found, range confirmed at | Single row |
| `network_devices` | Device fields in PRD Data | `CHECK` on review state and state |
| `network_addresses`, `network_ip_history` | Hardware address, flags, maker, reported name, IPs | Hardware address `UNIQUE`; FK to device, cascade |
| `network_checks` | Start, finish, devices answering, outcome | |
| `network_state_periods` | Device, state, start, end | One open period per device (partial unique index) |
| `network_no_data_periods` | Start, end, reason | `CHECK` on reason |
| `network_activity` | When, kind, device, detail, source, before, after, undo links | `CHECK` on kind and source |
| `network_alerts` | Activity entry, kind, sent times, held, combined count, reason not sent, false alarm | FK to activity |
| `chat_messages` | Author, time, text, sources, changes, alert | FK to alert |

# API changes

All under `/api/v1/`, session cookie required except `auth/*`.

| Route | Purpose |
| --- | --- |
| `GET auth/state`, `POST auth/password`, `POST auth/sign-in`, `POST auth/sign-out`, `PUT auth/password` | First-start password, sign-in, change |
| `GET/PUT network/settings` | Configuration values |
| `GET network/monitor`, `POST network/range/confirm` | Header status, first-run range |
| `GET network/overview` | Counts and Down now |
| `GET network/devices`, `GET/PATCH/DELETE network/devices/{id}` | List with filter and search, page, edit, remove |
| `POST network/devices/{id}/mute` | Mute for a time |
| `GET network/review`, `POST network/review/keep`, `POST network/devices/{id}/merge`, `POST network/devices/{id}/not-recognized` | Review actions |
| `GET network/activity`, `POST network/activity/{id}/undo` | Activity and Undo |
| `POST network/alerts/{id}/false-alarm`, `POST network/alerts/test` | False alarm, Send test |
| `GET network/measures` | Five 30-day figures |
| `GET chat/messages`, `POST chat/messages` | History and polling; ask or command |

# UI changes

Routes follow the mocks: `/` Overview (01), `/devices` and `/devices/:id` (02), `/review` (03), `/chat` (04), `/activity` (05), `/settings` (06), plus `/sign-in` and a first-run range page. Mock CSS variables move into `frontend/src/theme.css`, light and dark. Every state is a word with a mark (D11). The Settings measures row has five tiles and the waiting count excludes Not recognized devices (R60). The chat panel sits on Overview, Device and Review and collapses to the full page under 700 px.

# Test strategy

- Backend tests run against the compose Postgres, schema built by Alembic. Each test runs in a transaction that rolls back.
- Tests create their own data and never rely on the dev seed.
- Monitor tests call `run_check` with scripted scans and explicit times. No sleeps, no real clock.
- The notifier and the model are stubbed at the HTTP boundary with `httpx.MockTransport`. Chat tests replay fixed tool-call sequences.
- Frontend tests stub `fetch` only and query by role or text.
- The real `arp-scan` path is tested on captured output. A live scan on the chosen host is a manual check after work order F.

# Risks

- The gates never run a live scan. A host where the container cannot send ARP fails only at install (Q1).
- The 4-minute goal holds only while a check finishes inside the interval. `network_checks` records duration so a slow host shows up.
- Reverse DNS returns no name on some routers, so “Reports itself as” reads “Unknown”. An mDNS listener is added later only if the live-scan check after work order F shows too many devices reading “Unknown”.
- Alert text (device names, IP addresses) passes through the ntfy server. This is the alert notification the PRD allows to leave the machine.
- The gates replay fixed tool-call sequences and never call Qwen, apart from one question in work order E's demo. Whether the chosen Qwen size picks the right tool for R43 to R48 on the Linux host is a manual check after work order E; a size that fails it is swapped through `CHAT_MODEL` with no code change.
- Work order E's demo needs the `CHAT_MODEL` model pulled into the `ollama` service's volume, and an answer inside 60 seconds. Docker on macOS gives the container no GPU, so a slow answer there is fixed by a smaller Qwen size in `CHAT_MODEL`.
- On the Linux host the `ollama` container uses the CPU unless the host has an NVIDIA GPU and the NVIDIA container toolkit; `docs/running-in-docker.md` covers both.
- The home-network guard trusts `X-Forwarded-For` from the `web` container only. A wrong proxy setting opens or locks the site.
- Removing a device cascades to its history and cannot be undone (D6).

# Questions for the engineer

- Q1: What host runs the monitor (PRD Q3)? Options: a Linux machine or Raspberry Pi, where the `monitor` container uses host networking; a Mac or Windows machine, which needs the scanner to run outside Docker and a revised work order B.
  - Answer: A Linux machine on the home network runs the monitor. The `monitor` container uses host networking with `NET_RAW` and scans with `arp-scan`, as work orders B and F are written; the scanner does not run outside Docker. The manual live scan after work order F confirms the container can send ARP on that host.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T03:09:11Z
- Q2: How do alerts reach the phone (PRD Q6)? Options: an HTTPS POST to an ntfy topic URL held in settings, which needs no certificate on the home site; web push, which needs a certificate the phone trusts and one more work order.
  - Answer: Alerts reach the phone by an HTTPS POST to an ntfy topic URL held in settings, sent through the `Notifier` interface in work order D; Chris installs the ntfy app and subscribes to the topic. Web push is left out of release 1 because it needs a certificate the phone trusts on the home-only site and one more work order. Alert text (device names, IP addresses) passes through the ntfy server, which is the alert notification the PRD allows to leave the machine.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:40:36Z
- Q3: May chat send device names, addresses and activity to a hosted model (PRD Q7)? Options: yes, Claude through an API key, model set by `CHAT_MODEL` with default `claude-fable-5-2`; no, which blocks work order E until a local model is chosen.
  - Answer: No. Chat does not send device names, addresses or activity to a hosted model; it uses a model that runs on the home machine, so only the alert notification leaves it. The `anthropic` dependency, `ANTHROPIC_API_KEY` and the hosted `CHAT_MODEL` default are dropped, and `backend/app/chat/model.py` calls a local model server instead. The local model is Qwen, served by Ollama in the `ollama` compose service and set by `CHAT_MODEL` (default `qwen3:8b`) and `CHAT_MODEL_URL`. Work order E is no longer blocked; a manual check on the Linux host after work order E confirms the chosen size meets R43 to R48.
  - Resolved by: human:chrisantenesse, 2026-12-23T13:19:22Z
- Q4: May the dev stack seed mock-like data and a fixed dev password (`outpost-dev`, in `compose.yaml` only) so demos can sign in? Options: yes; no, and the demo runner supplies a password another way.
  - Answer: Yes. The dev stack seeds the mock devices and history and a fixed dev password (`outpost-dev`) when `DEV_SEED=true`, which is set in `compose.yaml` only; the seed is idempotent, and tests create their own data and never rely on it. `infra/compose.prod.yaml` never sets `DEV_SEED` or a password, so production always starts with the R66 first-start password screen. `outpost-dev` is a dev fixture, not a secret, and no real credential goes in a committed file.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:40:36Z
- Q5: Where does the reported name come from? Options: reverse DNS on the gateway only; reverse DNS plus an mDNS listener, which adds a dependency and a step to work order B.
  - Answer: Reverse DNS on the gateway only. Where the router returns no name, "Reports itself as" reads "Unknown" (R5, R6). An mDNS listener is left out of release 1 and is added later only if the live-scan check after work order F shows too many devices reading "Unknown".
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:40:36Z

# Work orders

## A — Scaffold the stack with sign-in, settings and the app shell

Mocks 01 (header) and 06.

1. Run `git init`, then add `Makefile`, `compose.yaml` (`db`, `api`, `web`, `monitor`, health checks, ports on `127.0.0.1`, `DEV_SEED=true`), `CLAUDE.md` and `.github/workflows/ci.yml`.
2. Add `backend/Dockerfile` (`dev` and `prod` on one `python:3.14` base with `arp-scan`), `backend/pyproject.toml`, `backend/uv.lock` and `backend/app/config.py`.
3. Add `backend/app/main.py` with `/healthz`, `backend/app/db.py` with `get_session`, and Alembic under `backend/migrations/`.
4. Add `backend/app/auth/` (argon2 hash, session cookie, the routes in API changes) and the migration for `accounts` and `sessions`.
5. Add the allowed-networks middleware in `backend/app/core/home_network.py`, configured by `ALLOWED_CLIENT_NETWORKS`.
6. Add `backend/app/network/settings.py` with routes, defaults and validation, including the ntfy topic URL, the `network_settings` migration, and an idempotent `backend/app/dev_seed.py` that sets the dev password `outpost-dev` when `DEV_SEED=true`.
7. Add `frontend/` (Vite, React 19, strict TypeScript, `src/api/`, `src/theme.css`, `Header`, `SignIn`, `SetPassword`, `Settings`) with its `Dockerfile` and tests.
8. Fill `okf/overview.md`, add architecture and data-model pages, run `brg okf index`, add a `log.md` entry.

## B — Run checks and record devices, states and No data

Mocks 01 (header), 02, 03 and 05.

1. Add the migration for `network_monitor_state`, `network_devices`, `network_addresses`, `network_ip_history`, `network_checks`, `network_state_periods`, `network_no_data_periods` and `network_activity`.
2. Add `backend/app/network/scanner.py`: an `ArpScanner` that runs `arp-scan` on a validated CIDR, a `FakeScanner` that reads `backend/dev/fake_network.json`, and private-address detection.
3. Add `backend/app/network/checks.py` with `run_check`: upsert by hardware address, IP changes, state periods under the R10 and R13 rules, and the R32 setting.
4. Add No data handling to `run_check` and to startup in `backend/app/network/monitor.py` (gateway silent, heartbeat gap).
5. Add the loop in `monitor.py`: find the range from the host address, wait for confirmation, check at the interval, write the heartbeat.
6. Add `GET network/monitor` and `POST network/range/confirm` in `backend/app/network/routes.py`.
7. Add `frontend/src/components/MonitorStatus.tsx` and `frontend/src/pages/ConfirmRange.tsx` with tests, and extend `dev_seed.py` with a confirmed range and the mock devices.
8. Add the tests named in the acceptance criteria and update the OKF data-model page.

## C — Build the Overview, Devices, Device and Review screens

Mocks 01, 02 and 03.

1. Add `backend/app/network/uptime.py`: uptime, minutes down, outage count and No data minutes per window, and 7-day timeline segments.
2. Add `backend/app/network/devices.py` and routes: overview counts, list with filter and search, device page, edit, mute, remove.
3. Add `backend/app/network/review.py` and routes: keep one or many with required names, merge, mark Not recognized, times on the network.
4. Record every change as a `network_activity` entry with source `web` and values before and after.
5. Add `frontend/src/pages/Overview.tsx` and `Devices.tsx` with the stat tiles, Down now, Needs your review, filters and search.
6. Add `frontend/src/pages/Device.tsx` with uptime, timeline, outages, “What the monitor sees”, the settings form, mute and remove with confirmation.
7. Add `frontend/src/pages/Review.tsx` with device cards, the private-address text and the first-scan bulk table.
8. Add the tests named in the acceptance criteria and an OKF playbook page on reviewing devices.

## D — Send alerts and show Activity

Mocks 04 (alert cards) and 05.

1. Add the migration for `network_alerts` and `chat_messages`.
2. Add `backend/app/network/notifier.py`: the `Notifier` interface and an ntfy notifier that sends an HTTPS POST to the topic URL held in settings.
3. Add `backend/app/network/alerts.py` with `send_alert`: alert text (R52), the chat message, the channel post, and the reason when nothing is sent.
4. Call `send_alert` from `run_check` for Down, Up, new device and Not recognized rejoin, skipping the first scan.
5. Add the mute rule, the repeated-outage rule and the restart rule with its chat-only summary to `alerts.py`.
6. Add `GET network/activity` with kind and device filters, and `POST network/alerts/{id}/false-alarm`.
7. Add `frontend/src/pages/Activity.tsx` with filters, the alert column and the False alarm action.
8. Add the tests named in the acceptance criteria, extend `dev_seed.py` with history, and update the OKF pages.

## E — Add chat with sourced answers, device changes and Undo

Mock 04, both sizes; chat panel in mocks 01 to 03.

1. Add `backend/app/chat/model.py`: the client for Ollama's chat API with tools behind one function, configured by `CHAT_MODEL_URL` and `CHAT_MODEL` (default `qwen3:8b`) in `config.py`, and add the `ollama` service to `compose.yaml` with a named volume for the model and no published port.
2. Add `backend/app/chat/tools.py`: read tools over devices, outages, activity, checks and addresses that return record ids, and write tools for the R46 changes only.
3. Add `backend/app/chat/service.py`: run the tool loop, build sources from returned ids, give the fixed cannot-answer reply when there are none, and return matches without changing anything when several devices fit.
4. Add `backend/app/network/undo.py` and `POST network/activity/{id}/undo` with the R65 availability rule.
5. Add `GET/POST chat/messages`: 409 when chat is off, 503 when the model is unreachable, and the first-scan message written when the first scan ends.
6. Add `frontend/src/chat/` (`ChatPanel`, `ChatPage`, `AlertCard`, `ChangeCard`, `MatchPicker`) with polling, device links, the three Down actions and Undo.
7. Mount the panel on Overview, Device and Review, hide it when chat is off, and add Undo to `Activity.tsx`.
8. Add the tests named in the acceptance criteria and an OKF page on what chat sends to the model, how to pull the Qwen model into the `ollama` service, and the manual R43 to R48 check on the host.

## F — Add quiet hours, the test alert, the measures, retention and the production stack

Mocks 05 (held alerts) and 06.

1. Add the quiet-hours rule to `send_alert` and the end-of-quiet-hours summary to the monitor loop, using the `TZ` setting in `config.py`.
2. Add `POST network/alerts/test` and the Send test button with its confirmation in `Settings.tsx`.
3. Add `backend/app/network/measures.py` and `GET network/measures` with the five R60 figures.
4. Add `frontend/src/pages/Measures.tsx` with five tiles and mount it on Settings.
5. Add `backend/app/network/retention.py`, run once a day from the monitor loop, with the open-period rule.
6. Add `infra/compose.prod.yaml`: `prod` images, `restart: unless-stopped`, `monitor` on `network_mode: host` with `NET_RAW`, configuration by environment, the `ollama` service with its model volume, and no `DEV_SEED` or password, so production starts with the R66 first-start password screen.
7. Add the tests named in the acceptance criteria.
8. Add `docs/running-in-docker.md`: what the host needs (Docker, and the NVIDIA container toolkit when it has a GPU), the environment values to set, starting the stack with `docker compose -f infra/compose.prod.yaml up -d`, pulling the model with `docker compose exec ollama ollama pull`, the first-start password, reading logs, updating, stopping, and backing up the `db` volume. Link it from `CLAUDE.md`.
9. Add an OKF playbook that points to `docs/running-in-docker.md` and covers subscribing the phone to the ntfy topic and the manual live-scan check, run `brg okf index`, add a `log.md` entry.
