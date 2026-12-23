---
type: Learning
title: cap_add does not reach a non-root process
description: Why does the production monitor need a file capability on arp-scan when compose already gives it NET_RAW, and what breaks if the Dockerfile loses it?
tags: [docker, monitor, production, arp-scan]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T16:00:00Z' }
status: draft
---

# What happened

The standards make the `prod` image run as a non-root user (`app`), and the production
monitor scans with `arp-scan`, which opens a raw socket. `cap_add: [NET_RAW]` in
`infra/compose.prod.yaml` only puts the capability in the container's bounding set. A
process started as a non-root user begins with empty effective and permitted sets, so
`arp-scan` would still be refused its socket. The dev monitor never showed this: it runs as
root and uses the fake scanner.

# Why

Linux grants a non-root process a capability at `execve` only through the file's own
capabilities (or ambient capabilities, which Docker does not set for `cap_add`).

# How to apply

The backend `Dockerfile` base stage runs `setcap cap_net_raw+ep` on `arp-scan`. Keep it
whenever the base stage is changed, and keep `cap_add: [NET_RAW]` on the production
`monitor`: a file capability outside the bounding set makes `execve` fail. Docker's default
set includes `NET_RAW`, so the dev containers run the binary unchanged. The live-scan check in
[Running in production](../playbooks/running-in-production.md) is where a regression shows.
