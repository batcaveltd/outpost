# Network monitor: device uptime, new-device alerts and chat


|  |  |
| --- | --- |
| Status | Draft for review by Chris Antenesse |
| Date | December 22, 2026 |
| Author | Chris Antenesse |
| Product | Outpost (working name, Q1). A new product. It is not part of PunchERP and has no tenants. |
| Follows | None. This is the first PRD for this product and covers its first module, Network. |
| Sources | Chris’s request of December 22, 2026; the six mocks beside this document |

## Summary

Outpost watches Chris’s home network and tells him when a device goes down, when it comes back, and when a device that has never been on the network joins. He can ask it questions and give it instructions in a chat, and he can see and do the same things in a web interface.

This PRD covers the first release: one network, one user, monitoring only. Outpost does not block, restart or otherwise act on devices yet. The product is laid out as modules so later PRDs can add more to command; Network is the first and only module here.

## Problem

- Chris finds out a device on his network is down only when he tries to use it. Nothing tells him at the time it happens.
- He has no record of when a device went down or for how long, so he cannot tell a one-off from a device that keeps dropping.
- A device he has never seen can join the network and he would not know.
- The facts that do exist sit in router screens that list addresses, not the names he uses for his devices.
- There is no single place to ask a plain question such as “what is down?” and get an answer he can trust.

## Users

- **Chris Antenesse**, owner of the network and the only user in this release. He sets it up, names devices, decides which ones matter, reads alerts on his phone, and asks questions in chat.

No one else signs in. Other people in the house are not users; their devices appear as devices.

## Goals

- Chris is told a watched device is down within 4 minutes of it dropping off the network, with default settings.
- Chris is told when it comes back, and how long it was down.
- Chris is told within 2 minutes when a device that has never been on the network joins.
- Every device has a history: when it was up, down or away, and its uptime over 24 hours, 7 days and 30 days.
- Chris can ask about the state and history of his network in plain language and see which records each answer came from.
- Everything chat can do, the web interface can do too, and the web interface works without chat.
- Alerts are few enough to trust: devices that come and go by nature, such as phones and laptops, do not raise down alerts.

## Non-goals

- Acting on a device: blocking it, disconnecting it, waking it or restarting it. Goes to a later PRD on device actions. Release 1 only watches.
- Any module other than Network. Each later module gets its own PRD. The header leaves room for them and shows none.
- Measuring traffic, speed, latency or data use per device. Goes to a later Network PRD.
- Scanning devices for open ports or security weaknesses. Goes to a later Network PRD.
- Guessing what a device is, or matching a private address to a known device automatically. Stays a decision Chris makes by hand (D5).
- More than one network, site or subnet. Depends on Q5.
- More than one user, roles or sharing. Goes to a later PRD if someone else needs to sign in.
- Opening the web interface from outside the home network. Depends on Q4.
- Chat in a messaging app or a terminal. Depends on Q2.

## Terms

| Term | Meaning in this PRD |
| --- | --- |
| Monitor | The always-on program on Chris’s network that checks devices and records what it finds. |
| Device | One thing on the network, identified by its hardware address, not its IP address. |
| Hardware address | The MAC address a device presents on the network. |
| Private address | A hardware address a phone, tablet or laptop made up for itself. It can change, so the same device can look new. |
| Check | One pass in which the monitor looks at every known device and looks for new ones. |
| Watched | A device Chris wants alerts for. Only watched devices can be Down. |
| Up, Down | States of a watched device: answering, or not answering for longer than its down-after time. |
| Online, Away | States of a device that is not watched: answering, or not. Neither raises an alert. |
| Down after | How long a watched device must miss checks before it counts as Down. |
| New | A device whose hardware address has not been on this network before and that Chris has not reviewed. |
| Kept | A device Chris has named and accepted. |
| Not recognized | A device Chris reviewed and does not know. It stays flagged. |
| No data | A period when the monitor was off or had lost the network, so nothing is known about devices. |
| Outage | One continuous Down period for a watched device, from the first missed check to the first answer. |
| Alert | A message about a change, sent to chat and to the notification channel. |

## Requirements

### First run and finding devices

