---
type: Implementation Plan
id: PLAN-0002
title: 'Discord integration: connection, alerts, buttons, chat and daily summary'
status: approved
prd: PRD-0002
created: '2026-12-27T17:23:18Z'
revisions:
- at: '2026-12-27T17:28:46Z'
  by: claude-code/claude-fable-5-2
  note: Initial draft
- at: '2026-12-27T17:33:32Z'
  by: human:chrisantenesse
  note: Folded the answers from the discussion into the plan (revision drafted by claude-fable-5-2)
approved:
  by: human:chrisantenesse
  at: '2026-12-27T17:33:40Z'
  digest: 40045db77afe0646
verified:
- by: human:chrisantenesse
  at: '2026-12-27T17:33:40Z'
materialized:
  A: WO-0007
  B: WO-0008
  C: WO-0009
  D: WO-0010
  E: WO-0011
  F: WO-0012
work_orders:
- key: A
  title: Connect Discord from Settings
  requirements:
  - R1
  - R2
  - R3
  - R6
  - R8
  summary: Store one Discord connection per instance, with its secret, server, channel and linked account,
    and manage it from a Discord card in Settings.
  acceptance:
  - id: AC1
    text: The Discord routes return 401 without a session.
    verify: curl -s -o /dev/null -w "%{http_code}" http://localhost:8003/api/v1/network/discord | grep
      -qx 401
  - id: AC2
    text: Connecting with a valid secret, server and channel and linking the account by its one-time code
      stores the connection and reads back all R2 fields, a rejected secret answers 422, linking answers
      409 when no message holds the code, and the channel and account can be changed afterwards.
    verify: docker compose exec -T api uv run pytest tests/discord/test_connection.py -q
  - id: AC3
    text: No response from the Discord or settings routes and no log record contains the secret, and saving
      a new secret replaces the old one.
    verify: docker compose exec -T api uv run pytest tests/discord/test_secret.py -q
  - id: AC4
    text: Disconnecting deletes the stored secret and connection, and the card reads Not connected.
    verify: docker compose exec -T api uv run pytest tests/discord/test_disconnect.py -q
  - id: AC5
    text: A request from outside the allowed networks gets 403 on every Discord route.
    verify: docker compose exec -T api uv run pytest tests/test_home_network_only.py -q
  - id: AC6
    text: The Discord card renders its loading, error, not connected, three-step connect (the third a
      code and a Link button) and connected states with Change, Replace and Disconnect.
    verify: docker compose exec -T web npx vitest run src/components/DiscordCard.test.tsx src/pages/Settings.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - click: Settings
  - expect: Connected
  - click: Disconnect
  - expect: Not connected
  - fill:
      field: Connection secret
      value: outpost-dev
  - click: Check secret
  - click: Link
  - expect: Only this Discord account can press buttons or chat.
