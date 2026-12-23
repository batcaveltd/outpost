---
type: Reference
title: outpost data model
description: Which tables does outpost have, what does each row mean, and which invariants does the database enforce?
tags: [data-model, database]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T13:41:52Z' }
status: draft
---

All instants are `timestamptz`; keys are `uuid` unless noted. Network tables carry the
`network_` prefix.

| Table | Migration | Row means | Invariants |
|---|---|---|---|
| `accounts` | `0002` | The one account: `password_hash` (argon2id) | `singleton` is `NOT NULL`, `CHECK (singleton)` and `UNIQUE`, so a second row fails |
| `sessions` | `0002` | A signed-in browser: `token_hash` (SHA-256 of the cookie), `expires_at` | FK `account_id` → `accounts` on delete cascade, indexed; `token_hash` `UNIQUE` |
| `network_settings` | `0003` | A Configuration value that has changed from its default: `key` (primary key), `value` (JSONB), `changed_at` | A key with no row reads as its default |

# Settings keys

Defaults and ranges are in `NetworkSettings` (`backend/app/network/settings.py`):
`network_range` (IPv4 /16–/30, null until confirmed), `check_interval_seconds` (60),
`down_after_minutes` (3), `repeated_outage_limit` (3 per rolling hour),
`watch_new_devices` (false), `alert_on_not_recognized_rejoin` (true),
`phone_notifications` (true), `ntfy_topic_url` (https, null), `quiet_hours`
(`{start, end}` or null), `chat_enabled` (true), `retention_months` (12).