- **R1**: On first start the monitor scans the network range it was given and records every device it finds, without sending an alert for each one. (mock 03)
- **R2**: After the first scan, chat and the Review screen each state how many devices were found and that none raised an alert. (mock 03)
- **R3**: On the first-scan Review screen Chris can name several devices, choose which to watch, and keep them in one step. (mock 03)
- **R4**: The monitor identifies a device by its hardware address, so a device that gets a new IP address keeps its name, settings and history. (mock 02)
- **R5**: For each device the monitor records its IP address, its hardware address, the name the device reports for itself if any, and the maker looked up from the hardware address. (mock 02)
- **R6**: When the maker or the reported name is not known, the field reads “Unknown”. The monitor does not guess a name or a device type. (mock 03)
- **R7**: The monitor runs a check at the check interval in settings, 60 seconds by default. (mock 06)
- **R8**: A device that is on the network but does not answer ping still counts as answering. (no mock)
- **R9**: The header of every screen states whether the monitor is checking and how long ago the last check finished. (mock 01)

### Up and down

- **R10**: A watched device is Up while it answers checks and becomes Down when it has not answered for longer than its down-after time, 3 minutes by default. One missed check does not make a device Down. (mock 02, mock 06)
- **R11**: When a watched device becomes Down, the monitor records an outage that starts at the first missed check and sends a Down alert. (mock 04, mock 05)
- **R12**: When a Down device answers again, the monitor ends the outage and sends an Up alert that states how long the device was down. (mock 05)
- **R13**: A device that is not watched shows Online while it answers and Away when it does not. The change is recorded and no alert is sent. (mock 01, mock 05)
- **R14**: The overview lists watched devices that are Down now above everything else, each with how long it has been down. (mock 01)
- **R15**: The overview states how many watched devices are up, how many are down, how many devices wait for review, and how many Not recognized devices were on the network today. (mock 01)
- **R16**: Each device page shows uptime for the last 24 hours, 7 days and 30 days, and under each figure the minutes down, the number of outages and the minutes left out as No data. (mock 02)
- **R17**: Each device page shows a 7-day timeline of Up, Down and No data periods and a list of outages with start, end and length. (mock 02)
- **R18**: Uptime figures are shown for watched devices only. (mock 01)
- **R19**: When the monitor cannot reach the router, it records one No data period for itself and does not mark any device Down or Away for that period. (mock 05)
- **R20**: Time when the monitor was off is recorded as No data, drawn as No data on timelines, and left out of uptime figures. (mock 02, mock 05)
- **R21**: After the monitor restarts, it sends no Up or Down alerts for changes that happened while it was off, and posts one summary of what changed in chat. (mock 05)
- **R22**: When a watched device has more outages in an hour than the repeated-outage limit, 3 by default, the monitor stops sending separate alerts for it for the rest of that hour and sends one combined alert that states the count. (mock 06)

### New devices

- **R23**: When a hardware address that has not been on the network before answers a check, the monitor records a New device, adds it to Review, and sends an alert within 2 minutes of it joining. (mock 03, mock 04)
- **R24**: Review shows for each device its maker, reported name, IP address, hardware address, first-seen time and whether it is on the network now. (mock 03)
- **R25**: A device with a private hardware address is labelled “Private address”, with a sentence saying it may be a device Chris already has. (mock 03)
- **R26**: For each device in Review, Chris can name it and keep it, say it is the same as a device he already has, or mark it Not recognized. (mock 03)
- **R27**: Keeping a device requires a name and asks whether to watch it. The device then leaves Review. (mock 03)
- **R28**: Saying a device is the same as an existing one adds its hardware address to that device and keeps that device’s name, settings and history. (mock 03)
- **R29**: The monitor never merges two devices on its own. (mock 03)
- **R30**: A device marked Not recognized stays in Review and near the top of the device list, labelled “Not recognized”, until Chris keeps it, merges it or removes it. Its Review card lists each time it has been on the network. (mock 01, mock 03)
- **R31**: Each time a Not recognized device rejoins the network the monitor sends an alert, unless that setting is off. (mock 05, mock 06)
- **R32**: A new device is not watched until Chris keeps it, unless the “watch new devices” setting is on. (mock 06)
- **R33**: The monitor does not block, disconnect or change any device on the network. (mock 03)

### Devices

