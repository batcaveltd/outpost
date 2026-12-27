---
type: Playbook
title: Local development
description: How do I start outpost locally, sign in, simulate devices with the fake scanner, run its tests and linters, change the schema, and reset the database?
tags: [playbook, development, docker]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T14:30:00Z' }
status: draft
---

# Prerequisites

Docker (with Compose) and `make`. Python, Node, and their dependencies live in the images.

# Steps

1. `make up` — builds the images on first run, starts `db`, `api`, `monitor` and `web`,
   applies migrations, seeds the dev password, and waits until all four are healthy.
   If another stack holds 8003 or 5176: `make up API_PORT=8010 WEB_PORT=5183` (pass the
   same values to `make test`, `make lint` and `make health`).
2. Open http://localhost:5176 and sign in with `outpost-dev`. The seed also confirms the
   range `192.168.1.0/24` and adds the mock devices, so the header reads "Checking".
3. Edit code. The API reloads on save (`backend/app/`), the UI hot-swaps (`frontend/src/`).
4. `make test` — pytest against a scratch `outpost_test` database built by the real
   migrations, each test inside a rolled-back transaction, then vitest.
5. `make lint` — ruff, `ruff format --check`, and `tsc`. `make fmt` fixes formatting.
6. `make down` when finished. `make reset` also deletes the database volume, so the next
   start seeds the dev password again.

# Simulating the network

Docker on macOS cannot see hardware addresses on the LAN, so the dev `monitor` runs with
`SCANNER=fake` and reads `backend/dev/fake_network.json` on every check. Set a device's
`"answers"` to `false` to take it off the network (a watched one turns Down after its
down-after time), change its `"ip_address"` to record an IP change, add an entry to see a
New device, or set the router's entry to `false` to get a No data period. Follow it with
`docker compose logs -f monitor` and `make psql`.

Discord is faked the same way: `DISCORD_CLIENT=fake` answers as server Home, channel network
and account chris, accepts only the secret `outpost-dev`, and always finds the Link code. The
seed connects it when no connection exists, so Settings reads Connected; after Disconnect,
paste `outpost-dev`, press Check secret, then Link. `DISCORD_CLIENT=http make up` uses a real
bot instead ([Connecting Discord](connecting-discord.md)).

Alerts from these changes appear in Activity and as `chat_messages` rows. They reach a phone
only once an ntfy topic URL is set in Settings (subscribe to the same topic in the ntfy
app); without one, each alert notes "no notification channel is set". The seed also writes
Activity history (the printer's Down alert, a web change, a restart summary) while no web or
chat change exists. Clock times in alert text use `TZ` (default UTC):
`TZ=America/New_York make up`.

Chat needs its model pulled into the `ollama` service once
(`docker compose exec ollama ollama pull qwen3:8b`); until then questions answer 503 and
everything else works. See [Chat and the local model](chat-and-the-local-model.md).

To see the first-run range page, clear the range: `make psql`, then
`DELETE FROM network_settings WHERE key = 'network_range';`. The header then says it is
waiting, and links to `/range`.

# Changing the schema

1. Change or add models that inherit from `app.db.Base`, and import the module in
   `backend/migrations/env.py` so autogenerate sees it.
2. `make migration name="add widgets"` and read the generated file — autogenerate is a draft.
3. `make migrate` (also runs on every `api` container start).

# Changing dependencies

- Backend: edit `backend/pyproject.toml`, run `uv lock` in `backend/`, then `make up`.
- Frontend: `docker compose exec web npm install <pkg>`; commit `package.json` and
  `package-lock.json`.

# Troubleshooting

- 403 "answers only on the home network": the client address is outside
  `ALLOWED_CLIENT_NETWORKS` (`compose.yaml`). See [architecture](/architecture.md).
- Locked out in development: `make reset` and sign in with `outpost-dev` again.
