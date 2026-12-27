---
type: Work Order
id: WO-0010
title: Act on alerts with buttons in Discord
status: in_review
branch: wo/0010-act-on-alerts-with-buttons-in-discord
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: D
requirements:
- R5
- R23
- R24
- R25
- R26
- R27
- R28
- R29
- R30
- R31
- R52
- R55
created: '2026-12-27T17:33:40Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- click: Activity
- expect: Changed from Discord
- click: Chat
- expect: Changed from Discord at
acceptance:
- id: AC1
  text: The Gateway client identifies with the guild, guild-message and message-content intents only,
    and passes each interaction to its handler.
  verify: docker compose exec -T api uv run pytest tests/discord/test_gateway.py -q
- id: AC2
  text: Each alert kind carries the buttons of R23 and R24, and a press by the linked account changes
    the device, records the change with source `discord`, and edits the message as R26 and R28 say.
  verify: docker compose exec -T api uv run pytest tests/discord/test_buttons.py -q
- id: AC3
  text: Name and keep opens a form, and submitting it keeps the device with that name and watch choice.
  verify: docker compose exec -T api uv run pytest tests/discord/test_name_and_keep.py -q
- id: AC4
  text: A press by any other account, on a removed device, or for an action that no longer applies gets
    a private answer and changes nothing.
  verify: docker compose exec -T api uv run pytest tests/discord/test_button_refusals.py -q
- id: AC5
  text: Undo from Discord or from Activity restores every value a Discord change set, an unavailable Undo
    says why, a false alarm marked in Discord counts in the false-alarm figure, and undoing a false alarm
    marked from the web clears it and lowers the figure.
  verify: docker compose exec -T api uv run pytest tests/discord/test_discord_undo.py tests/network/test_false_alarm_undo.py
    tests/network/test_measures.py -q
- id: AC6
  text: Activity tags a Discord change Changed from Discord, and the alert's message in chat in Outpost
    says it was handled from Discord.
  verify: docker compose exec -T web npx vitest run src/chat/AlertCard.test.tsx src/pages/Activity.test.tsx
---

# Goal

Read button presses over the Gateway and run mute, false alarm, keep, Not recognized and Undo through the existing service functions with source `discord`.
Requirements satisfied:

- **R5**: Outpost acts on buttons and messages from the linked account only. (source §Connecting Discord, mock 02, mock 03)
- **R23**: A Down alert has the buttons Mute 1 hour, False alarm and Open in Outpost, the same three actions as in chat in Outpost (PRD-0001 R53). (source §Buttons, mock 01)
- **R24**: A new-device alert has Name and keep, Not recognized and Open in Outpost. A Not recognized rejoin alert has Name and keep and Open in Outpost. (source §Buttons, mock 01)
- **R25**: Name and keep opens a form that asks for a name and whether to watch the device. Submitting it keeps the device. (source §Buttons, mock 02)
- **R26**: After a button is used, Outpost edits the message to say what changed, which account did it and when, and offers Undo. (source §Buttons, mock 02)
- **R27**: Undo in Discord follows PRD-0001 R65: it restores every value the change set, and when Undo is no longer available the message says so instead of offering it. (source §Buttons, mock 02)
- **R28**: After Mute 1 hour, the message shows when the mute ends and the button reads Unmute. (source §Buttons, mock 02)
- **R29**: A button pressed by anyone other than the linked account changes nothing. That person gets an answer that only they can see. (source §Buttons, mock 02)
- **R30**: A button acts on the device as it is now. If the action no longer applies, or the device was removed, Outpost says why and changes nothing. (source §Buttons, mock 02)
- **R31**: Merging a new device into one the owner already has is not offered in Discord. The new-device alert points to Review in Outpost. (source §Buttons, mock 01)
- **R52**: A change made from Discord is recorded in Activity with the source Discord, beside web and chat, and can be undone from Activity. An alert handled from Discord says so on its message in chat in Outpost. (source §Records and measures, mock 06, mock 07)
- **R55**: A false alarm marked in Discord counts in the false-alarm figure of PRD-0001 R60. (source §Records and measures, mock 06)

# Plan

Source §Buttons and §Records and measures, mocks 01, 02, 06 and 07.

1. Migration `0012`: Activity source `discord`, kind `alert_false_alarm`, and `network_activity.alert_id`; widen `Source` in `backend/app/network/devices.py` and `CHANGE_SOURCES` in `undo.py`.
2. Give `mark_false_alarm` a `source`, have it write the entry for every source, and teach `undo.py` to undo it by clearing `false_alarm_at`.
3. Add `backend/app/discord/gateway.py`: identify with three intents, heartbeat, resume, and hand events to a dispatcher; start it from `bot.py`.
4. Add `backend/app/discord/interactions.py`: handlers for Mute, Unmute, False alarm, Name and keep with its form, Not recognized and Undo, each checking the linked account and the device as it is now.
5. Add the buttons, the changed-by line and the Review pointer (R31) to `render.py`.
6. Add `handled` to alert messages in `backend/app/chat/service.py` and include source `discord` under `kind=changes` in `activity.py`.
7. Update `frontend/src/chat/AlertCard.tsx` and `frontend/src/components/ActivityWhat.tsx`; seed one Discord change in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/` and the playbook's manual check.

# Out of scope

- Anything not required by R5, R23, R24, R25, R26, R27, R28, R29, R30, R31, R52, R55 of PRD-0002.
