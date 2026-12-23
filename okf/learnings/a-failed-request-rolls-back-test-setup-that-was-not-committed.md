---
type: Learning
title: A failed request rolls back test setup that was not committed
description: Why did rows a test created vanish after an API call that returned 409 or 404, and how should a test that expects an error response set up its data?
tags: [testing, database]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T15:00:00Z' }
status: draft
---

# What happened

A Review test ran `run_check` on the `db` session to create devices, then called
`POST network/devices/{id}/merge` and got the expected 409. The next line,
`device_for(db, ...)`, found no devices at all: the scan was gone.

# Why

API tests share one session with the app (`make_client` in `backend/tests/conftest.py`).
The overridden `get_session` commits after a handler succeeds and calls `db.rollback()` when
it raises, including an `HTTPException`. The session runs in `create_savepoint` mode, so that
rollback undoes everything since the last commit, which includes setup written directly on
`db` before the request. A successful request commits, which is why the same setup survives
in tests whose first call succeeds.

# How to apply

- In a fixture that writes data directly and is followed by a request that may fail, end
  the setup with `db.commit()`. It only releases the savepoint; the outer transaction still
  rolls everything back when the test ends. `first_scan` in `tests/network/test_review.py`
  does this.
- Or make a successful request first (for example a GET), which commits for you.