- **R34**: The device list shows each device’s name, state, IP address, maker, whether it is watched, when it was last seen and, for watched devices, 7-day uptime. (mock 01)
- **R35**: The device list can be filtered by Watched, Down, Away, New and Not recognized, and searched by name, IP address or hardware address. (mock 01)
- **R36**: On a device page Chris can set the name, notes, whether the device is watched, and its down-after time. (mock 02)
- **R37**: A name or note Chris typed is never replaced by the monitor. The name the device reports is shown separately as “Reports itself as”. (mock 02)
- **R38**: A change of IP address is recorded on the device and in Activity, and sends no alert. (mock 02, mock 05)
- **R39**: Chris can mute a device’s alerts for a set time. A muted device keeps recording history, and its page shows when the mute ends. (mock 02)
- **R40**: Chris can remove a device after confirming. If its hardware address appears again it is treated as New. (mock 02)

### Chat

- **R41**: Chat is a panel on the Overview, Device and Review screens and a full page that fits a phone screen. (mock 01, mock 04)
- **R42**: Every alert appears in chat as a message at the time it is sent, with a link to the device. (mock 04)
- **R43**: Chris can ask in plain language which devices are down or away, when and how often a device has been down, what joined in a period, and which device has a given address. (mock 04)
- **R44**: Chat answers only from the monitor’s own records, and every answer that states a fact names the records it came from, with a link to them. (mock 04)
- **R45**: When the records do not hold the answer, chat says it cannot answer and does not estimate. (mock 04)
- **R46**: From chat Chris can name a device, keep it or mark it Not recognized, watch or stop watching it, set its down-after time, and mute it. (mock 04)
- **R47**: After a change made from chat, chat lists each value it changed, before and after, and offers Undo. The same Undo is on the change’s entry in Activity. (mock 04, mock 05)
- **R48**: When a request matches more than one device, chat lists the matches, asks which one, and changes nothing until Chris picks. (mock 04)
- **R49**: Chat cannot remove a device or change anything on the Settings screen. Asked to, it says where in the web interface to do it. (no mock)
- **R50**: With chat turned off or unavailable, every screen and action in the web interface still works and alerts still reach the notification channel. (mock 06)

### Alerts

- **R51**: Every alert is sent to chat and to the notification channel in settings, which is a notification on Chris’s phone. (mock 06)
- **R52**: Each alert names the device and says what happened and when. An alert for a new device gives its maker, reported name and IP address. (mock 04)
- **R53**: Each Down alert offers three actions: open the device, mute it for 1 hour, and mark the alert a false alarm. (mock 04)
- **R54**: During quiet hours alerts still appear in chat, no phone notification is sent, and one summary notification is sent when quiet hours end. Quiet hours are off by default. (mock 05, mock 06)
- **R55**: Settings has a “Send test” action that sends a test alert to chat and to the notification channel. (mock 06)

### Activity, records and measures

- **R56**: Activity lists every state change, new device, IP change, No data period and change Chris made, newest first, and can be filtered by kind and by device. (mock 05)
- **R57**: Each change Chris made records whether it came from the web interface or from chat. (mock 05)
- **R58**: Each alert in Activity states when it was sent and how long after the change, or why none was sent. (mock 05)
- **R59**: Chris can mark any alert a false alarm from chat or from Activity. (mock 04, mock 05)
- **R60**: Settings shows, for the last 30 days, the middle time from change to alert, false alarms out of alerts sent, minutes of No data, and devices waiting for review. (mock 06)
- **R61**: Checks and activity are kept for the retention period in settings, 12 months by default, and then deleted. (mock 06)
- **R62**: The web interface requires Chris to sign in and answers only on the home network. (mock 06)
- **R63**: The header names Network as the current module and shows no other module. (mock 01)

## Obligations on the implementation plan

This PRD does not choose how devices are found, how notifications are delivered, which language model chat uses or how records are stored. The plan chooses, inside these limits:

- Finding and checking devices needs no software installed on the devices.
- Checks are light: no port scans and nothing that disturbs a device.
- A check of 100 devices finishes inside the check interval.
- The monitor starts on its own when its host starts, and records its own off time.
- Records stay on the machine the monitor runs on. Two things leave it: the alert notification, and what chat sends to the language model (Q7).
- A second module can be added later without changing the Network module’s records.

