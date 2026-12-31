---
type: PRD
id: PRD-0003
title: Integrations, starting with a DNS check
status: draft
---

# Problem

- Outpost says whether a device answers, not whether it does its job. A home's DNS server can stop looking up names while its device still answers every check. The internet then looks broken all over the house, and Outpost shows everything as up.
- Outpost already reads one optional outside source, the UniFi controller, but it is set in environment variables. The owner cannot see in Settings whether it works, test it or turn it off.
- More sources would be useful (see Later integrations). Without one shared way to add them, each would bring its own way to be set up, tested and shown as failing.
- Home networks differ. Anything built around one person's servers and scripts is no use to the next owner.

# Users

- **The owner** of an instance, as PRD-0002 defines them. They choose which integrations to use and point each at their own equipment.
- **An owner with none of this equipment.** They should notice nothing new except a section in Settings.

# Goals

- The owner knows within 5 minutes when name lookups stop working, and which part failed.
- An integration is set up, tested and turned off entirely in Settings.
- An integration that is off changes nothing else in Outpost.
- An integration that fails never delays or stops device checks and alerts.
- Nothing in the code assumes a particular home's addresses, names, products or scripts.

# Non-goals

- The other integrations under Later integrations. Each gets its own PRD.
- A plugin system, or integrations written outside this repository.
- Changing anything on the DNS server, such as pausing its blocking. This release only asks it questions.
- Checking more than one DNS server. A later PRD if wanted (Q4).
- Answering questions about DNS in chat with a tool of its own. A later PRD if wanted.
- Moving Discord's setup. Its card stays as PRD-0002 built it.
- An alarm for when the whole monitor is off. Unchanged from PRD-0002.

# Requirements

## Integrations in Settings

- **R1**: Settings has an Integrations section that lists every integration, each with its own switch, its settings and its status. (mock 02)
- **R2**: Every integration is off by default. Outpost contacts nothing for an integration that is off, and shows nothing about it outside Settings.
- **R3**: An integration's address, login and options are entered in Settings. No integration needs an environment variable or a restart. (mock 02)
- **R4**: A password, token or key is entered once and stored on the machine Outpost runs on. The web interface never shows it or returns it afterwards, and it never appears in a log. It can be replaced. This is the rule PRD-0002 R3 set for Discord. (mock 02)
- **R5**: Each integration has a Test button that tries the values on screen, saved or not, and says in plain words what worked or why it failed. Testing saves nothing and sends no alert. (mock 02)
- **R6**: The status says whether the integration is working and when it last did. When it is failing, it says since when and why. (mock 02)
- **R7**: A slow or failing integration does not delay device checks, change any device's state or stop any alert.
- **R8**: Turning an integration off keeps its settings and past records. A separate Remove action deletes its settings and stored secret.
- **R9**: UniFi moves into this section with the same behavior as today. An instance that has the UniFi environment variables keeps working after the update without the owner doing anything, and values saved in Settings take over from then on.
- **R10**: The Discord card stays where it is. The Integrations section shows whether Discord is connected and links to it. (mock 02)

## The DNS check

- **R11**: The owner enters the IP address of any DNS server: a Pi-hole, another DNS server, a router or a public service. Outpost does not need to know what product it is. (mock 02)
- **R12**: While the check is on, Outpost asks the server two questions with every device check: one the server can answer without the internet, and one that it can answer only by reaching the internet.
- **R13**: The internet question must be one the server cannot answer from its cache. Some servers keep giving old answers after the internet is gone, which would hide the failure.
- **R14**: For the first question, any reply counts as an answer. For the second, a reply that the name does not exist also counts, because it came from the internet. An error or no reply counts as a failure.
- **R15**: The check has three states: **Working**; **Internet names not working**, when only the second question fails; and **Not answering**, when the first question fails. (mock 01)
- **R16**: The state changes to a failing one after the number of failed checks in a row set in Settings, 3 by default. It returns to Working at the first check where both questions are answered.
- **R17**: While the monitor is off or the router is silent (PRD-0001 No data), DNS is also No data. It does not count as failing and sends no alert.

## Overview