- key: B
  title: Post alerts to the Discord channel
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
  summary: Queue every sent alert for Discord beside the ntfy post and deliver it from a new `discord`
    service, with mentions, quiet hours, the address switch and Send test.
  acceptance:
  - id: AC1
    text: The `discord` compose service is healthy after `make up`.
    verify: docker compose ps discord --format '{{.Health}}' | grep -qx healthy
  - id: AC2
    text: With Discord connected and on, each kind of sent alert is posted once to the chosen channel
      with the content of R11 to R13 and an Open in Outpost link.
    verify: docker compose exec -T api uv run pytest tests/discord/test_alert_posts.py -q
  - id: AC3
    text: With Discord not connected or its switch off, no Discord message is queued and the chat and
      ntfy outcomes of every existing alert test are unchanged.
    verify: docker compose exec -T api uv run pytest tests/discord/test_discord_off.py tests/network/test_alerts.py
      tests/network/test_quiet_hours.py -q
  - id: AC4
    text: Mentions follow the Mention me for setting, quiet-hours alerts are posted silently with one
      mentioning summary when quiet hours end, and the restart summary and No data message are posted
      without a mention.
    verify: docker compose exec -T api uv run pytest tests/discord/test_mentions_and_quiet_hours.py -q
  - id: AC5
    text: With the address setting off, no rendered Discord message contains an IP or hardware address.
    verify: docker compose exec -T api uv run pytest tests/discord/test_addresses.py -q
  - id: AC6
    text: Send test posts to the channel and Settings shows one result each for chat, Discord and ntfy.
    verify: docker compose exec -T api uv run pytest tests/network/test_send_test.py -q && docker compose
      exec -T web npx vitest run src/components/SendTest.test.tsx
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
- key: C
  title: Keep one message per outage and hold alerts while Discord is unreachable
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
  summary: Edit the Down message and reply when a device returns, hold alerts through an unreachable period,
    post one catch-up, and show each alert's Discord outcome.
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
    text: A 429 answer delays a post by the stated time without opening an unreachable period, and an
      edit of a deleted message changes no alert, device or Activity entry.
    verify: docker compose exec -T api uv run pytest tests/discord/test_rate_limit_and_deleted.py -q
  - id: AC5
    text: Each alert in Activity states its Discord outcome as posted, posted without a notification,
      held, or not posted with the reason.
    verify: docker compose exec -T api uv run pytest tests/network/test_activity_api.py -q && docker compose
      exec -T web npx vitest run src/components/AlertCell.test.tsx
  - id: AC6
    text: While a period is open, the notice under the header and the Discord card say Discord is not
      reachable and since when.
    verify: docker compose exec -T web npx vitest run src/components/Header.test.tsx src/components/DiscordCard.test.tsx
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - click: Activity
  - expect: Posted to Discord
- key: D
  title: Act on alerts with buttons in Discord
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
  summary: Read button presses over the Gateway and run mute, false alarm, keep, Not recognized and Undo
    through the existing service functions with source `discord`.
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
    text: Undo from Discord or from Activity restores every value a Discord change set, an unavailable
      Undo says why, a false alarm marked in Discord counts in the false-alarm figure, and undoing a false
      alarm marked from the web clears it and lowers the figure.
    verify: docker compose exec -T api uv run pytest tests/discord/test_discord_undo.py tests/network/test_false_alarm_undo.py
      tests/network/test_measures.py -q
  - id: AC6
    text: Activity tags a Discord change Changed from Discord, and the alert's message in chat in Outpost
      says it was handled from Discord.
    verify: docker compose exec -T web npx vitest run src/chat/AlertCard.test.tsx src/pages/Activity.test.tsx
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
- key: E
  title: Chat with Outpost in the channel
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
  summary: Treat each message from the linked account in the channel as a chat question, answer through
    `ask` and `pick`, and mark those messages From Discord in chat in Outpost.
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
    text: A change made from the channel lists each value before and after with an Undo button, and a
      request matching several devices offers one button per device and Neither and changes nothing until
      one is pressed.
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
  demo:
  - goto: /
  - fill:
      field: Password
      value: outpost-dev
  - click: Sign in
  - click: Chat
  - expect: From Discord
- key: F
  title: Post the daily summary and show Discord in Activity and Settings
  requirements:
  - R42
  - R43
  - R44
  - R45
  - R46
  - R54
  - R56
  - R58
  summary: Have the monitor write one summary a day to chat and Discord, record summaries and unreachable
    periods in Activity behind a Discord filter, and add the four Discord figures.
  acceptance:
  - id: AC1
    text: At the set time the monitor writes one summary of the day before in the instance's time zone
      with the content of R43, as one line after a quiet day, to chat in Outpost and to the Discord queue.
    verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary.py -q
  - id: AC2
    text: While the setting is off or Discord is disconnected the monitor writes no chat message, outbox
      row, Activity entry or summary row, and the Review button is present only when New devices wait.
    verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary_switches.py -q
  - id: AC3
    text: A summary due while Discord is unreachable appears in chat in Outpost on time and is posted
      once after the catch-up message, marked with its due time and recorded as late, or recorded as not
      posted once the next one is due.
    verify: docker compose exec -T api uv run pytest tests/discord/test_daily_summary_late.py -q
  - id: AC4
    text: The Activity filter `discord` returns daily summaries, unreachable periods and changes made
      from Discord, and nothing else.
    verify: docker compose exec -T api uv run pytest tests/discord/test_activity_discord_filter.py -q
  - id: AC5
    text: The measures route returns the four R56 figures for the last 30 days or since the connection,
      whichever is shorter.
    verify: docker compose exec -T api uv run pytest tests/discord/test_discord_measures.py -q
  - id: AC6
    text: Settings shows the four figures, Activity has the Discord filter and Daily summary tag, and
      chat in Outpost shows the summary with its Review button.
    verify: docker compose exec -T web npx vitest run src/pages/Measures.test.tsx src/pages/Activity.test.tsx
      src/chat/ChatPage.test.tsx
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
---

