---
type: Work Order
id: WO-0006
title: Add quiet hours, the test alert, the measures, retention and the production stack
status: in_review
branch: wo/0006-add-quiet-hours-the-test-alert-the-measures-rete
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: F
requirements:
- R54
- R55
- R60
- R61
created: '2026-12-23T13:23:25Z'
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
acceptance:
- id: AC1
  text: An alert inside quiet hours is stored in chat and not posted, and the first check after quiet
    hours end posts one summary.
  verify: docker compose exec -T api uv run pytest tests/network/test_quiet_hours.py -q
- id: AC2
  text: Send test stores a test alert in chat and posts it to the notification channel.
  verify: docker compose exec -T api uv run pytest tests/network/test_send_test.py -q
- id: AC3
  text: The measures endpoint returns the five R60 figures, with Not recognized devices left out of the
    waiting count.
  verify: docker compose exec -T api uv run pytest tests/network/test_measures.py -q
- id: AC4
  text: Retention deletes history older than the setting and keeps open periods, devices, addresses and
    settings.
  verify: docker compose exec -T api uv run pytest tests/network/test_retention.py -q
- id: AC5
  text: The Settings screen shows the five figures and confirms a sent test alert.
  verify: docker compose exec -T web npx vitest run src/pages/Settings.test.tsx src/pages/Measures.test.tsx
- id: AC6
  text: The production compose file restarts every service with the host, runs the monitor on the host
    network, and never sets `DEV_SEED`.
  verify: 'grep -q "restart: unless-stopped" infra/compose.prod.yaml && grep -q "network_mode: host" infra/compose.prod.yaml
    && ! grep -q DEV_SEED infra/compose.prod.yaml'
- id: AC7
  text: '`docs/running-in-docker.md` tells Chris how to start, update and stop the whole application in
    Docker from the production compose file, including pulling the Qwen model.'
  verify: test -s docs/running-in-docker.md && grep -q "compose.prod.yaml" docs/running-in-docker.md &&
    grep -q "ollama pull" docs/running-in-docker.md
---

# Goal

Settings gains quiet hours behaviour, Send test and the five 30-day figures, old records are deleted, and a production compose file starts the monitor with its host.
Requirements satisfied:

- **R54**: During quiet hours alerts still appear in chat, no phone notification is sent, and one summary notification is sent when quiet hours end. Quiet hours are off by default. (source §Requirements, Alerts; mock 05, mock 06)
- **R55**: Settings has a “Send test” action that sends a test alert to chat and to the notification channel. (source §Requirements, Alerts; mock 06) ## Activity, records and measures
- **R60**: Settings shows five figures for the last 30 days: the middle time to a Down alert, counted from the outage start (R11) to the alert being sent; the middle time to a new-device alert, counted from first seen to the alert being sent; false alarms out of alerts sent; minutes of No data; and New devices waiting for review. Not recognized devices are not counted as waiting. (source §Requirements, Activity, records and measures; mock 06)
- **R61**: Checks, activity, state periods, No data periods, alerts and chat messages are kept for the retention period in settings, 12 months by default, and then deleted. An outage or state period still open at the cutoff is kept until it ends. Devices, addresses and settings are not deleted by retention. (source §Requirements, Activity, records and measures; mock 06)

# Plan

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

# Out of scope

- Anything not required by R54, R55, R60, R61 of PRD-0001.
