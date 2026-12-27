---
type: Work Order
id: WO-0012
title: Post the daily summary and show Discord in Activity and Settings
status: in_review
branch: wo/0012-post-the-daily-summary-and-show-discord-in-activ
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: F
requirements:
- R42
- R43
- R44
- R45
- R46
- R54
- R56
- R58
created: '2026-12-27T17:33:40Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- click: Activity
- click: Discord
- expect: Daily summary
- click: Settings
- expect: Handled in Discord
acceptance:
- id: AC1
  text: At the set time the monitor writes one summary of the day before in the instance's time zone with
    the content of R43, as one line after a quiet day, to chat in Outpost and to the Discord queue.
  verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary.py -q
- id: AC2
  text: While the setting is off or Discord is disconnected the monitor writes no chat message, outbox
    row, Activity entry or summary row, and the Review button is present only when New devices wait.
  verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary_switches.py -q
- id: AC3
  text: A summary due while Discord is unreachable appears in chat in Outpost on time and is posted once
    after the catch-up message, marked with its due time and recorded as late, or recorded as not posted
    once the next one is due.
  verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary_late.py -q
- id: AC4
  text: The Activity filter `discord` returns daily summaries, unreachable periods and changes made from
    Discord, and nothing else.
  verify: docker compose exec -T api uv run pytest tests/discord/test_activity_discord_filter.py -q
- id: AC5
  text: The measures route returns the four R56 figures for the last 30 days or since the connection,
    whichever is shorter.
  verify: docker compose exec -T api uv run pytest tests/discord/test_discord_measures.py -q
- id: AC6
  text: Settings shows the four figures, Activity has the Discord filter and Daily summary tag, and chat
    in Outpost shows the summary with its Review button.
  verify: docker compose exec -T web npx vitest run src/pages/Measures.test.tsx src/pages/Activity.test.tsx
    src/chat/ChatPage.test.tsx
---

# Goal

Have the monitor write one summary a day to chat and Discord, record summaries and unreachable periods in Activity behind a Discord filter, and add the four Discord figures.
Requirements satisfied:

- **R42**: Outpost posts one summary to the channel each day at the time in settings, 8:00 AM by default. It covers the day before, midnight to midnight in the instance’s time zone. (source §Daily summary, mock 04)
- **R43**: The summary states how many watched devices are up now, each outage of the day before with its start, end and length, the devices that joined, how many New devices wait for review and the age of the oldest, and any No data time. (source §Daily summary, mock 04)
- **R44**: After a day with no outages, no new devices and no No data time, the summary is one line that says so. It is still posted. (source §Daily summary, mock 04)
- **R45**: The summary has a Review button when New devices are waiting, and it also appears in chat in Outpost. (source §Daily summary, mock 04, mock 07)
- **R46**: The daily summary can be turned off in Settings, and it is not posted while Discord is disconnected. (source §Daily summary, mock 05)
- **R54**: Activity records each daily summary posted and each time Discord could not be reached. A Discord filter lists these and the changes made from Discord. (source §Records and measures, mock 06)
- **R56**: Settings shows four Discord figures, for the last 30 days or since Discord was connected if that is shorter: alerts posted with the middle time from sent to posted, alerts held, the longest time Discord could not be reached, and alerts handled in Discord. (source §Records and measures, mock 05)
- **R58**: When Discord cannot be reached at the daily summary’s time, Outpost holds the summary and posts it once when Discord is reachable again, after the catch-up message (R48). It still covers the day before and is marked with the time it was due, and Activity records that it was posted late. If Discord is still unreachable when the next day’s summary is due, the older one is skipped and recorded in Activity as not posted. (Q8)

# Plan

Source §Daily summary and §Records and measures, mocks 04, 05, 06 and 07.

1. Add `daily_summary_enabled` and `daily_summary_time` to `NetworkSettings`; migration `0014` for `network_daily_summaries`, chat kind `daily_summary` and Activity kind `daily_summary`.
2. Add `backend/app/discord/daily_summary.py`: build the R43 content for the day before in `TZ`, or the one-line form, from `uptime.py`, `review.py` and the No data periods.
3. Call it from `tick` in `backend/app/network/monitor.py` once the time has passed and no row exists for the day; write the chat message, the outbox row and the Activity entry. Write nothing while the summary is off or Discord is disconnected.
4. In `bot.py` post a held summary after the catch-up marked with its due time, and mark the older one skipped when the next is due.
5. Add `kind=discord` to `list_activity` and the four figures to `read_measures` in `backend/app/network/measures.py`.
6. Add the daily summary controls to the In Discord card, the tiles to `frontend/src/pages/Measures.tsx`, the filter and tags to `Activity.tsx`, and a summary card to `frontend/src/chat/`.
7. Add the new tables to `backend/app/network/retention.py`; seed one posted summary in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/` and add a `log.md` entry.

# Out of scope

- Anything not required by R42, R43, R44, R45, R46, R54, R56, R58 of PRD-0002.