# Approach

Outpost connects as a Discord bot that the owner creates in Discord's Developer Portal. Its bot token is the connection secret (R3). All traffic is outbound: REST over `httpx`, and one Gateway websocket over `websockets`. Button presses arrive on that websocket, so no route into Outpost exists (R8).

The code is a new module, `backend/app/discord/`, and a new compose service, `discord` (the backend image, `python -m app.discord.bot`).

- **Posting is an outbox.** `send_alert` still decides. Beside the ntfy post it writes a `network_discord_messages` row in the check's transaction. The `discord` service posts pending rows every 2 seconds, waits out 429 answers, and owns held alerts, the catch-up and edits. A check never waits on Discord.
- **The monitor writes the daily summary**, as a chat message and an outbox row, so its arrival still shows the monitor runs. While the summary is off or Discord is disconnected it writes nothing.
- **The Gateway reader calls plain handlers.** Buttons call `mute_device`, `keep_devices`, `mark_not_recognized`, `mark_false_alarm` and `undo_change`. Channel messages call `ask` and `pick`. All pass source `discord`.
- **The account is linked with a one-time code.** The owner posts the code in the chosen channel; Outpost reads the channel's recent messages over REST and links the author of the message holding it. No Server Members intent is requested.
- **Open in Outpost links use the browser's origin**, sent by the Discord card when the owner connects or changes the connection and stored as `web_url`. An owner who moves Outpost to another address re-saves the connection from that address.
- **Unreachable** means a connection error, a timeout or a 5xx from REST. 401, 403 and 404 are recorded as not posted with the reason, and are not held.
- **Messages are rendered when posted**, from the device as it is then. R11's running time is Discord's relative timestamp markup. Silent posts use the suppress-notifications flag. Private answers are ephemeral replies.
- **Development uses a fake.** `DISCORD_CLIENT=fake` in `compose.yaml` selects `FakeDiscordClient`, as `SCANNER=fake` does for the scanner: server Home, channel network, the code message from chris, secret `outpost-dev`. The dev seed connects it.

Dependency: `websockets` becomes a direct dependency. It is already locked through `uvicorn[standard]`.

# Data model changes

One migration per work order, `0009` to `0014`. Retention deletes the three history tables by age.

