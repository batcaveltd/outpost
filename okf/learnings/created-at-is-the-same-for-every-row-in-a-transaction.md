---
type: Learning
title: created_at is the same for every row written in one transaction
description: Why can't a test or a query order rows by created_at to get the order they were written, and what should it order by instead?
tags: [testing, database]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T15:10:00Z' }
status: draft
---

# What happened

Alert tests listed `network_alerts` rows ordered by `created_at` to check the order alerts
were raised. Every row had the same `created_at`, so the order was arbitrary.

# Why

`created_at` uses `server_default=func.now()`. Postgres `now()` is the start time of the
current transaction, not the moment of the insert. Each backend test runs inside one outer
transaction, and the monitor writes a whole check in one transaction, so every row a test or
a check writes shares one `created_at`.

# How to apply

- Order by a domain instant the code sets explicitly: `Activity.at`, `Alert.changed_at`,
  `ChatMessage.at`, `StatePeriod.started_at`. Tests pass those instants in (`at(seconds)`).
- Use `created_at` only as a last tie-breaker, never as the only order.
- Need the insert moment itself? Use `clock_timestamp()`, but prefer passing `now` in.
