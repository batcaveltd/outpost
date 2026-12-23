---
type: Work Order
id: WO-0004
title: Send alerts and show Activity
status: in_review
branch: wo/0004-send-alerts-and-show-activity
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: D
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
created: '2026-12-23T13:23:25Z'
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
acceptance:
- id: AC1
  text: A Down transition sends one Down alert and the next answer sends one Up alert stating the outage
    length, each stored as a chat message and posted to the notification channel.
  verify: docker compose exec -T api uv run pytest tests/network/test_alerts.py -q
- id: AC2
  text: A new hardware address after the first scan sends an alert with maker, reported name and IP, and
    a Not recognized device alerts on return only after a gap longer than its down-after time and only
    while the setting is on.
  verify: docker compose exec -T api uv run pytest tests/network/test_new_device_alerts.py -q
- id: AC3
  text: The outage that passes the repeated-outage limit sends one combined alert with the count, and
    no Up or Down alert follows until the trailing 60 minutes is back at the limit.
  verify: docker compose exec -T api uv run pytest tests/network/test_repeated_outages.py -q
- id: AC4
  text: A muted device's changes send nothing to chat or the channel and their activity entries read “No
    alert. Muted until <time>.”
  verify: docker compose exec -T api uv run pytest tests/network/test_mute.py -q
- id: AC5
  text: After a heartbeat gap the monitor sends no alert for changes during the gap and stores one chat
    summary that is not posted to the channel.
  verify: docker compose exec -T api uv run pytest tests/network/test_restart.py -q
- id: AC6
  text: Activity lists entries newest first, filters by kind and device, shows each change's source and
    each alert's send time and delay or the reason none was sent, and marks an alert a false alarm.
  verify: docker compose exec -T api uv run pytest tests/network/test_activity_api.py -q && docker compose
    exec -T web npx vitest run src/pages/Activity.test.tsx
---

# Goal

State changes and new devices raise alerts to chat messages and the notification channel under the mute, repeat and restart rules, and Activity shows what happened to each.
Requirements satisfied:

- **R11**: When a watched device becomes Down, the monitor records an outage that starts at the first missed check and sends a Down alert. (source §Requirements, Up and down; mock 04, mock 05)
- **R12**: When a Down device answers again, the monitor ends the outage and sends an Up alert that states how long the device was down. (source §Requirements, Up and down; mock 05)
- **R21**: After the monitor restarts, it sends no Up or Down alerts for changes that happened while it was off, and posts one summary of what changed in chat. The summary is not an alert and is not sent to the notification channel. (source §Requirements, Up and down; mock 05)
- **R22**: When an outage starts that takes a watched device over the repeated-outage limit, 3 by default, in a rolling 60 minutes, the monitor sends one combined alert that states the count, in place of that outage’s Down alert. It then sends no separate Up or Down alerts for that device until its outages in the trailing 60 minutes are back at or under the limit. Every outage is still recorded in Activity with the reason no alert was sent (R58). (source §Requirements, Up and down; mock 06) ## New devices
- **R23**: When a hardware address that has not been on the network before answers a check, the monitor records a New device, adds it to Review, and sends an alert within 2 minutes of it joining. (source §Requirements, New devices; mock 03, mock 04)
- **R31**: When a Not recognized device answers again after not answering for longer than its down-after time, 3 minutes by default, the monitor sends an alert, unless that setting is off. A return after a shorter gap is recorded and sends no alert. (source §Requirements, New devices; mock 05, mock 06)
- **R39**: Chris can mute a device’s alerts for a set time. While a device is muted, its alerts are sent neither to chat nor to the notification channel. Its history is still recorded, each state change’s Activity entry reads “No alert. Muted until <time>.”, and its page shows when the mute ends. (source §Requirements, Devices; mock 02)
- **R51**: Every alert that is sent goes to chat and to the notification channel in settings, which is a notification on Chris’s phone. A muted device’s alerts are not sent (R39). (source §Requirements, Alerts; mock 06)
- **R52**: Each alert names the device and says what happened and when. An alert for a new device gives its maker, reported name and IP address. (source §Requirements, Alerts; mock 04)
- **R56**: Activity lists every state change, new device, IP change, No data period and change Chris made, newest first, and can be filtered by kind and by device. (source §Requirements, Activity, records and measures; mock 05)
- **R57**: Each change Chris made records whether it came from the web interface or from chat. (source §Requirements, Activity, records and measures; mock 05)
- **R58**: Each alert in Activity states when it was sent and how long after the change, or why none was sent. (source §Requirements, Activity, records and measures; mock 05)
- **R59**: Chris can mark any alert a false alarm from chat or from Activity. (source §Requirements, Activity, records and measures; mock 04, mock 05)

# Plan

Mocks 04 (alert cards) and 05.

1. Add the migration for `network_alerts` and `chat_messages`.
2. Add `backend/app/network/notifier.py`: the `Notifier` interface and an ntfy notifier that sends an HTTPS POST to the topic URL held in settings.
3. Add `backend/app/network/alerts.py` with `send_alert`: alert text (R52), the chat message, the channel post, and the reason when nothing is sent.
4. Call `send_alert` from `run_check` for Down, Up, new device and Not recognized rejoin, skipping the first scan.
5. Add the mute rule, the repeated-outage rule and the restart rule with its chat-only summary to `alerts.py`.
6. Add `GET network/activity` with kind and device filters, and `POST network/alerts/{id}/false-alarm`.
7. Add `frontend/src/pages/Activity.tsx` with filters, the alert column and the False alarm action.
8. Add the tests named in the acceptance criteria, extend `dev_seed.py` with history, and update the OKF pages.

# Out of scope

- Anything not required by R11, R12, R21, R22, R23, R31, R39, R51, R52, R56, R57, R58, R59 of PRD-0001.