| Table | Work order | Change |
|---|---|---|
| `network_discord_connection` | A | New, single row: `bot_token` (plain text), `token_saved_at`, server, channel and linked account ids and names, `web_url`, `connected_at`, `last_delivered_at`. Disconnect deletes the row. |
| `network_settings` | B, F | New keys: `discord_alerts` (true), `discord_mentions` (`{down, new_devices, up, daily_summary}`), `discord_show_addresses` (true), `daily_summary_enabled` (true), `daily_summary_time` (08:00). |
| `network_discord_messages` | B, C | New: `kind`, `alert_id`, `chat_message_id`, `reply_to_id`, `status` (`pending`, `posted`, `held`, `caught_up`, `failed`, `skipped`), `silent`, `mentioned`, `edit_pending`, `discord_message_id` (unique), `queued_at`, `posted_at`, `edited_at`, `note`, `unreachable_period_id`. `CHECK` on kind and status; FKs indexed. |
| `network_alerts` | B | Unchanged. `channel_posted_at` and `channel_note` are the ntfy outcome; the Discord outcome is the alert's message row. |
| `network_discord_unreachable_periods` | C | New: `started_at`, `ended_at`; one open row (partial unique index). |
| `network_activity` | C, D, F | Source gains `discord`. Kinds gain `discord_unreachable`, `alert_false_alarm`, `daily_summary`. New `alert_id` (FK, indexed): the alert a change was made from. |
| `chat_messages` | E, F | New `origin` (`web`, `discord`; default `web`, `NOT NULL`, `CHECK`). Kind gains `daily_summary`. |
| `network_daily_summaries` | F | New: `day` (unique), `due_at`, `text`, `status` (`pending`, `posted`, `posted_late`, `skipped`), `posted_at`, `chat_message_id`. |

# API changes

All under `/api/v1/network/`, behind `current_account` and the home-network guard.

| Route | Work order | Change |
|---|---|---|
| `GET discord` | A, C | New. Connection state without the secret; `unreachable_since` from C. |
| `PUT discord/secret` | A | New. Checks the secret with Discord, stores it, returns the servers the bot is in. 422 when Discord rejects it, 502 when Discord does not answer. |
| `GET discord/servers/{id}/channels` | A | New. The channel picker for step 2. 409 with no secret stored. |
| `PUT discord/connection` | A | New. Sets server, channel and `web_url`; 422 when server and channel do not belong together or `web_url` is not an http(s) origin with no path. |
| `POST discord/link` | A | New. Links the author of the channel message holding the code; 409 when no message holds it. |
| `DELETE discord` | A | New. Disconnects. |
| `GET/PUT settings` | B, F | The new keys. |
| `POST alerts/test` | B | Response gains one result each for `chat`, `discord` and `ntfy`. |
| `GET monitor` | C | Gains `discord_unreachable_since`. |
| `GET activity` | C, D, F | Alerts gain `discord`; `kind=changes` includes source `discord`; new `kind=discord`. |
| `POST alerts/{id}/false-alarm` | D | Also writes an undoable `alert_false_alarm` entry. |
| `GET chat/messages` | D, E, F | Messages gain `origin` and, on alerts, `handled`; new kind `daily_summary`. |
| `GET measures` | F | Gains `discord`, null while not connected. |

# UI changes

- **Settings** (mock 05). New `DiscordCard`: not connected with three steps, connected with Change, Replace and Disconnect, and the unreachable notice. Step 1 has a `Check secret` button, which the mock does not show; the channel picker needs a checked secret. Step 3 shows a short code and a `Link` button instead of the mock's picker: the owner posts the code in the chosen channel and presses Link. Change uses the same step. The card sends the browser's origin when connecting or changing. The Alerts card lists Discord under Send alerts to and shows three Send test results. New In Discord card. New wording on the Chat card. Four Discord tiles in `Measures`.
- **Header** (mock 05). A notice under the header while Discord is unreachable.
- **Activity** (mock 06). Discord filter; Changed from Discord, Daily summary and Discord tags; a Discord line in the Alert column.
- **Chat** (mock 07). From Discord tag on messages, the daily summary with its Review button, and a handled line with Undo on an alert.

Every new view renders loading, empty and error states. All calls go through a new `frontend/src/api/discord.ts`.

# Test strategy

- No test and no `verify` command talks to Discord. REST tests build `HttpDiscordClient` on an `httpx.MockTransport`, as the ntfy tests do. Handler tests pass decoded Gateway events to plain functions with a real Postgres session and a recording client.
- The Gateway loop is tested against a scripted websocket server in the test process: hello, identify, heartbeat, resume. Sleep and clock are injected, so no test waits on wall-clock time.
- Each limit has its own test: a 429, an unreachable period, quiet hours, and a late summary are never combined in one test.
- Every new route has a success case, one validation failure, 401, and its 404 or 409 branches.
- Frontend tests stub `fetch` only.
- One manual check against a real Discord server before release, written as a playbook in work order A and extended by each later one.

