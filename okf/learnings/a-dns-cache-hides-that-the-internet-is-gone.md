---
type: Learning
title: A DNS cache hides that the internet is gone
description: Why does the DNS check look up a new, made-up name every time instead of a well-known one, and which internet name should not be used with Unbound?
tags: [monitor, dns, integrations]
generated: { by: claude-code/claude-opus-5-6, at: '2026-12-29T15:20:00Z' }
status: draft
---

# What happened

A dnsmasq set up as Pi-hole sets it up (`use-stale-cache=3600`) was asked for `example.com`,
then its upstream was stopped. It kept answering for `example.com` as if nothing had happened.

# Why

A DNS server answers from its cache first, and with a stale cache it goes on doing so after the
answer has expired. A check that asks for a well-known name can pass for an hour or more after
the internet has gone.

# What to do

`dns_query.ask_internet` asks for a new name every time, such as
`outpost-check-a7ee9b795d24.example.com`. It cannot be in a cache. "No such name" is the normal
answer and counts as working, because only the internet can have given it.

One exception is not covered: a server that applies RFC 8198, as Unbound can, may answer "no
such name" by itself from a signed domain's cached NSEC records. `example.com` is signed. With
such a server, set the internet name to one in a domain that is not signed. This comes from the
RFC; it was not tested.
