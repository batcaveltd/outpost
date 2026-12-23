---
type: Playbook
title: Reviewing devices
description: How do I keep, merge or flag a New device in Review, name many devices after the first scan, and edit, mute or remove a device, and what does each action change?
tags: [playbook, devices, review]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-23T15:00:00Z' }
status: draft
---

# Prerequisites

The stack is up (`make up`) and the range is confirmed. With the dev seed, sign in with
`outpost-dev`: the fake network gives two New devices (one with a private address) and one
Not recognized device.

# Steps

1. **Open Review** (`/review`). Each card shows maker, reported name, IP and hardware
   address, first seen, and whether the device is on the network now. A missing maker or
   reported name reads "Unknown"; nothing is guessed.
2. **Keep it**: "Name it and keep it", type a name, choose whether to watch, "Keep device".
   A name is required. The device leaves Review; if watched and answering, it is Up at once.
3. **Same as a device I already have**: pick a kept device. Its hardware address joins that
   device, which keeps its name, settings and history. Use this for a private address that
   is really a known phone or laptop. Only kept devices can be picked.
4. **I do not recognize it**: the device stays in Review and near the top of the device list,
   labelled Not recognized, with each time it was on the network. Keep or merge it later.
5. **After the first scan** (no device reviewed yet) Review shows one table instead of cards:
   type names for the devices you know, tick Watch, then "Keep N named devices". Unnamed rows
   stay in Review.
6. **Edit a device** on its page (`/devices/<id>`): name, notes, watch, down-after (empty
   means the setting). "Save changes" sends only what changed. A kept device cannot lose its
   name. The monitor never writes name or notes; what the device reports shows under "What
   the monitor sees" as "Reports itself as".
7. **Mute** for an hour from the overview or the device page; "Unmute" in the settings card.
8. **Remove** from the device page, after confirming. Its history is deleted; if its hardware
   address answers again, it comes back as New.

# Checking a change

Each action writes one `network_activity` row with `source = 'web'` and `before`/`after`:

```
make psql
SELECT at, kind, detail, before, after FROM network_activity
WHERE source = 'web' ORDER BY at DESC LIMIT 5;
```

A removed dev device that the fake network still answers for comes back as New at the next
check. To restore the seeded devices as they were, run `make reset` and then `make up`.

# Related

- [Architecture: devices, uptime and Review](/architecture.md)
- [Data model](/data-model.md)