# Risks

- **Privileged intent.** Reading channel messages without a mention needs Discord's Message Content intent, switched on by the owner in the Developer Portal. Without it the Gateway refuses the connection; the card must say so.
- **Hand-written Gateway client.** Reconnect and resume errors would stop buttons and chat, not alerts: delivery uses REST only. `discord.py` is reconsidered only if reconnect and resume prove unreliable in the manual check.
- **Form fields.** Whether a Discord form may hold a choice field for Watch it is unconfirmed; Discord's component reference settles it. The fallback is a yes or no text field.
- **Secret in backups.** The bot token is stored as plain text, so a `pg_dump` backup contains it; `docs/running-in-docker.md` says so and names Replace in Settings as the way to rotate it.
- **Channel scope.** Discord grants access per server. R4 holds because Outpost ignores other channels; the playbook also limits the bot's role to the one channel.
- **Outbox delay.** Posting adds up to 2 seconds, well inside the 30-second target.

# Questions for the engineer

- Q1: Which Gateway client? Options: write a small one on `websockets` and `httpx`, both already locked; add `discord.py` as a new dependency.
  - Answer: Write a small Gateway client in `backend/app/discord/gateway.py` on `websockets` and `httpx`; do not add `discord.py`. Both are already in `backend/uv.lock` (`websockets` through `uvicorn[standard]`, promoted to a direct dependency), and the client covers only identify, heartbeat, resume and dispatch, tested against a scripted websocket server. Revisit `discord.py` only if reconnect and resume prove unreliable in the manual check against a real server.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z
- Q2: How does the owner link their account (R1)? Options: pick from the server's members as mock 05 shows, which needs Discord's Server Members privileged intent; type a one-time code in the channel, which needs no extra access but changes step 3 of the mock.
  - Answer: The owner links their account with a one-time code: step 3 of the Discord card shows a short code, the owner posts it in the chosen channel and presses Link, and Outpost reads the channel's recent messages over REST and links the author of the message holding the code; Change uses the same step. No Server Members intent is requested, so `GET discord/servers/{id}/members` is dropped, `PUT discord/connection` takes the server and channel only, a new `POST discord/link` does the linking (409 when no message holds the code), and step 3 of mock 05 becomes the code and a Link button instead of a picker. Work order A needs no Gateway for this; `FakeDiscordClient` returns the code message from chris.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z
- Q3: Where does the Open in Outpost address come from (R13)? Options: the browser's origin when the owner connects or changes Discord, stored on the connection; a `WEB_URL` value in `infra/.env`.
  - Answer: The Open in Outpost address is the browser's origin, sent by the Discord card when the owner connects or changes the connection and stored as `web_url` on `network_discord_connection`. `PUT discord/connection` validates it as an http(s) origin with no path. No `WEB_URL` is added to `infra/.env`; an owner who moves Outpost to another address re-saves the connection from that address.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z
- Q4: How is the bot token stored (R3)? Options: as plain text in the connection row, in the database on the home machine; encrypted with a key from `infra/.env`.
  - Answer: Store the bot token as plain text in `network_discord_connection.bot_token`, in the database on the home machine. It is never returned by any route or written to a log (work order A, AC3), and `docs/running-in-docker.md` states that a `pg_dump` backup contains it and that Replace in Settings is how to rotate it. No encryption key is added to `infra/.env` and no new dependency is needed.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z
- Q5: Does a false alarm become an undoable Activity entry for every source, or only when marked in Discord? Options: every source, so web and chat gain Undo for it too; Discord only.
  - Answer: Every source. `mark_false_alarm` takes a `source` and always writes an undoable `alert_false_alarm` Activity entry, so a false alarm marked from the web or chat in Outpost can be undone from Activity as well as one marked in Discord (R26, R27, R52). Undo clears `false_alarm_at`, so the false-alarm figure (R55) drops back; work order D covers the web path with a test.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z