- **R18**: While DNS is working, Overview shows it as one line with its state. Selecting the line opens and closes the detail. (mock 01)
- **R19**: While DNS is failing, the full card is always open. It says which part failed, since when, and what to check first. (mock 01)
- **R20**: The detail shows each question's result with its response time, or how long it has gone unanswered, and when the last check ran. (mock 01)
- **R21**: If the server's address belongs to a device Outpost knows, a failing card names the device and says whether it still answers on the network. (mock 01)
- **R22**: The owner can enter a link to the server's own page. If set, the card shows it. (mock 01, mock 02)
- **R23**: State is always given in words and a symbol, not by color alone. The line can be opened with the keyboard.

## Alerts and records

- **R24**: Outpost sends an alert when DNS starts failing, when it changes from one failing state to the other, and when it works again. The last one says how long it was failing.
- **R25**: DNS alerts go everywhere other alerts go and follow the same quiet hours, repeated-outage limit and retention.
- **R26**: A DNS alert offers Mute 1 hour and False alarm, in chat and in Discord, as a Down alert does. Open in Outpost goes to Overview.
- **R27**: An alert that DNS is failing must be able to leave the house while the internet works, even if the server that failed is the one Outpost's own machine uses. An alert that could not be sent is sent when it can be, marked with the time it happened.
- **R28**: Activity records each change of DNS state and can be filtered to show only these.
- **R29**: The daily summary lists the previous day's DNS failures with start, end and length. A day with one is not a quiet day.
- **R30**: “Mention me for” in the Discord settings covers DNS failures under Down alerts, and DNS working again under Up alerts.

# Success metrics

| Measure | How it is measured | Target |
| --- | --- | --- |
| Time to a DNS alert | From the first failed check to the alert being sent, the middle value over 30 days, counted from Activity | 5 minutes or less with the default settings |
| False DNS alarms | DNS alerts marked a false alarm, out of DNS alerts sent | Set after 30 days |
| Effect on device checks | Time a device check takes with integrations on, compared with off | No longer than the check interval |

# Open questions

The first option is the working choice already written into the requirements.

- Q1: (Chris) Do integrations belong in the base app? Options: yes, optional and off by default; no, keep them in the `batcaveltd` fork.
- Q2: (Chris) Who builds this, and where? Options: Donnie builds it on a branch from this repository's `main` and opens a pull request here; Chris builds it. Building in the fork first would repeat the migration clash described under Obligations.
- Q3: (Chris) Should UniFi move into Settings in this PRD (R9)? Options: yes, because it proves the section works for a source that needs a login; no, leave it in the environment and do only the DNS check first.
- Q4: (Chris) Is one DNS server enough? Options: yes, for this release; allow two, for homes with a backup.
- Q5: (Chris) What should the default internet name be? It is looked up about once a minute, all day. Options: `example.com`, which is reserved for examples; a name the owner must choose.

# Summary

Settings gains an Integrations section where the owner turns on optional extras and points each at their own equipment. Every one is off until then. The first new one is a DNS check: Outpost asks the home's DNS server to look up names with every device check, shows the result on Overview as one line, and alerts when it stops working. UniFi, which Outpost already reads, moves into the same section.

# Context

|  |  |
| --- | --- |
| Status | Draft for review by Chris Antenesse |
| Date | December 28, 2026 |
| Author | Donnie (`batcaveltd`), written with Claude |
| Product | Outpost, Network module, in the `outpost` repository |
| Follows | PRD-0001, network monitor. PRD-0002, Discord integration. Both built and merged. |
| Basis | Donnie's requests of December 28, 2026; this repository at commit 2919e10; the two mocks below |

This also helps with PRD-0002 Q2, which was left open. Donnie runs his own instance on his own network, from the `batcaveltd` fork.

# Terms

Terms from PRD-0001 and PRD-0002 keep their meaning. This PRD adds:

| Term | Meaning in this PRD |
| --- | --- |
| Integration | An optional source or service outside Outpost that the owner turns on in Settings. |
| DNS server | The machine or service that turns names such as example.com into addresses. |
| Internet names | Names the DNS server can look up only by asking a service on the internet. |

# Obligations on the implementation plan

This PRD does not choose how any of this is built. The plan chooses, inside these limits:

- **Migrations are numbered in this repository.** The WiFi migration was first numbered in the fork and clashed with Discord's, and the fork's database had to be rolled back to update. Work starts from this repository's current `main`, and the plan reserves its migration numbers.
- Integrations share one shape for settings, secrets, Test and status, so that the next one adds only what is specific to it.
- Secrets stay out of `GET network/settings` and out of logs.
- An integration runs with a short time limit and cannot hold up or roll back the check it runs beside. `backend/app/network/wifi.py` already works this way.
- The monitor already sends its own DNS queries (`backend/app/network/scanner.py`). The plan says whether the check builds on that code.
- R27 needs a decision: the alert services are themselves internet names, so the plan says how Outpost finds them when the home's DNS server is down.
- The home-network guard keeps applying to every request. Nothing becomes reachable from the internet.
- The only thing that newly leaves the home is the lookup of the internet test name, sent through the owner's DNS server.
- Tests need no real DNS server or controller.

# Configuration

| Setting | Default | Notes |
| --- | --- | --- |
| DNS check | Off |  |
| DNS server | Blank | An IP address, not a name, because a name would need DNS. |
| Internet name to test | `example.com` | See Q5. |
| Failed checks before an alert | 3 | At the default check interval, about 3 minutes. |
| Link to its own page | Blank | Optional. |
| UniFi | Off, or on if its environment variables are set | Address, user name, password, site, and whether to verify the certificate. |

# Data

- **Integration**: which one it is, whether it is on, its settings, when its secret was saved, when it last worked, and since when and why it is failing.
- **DNS state period**: a stretch in one state, with start and end.
- **Activity entry** (changed): gains a kind for a change of DNS state. It belongs to no device.
- **Alert** (changed): gains kinds for DNS failing and DNS working again.

# What this changes in earlier PRDs

| Item | Change |
| --- | --- |
| PRD-0001 R51 to R55 | Alerts can be about DNS as well as about a device. |
| PRD-0001 R56 | Activity also lists changes of DNS state. |
| PRD-0002 R14 | Down and Up mentions also cover DNS. |
| PRD-0002 R23 | The buttons also appear on a DNS alert. |
| PRD-0002 R43, R44 | The daily summary includes DNS failures. |

# Decisions

These are proposals until this PRD is approved.

|  | Decision | Options considered | Why |
| --- | --- | --- | --- |
| D1 | Integrations are part of the base app, off by default. | In the base app; plugins; only in the fork | Donnie asked for features that work on any network. Plugins are more than two instances need. |
| D2 | The DNS check works with any DNS server and does not depend on Pi-hole. | Check Pi-hole through its own interface; ask any server over DNS | Every home has a DNS server. Asking it a question tests what the house depends on, and needs no login. |
| D3 | DNS shows as one line while it works and as a full card when it fails. | Always a full card; one line, open on failure | Donnie's choice. Overview stays short on a normal day. |
| D4 | Two questions are asked instead of one. | One question; two | One question cannot tell a stopped server from a lost internet connection, and the fix is different. |
| D5 | DNS alerts follow quiet hours. | Always notify; follow quiet hours | Same rule as every other alert. |

# Later integrations

Not part of this PRD. They are listed so the shared parts are built with them in mind. Each would be optional and gets its own PRD.

| Idea | How it would work on any network |
| --- | --- |
| Device groups | Not an integration. The owner names their own groups, sorts Devices by them, and can import names and groups from a file. |
| Pi-hole | Address and app password. Adds a page with lookups, percent blocked and the busiest devices, using Outpost's device names. What each device looks up is private, so it would stay out of chat and Discord. |
| Router | Read over SNMP: uptime, internet traffic, port errors. |
| Internet quality | Outpost measures latency, packet loss and speed itself. |
| Server health | Memory, disk and uptime from an InfluxDB that Telegraf writes to, using Telegraf's standard names. |

# Assumptions

- The machine Outpost runs on can reach the DNS server on port 53.
- About one extra lookup a minute for each question is not noticeable to a home DNS server.
- The owner of an instance is allowed to test the DNS server they enter.
- Every device, address and time in the mocks is invented.

# Mocks

| Screen | Picture | Source | Shows |
| --- | --- | --- | --- |
| 01 Overview | [01-overview-dns.png](mocks/01-overview-dns.png) | [01-overview-dns.html](mocks/01-overview-dns.html) | The DNS line while working, opened, and the card in both failing states |
| 02 Settings | [02-settings-integrations.png](mocks/02-settings-integrations.png) | [02-settings-integrations.html](mocks/02-settings-integrations.html) | The DNS check after a test, UniFi while failing, and Discord's entry |

The captions above each card in mock 01 are notes for the reader.
