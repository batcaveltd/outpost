---
type: Work Order
id: WO-0001
title: Scaffold the stack with sign-in, settings and the app shell
status: proof_failed
branch: wo/0001-scaffold-the-stack-with-sign-in-settings-and-the
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: A
requirements:
- R62
- R63
- R66
created: '2026-12-23T13:23:25Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- expect: 'Module: Network'
- click: Settings
- expect: Keep history for
acceptance:
- id: AC1
  text: The API answers `/healthz` with 200 only when it can query Postgres.
  verify: curl -fsS http://localhost:8000/healthz
- id: AC2
  text: A versioned route called without a session returns 401.
  verify: curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/v1/network/settings | grep
    -qx 401
- id: AC3
  text: The password can be set once at first start, is stored only as a hash, signs Chris in, and can
    be changed from Settings.
  verify: docker compose exec -T api uv run pytest tests/test_auth.py -q
- id: AC4
  text: A request from an address outside the allowed networks gets 403 on every route except `/healthz`.
  verify: docker compose exec -T api uv run pytest tests/test_home_network_only.py -q
- id: AC5
  text: Every setting in Configuration reads back its default, saves a valid change with its change time,
    and rejects an invalid value with 422.
  verify: docker compose exec -T api uv run pytest tests/network/test_settings.py -q
- id: AC6
  text: The header names Network as the current module, lists no other module, and the Settings screen
    renders loading, error and saved states.
  verify: docker compose exec -T web npx vitest run src/components/Header.test.tsx src/pages/Settings.test.tsx
---

# Goal

Stand up the db, api, web and monitor services with one password account, the home-network guard, stored settings and the header.
Requirements satisfied:

- **R62**: The web interface requires Chris to sign in and answers only on the home network. (source §Requirements, Activity, records and measures; mock 06)
- **R63**: The header names Network as the current module and shows no other module. (source §Requirements, Activity, records and measures; mock 01)
- **R66**: Chris signs in with a password he sets at first start. There is one account and no self-service sign-up. The password is stored only as a hash and can be changed from Settings. (Q17)

# Plan

Mocks 01 (header) and 06.

1. Run `git init`, then add `Makefile`, `compose.yaml` (`db`, `api`, `web`, `monitor`, health checks, ports on `127.0.0.1`, `DEV_SEED=true`), `CLAUDE.md` and `.github/workflows/ci.yml`.
2. Add `backend/Dockerfile` (`dev` and `prod` on one `python:3.14` base with `arp-scan`), `backend/pyproject.toml`, `backend/uv.lock` and `backend/app/config.py`.
3. Add `backend/app/main.py` with `/healthz`, `backend/app/db.py` with `get_session`, and Alembic under `backend/migrations/`.
4. Add `backend/app/auth/` (argon2 hash, session cookie, the routes in API changes) and the migration for `accounts` and `sessions`.
5. Add the allowed-networks middleware in `backend/app/core/home_network.py`, configured by `ALLOWED_CLIENT_NETWORKS`.
6. Add `backend/app/network/settings.py` with routes, defaults and validation, including the ntfy topic URL, the `network_settings` migration, and an idempotent `backend/app/dev_seed.py` that sets the dev password `outpost-dev` when `DEV_SEED=true`.
7. Add `frontend/` (Vite, React 19, strict TypeScript, `src/api/`, `src/theme.css`, `Header`, `SignIn`, `SetPassword`, `Settings`) with its `Dockerfile` and tests.
8. Fill `okf/overview.md`, add architecture and data-model pages, run `brg okf index`, add a `log.md` entry.

# Out of scope

- Anything not required by R62, R63, R66 of PRD-0001.
