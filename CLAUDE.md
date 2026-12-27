# outpost

Outpost watches the devices on a home network: what is connected, whether watched devices
are up, and alerts when something goes down or a new device joins. FastAPI, React, Postgres.

## Commands

- `make up` / `make down` — dev stack with hot reload: `db`, `api` (:8003), `web` (:5176),
  `monitor`, `discord` (posts the Discord outbox; the fake logs instead), `ollama`. Postgres
  is not published; use `make psql`. `API_PORT=… WEB_PORT=… make up`
  moves the host ports when another stack holds them.
- `make test` — pytest against a real Postgres, and vitest. `make lint` — ruff, format check, tsc.
- `make migration name="..."` then `make migrate` — schema changes are always Alembic migrations.
- `brg check` — the factory's machine-checked standards. Must pass before a proof can.
- Dev sign-in: the dev stack seeds the password `outpost-dev` (`DEV_SEED=true`, compose only).
- Production: `docker compose -f infra/compose.prod.yaml up -d --build --wait`, configured by
  `infra/.env`. Start, update, stop and back up: [docs/running-in-docker.md](docs/running-in-docker.md).

## Layout

- `backend/app/` — FastAPI. `auth/` (the one account, sessions), `core/home_network.py`
  (the 403 guard for clients outside `ALLOWED_CLIENT_NETWORKS`), `network/` (the Network
  module: settings, monitor), `discord/` (the connection, the outbox and `bot.py`, the
  `discord` service that posts it), `config.py` (the only place environment is read).
- `backend/migrations/` — Alembic. `backend/tests/` — pytest; each test rolls back.
- `frontend/src/` — React + TypeScript. `api/` is the only code that calls `fetch`;
  `components/`, `pages/`; tests sit next to the code as `*.test.tsx`.
- `infra/compose.prod.yaml` — the production stack; `docs/` — documentation for running it.
- `okf/` — this project's knowledge bundle (OKF v0.2). Start at `okf/index.md`.
- `prds/`, `plans/`, `work-orders/` — the factory's planning documents and proofs.

## Rules

- This project follows the bearington factory standards. Load them with `brg okf context`
  (they are printed in full) before planning or writing code; project-specific binding
  rules are `type: Standard` pages under `okf/`.
- Feature work starts from an approved PRD and an approved implementation plan. Do not
  build a work order whose plan is not approved; small PRD-less work uses `brg wo new`.
- Every versioned route except `auth/*` depends on `current_account` (401 without a session).
- Network tables carry the `network_` prefix and live in `backend/app/network/`.
- Source changes come with test changes in the same branch.
- When you learn something a later session would have to rediscover, add or update a
  page under `okf/`, then run `brg okf index && brg okf lint --strict`.