- Q6: When Discord is disconnected or the daily summary is off, should the summary still appear in chat in Outpost (R45, R46)? Options: no, nothing is written; yes, chat in Outpost gets it regardless of Discord.
  - Answer: No. While the daily summary is off or Discord is disconnected, the monitor writes no summary anywhere: no chat message in Outpost, no outbox row, no Activity entry and no `network_daily_summaries` row. This keeps R7 (chat unchanged until Discord is connected) and is what work order F's AC2 tests. A summary held because Discord is unreachable (R58) is a different case and still appears in chat in Outpost on time.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:30:22Z

# Work orders

## A — Connect Discord from Settings

Source §Connecting Discord, mock 05.

1. Add `backend/app/discord/client.py`: the `DiscordClient` protocol, `HttpDiscordClient` (REST, bot token never logged) and `FakeDiscordClient`; add `discord_client` to `backend/app/config.py` and `DISCORD_CLIENT: fake` to `compose.yaml`.
2. Add `backend/app/discord/models.py` and migration `0009` for `network_discord_connection`.
3. Add `backend/app/discord/connection.py`: save the secret, list servers and channels, connect, link the account by its one-time code, change, disconnect, read.
4. Add `backend/app/discord/routes.py` with the six routes and register it in `backend/app/main.py`.
5. Connect the fake in `backend/app/dev_seed.py` at api start when no connection row exists.
6. Add `frontend/src/api/discord.ts` and `frontend/src/components/DiscordCard.tsx`, and place the card in `frontend/src/pages/Settings.tsx`.
7. Add tests under `backend/tests/discord/`, a Discord case in `backend/tests/test_home_network_only.py`, and `DiscordCard.test.tsx`.
8. Add `okf/playbooks/connecting-discord.md` (create the bot, intents, invite, limit to one channel, manual check); state in `docs/running-in-docker.md` that a `pg_dump` backup contains the bot token and that Replace in Settings rotates it; update `okf/architecture.md` and `okf/data-model.md`; run `brg okf index`.

## B — Post alerts to the Discord channel

Source §Alerts in the channel, mocks 01, 04 and 05.

1. Add the B settings keys to `NetworkSettings` in `backend/app/network/settings.py`.
2. Add `network_discord_messages` to `backend/app/discord/models.py` with migration `0010`.
3. Add `backend/app/discord/render.py`: one function per message kind, taking the mention, silent and address choices.
4. Add `backend/app/discord/outbox.py` and call it from `send_alert`, `send_quiet_hours_summary`, `restart_summary` and `_record_no_data` in `backend/app/network/alerts.py` and `checks.py`.
5. Add `backend/app/discord/bot.py`: the delivery loop, a heartbeat file and `--healthcheck`; add the `discord` service to `compose.yaml` and `infra/compose.prod.yaml`.
6. Make `send_test_alert` post to Discord directly and return the three results; update `POST alerts/test` in `backend/app/network/routes.py`.
7. Update the Alerts card, add the In Discord card in `Settings.tsx`, and update `frontend/src/components/SendTest.tsx` and `frontend/src/api/settings.ts`.
8. Add the tests named in AC2 to AC6; update `okf/`, `CLAUDE.md` and `docs/running-in-docker.md` for the new service.

## C — Keep one message per outage and hold alerts while Discord is unreachable

Source §One message per outage and §When Discord cannot be reached, mocks 01, 02, 04, 05 and 06.

