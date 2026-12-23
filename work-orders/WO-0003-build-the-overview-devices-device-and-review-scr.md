---
type: Work Order
id: WO-0003
title: Build the Overview, Devices, Device and Review screens
status: in_review
branch: wo/0003-build-the-overview-devices-device-and-review-scr
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: C
requirements:
- R3
- R6
- R14
- R15
- R16
- R17
- R18
- R24
- R25
- R26
- R27
- R28
- R30
- R34
- R35
- R36
- R37
- R40
created: '2026-12-23T13:23:25Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- expect: watched devices are up
- click: Office printer
- expect: Last 7 days
- click: Review
- expect: Private address
acceptance:
- id: AC1
  text: The device list returns the R34 columns, filters by Watched, Down, Away, New and Not recognized,
    and searches by name, IP and hardware address.
  verify: docker compose exec -T api uv run pytest tests/network/test_devices_api.py -q
- id: AC2
  text: Uptime for 24 hours, 7 days and 30 days leaves No data minutes out, reports minutes down and outage
    count, and is absent for unwatched devices.
  verify: docker compose exec -T api uv run pytest tests/network/test_uptime.py -q
- id: AC3
  text: Review keeps one or several devices only with a name, merges a hardware address into an existing
    device keeping that device's history, and keeps a Not recognized device listed with its times on the
    network.
  verify: docker compose exec -T api uv run pytest tests/network/test_review.py -q
- id: AC4
  text: A device edit saves name, notes, watched and down-after, a later check never replaces the typed
    name, and a removed device's hardware address comes back as New.
  verify: docker compose exec -T api uv run pytest tests/network/test_device_changes.py -q
- id: AC5
  text: The Overview shows the four counts and lists Down devices first with time down, and shows loading,
    empty and error states.
  verify: docker compose exec -T web npx vitest run src/pages/Overview.test.tsx src/pages/Devices.test.tsx
- id: AC6
  text: The Device and Review screens show “Unknown” for a missing maker or reported name, the “Private
    address” label, the 7-day timeline and the outage list.
  verify: docker compose exec -T web npx vitest run src/pages/Device.test.tsx src/pages/Review.test.tsx
---

# Goal

Chris can see every device and its uptime, edit and remove devices, and keep, merge or flag devices in Review.
Requirements satisfied:

- **R3**: On the first-scan Review screen Chris can name several devices, choose which to watch, and keep them in one step. (source §Requirements, First run and finding devices; mock 03)
- **R6**: When the maker or the reported name is not known, the field reads “Unknown”. The monitor does not guess a name or a device type. (source §Requirements, First run and finding devices; mock 03)
- **R14**: The overview lists watched devices that are Down now above everything else, each with how long it has been down. (source §Requirements, Up and down; mock 01)
- **R15**: The overview states how many watched devices are up, how many are down, how many New devices wait for review, and how many Not recognized devices were on the network today. (source §Requirements, Up and down; mock 01)
- **R16**: Each device page shows uptime for the last 24 hours, 7 days and 30 days, and under each figure the minutes down, the number of outages and the minutes left out as No data. (source §Requirements, Up and down; mock 02)
- **R17**: Each device page shows a 7-day timeline of Up, Down and No data periods and a list of outages with start, end and length. (source §Requirements, Up and down; mock 02)
- **R18**: Uptime figures are shown for watched devices only. (source §Requirements, Up and down; mock 01)
- **R24**: Review shows for each device its maker, reported name, IP address, hardware address, first-seen time and whether it is on the network now. (source §Requirements, New devices; mock 03)
- **R25**: A device with a private hardware address is labelled “Private address”, with a sentence saying it may be a device Chris already has. (source §Requirements, New devices; mock 03)
- **R26**: For each device in Review, Chris can name it and keep it, say it is the same as a device he already has, or mark it Not recognized. (source §Requirements, New devices; mock 03)
- **R27**: Keeping a device requires a name and asks whether to watch it. The device then leaves Review. (source §Requirements, New devices; mock 03)
- **R28**: Saying a device is the same as an existing one adds its hardware address to that device and keeps that device’s name, settings and history. (source §Requirements, New devices; mock 03)
- **R30**: A device marked Not recognized stays in Review and near the top of the device list, labelled “Not recognized”, until Chris keeps it, merges it or removes it. Its Review card lists each time it has been on the network. (source §Requirements, New devices; mock 01, mock 03)
- **R34**: The device list shows each device’s name, state, IP address, maker, whether it is watched, when it was last seen and, for watched devices, 7-day uptime. (source §Requirements, Devices; mock 01)
- **R35**: The device list can be filtered by Watched, Down, Away, New and Not recognized, and searched by name, IP address or hardware address. (source §Requirements, Devices; mock 01)
- **R36**: On a device page Chris can set the name, notes, whether the device is watched, and its down-after time. (source §Requirements, Devices; mock 02)
- **R37**: A name or note Chris typed is never replaced by the monitor. The name the device reports is shown separately as “Reports itself as”. (source §Requirements, Devices; mock 02)
- **R40**: Chris can remove a device after confirming. If its hardware address appears again it is treated as New. (source §Requirements, Devices; mock 02) ## Chat

# Plan

Mocks 01, 02 and 03.

1. Add `backend/app/network/uptime.py`: uptime, minutes down, outage count and No data minutes per window, and 7-day timeline segments.
2. Add `backend/app/network/devices.py` and routes: overview counts, list with filter and search, device page, edit, mute, remove.
3. Add `backend/app/network/review.py` and routes: keep one or many with required names, merge, mark Not recognized, times on the network.
4. Record every change as a `network_activity` entry with source `web` and values before and after.
5. Add `frontend/src/pages/Overview.tsx` and `Devices.tsx` with the stat tiles, Down now, Needs your review, filters and search.
6. Add `frontend/src/pages/Device.tsx` with uptime, timeline, outages, “What the monitor sees”, the settings form, mute and remove with confirmation.
7. Add `frontend/src/pages/Review.tsx` with device cards, the private-address text and the first-scan bulk table.
8. Add the tests named in the acceptance criteria and an OKF playbook page on reviewing devices.

# Out of scope

- Anything not required by R3, R6, R14, R15, R16, R17, R18, R24, R25, R26, R27, R28, R30, R34, R35, R36, R37, R40 of PRD-0001.
