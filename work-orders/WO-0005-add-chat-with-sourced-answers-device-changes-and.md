---
type: Work Order
id: WO-0005
title: Add chat with sourced answers, device changes and Undo
status: in_review
branch: wo/0005-add-chat-with-sourced-answers-device-changes-and
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: E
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
created: '2026-12-23T13:23:25Z'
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
acceptance:
- id: AC1
  text: An answer links only to records a read tool returned in that turn, and a turn that returned no
    records replies that it cannot answer.
  verify: docker compose exec -T api uv run pytest tests/chat/test_answers.py -q
- id: AC2
  text: A change from chat lists each value before and after and is recorded with source chat, and a request
    that matches several devices lists them and changes nothing.
  verify: docker compose exec -T api uv run pytest tests/chat/test_commands.py -q
- id: AC3
  text: Undo from chat or Activity restores every listed value and is recorded, and it is refused with
    a stated reason once a value was changed again or the device removed.
  verify: docker compose exec -T api uv run pytest tests/network/test_undo.py -q
- id: AC4
  text: Chat has no tool that removes a device or changes a setting and answers such a request with the
    screen where Chris can do it.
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
---

# Goal

Chat shows alerts with their actions, answers questions from the records with links to them, changes per-device values with Undo, and can be turned off without affecting the rest.
Requirements satisfied:

- **R2**: After the first scan, chat and the Review screen each state how many devices were found and that none raised an alert. (source §Requirements, First run and finding devices; mock 03)
- **R41**: Chat is a panel on the Overview, Device and Review screens and a full page that fits a phone screen. (source §Requirements, Chat; mock 01, mock 04)
- **R42**: Every alert appears in chat as a message at the time it is sent, with a link to the device. (source §Requirements, Chat; mock 04)
- **R43**: Chris can ask in plain language which devices are down or away, when and how often a device has been down, what joined in a period, and which device has a given address. (source §Requirements, Chat; mock 04)
- **R44**: Chat answers only from the monitor’s own records, and every answer that states a fact names the records it came from, with a link to them. (source §Requirements, Chat; mock 04)
- **R45**: When the records do not hold the answer, chat says it cannot answer and does not estimate. (source §Requirements, Chat; mock 04)
- **R46**: From chat Chris can name a device, keep it or mark it Not recognized, watch or stop watching it, set its down-after time, and mute it. (source §Requirements, Chat; mock 04)
- **R47**: After a change made from chat, chat lists each value it changed, before and after, and offers Undo. The same Undo is on the change’s entry in Activity. (source §Requirements, Chat; mock 04, mock 05)
- **R48**: When a request matches more than one device, chat lists the matches, asks which one, and changes nothing until Chris picks. (source §Requirements, Chat; mock 04)
- **R49**: Chat cannot remove a device or change anything on the Settings screen. Asked to, it says where in the web interface to do it. (source §Requirements, Chat; no mock)
- **R50**: With chat turned off or unavailable, every screen and action in the web interface still works and alerts still reach the notification channel. (source §Requirements, Chat; mock 06)
- **R53**: Each Down alert offers three actions: open the device, mute it for 1 hour, and mark the alert a false alarm. (source §Requirements, Alerts; mock 04)
- **R64**: Turning chat off hides the chat panel and stops questions and commands. Alerts sent while chat is off or unavailable are stored as chat messages with their original sent time and appear in the chat history when chat is turned back on, without being sent to the notification channel again. (Q14)
- **R65**: Undo stays available on a change, in chat and on its Activity entry, until any value that change set is changed again or the device is removed. There is no time limit. Undo restores every value the change listed and is itself recorded in Activity. Once Undo is no longer available, the entry says so. (Q18) ## Alerts

# Plan

Mock 04, both sizes; chat panel in mocks 01 to 03.

1. Add `backend/app/chat/model.py`: the client for Ollama's chat API with tools behind one function, configured by `CHAT_MODEL_URL` and `CHAT_MODEL` (default `qwen3:8b`) in `config.py`, and add the `ollama` service to `compose.yaml` with a named volume for the model and no published port.
2. Add `backend/app/chat/tools.py`: read tools over devices, outages, activity, checks and addresses that return record ids, and write tools for the R46 changes only.
3. Add `backend/app/chat/service.py`: run the tool loop, build sources from returned ids, give the fixed cannot-answer reply when there are none, and return matches without changing anything when several devices fit.
4. Add `backend/app/network/undo.py` and `POST network/activity/{id}/undo` with the R65 availability rule.
5. Add `GET/POST chat/messages`: 409 when chat is off, 503 when the model is unreachable, and the first-scan message written when the first scan ends.
6. Add `frontend/src/chat/` (`ChatPanel`, `ChatPage`, `AlertCard`, `ChangeCard`, `MatchPicker`) with polling, device links, the three Down actions and Undo.
7. Mount the panel on Overview, Device and Review, hide it when chat is off, and add Undo to `Activity.tsx`.
8. Add the tests named in the acceptance criteria and an OKF page on what chat sends to the model, how to pull the Qwen model into the `ollama` service, and the manual R43 to R48 check on the host.

# Out of scope

- Anything not required by R2, R41, R42, R43, R44, R45, R46, R47, R48, R49, R50, R53, R64, R65 of PRD-0001.