1. Add `network_discord_unreachable_periods` and the Activity kind `discord_unreachable` with migration `0011`.
2. In `outbox.py`, on an Up alert mark the outage's Down message `edit_pending` and queue the reply unless the device was muted during the outage.
3. In `bot.py`, apply pending edits, wait out 429 answers, and record an edit that answers 404 as a note.
4. Add `backend/app/discord/unreachable.py`: open a period on a failed call, mark pending alerts held, probe, and close the period with its Activity entry.
5. On recovery post the catch-up message (mention rule R57), then an outage message for each device still down.
6. Add `discord` to `AlertRead` in `backend/app/network/activity.py` and `discord_unreachable_since` to `GET monitor` and `GET discord`.
7. Update `frontend/src/components/AlertCell.tsx`, `Header.tsx` and `DiscordCard.tsx`; seed one posted Discord message in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/architecture.md` and `okf/data-model.md`.

## D — Act on alerts with buttons in Discord

Source §Buttons and §Records and measures, mocks 01, 02, 06 and 07.

1. Migration `0012`: Activity source `discord`, kind `alert_false_alarm`, and `network_activity.alert_id`; widen `Source` in `backend/app/network/devices.py` and `CHANGE_SOURCES` in `undo.py`.
2. Give `mark_false_alarm` a `source`, have it write the entry for every source, and teach `undo.py` to undo it by clearing `false_alarm_at`.
3. Add `backend/app/discord/gateway.py`: identify with three intents, heartbeat, resume, and hand events to a dispatcher; start it from `bot.py`.
4. Add `backend/app/discord/interactions.py`: handlers for Mute, Unmute, False alarm, Name and keep with its form, Not recognized and Undo, each checking the linked account and the device as it is now.
5. Add the buttons, the changed-by line and the Review pointer (R31) to `render.py`.
6. Add `handled` to alert messages in `backend/app/chat/service.py` and include source `discord` under `kind=changes` in `activity.py`.
7. Update `frontend/src/chat/AlertCard.tsx` and `frontend/src/components/ActivityWhat.tsx`; seed one Discord change in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/` and the playbook's manual check.

## E — Chat with Outpost in the channel

Source §Chat in the channel, mocks 03, 05 and 07.

1. Migration `0013`: `chat_messages.origin`.
2. Give `ask` and `pick` in `backend/app/chat/service.py` a `source` that sets `origin` and reaches the write tools through `Context` in `backend/app/chat/tools.py`.
3. Add a decline path to `pick` for the Neither button, changing nothing.
4. Add `backend/app/discord/channel_chat.py`: accept a message only from the linked account in the chosen channel, call `ask`, and queue the reply; map `ChatOff` and `ModelUnavailable` to their fixed replies.
5. Render answers with their sources, changes with before, after and Undo, and matches with one button each and Neither, in `render.py`; route those buttons in `interactions.py`.
6. Add `origin` to `MessageRead`; show From Discord in `frontend/src/chat/MessageItem.tsx`; update the Chat card text in `Settings.tsx`.
7. Seed one question and answer from Discord in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/architecture.md`, `okf/data-model.md` and `okf/playbooks/chat-and-the-local-model.md`.

## F — Post the daily summary and show Discord in Activity and Settings

Source §Daily summary and §Records and measures, mocks 04, 05, 06 and 07.

1. Add `daily_summary_enabled` and `daily_summary_time` to `NetworkSettings`; migration `0014` for `network_daily_summaries`, chat kind `daily_summary` and Activity kind `daily_summary`.
2. Add `backend/app/discord/daily_summary.py`: build the R43 content for the day before in `TZ`, or the one-line form, from `uptime.py`, `review.py` and the No data periods.
3. Call it from `tick` in `backend/app/network/monitor.py` once the time has passed and no row exists for the day; write the chat message, the outbox row and the Activity entry. Write nothing while the summary is off or Discord is disconnected.
4. In `bot.py` post a held summary after the catch-up marked with its due time, and mark the older one skipped when the next is due.
5. Add `kind=discord` to `list_activity` and the four figures to `read_measures` in `backend/app/network/measures.py`.
6. Add the daily summary controls to the In Discord card, the tiles to `frontend/src/pages/Measures.tsx`, the filter and tags to `Activity.tsx`, and a summary card to `frontend/src/chat/`.
7. Add the new tables to `backend/app/network/retention.py`; seed one posted summary in `dev_seed.py`.
8. Add the tests named in AC1 to AC6; update `okf/` and add a `log.md` entry.
