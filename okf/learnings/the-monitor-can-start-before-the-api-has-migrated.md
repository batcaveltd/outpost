---
type: Learning
title: The monitor can start before the API has migrated
description: Why did the monitor exit with "relation network_monitor_state does not exist" after a schema change, and why does its startup retry?
tags: [docker, migrations, monitor]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T14:30:00Z' }
status: draft
---

# What happened

After migration `0004` was added, `docker compose up -d --wait` recreated the `monitor`
container (its environment had changed) while the running `api` container was still
healthy on the old schema. Compose's `depends_on: api: service_healthy` was already met, so
the monitor queried `network_monitor_state` before any `alembic upgrade head` had run, and
exited.

# Why

Only the `api` container applies migrations, and only when it starts. A healthy `api` says
nothing about whether the schema matches the code the monitor is running.

# How to apply

- The monitor's startup retries on any `SQLAlchemyError` every 5 seconds, touching its
  heartbeat file meanwhile, instead of exiting. Keep it that way.
- After adding a migration in development, restart the `api` (`docker compose restart api`)
  or run `make migrate`; the monitor picks the tables up on its next retry.
