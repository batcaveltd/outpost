---
type: Work Order
id: WO-0008
title: Post alerts to the Discord channel
status: in_review
branch: wo/0008-post-alerts-to-the-discord-channel
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: B
requirements:
- R7
- R9
- R10
- R11
- R12
- R13
- R14
- R15
- R16
- R17
- R18
created: '2026-12-27T17:33:40Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- click: Settings
- expect: Mention me for
- click: Send test
- expect: 'Discord: posted to # network'
acceptance:
- id: AC1
  text: The `discord` compose service is healthy after `make up`.
  verify: docker compose ps discord --format '{{.Health}}' | grep -qx healthy
- id: AC2
  text: With Discord connected and on, each kind of sent alert is posted once to the chosen channel with
    the content of R11 to R13 and an Open in Outpost link.
  verify: docker compose exec -T api uv run pytest tests/discord/test_alert_posts.py -q
- id: AC3
  text: With Discord not connected or its switch off, no Discord message is queued and the chat and ntfy
    outcomes of every existing alert test are unchanged.
  verify: docker compose exec -T api uv run pytest tests/discord/test_discord_off.py tests/network/test_alerts.py
    tests/network/test_quiet_hours.py -q
- id: AC4
  text: Mentions follow the Mention me for setting, quiet-hours alerts are posted silently with one mentioning
    summary when quiet hours end, and the restart summary and No data message are posted without a mention.
  verify: docker compose exec -T api uv run pytest tests/discord/test_mentions_and_quiet_hours.py -q
- id: AC5
  text: With the address setting off, no rendered Discord message contains an IP or hardware address.
  verify: docker compose exec -T api uv run pytest tests/discord/test_addresses.py -q
- id: AC6
  text: Send test posts to the channel and Settings shows one result each for chat, Discord and ntfy.
  verify: docker compose exec -T api uv run pytest tests/network/test_send_test.py -q && docker compose
    exec -T web npx vitest run src/components/SendTest.test.tsx
---

# Goal

Queue every sent alert for Discord beside the ntfy post and deliver it from a new `discord` service, with mentions, quiet hours, the address switch and Send test.
Requirements satisfied:

- **R7**: Until the owner connects Discord, alerts, chat and ntfy behave exactly as PRD-0001 built them. (source §Connecting Discord, mock 05)
- **R9**: “Send alerts to” in Settings lists Discord beside chat and ntfy. Discord and ntfy each have their own switch, and both can be on. (source §Alerts in the channel, mock 05)
- **R10**: With Discord on, every alert that is sent is posted to the channel as well as to chat in Outpost: Down, Up, new device, Not recognized rejoin and the combined repeated-outage alert. The rules that decide whether an alert is sent are those of PRD-0001 and do not change. (source §Alerts in the channel, mock 01)
- **R11**: A Down alert names the device, says when it stopped answering, shows how long ago that was without Outpost posting again, and states how many times the device has been down in the last 7 days. (source §Alerts in the channel, mock 01)
- **R12**: A new-device alert gives the maker, reported name, IP address and first-seen time, and says so when the address is a private address. (source §Alerts in the channel, mock 01)
- **R13**: Every alert has an “Open in Outpost” link to the device in the web interface. The link works on the home network only. (source §Alerts in the channel, mock 01)
- **R14**: Settings chooses which kinds of message mention the linked account. By default Down alerts and new and Not recognized device alerts do. Up alerts and the daily summary do not. (source §Alerts in the channel, mock 05)
- **R15**: The restart summary (PRD-0001 R21) and the message for a No data period are posted to the channel without a mention. (source §Alerts in the channel, no mock)
- **R16**: During quiet hours, alerts are posted to the channel when they happen, without a notification and without a mention. When quiet hours end, one summary that mentions the linked account lists them. (source §Alerts in the channel, mock 04)
- **R17**: With “Show IP and hardware addresses” off, messages in Discord leave out both kinds of address. (source §Alerts in the channel, mock 05)
- **R18**: Send test posts a test message to the channel when Discord is on, and Settings reports the result for chat, Discord and ntfy separately. (source §Alerts in the channel, mock 05)

# Plan

Source §Alerts in the channel, mocks 01, 04 and 05.

1. Add the B settings keys to `NetworkSettings` in `backend/app/network/settings.py`.
2. Add `network_discord_messages` to `backend/app/discord/models.py` with migration `0010`.
3. Add `backend/app/discord/render.py`: one function per message kind, taking the mention, silent and address choices.
4. Add `backend/app/discord/outbox.py` and call it from `send_alert`, `send_quiet_hours_summary`, `restart_summary` and `_record_no_data` in `backend/app/network/alerts.py` and `checks.py`.
5. Add `backend/app/discord/bot.py`: the delivery loop, a heartbeat file and `--healthcheck`; add the `discord` service to `compose.yaml` and `infra/compose.prod.yaml`.
6. Make `send_test_alert` post to Discord directly and return the three results; update `POST alerts/test` in `backend/app/network/routes.py`.
7. Update the Alerts card, add the In Discord card in `Settings.tsx`, and update `frontend/src/components/SendTest.tsx` and `frontend/src/api/settings.ts`.
8. Add the tests named in AC2 to AC6; update `okf/`, `CLAUDE.md` and `docs/running-in-docker.md` for the new service.

# Out of scope

- Anything not required by R7, R9, R10, R11, R12, R13, R14, R15, R16, R17, R18 of PRD-0002.
