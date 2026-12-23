---
type: Playbook
title: Local development
description: How do I start outpost locally, sign in, run its tests and linters, change the schema, and reset the database?
tags: [playbook, development, docker]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T13:41:52Z' }
status: draft
---

# Prerequisites

Docker (with Compose) and `make`. Python, Node, and their dependencies live in the images.

# Steps

1. `make up` — builds the images on first run, starts `db`, `api`, `monitor` and `web`,
   applies migrations, seeds the dev password, and waits until all four are healthy.
   If another stack holds 8000 or 5173: `make up API_PORT=8010 WEB_PORT=5183` (pass the
   same values to `make test`, `make lint` and `make health`).
2. Open http://localhost:5173 and sign in with `outpost-dev`.
3. Edit code. The API reloads on save (`backend/app/`), the UI hot-swaps (`frontend/src/`).
4. `make test` — pytest against a scratch `outpost_test` database built by the real
   migrations, each test inside a rolled-back transaction, then vitest.
5. `make lint` — ruff, `ruff format --check`, and `tsc`. `make fmt` fixes formatting.
6. `make down` when finished. `make reset` also deletes the database volume, so the next
   start seeds the dev password again.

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
