---
type: Work Order
id: WO-0009
title: Keep one message per outage and hold alerts while Discord is unreachable
status: in_review
branch: wo/0009-keep-one-message-per-outage-and-hold-alerts-whil
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: C
requirements:
- R19
- R20
- R21
- R22
- R47
- R48
- R49
- R50
- R51
- R53
- R57
created: '2026-12-27T17:33:40Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- click: Activity
- expect: Posted to Discord
acceptance:
- id: AC1
  text: When a Down device answers again its original message is edited and an Up reply is posted, and
    when it was muted during the outage the message is edited and no reply is posted.
  verify: docker compose exec -T api uv run pytest tests/discord/test_outage_message.py -q
- id: AC2
  text: When Discord cannot be reached, alerts keep their chat and ntfy outcomes, are marked held, and
    one unreachable period is open.
  verify: docker compose exec -T api uv run pytest tests/discord/test_unreachable.py -q
- id: AC3
  text: On recovery one catch-up message lists the held alerts with their times, mentions as R57 says,
    and a device still down gets its own outage message.
  verify: docker compose exec -T api uv run pytest tests/discord/test_catch_up.py -q
- id: AC4
  text: A 429 answer delays a post by the stated time without opening an unreachable period, and an edit
    of a deleted message changes no alert, device or Activity entry.
  verify: docker compose exec -T api uv run pytest tests/discord/test_rate_limit_and_deleted.py -q
- id: AC5
  text: Each alert in Activity states its Discord outcome as posted, posted without a notification, held,
    or not posted with the reason.
  verify: docker compose exec -T api uv run pytest tests/network/test_activity_api.py -q && docker compose
    exec -T web npx vitest run src/components/AlertCell.test.tsx
- id: AC6
  text: While a period is open, the notice under the header and the Discord card say Discord is not reachable
    and since when.
  verify: docker compose exec -T web npx vitest run src/components/Header.test.tsx src/components/DiscordCard.test.tsx
---

# Goal

Edit the Down message and reply when a device returns, hold alerts through an unreachable period, post one catch-up, and show each alert's Discord outcome.
Requirements satisfied:

- **R19**: When a Down device answers again, Outpost edits the original Down message to say the device is back, when, and how long it was down, and removes the Mute button from it. (source §One message per outage, mock 01)
- **R20**: Outpost also posts the Up alert as a reply to the original Down message. (source §One message per outage, mock 01)
- **R21**: While an outage is still going, Outpost posts no second Down message for it. (source §One message per outage, mock 01)
- **R22**: If the device was muted during the outage, the original message is still edited when the device comes back, and no reply is posted. (source §One message per outage, mock 02)
- **R47**: When Outpost cannot reach Discord, alerts still reach chat in Outpost and ntfy on time, and are held for Discord. (source §When Discord cannot be reached, mock 06)
- **R48**: When Discord can be reached again, Outpost posts one catch-up message that lists each held alert with the time it happened, in place of posting them one by one. (source §When Discord cannot be reached, mock 04)
- **R49**: A device that is still down when Discord comes back also gets its own outage message with buttons. (source §When Discord cannot be reached, no mock)
- **R50**: While Discord cannot be reached, the web interface says so and since when, under the header and on the Discord card. (source §When Discord cannot be reached, mock 05)
- **R51**: Deleting one of Outpost’s messages in Discord changes nothing in Outpost. (source §When Discord cannot be reached, no mock)
- **R53**: Each alert in Activity states what happened to it in Discord: when it was posted, that it was posted without a notification, that it was held, or why it was not posted. (source §Records and measures, mock 06)
- **R57**: The catch-up message (R48) mentions the linked account when at least one alert it lists is of a kind that “Mention me for” (R14) has on. Otherwise it is posted without a mention. If Discord becomes reachable during quiet hours, it is posted without a notification and without a mention. (Q7)

# Plan

Source §One message per outage and §When Discord cannot be reached, mocks 01, 02, 04, 05 and 06.

1. Add `network_discord_unreachable_periods` and the Activity kind `discord_unreachable` with migration `0011`.
2. In `outbox.py`, on an Up alert mark the outage's Down message `edit_pending` and queue the reply unless the device was muted during the outage.
3. In `bot.py`, apply pending edits, wait out 429 answers, and record an edit that answers 404 as a note.
4. Add `backend/app/discord/unreachable.py`: open a period on a failed call, mark pending alerts held, probe, and close the period with its Activity entry.
5. On recovery post the catch-up message (mention rule R57), then an outage message for each device still down.
6. Add `discord` to `AlertRead` in `backend/app/network/activity.py` and `discord_unreachable_since` to `GET monitor` and `GET discord`.
7. Update `frontend/src/components/AlertCell.tsx`, `Header.tsx` and `DiscordCard.tsx`; seed one posted Discord message in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/architecture.md` and `okf/data-model.md`.

# Out of scope

- Anything not required by R19, R20, R21, R22, R47, R48, R49, R50, R51, R53, R57 of PRD-0002.
