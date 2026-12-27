---
type: Learning
title: pytest collects app code whose name starts with test
description: Why must app functions and classes not be named test_… or Test…, and how do Discord tests share the monitor tests' fixtures without ruff errors?
tags: [learning, pytest, testing]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-27T18:10:00Z' }
status: draft
---

# What happened

The Discord renderer had a `test_message` function, and Send test returned a pydantic
`TestResults` model. A test module that imports either makes pytest collect it: the function
runs as a test with the wrong arguments, and the class gives a "cannot collect test class"
warning, because pytest looks at every name in a test module's namespace, imported or not.
They are now `send_test_message` and `SendTestResults`.

The Discord tests also need the monitor tests' `confirmed` and `channel` fixtures, which live
in `tests/network/conftest.py`. A fixture is visible only below the conftest that defines it,
so `tests/discord/conftest.py` imports the two by name. Ruff then reports F401 on the import
and F811 where a fixture takes them as parameters.

# How to apply

- Name nothing under `backend/app/` `test_…` or `Test…`; Send test code says `send_test`.
- To share fixtures across test packages, import them into the other package's
  `conftest.py` with `# noqa: F401`, and mark the parameters that use them `# noqa: F811`
  (see `discord_on` in `tests/discord/conftest.py`). `pytest_plugins` is not allowed outside
  the root conftest.
