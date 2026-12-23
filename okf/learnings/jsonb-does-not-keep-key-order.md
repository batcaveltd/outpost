---
type: Learning
title: JSONB does not keep key order
description: Why did a change's before and after values come back from network_activity in a different order than they were written, and how should code that lists them choose the order?
tags: [learning, postgres, jsonb, activity]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T15:30:00Z' }
status: draft
---

# What happened

A keep from chat wrote `after = {"review_state": …, "name": …, "watched": …}` to
`network_activity`. Read back, the keys came in the order `name`, `watched`, `review_state`,
so the change card and the tests that expected the written order disagreed.

# Why

`jsonb` stores an object's keys sorted (shorter keys first, then bytewise), not in insertion
order. Only `json` keeps the text as written.

# How to apply

Never rely on the key order of a JSONB object. Code that lists fields picks the order itself:
`value_changes` in `backend/app/network/undo.py` walks `FIELD_WORDS` (name, notes, review
state, watched, down-after, mute) and takes the keys present in `after`.
