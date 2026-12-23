---
type: Learning
title: A port conflict can pass the health check against another app
description: Why did WO-0001's proof pass HEALTH and AC1 but fail everything else, and why are the dev ports 8003 and 5176?
tags: [docker, proof, ports]
generated: { by: claude-code/claude-opus-5-6, at: '2026-12-23T14:10:00Z' }
status: draft
---

# What happened

The first proof of WO-0001 failed lint, tests and AC2 to AC6 with `Bind for 0.0.0.0:8000
failed: port is already allocated`, while HEALTH and AC1 passed. Another project's stack
held 8000 and 5173 and answered `/healthz` and `/` itself.

# Why

`make health` checks only that something answers on the host ports. `brg prove` starts the
stack only when health fails, so a passing answer from another app hides the conflict until
`make lint` runs `make up`.

# How to apply

- Outpost's defaults are 8003 (API) and 5176 (UI). They appear in `Makefile`,
  `compose.yaml` and `factory.toml` `[urls]`; change them together.
- A `verify` command that uses a host port must name 8003 or 5176. PLAN-0001 still shows
  8000 in work order A, because editing an approved plan voids its approval.
- If health passes but `docker compose ps` shows no `api`, look for another stack on the port.
