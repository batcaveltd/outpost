---
type: Architecture
title: outpost architecture
description: Which services make up outpost, how does a request reach the API, and how are sign-in and the home-network guard enforced?
tags: [architecture, overview]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T13:41:52Z' }
status: draft
---

# Services

| Service | Code | Dev address | Role |
|---|---|---|---|
| `db` | — | not published (`make psql`) | Postgres 19. Schema is owned by Alembic migrations. |
| `api` | `backend/` | http://localhost:8000 | FastAPI on Python 3.14; owns all data access. Runs migrations and the dev seed on start. |
| `monitor` | `backend/` | — | Same image as `api`, command `python -m app.network.monitor`. Until checks exist it only writes a heartbeat file its health check reads. |
| `web` | `frontend/` | http://localhost:5173 | React 19 + TypeScript, built with Vite. |

`API_PORT` and `WEB_PORT` move the host ports in `compose.yaml` and the Makefile.

# Request flow

The browser only talks to the UI's own origin. `/api/*` and `/healthz` are proxied to the
API by Vite in development and by Caddy in the production image, so there is no CORS and
no API URL in the bundle.

In the API, every request passes two gates:

1. `HomeNetworkOnly` (ASGI middleware, `backend/app/core/home_network.py`) returns 403 unless
   the client address is inside `ALLOWED_CLIENT_NETWORKS`. `/healthz` is exempt. The client
   address is the TCP peer, or, when the peer is in `TRUSTED_PROXY_NETWORKS`, the right-most
   `X-Forwarded-For` entry that is not a trusted proxy. Dev leaves `TRUSTED_PROXY_NETWORKS`
   blank: Vite does not add `X-Forwarded-For`, so the API sees the `web` container's address.
2. `current_account` (dependency) returns 401 unless the `outpost_session` cookie matches an
   unexpired row in `sessions`. Every router under `/api/v1/` uses it except `auth/*`.

# Sign-in

One account (R66). `GET auth/state` tells the UI whether a password exists. With none, the
UI shows `SetPassword` and `POST auth/password` creates the account and signs in; after that
the route answers 409. `POST auth/sign-in` checks the argon2 hash and sets an HttpOnly,
SameSite=Lax cookie holding a random token; only its SHA-256 is stored. `PUT auth/password`
needs the current password and ends every other session.

# Settings

`GET/PUT network/settings` read and write the Configuration values. Defaults and validation
live in the `NetworkSettings` model in `backend/app/network/settings.py`; a value is stored
only once it changes, with `changed_at`. A PUT carries any subset; one invalid value fails
the whole request with 422.

# Environments

One Dockerfile per service with `dev` and `prod` targets on the same base image and lockfile.
The backend base installs `arp-scan` for the monitor. Development bind-mounts source; `prod`
bakes it in and runs as a non-root user. `DEV_SEED=true` is set in `compose.yaml` only.
