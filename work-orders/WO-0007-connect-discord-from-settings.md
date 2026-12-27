---
type: Work Order
id: WO-0007
title: Connect Discord from Settings
status: in_review
branch: wo/0007-connect-discord-from-settings
kind: feature
prd: PRD-0002
plan: PLAN-0002
plan_item: A
requirements:
- R1
- R2
- R3
- R6
- R8
created: '2026-12-27T17:33:40Z'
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
acceptance:
- id: AC1
  text: The Discord routes return 401 without a session.
  verify: curl -s -o /dev/null -w "%{http_code}" http://localhost:8003/api/v1/network/discord | grep -qx
    401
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
  text: The Discord card renders its loading, error, not connected, three-step connect (the third a code
    and a Link button) and connected states with Change, Replace and Disconnect.
  verify: docker compose exec -T web npx vitest run src/components/DiscordCard.test.tsx src/pages/Settings.test.tsx
---

# Goal

Store one Discord connection per instance, with its secret, server, channel and linked account, and manage it from a Discord card in Settings.
Requirements satisfied:

- **R1**: Settings has a Discord card where the owner connects Outpost to one Discord server, picks one channel in it, and links one Discord account as their own. The channel and the linked account can be changed later. (source §Connecting Discord, mock 05)
- **R2**: The Discord card shows whether Discord is connected and since when, the server, the channel, the linked account, and when the last message was delivered. (source §Connecting Discord, mock 05)
- **R3**: The secret that connects Outpost to Discord is entered once and stored on the machine Outpost runs on. The web interface never shows it or returns it afterwards. It can be replaced. (source §Connecting Discord, mock 05)
- **R6**: Disconnecting in Settings stops every post and reply in Discord. Alerts keep reaching chat in Outpost and ntfy as before. (source §Connecting Discord, mock 05)
- **R8**: The web interface still answers only on the home network (PRD-0001 R62). Nothing in this PRD makes Outpost reachable from the internet. (source §Connecting Discord, no mock)

# Plan

Source §Connecting Discord, mock 05.

1. Add `backend/app/discord/client.py`: the `DiscordClient` protocol, `HttpDiscordClient` (REST, bot token never logged) and `FakeDiscordClient`; add `discord_client` to `backend/app/config.py` and `DISCORD_CLIENT: fake` to `compose.yaml`.
2. Add `backend/app/discord/models.py` and migration `0009` for `network_discord_connection`.
3. Add `backend/app/discord/connection.py`: save the secret, list servers and channels, connect, link the account by its one-time code, change, disconnect, read.
4. Add `backend/app/discord/routes.py` with the six routes and register it in `backend/app/main.py`.
5. Connect the fake in `backend/app/dev_seed.py` at api start when no connection row exists.
6. Add `frontend/src/api/discord.ts` and `frontend/src/components/DiscordCard.tsx`, and place the card in `frontend/src/pages/Settings.tsx`.
7. Add tests under `backend/tests/discord/`, a Discord case in `backend/tests/test_home_network_only.py`, and `DiscordCard.test.tsx`.
8. Add `okf/playbooks/connecting-discord.md` (create the bot, intents, invite, limit to one channel, manual check); state in `docs/running-in-docker.md` that a `pg_dump` backup contains the bot token and that Replace in Settings rotates it; update `okf/architecture.md` and `okf/data-model.md`; run `brg okf index`.

# Out of scope

- Anything not required by R1, R2, R3, R6, R8 of PRD-0002.
