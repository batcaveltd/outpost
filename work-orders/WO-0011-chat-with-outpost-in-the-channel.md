---
type: Work Order
id: WO-0011
title: Chat with Outpost in the channel
status: in_review
branch: wo/0011-chat-with-outpost-in-the-channel
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: E
requirements:
- R4
- R32
- R33
- R34
- R35
- R36
- R37
- R38
- R39
- R40
- R41
created: '2026-12-27T17:33:40Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- click: Chat
- expect: From Discord
acceptance:
- id: AC1
  text: A message from the linked account in the channel is answered in the channel through `ask`, the
    reply names its records, and both messages are stored in the one history as from Discord.
  verify: docker compose exec -T api uv run pytest tests/discord/test_channel_chat.py -q
- id: AC2
  text: A message from another account, from a bot, in another channel or in a direct message gets no
    reply and stores nothing.
  verify: docker compose exec -T api uv run pytest tests/discord/test_channel_scope.py -q
- id: AC3
  text: A change made from the channel lists each value before and after with an Undo button, and a request
    matching several devices offers one button per device and Neither and changes nothing until one is
    pressed.
  verify: docker compose exec -T api uv run pytest tests/discord/test_channel_changes.py -q
- id: AC4
  text: When the model fails the reply says chat is not available right now, when chat is off the reply
    says so, and buttons work in both cases.
  verify: docker compose exec -T api uv run pytest tests/discord/test_channel_chat_unavailable.py -q
- id: AC5
  text: A question asked in chat in Outpost queues no Discord message.
  verify: docker compose exec -T api uv run pytest tests/discord/test_web_chat_not_mirrored.py -q
- id: AC6
  text: Chat in Outpost marks questions and answers that came from Discord with From Discord.
  verify: docker compose exec -T web npx vitest run src/chat/MessageItem.test.tsx src/chat/ChatPage.test.tsx
---

# Goal

Treat each message from the linked account in the channel as a chat question, answer through `ask` and `pick`, and mark those messages From Discord in chat in Outpost.
Requirements satisfied:

- **R4**: Outpost posts and reads in the chosen channel only. It does not read or post in any other channel, and it sends no direct messages. (source §Connecting Discord, mock 05)
- **R32**: Every message the linked account posts in the channel is a chat message to Outpost, and Outpost replies in the channel. No mention is needed. (source §Chat in the channel, mock 03)
- **R33**: Outpost does not reply to messages from anyone else. (source §Chat in the channel, mock 03)
- **R34**: Chat in the channel is the same chat as in Outpost: the same language model on the home machine and the same rules as PRD-0001 R43 to R49. (source §Chat in the channel, mock 03)
- **R35**: An answer in the channel names the records it came from. (source §Chat in the channel, mock 03)
- **R36**: A change made from the channel lists each value before and after and carries an Undo button. (source §Chat in the channel, mock 03)
- **R37**: When a request matches more than one device, the reply has one button per match and a Neither button, and nothing changes until the owner picks. (source §Chat in the channel, mock 03)
- **R38**: Questions and answers from the channel are part of the one chat history. They appear in chat in Outpost marked “From Discord”. (source §Chat in the channel, mock 07)
- **R39**: Messages typed in chat in Outpost are not posted to Discord. (source §Chat in the channel, mock 07)
- **R40**: When the language model does not answer, Outpost replies in the channel that chat is not available right now. Alerts and buttons still work. (source §Chat in the channel, mock 03)
- **R41**: With chat turned off in Settings, alerts, buttons and the daily summary still work, and a message in the channel gets one reply saying chat is off. (source §Chat in the channel, mock 05)

# Plan

Source §Chat in the channel, mocks 03, 05 and 07.

1. Migration `0013`: `chat_messages.origin`.
2. Give `ask` and `pick` in `backend/app/chat/service.py` a `source` that sets `origin` and reaches the write tools through `Context` in `backend/app/chat/tools.py`.
3. Add a decline path to `pick` for the Neither button, changing nothing.
4. Add `backend/app/discord/channel_chat.py`: accept a message only from the linked account in the chosen channel, call `ask`, and queue the reply; map `ChatOff` and `ModelUnavailable` to their fixed replies.
5. Render answers with their sources, changes with before, after and Undo, and matches with one button each and Neither, in `render.py`; route those buttons in `interactions.py`.
6. Add `origin` to `MessageRead`; show From Discord in `frontend/src/chat/MessageItem.tsx`; update the Chat card text in `Settings.tsx`.
7. Seed one question and answer from Discord in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/architecture.md`, `okf/data-model.md` and `okf/playbooks/chat-and-the-local-model.md`.

# Out of scope

- Anything not required by R4, R32, R33, R34, R35, R36, R37, R38, R39, R40, R41 of PRD-0002.