## Configuration

Nothing about Chris’s network is built in. Each value below is a setting on the Settings screen (mock 06). The product has no tenants, so this section takes the place of tenant configuration.

| Setting | Default | Notes |
| --- | --- | --- |
| Network range | Found from the monitor’s own address | Chris confirms it at first start. The mocks use 192.168.1.0/24. |
| Check interval | 60 seconds |  |
| Down after | 3 minutes | Can be set per device. |
| Repeated-outage limit | 3 outages in an hour | After that, one combined alert. |
| Watch new devices before they are named | Off |  |
| Alert when a Not recognized device rejoins | On |  |
| Notification channel | A notification on Chris’s phone | Chat always receives alerts and cannot be turned off as a destination. |
| Quiet hours | Off | The mocks show Chris’s value, 11:00 PM to 7:00 AM. |
| Chat | On |  |
| Keep history for | 12 months |  |

## Data

- **Device**: Chris’s name and notes, review state (New, Kept, Not recognized), watched or not, down-after time, mute end time, first seen, last seen, current state.
- **Address**: a hardware address that belongs to a device, whether it is a private address, the maker, the reported name, the current IP address and past IP addresses. A device has one or more.
- **State period**: for one device, a stretch of time in one state (Up, Down, Online, Away), with start and end. Outages are the Down periods.
- **No data period**: a stretch when the monitor was off or had lost the network, with the reason.
- **Activity entry**: when, what kind, which device, the detail, and for a change Chris made, whether it came from the web interface or chat and the values before and after.
- **Alert**: which activity entry it is for, when it was sent, where it was sent, whether it was held for quiet hours or combined, and whether Chris marked it a false alarm.
- **Chat message**: who said it, when, the text, the records an answer came from, and the changes it made.
- **Settings**: the values in Configuration, with when each last changed.

## Success metrics

All five are recorded from the first day and shown on the Settings screen (R60). Targets for the last three are set after 30 days of real use.

| Measure | How it is measured | Target |
| --- | --- | --- |
| Time to a Down alert | From the device dropping off the network to the alert being sent. Checked once a month by unplugging a watched device. The delay after the device counts as Down is recorded on every alert. | 4 minutes or less at default settings |
| Time to a new-device alert | From the device joining to the alert being sent. Checked by joining a test device. | 2 minutes or less |
| False alarms | Alerts Chris marks as false alarms, out of alerts sent, per 30 days. | Set after 30 days |
| Monitor No data time | Minutes per 30 days when the monitor was off or had lost the network. | Set after 30 days |
| Review backlog | Devices waiting in Review, and the age of the oldest. | Set after 30 days |

## Decisions

These are settled in this draft. D11 is visual design. The rest are product behavior, and Chris can overrule any of them in review.

|  | Decision | Options considered | Why |
| --- | --- | --- | --- |
| D1 | A device is its hardware address, not its IP address. | IP address; hardware address | IP addresses get handed to other devices. History tied to an IP would mix devices. |
| D2 | Only watched devices can be Down and raise alerts. Others are Online or Away. | Alert for every device; guess by device type; a watched setting Chris controls | Phones and laptops leave all day. Guessing a type is inventing a fact. |
| D3 | Down means missing checks for a down-after time, not one missed check. | First missed check; a fixed number of misses; a time, settable per device | Single misses are normal on Wi-Fi. False alarms make every alert worth less. |
| D4 | The first scan is a quiet baseline that Chris reviews in bulk. | An alert per device; a quiet baseline | The first run would otherwise send an alert for every device in the house. |
| D5 | Private addresses are labelled, and only Chris merges them into a known device. | Merge automatically; label and let Chris merge; ignore private addresses | The monitor cannot know which device it is. A wrong merge mixes two histories. Ignoring them would hide a real stranger. |
| D6 | Chat can read everything and change per-device values, showing before and after with Undo. It cannot remove a device or change Settings. | Read only; full control; device changes with Undo | Removing a device deletes history and cannot be undone. A settings change affects every alert. |
| D7 | Release 1 takes no action on any device. | Include block and wake; watch only | Chris asked to start simply. An action that goes wrong can take the network down and needs its own safety design. |
| D8 | Time the monitor could not see is No data and is left out of uptime. | Count it as up; count it as down; No data | Either other choice states something nobody knows. |
| D9 | Not recognized is a state that stays, with an alert on each rejoin. | Dismiss and forget; keep flagged | A device Chris does not know is the case that matters most. |
| D10 | Chat answers only from the monitor’s records and names them. It does not estimate. | Free answers; answers with sources | An answer about the network is only useful if it can be checked. |
| D11 | The mocks reuse the colors and cards of the PunchERP mocks and add one green for Up. Every state is a word with a mark, never color alone. Chat is a side panel on working screens and a full page on a phone. Each area has one accent button. | A new visual language; the existing one | One look across products built in the same factory. State must be readable in dark mode and without color. |
| D12 | One network and one user. | Multi-network and multi-user from the start; single | Nothing in the request needs more. Q5 can reopen the network half. |

