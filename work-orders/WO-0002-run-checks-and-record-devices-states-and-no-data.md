---
type: Work Order
id: WO-0002
title: Run checks and record devices, states and No data
status: in_review
branch: wo/0002-run-checks-and-record-devices-states-and-no-data
kind: feature
prd: PRD-0001
plan: PLAN-0001
plan_item: B
requirements:
- R1
- R4
- R5
- R7
- R8
- R9
- R10
- R13
- R19
- R20
- R29
- R32
- R33
- R38
created: '2026-12-23T13:23:25Z'
demo:
- goto: /
- fill:
    field: Password
    value: outpost-dev
- click: Sign in
- expect: Checking every 60 seconds
acceptance:
- id: AC1
  text: Nothing is scanned until the range is confirmed, and the first scan after that records every device
    found, unwatched unless the watch-new setting is on.
  verify: docker compose exec -T api uv run pytest tests/network/test_first_run.py -q
- id: AC2
  text: A hardware address that answers from a new IP stays the same device with an IP-change activity
    entry, and two hardware addresses are never joined into one device.
  verify: docker compose exec -T api uv run pytest tests/network/test_identity.py -q
- id: AC3
  text: A watched device turns Down only at the first check more than its down-after time after its last
    answer, with the outage starting at the first missed check, and an unwatched device turns Away at
    its first missed check.
  verify: docker compose exec -T api uv run pytest tests/network/test_states.py -q
- id: AC4
  text: A check where the router does not answer, and a gap in the monitor heartbeat, each produce one
    No data period and change no device state.
  verify: docker compose exec -T api uv run pytest tests/network/test_no_data.py -q
- id: AC5
  text: The scanner turns ARP replies into hardware address, IP, maker and private-address flag, and counts
    a device that answers ARP but not ping as answering.
  verify: docker compose exec -T api uv run pytest tests/network/test_scanner.py -q
- id: AC6
  text: The header states that the monitor is waiting for the range, or that it is checking and how long
    ago the last check finished.
  verify: docker compose exec -T web npx vitest run src/components/MonitorStatus.test.tsx src/pages/ConfirmRange.test.tsx
---

# Goal

The monitor service scans the confirmed range at the check interval and writes devices, addresses, state periods, No data periods and activity.
Requirements satisfied:

- **R1**: On first start the monitor shows the network range it found from its own address and scans nothing until Chris confirms or corrects it. It then scans the confirmed range and records every device it finds, without sending an alert for each one. (source §Requirements, First run and finding devices; mock 03)
- **R4**: The monitor identifies a device by its hardware address, so a device that gets a new IP address keeps its name, settings and history. (source §Requirements, First run and finding devices; mock 02)
- **R5**: For each device the monitor records its IP address, its hardware address, the name the device reports for itself if any, and the maker looked up from the hardware address. (source §Requirements, First run and finding devices; mock 02)
- **R7**: The monitor runs a check at the check interval in settings, 60 seconds by default. (source §Requirements, First run and finding devices; mock 06)
- **R8**: A device that is on the network but does not answer ping still counts as answering. (source §Requirements, First run and finding devices; no mock)
- **R9**: The header of every screen states whether the monitor is checking and how long ago the last check finished. Until the network range is confirmed at first start, it states that the monitor is waiting for the range to be confirmed. (source §Requirements, First run and finding devices; mock 01) ## Up and down
- **R10**: A watched device is Up while it answers checks and becomes Down at the first check where more than its down-after time, 3 minutes by default, has passed since it last answered. One missed check does not make a device Down. (source §Requirements, Up and down; mock 02, mock 06)
- **R13**: A device that is not watched shows Online while it answers and Away when it does not. The change is recorded and no alert is sent. (source §Requirements, Up and down; mock 01, mock 05)
- **R19**: When the monitor cannot reach the router, it records one No data period for itself and does not mark any device Down or Away for that period. (source §Requirements, Up and down; mock 05)
- **R20**: Time when the monitor was off is recorded as No data, drawn as No data on timelines, and left out of uptime figures. (source §Requirements, Up and down; mock 02, mock 05)
- **R29**: The monitor never merges two devices on its own. (source §Requirements, New devices; mock 03)
- **R32**: A new device is not watched until Chris keeps it, unless the “watch new devices” setting is on. (source §Requirements, New devices; mock 06)
- **R33**: The monitor does not block, disconnect or change any device on the network. (source §Requirements, New devices; mock 03) ## Devices
- **R38**: A change of IP address is recorded on the device and in Activity, and sends no alert. (source §Requirements, Devices; mock 02, mock 05)

# Plan

Mocks 01 (header), 02, 03 and 05.

1. Add the migration for `network_monitor_state`, `network_devices`, `network_addresses`, `network_ip_history`, `network_checks`, `network_state_periods`, `network_no_data_periods` and `network_activity`.
2. Add `backend/app/network/scanner.py`: an `ArpScanner` that runs `arp-scan` on a validated CIDR, a `FakeScanner` that reads `backend/dev/fake_network.json`, and private-address detection.
3. Add `backend/app/network/checks.py` with `run_check`: upsert by hardware address, IP changes, state periods under the R10 and R13 rules, and the R32 setting.
4. Add No data handling to `run_check` and to startup in `backend/app/network/monitor.py` (gateway silent, heartbeat gap).
5. Add the loop in `monitor.py`: find the range from the host address, wait for confirmation, check at the interval, write the heartbeat.
6. Add `GET network/monitor` and `POST network/range/confirm` in `backend/app/network/routes.py`.
7. Add `frontend/src/components/MonitorStatus.tsx` and `frontend/src/pages/ConfirmRange.tsx` with tests, and extend `dev_seed.py` with a confirmed range and the mock devices.
8. Add the tests named in the acceptance criteria and update the OKF data-model page.

# Out of scope

- Anything not required by R1, R4, R5, R7, R8, R9, R10, R13, R19, R20, R29, R32, R33, R38 of PRD-0001.
