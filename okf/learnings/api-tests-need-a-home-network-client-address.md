---
type: Learning
title: API tests need a home-network client address
description: Why does every API test get 403, and how do tests set the client address the home-network guard checks?
tags: [testing, security]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T13:41:52Z' }
status: draft
---

# What happened

Starlette's `TestClient` reports the client host as the string `testclient`, which is not an
IP address. `HomeNetworkOnly` refuses any client it cannot parse, so every route but
`/healthz` answered 403 in tests.

# Why

The guard fails closed: an unknown address is outside the home network (R62).

# How to apply

- Build clients with `make_client(db, client=(ip, port))` from `backend/tests/conftest.py`.
  The `client` fixture uses `HOME_CLIENT` (`192.168.1.20`); use an address such as
  `203.0.113.7` to test refusal.
- Test `X-Forwarded-For` handling on a bare Starlette app wrapped in `HomeNetworkOnly`
  with explicit `trusted_proxies`, as `tests/test_home_network_only.py` does; the real app
  reads its networks once at import.