## Open questions

The first option of each is the working choice already written into the requirements.

- **Q1**: (Chris) What is the product called? Options: Outpost, the working name used here and in the mocks; another name.
- **Q2**: (Chris) Where should chat live besides the web interface? Options: nowhere else in release 1, with the full-page chat on the phone as the way to talk to it away from the desk; a bot in a messaging app such as Slack or iMessage; a terminal command.
- **Q3**: (Chris) What machine runs the monitor? Options: an always-on computer already on the home network; a small dedicated box such as a Raspberry Pi; the router itself.
- **Q4**: (Chris) Should the web interface be reachable away from home? Options: no, home network only, with alerts still reaching the phone anywhere; yes, over a private VPN; yes, on the public internet.
- **Q5**: (Chris) What does the network look like? Options: one home network with one address range; several ranges, such as a guest or smart-home network, that all need watching.
- **Q6**: (Chris) How should alerts reach the phone? Options: a push notification from the web interface saved to the phone’s home screen; a message in an app Chris already uses; email or text.
- **Q7**: (Chris) May chat send device names, addresses and activity to a hosted language model? Options: yes, only the question and the records needed to answer it; no, chat must use a model that runs on the home machine.
- **Q8**: (Chris) Which bearington project imports this PRD? Options: a new repository with its own factory, where this is the first PRD; the PunchERP platform project.

## Assumptions

- “My network” is Chris’s home network: one address range and fewer than 100 devices.
- An always-on machine on that network can run the monitor, on the same address range as the devices it watches.
- Chris is the only person who signs in.
- Phones, tablets and laptops in the house use private addresses, so a known device will sometimes show up as New.
- When the monitor’s own host is off, nothing alerts Chris. He sees it afterwards as a No data period. A watcher outside the house is not part of this release.
- Outpost is a separate product from PunchERP. It shares the factory and the look of the mocks, and nothing else.
- Every device, address and time in the mocks is invented.

## Mocks

Six screens, each as a PNG and as the self-contained HTML it was rendered from. The files sit in the `mocks` folder beside this document.

| Screen | Picture | Source | Shows |
| --- | --- | --- | --- |
| 01 Overview | [01-overview.png](mocks/01-overview.png), [dark](mocks/01-overview-dark.png) | [01-overview.html](mocks/01-overview.html) | Counts, Down now, Needs your review, the device list, the chat panel |
| 02 Device | [02-device.png](mocks/02-device.png) | [02-device.html](mocks/02-device.html) | Uptime with its reasons, the 7-day timeline, outages, what the monitor sees, Chris’s settings |
| 03 Review | [03-review.png](mocks/03-review.png) | [03-review.html](mocks/03-review.html) | A new device being named, a private address, a Not recognized device, and the first-scan state |
| 04 Chat | [04-chat.png](mocks/04-chat.png), [phone](mocks/04-chat-phone.png) | [04-chat.html](mocks/04-chat.html) | Alerts, a sourced answer, a change with Undo, two matching devices, a question it cannot answer |
| 05 Activity | [05-activity.png](mocks/05-activity.png) | [05-activity.html](mocks/05-activity.html) | The record of changes, No data periods, and what happened to each alert |
| 06 Settings | [06-settings.png](mocks/06-settings.png) | [06-settings.html](mocks/06-settings.html) | Every setting in Configuration and the 30-day measures |

Not built in release 1, though the mocks hint at it: the “Module” label in the header does not open a list of modules (R63).
