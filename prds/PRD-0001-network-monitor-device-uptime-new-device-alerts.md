---
type: PRD
id: PRD-0001
title: 'Network monitor: device uptime, new-device alerts and chat'
status: approved
created: '2026-12-23T01:23:47Z'
source: attachments/PRD-0001/PRD.md
approved:
  by: human:chrisantenesse
  at: '2026-12-23T01:34:51Z'
  digest: 1f8f509ab5a63671
verified:
- by: human:chrisantenesse
  at: '2026-12-23T01:34:51Z'
---

# Problem

- Chris finds out a device on his network is down only when he tries to use it. Nothing tells him at the time it happens.
- He has no record of when a device went down or for how long, so he cannot tell a one-off from a device that keeps dropping.
- A device he has never seen can join the network and he would not know.
- The facts that do exist sit in router screens that list addresses, not the names he uses for his devices.
- There is no single place to ask a plain question such as “what is down?” and get an answer he can trust.

# Users

- **Chris Antenesse**, owner of the network and the only user in this release. He sets it up, names devices, decides which ones matter, reads alerts on his phone, and asks questions in chat.

No one else signs in. Other people in the house are not users; their devices appear as devices.

# Goals

- Chris is told a watched device is down within 4 minutes of it dropping off the network, with default settings.
- Chris is told when it comes back, and how long it was down.
- Chris is told within 2 minutes when a device that has never been on the network joins.
- Every device has a history: when it was up, down or away, and its uptime over 24 hours, 7 days and 30 days.
- Chris can ask about the state and history of his network in plain language and see which records each answer came from.
- Everything chat can do, the web interface can do too, and the web interface works without chat.
- Alerts are few enough to trust: devices that come and go by nature, such as phones and laptops, do not raise down alerts.

# Non-goals

- Acting on a device: blocking it, disconnecting it, waking it or restarting it. Goes to a later PRD on device actions. Release 1 only watches.
- Any module other than Network. Each later module gets its own PRD. The header leaves room for them and shows none.
- Measuring traffic, speed, latency or data use per device. Goes to a later Network PRD.
- Scanning devices for open ports or security weaknesses. Goes to a later Network PRD.
- Guessing what a device is, or matching a private address to a known device automatically. Stays a decision Chris makes by hand (D5).
- More than one network, site or subnet. Depends on Q5.
- More than one user, roles or sharing. Goes to a later PRD if someone else needs to sign in.
- Opening the web interface from outside the home network. Goes to a later PRD if Chris wants it.
- Chat in a messaging app or a terminal. Goes to a later PRD if wanted.
- Signing in with a passkey. Goes to a later release.

# Requirements

Words such as Watched, Down, Away, New, Kept and No data are defined in Terms. Mock numbers refer to the table in Mocks.

## First run and finding devices

- **R1**: On first start the monitor shows the network range it found from its own address and scans nothing until Chris confirms or corrects it. It then scans the confirmed range and records every device it finds, without sending an alert for each one. (source §Requirements, First run and finding devices; mock 03)
- **R2**: After the first scan, chat and the Review screen each state how many devices were found and that none raised an alert. (source §Requirements, First run and finding devices; mock 03)
- **R3**: On the first-scan Review screen Chris can name several devices, choose which to watch, and keep them in one step. (source §Requirements, First run and finding devices; mock 03)
- **R4**: The monitor identifies a device by its hardware address, so a device that gets a new IP address keeps its name, settings and history. (source §Requirements, First run and finding devices; mock 02)
- **R5**: For each device the monitor records its IP address, its hardware address, the name the device reports for itself if any, and the maker looked up from the hardware address. (source §Requirements, First run and finding devices; mock 02)
- **R6**: When the maker or the reported name is not known, the field reads “Unknown”. The monitor does not guess a name or a device type. (source §Requirements, First run and finding devices; mock 03)
- **R7**: The monitor runs a check at the check interval in settings, 60 seconds by default. (source §Requirements, First run and finding devices; mock 06)
- **R8**: A device that is on the network but does not answer ping still counts as answering. (source §Requirements, First run and finding devices; no mock)
- **R9**: The header of every screen states whether the monitor is checking and how long ago the last check finished. Until the network range is confirmed at first start, it states that the monitor is waiting for the range to be confirmed. (source §Requirements, First run and finding devices; mock 01)

## Up and down

- **R10**: A watched device is Up while it answers checks and becomes Down at the first check where more than its down-after time, 3 minutes by default, has passed since it last answered. One missed check does not make a device Down. (source §Requirements, Up and down; mock 02, mock 06)
- **R11**: When a watched device becomes Down, the monitor records an outage that starts at the first missed check and sends a Down alert. (source §Requirements, Up and down; mock 04, mock 05)
- **R12**: When a Down device answers again, the monitor ends the outage and sends an Up alert that states how long the device was down. (source §Requirements, Up and down; mock 05)
- **R13**: A device that is not watched shows Online while it answers and Away when it does not. The change is recorded and no alert is sent. (source §Requirements, Up and down; mock 01, mock 05)
- **R14**: The overview lists watched devices that are Down now above everything else, each with how long it has been down. (source §Requirements, Up and down; mock 01)
- **R15**: The overview states how many watched devices are up, how many are down, how many New devices wait for review, and how many Not recognized devices were on the network today. (source §Requirements, Up and down; mock 01)
- **R16**: Each device page shows uptime for the last 24 hours, 7 days and 30 days, and under each figure the minutes down, the number of outages and the minutes left out as No data. (source §Requirements, Up and down; mock 02)
- **R17**: Each device page shows a 7-day timeline of Up, Down and No data periods and a list of outages with start, end and length. (source §Requirements, Up and down; mock 02)
- **R18**: Uptime figures are shown for watched devices only. (source §Requirements, Up and down; mock 01)
- **R19**: When the monitor cannot reach the router, it records one No data period for itself and does not mark any device Down or Away for that period. (source §Requirements, Up and down; mock 05)
- **R20**: Time when the monitor was off is recorded as No data, drawn as No data on timelines, and left out of uptime figures. (source §Requirements, Up and down; mock 02, mock 05)
- **R21**: After the monitor restarts, it sends no Up or Down alerts for changes that happened while it was off, and posts one summary of what changed in chat. The summary is not an alert and is not sent to the notification channel. (source §Requirements, Up and down; mock 05)
- **R22**: When an outage starts that takes a watched device over the repeated-outage limit, 3 by default, in a rolling 60 minutes, the monitor sends one combined alert that states the count, in place of that outage’s Down alert. It then sends no separate Up or Down alerts for that device until its outages in the trailing 60 minutes are back at or under the limit. Every outage is still recorded in Activity with the reason no alert was sent (R58). (source §Requirements, Up and down; mock 06)

## New devices

- **R23**: When a hardware address that has not been on the network before answers a check, the monitor records a New device, adds it to Review, and sends an alert within 2 minutes of it joining. (source §Requirements, New devices; mock 03, mock 04)
- **R24**: Review shows for each device its maker, reported name, IP address, hardware address, first-seen time and whether it is on the network now. (source §Requirements, New devices; mock 03)
- **R25**: A device with a private hardware address is labelled “Private address”, with a sentence saying it may be a device Chris already has. (source §Requirements, New devices; mock 03)
- **R26**: For each device in Review, Chris can name it and keep it, say it is the same as a device he already has, or mark it Not recognized. (source §Requirements, New devices; mock 03)
- **R27**: Keeping a device requires a name and asks whether to watch it. The device then leaves Review. (source §Requirements, New devices; mock 03)
- **R28**: Saying a device is the same as an existing one adds its hardware address to that device and keeps that device’s name, settings and history. (source §Requirements, New devices; mock 03)
- **R29**: The monitor never merges two devices on its own. (source §Requirements, New devices; mock 03)
- **R30**: A device marked Not recognized stays in Review and near the top of the device list, labelled “Not recognized”, until Chris keeps it, merges it or removes it. Its Review card lists each time it has been on the network. (source §Requirements, New devices; mock 01, mock 03)
- **R31**: When a Not recognized device answers again after not answering for longer than its down-after time, 3 minutes by default, the monitor sends an alert, unless that setting is off. A return after a shorter gap is recorded and sends no alert. (source §Requirements, New devices; mock 05, mock 06)
- **R32**: A new device is not watched until Chris keeps it, unless the “watch new devices” setting is on. (source §Requirements, New devices; mock 06)
- **R33**: The monitor does not block, disconnect or change any device on the network. (source §Requirements, New devices; mock 03)

## Devices

- **R34**: The device list shows each device’s name, state, IP address, maker, whether it is watched, when it was last seen and, for watched devices, 7-day uptime. (source §Requirements, Devices; mock 01)
- **R35**: The device list can be filtered by Watched, Down, Away, New and Not recognized, and searched by name, IP address or hardware address. (source §Requirements, Devices; mock 01)
- **R36**: On a device page Chris can set the name, notes, whether the device is watched, and its down-after time. (source §Requirements, Devices; mock 02)
- **R37**: A name or note Chris typed is never replaced by the monitor. The name the device reports is shown separately as “Reports itself as”. (source §Requirements, Devices; mock 02)
- **R38**: A change of IP address is recorded on the device and in Activity, and sends no alert. (source §Requirements, Devices; mock 02, mock 05)
- **R39**: Chris can mute a device’s alerts for a set time. While a device is muted, its alerts are sent neither to chat nor to the notification channel. Its history is still recorded, each state change’s Activity entry reads “No alert. Muted until <time>.”, and its page shows when the mute ends. (source §Requirements, Devices; mock 02)
- **R40**: Chris can remove a device after confirming. If its hardware address appears again it is treated as New. (source §Requirements, Devices; mock 02)

## Chat

- **R41**: Chat is a panel on the Overview, Device and Review screens and a full page that fits a phone screen. (source §Requirements, Chat; mock 01, mock 04)
- **R42**: Every alert appears in chat as a message at the time it is sent, with a link to the device. (source §Requirements, Chat; mock 04)
- **R43**: Chris can ask in plain language which devices are down or away, when and how often a device has been down, what joined in a period, and which device has a given address. (source §Requirements, Chat; mock 04)
- **R44**: Chat answers only from the monitor’s own records, and every answer that states a fact names the records it came from, with a link to them. (source §Requirements, Chat; mock 04)
- **R45**: When the records do not hold the answer, chat says it cannot answer and does not estimate. (source §Requirements, Chat; mock 04)
- **R46**: From chat Chris can name a device, keep it or mark it Not recognized, watch or stop watching it, set its down-after time, and mute it. (source §Requirements, Chat; mock 04)
- **R47**: After a change made from chat, chat lists each value it changed, before and after, and offers Undo. The same Undo is on the change’s entry in Activity. (source §Requirements, Chat; mock 04, mock 05)
- **R48**: When a request matches more than one device, chat lists the matches, asks which one, and changes nothing until Chris picks. (source §Requirements, Chat; mock 04)
- **R49**: Chat cannot remove a device or change anything on the Settings screen. Asked to, it says where in the web interface to do it. (source §Requirements, Chat; no mock)
- **R50**: With chat turned off or unavailable, every screen and action in the web interface still works and alerts still reach the notification channel. (source §Requirements, Chat; mock 06)
- **R64**: Turning chat off hides the chat panel and stops questions and commands. Alerts sent while chat is off or unavailable are stored as chat messages with their original sent time and appear in the chat history when chat is turned back on, without being sent to the notification channel again. (Q14)
- **R65**: Undo stays available on a change, in chat and on its Activity entry, until any value that change set is changed again or the device is removed. There is no time limit. Undo restores every value the change listed and is itself recorded in Activity. Once Undo is no longer available, the entry says so. (Q18)

## Alerts

- **R51**: Every alert that is sent goes to chat and to the notification channel in settings, which is a notification on Chris’s phone. A muted device’s alerts are not sent (R39). (source §Requirements, Alerts; mock 06)
- **R52**: Each alert names the device and says what happened and when. An alert for a new device gives its maker, reported name and IP address. (source §Requirements, Alerts; mock 04)
- **R53**: Each Down alert offers three actions: open the device, mute it for 1 hour, and mark the alert a false alarm. (source §Requirements, Alerts; mock 04)
- **R54**: During quiet hours alerts still appear in chat, no phone notification is sent, and one summary notification is sent when quiet hours end. Quiet hours are off by default. (source §Requirements, Alerts; mock 05, mock 06)
- **R55**: Settings has a “Send test” action that sends a test alert to chat and to the notification channel. (source §Requirements, Alerts; mock 06)

## Activity, records and measures

- **R56**: Activity lists every state change, new device, IP change, No data period and change Chris made, newest first, and can be filtered by kind and by device. (source §Requirements, Activity, records and measures; mock 05)
- **R57**: Each change Chris made records whether it came from the web interface or from chat. (source §Requirements, Activity, records and measures; mock 05)
- **R58**: Each alert in Activity states when it was sent and how long after the change, or why none was sent. (source §Requirements, Activity, records and measures; mock 05)
- **R59**: Chris can mark any alert a false alarm from chat or from Activity. (source §Requirements, Activity, records and measures; mock 04, mock 05)
- **R60**: Settings shows five figures for the last 30 days: the middle time to a Down alert, counted from the outage start (R11) to the alert being sent; the middle time to a new-device alert, counted from first seen to the alert being sent; false alarms out of alerts sent; minutes of No data; and New devices waiting for review. Not recognized devices are not counted as waiting. (source §Requirements, Activity, records and measures; mock 06)
- **R61**: Checks, activity, state periods, No data periods, alerts and chat messages are kept for the retention period in settings, 12 months by default, and then deleted. An outage or state period still open at the cutoff is kept until it ends. Devices, addresses and settings are not deleted by retention. (source §Requirements, Activity, records and measures; mock 06)
- **R62**: The web interface requires Chris to sign in and answers only on the home network. (source §Requirements, Activity, records and measures; mock 06)
- **R63**: The header names Network as the current module and shows no other module. (source §Requirements, Activity, records and measures; mock 01)
- **R66**: Chris signs in with a password he sets at first start. There is one account and no self-service sign-up. The password is stored only as a hash and can be changed from Settings. (Q17)

# Success metrics

All five are recorded from the first day and shown on the Settings screen (R60). Targets for the last three are set after 30 days of real use.

| Measure | How it is measured | Target |
| --- | --- | --- |
| Time to a Down alert | From the outage start (R11) to the alert being sent. Checked once a month by unplugging a watched device. The delay after the device counts as Down is recorded on every alert. | 4 minutes or less at default settings |
| Time to a new-device alert | From first seen to the alert being sent. Checked by joining a test device. | 2 minutes or less |
| False alarms | Alerts Chris marks as false alarms, out of alerts sent, per 30 days. | Set after 30 days |
| Monitor No data time | Minutes per 30 days when the monitor was off or had lost the network. | Set after 30 days |
| Review backlog | New devices waiting in Review, and the age of the oldest. Not recognized devices are not counted. | Set after 30 days |

# Open questions

For Q1 to Q8, the first option is the working choice already written into the requirements.

- Q1: (Chris) What is the product called? Options: Outpost, the working name used here and in the mocks; another name.
  - Deferred: waiting on Chris Antenesse — Deferred to Chris. Outpost stays the working name in the PRD and mocks until he confirms it or gives another.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
  - To ask Chris Antenesse: PRD-0001 Q1: what is the network monitor product called? Option 1: Outpost, the working name already used in the PRD and all six mocks; nothing changes. Option 2: another name (the repository is called command_control, if that is the intended one); the PRD's Scope section and the header text in the six mocks get renamed, and the name the UI shows changes before the build starts. No requirement changes either way. Which name should it be?
- Q2: (Chris) Where should chat live besides the web interface? Options: nowhere else in release 1, with the full-page chat on the phone as the way to talk to it away from the desk; a bot in a messaging app such as Slack or iMessage; a terminal command.
  - Answer: Chat lives only in the web interface in release 1: the side panel and the full-page chat that fits a phone (R41). A messaging-app bot and a terminal command stay non-goals and go to a later PRD if wanted.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q3: (Chris) What machine runs the monitor? Options: an always-on computer already on the home network; a small dedicated box such as a Raspberry Pi; the router itself.
  - Deferred: waiting on Chris Antenesse — Deferred to Chris: which machine runs the monitor depends on what hardware he has. The router is ruled out because the stack needs Docker and Postgres; the choice is between an always-on computer already on the network and a small dedicated box.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
  - To ask Chris Antenesse: Q3 of PRD-0001: what machine will run the Outpost monitor? It has to be on all the time, sit on the same address range as the devices it watches, and run Docker with Postgres. Options: (a) an always-on computer you already have on the home network. Please say which one and its operating system. This is the working choice in the PRD and needs no new hardware. If it is a Mac or Windows machine, Docker runs inside a virtual machine there and may not see hardware addresses on the network, so the plan would need to work around that or run the scanner outside Docker. (b) a small dedicated Linux box such as a Raspberry Pi. This costs a purchase and setup, but gives direct network access and nothing else competing for the machine. (c) the router itself. I recommend against this, because the stack will not run on a router and it would need a different build. Whichever you pick, the monitor records No data whenever that machine is off or asleep, so a laptop or a computer that sleeps is a poor fit.
- Q4: (Chris) Should the web interface be reachable away from home? Options: no, home network only, with alerts still reaching the phone anywhere; yes, over a private VPN; yes, on the public internet.
  - Answer: No. In release 1 the web interface answers only on the home network, as R62 says; alerts still reach the phone anywhere through the notification channel (R51). Reaching the interface from outside stays a non-goal and goes to a later PRD if Chris wants it.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q5: (Chris) What does the network look like? Options: one home network with one address range; several ranges, such as a guest or smart-home network, that all need watching.
  - Deferred: waiting on Chris Antenesse — Deferred to Chris: the layout of his home network is not in the material. Until he answers, the working choice stands: one home network with one address range (D12, Assumptions), and more than one range stays a non-goal.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
  - To ask Chris Antenesse: Q5 on PRD-0001 (Outpost network monitor): how many address ranges does your home network have that you want watched? Option A: one network with one range (for example 192.168.1.0/24), everything on it. This is what the PRD assumes today; nothing changes, and D12 and the 'more than one network, site or subnet' non-goal stand. Option B: several ranges that all need watching, such as a guest network, a smart-home/IoT network or VLANs. This reopens D12: the Network range setting becomes a list, each device and No data period records which range it is on, the monitor's host must be able to reach every range (it can only see hardware addresses on ranges it is directly attached to, which affects Q3), and the 'check of 100 devices inside the check interval' limit needs restating per range or in total. If B, please list the ranges and say whether the machine that will run the monitor is attached to each of them.
- Q6: (Chris) How should alerts reach the phone? Options: a push notification from the web interface saved to the phone’s home screen; a message in an app Chris already uses; email or text.
  - Deferred: waiting on Chris Antenesse — Deferred to Chris: choose between web push from the home-screen web app (working choice), a message in a named app he already uses, or email/text, and state whether his phone is an iPhone or Android. R51 stays mechanism-neutral until he answers.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
  - To ask Chris Antenesse: Q6 of PRD-0001: how should Outpost alerts reach your phone? The PRD only says "a notification on Chris's phone" (R51), so the plan needs you to pick the delivery route. (a) Web push from the Outpost web interface saved to your phone's home screen — the working choice. Nothing else to install and no third-party account, but you must add the site to your home screen once, the monitor has to serve the web interface over HTTPS on the home network, and the alert passes through Apple's or Google's push service. (b) A message in an app you already use — say which one (Slack, Telegram, ntfy, Pushover or another). Simplest to build and works anywhere, but alert text (device names, IP addresses) goes through that service, and the plan adds its token as a setting. (c) Email or text — say which. Email needs a mail account to send from and tends to arrive slower and get less attention; text needs a paid SMS provider. Also tell us whether your phone is an iPhone or Android, since web push on iPhone only works from a home-screen app. Recommended: (a), unless you already rely on an app in (b).
- Q7: (Chris) May chat send device names, addresses and activity to a hosted language model? Options: yes, only the question and the records needed to answer it; no, chat must use a model that runs on the home machine.
  - Deferred: waiting on Chris Antenesse — Deferred to Chris: whether chat may send device names, addresses and activity to a hosted language model is his consent to give. Until he answers, the working choice stands: hosted model, sending only the question and the records needed to answer it.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
  - To ask Chris Antenesse: PRD-0001 Q7: may Outpost's chat send device names, IP and hardware addresses, and activity records to a hosted language model? Option A (the working choice in the PRD): yes, but only the question and the records needed to answer it. The plan picks a hosted model. Chat needs an internet connection and an API key, and that data leaves the home machine on each chat turn. When the model is unreachable, the web interface and alerts still work (R50). Option B: no, chat must use a model that runs on the home machine. Nothing but the alert notification leaves the machine. The machine chosen in Q3 must then be able to run a model, which probably rules out a Raspberry Pi or the router, and the plan must show a local model can meet R43 to R48 (sourced answers, changes from chat, picking between matching devices). That last point is unproven. Which one? If A, is there any record type that must never be sent, such as hardware addresses or your notes on a device?
- Q8: (Chris) Which bearington project imports this PRD? Options: a new repository with its own factory, where this is the first PRD; the PunchERP platform project.
  - Answer: A new repository of its own, `command_control`, where this is the first PRD (`PRD-0001`). It is not imported into the PunchERP platform project; Outpost shares the factory and the look of the mocks with PunchERP, and nothing else.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q9: Success metrics names five measures shown on Settings, but R60 lists four, with one “middle time from change to alert”. Options: show time to a Down alert and time to a new-device alert as separate figures, five in all; show one combined figure as R60 says.
  - Answer: Settings shows five figures for the last 30 days: time to a Down alert and time to a new-device alert as separate middle values, plus false alarms out of alerts sent, minutes of No data, and devices waiting for review. Time to a Down alert counts from the outage start (R11) to the alert being sent, and time to a new-device alert from first seen to the alert being sent, so each reads against its own target (4 minutes, 2 minutes). R60 is reworded to match, and the single "Change to alert" tile in mock 06 becomes two.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q10: From when does the down-after time count (R10)? Options: from the last answered check, which gives a Down alert at 4 minutes with default settings; from the first missed check, which can pass the 4-minute goal with a 60-second check interval.
  - Answer: The down-after time counts from the last answered check. A watched device becomes Down at the first check where more than its down-after time has passed since it last answered, which is 4 minutes at most after it drops with the default 60-second interval and 3-minute down-after time. The outage still starts at the first missed check (R11).
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q11: In R22, what is “an hour”, and when is the combined alert sent? Options: a rolling 60 minutes, with the combined alert sent when the outage over the limit starts; a clock hour, with the combined alert sent when the hour ends.
  - Answer: "An hour" in R22 is a rolling 60 minutes counted per device. When an outage starts that takes the device over the repeated-outage limit, the monitor sends the combined alert in place of that outage's Down alert, stating the count. It then sends no separate Up or Down alerts for that device until its outages in the trailing 60 minutes are back at or under the limit; every outage is still recorded in Activity with the reason no alert was sent (R58).
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q12: How long must a Not recognized device be Away before its return counts as a rejoin and sends an alert (R31)? Options: a set time, such as the default down-after time; any return after one missed check.
  - Answer: A Not recognized device's return counts as a rejoin, and sends the R31 alert, only when it has not answered for longer than its down-after time (3 minutes by default) before answering again. A return after a shorter gap is recorded and sends no alert, for the reason in D3.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q13: R51 sends every alert to chat, and R39 mutes a device’s alerts. Do a muted device’s alerts still appear in chat? Options: no, they go nowhere and Activity states why (R58); yes, chat only, with no phone notification.
  - Answer: No. While a device is muted, its alerts are sent neither to chat nor to the notification channel. The state change is still recorded, and its Activity entry reads "No alert. Muted until <time>." (R58). R51 applies to alerts that are sent; a muted alert is not sent.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q14: Configuration says chat always receives alerts, and R50 lets chat be turned off. Are alerts sent while chat is off stored as chat messages and shown when chat is turned back on? Options: yes; no, they appear only in Activity and on the notification channel.
  - Answer: Yes. Turning chat off hides the chat panel and stops questions and commands; it does not stop chat from receiving alerts (Configuration, R42, R51). Alerts sent while chat is off or unavailable are stored as chat messages with their original sent time and appear in the chat history when chat is turned back on, without being re-sent to the notification channel.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q15: Does the restart summary (R21) also go to the notification channel? Options: chat only, as R21 says; chat and the notification channel, as R51 says for alerts.
  - Answer: Chat only. The restart summary (R21) is not an alert under R51 and is not sent to the notification channel; Activity records it as one summary in chat, as mock 05 shows.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q16: R61 names checks and activity. Do state periods, alerts and chat messages follow the same retention period? Options: yes, all records are deleted after the retention period; no, only checks and activity are deleted.
  - Answer: Yes. State periods, No data periods, alerts and chat messages follow the same retention period as checks and activity (R61): anything older than the "Keep history for" setting is deleted. An outage or state period still open at the cutoff is kept until it ends. Devices, addresses and settings are not history and are not deleted by retention.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q17: How does Chris sign in (R62)? Options: a password set at first start; a passkey; another method.
  - Answer: Chris signs in with a password he sets at first start; there is one account and no self-service sign-up. The password is stored only as a hash, and it can be changed from Settings. Passkeys are left for a later release, since they need HTTPS on a stable hostname that a home-network-only site (R62) does not have by default.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q18: How long does Undo stay available on a change (R47)? Options: until the same value is changed again; for a fixed time.
  - Answer: Undo stays available on a change, in chat and on its Activity entry (R47), until any value that change set is changed again or the device is removed; there is no time limit. Undo restores every value the change listed, is itself recorded in Activity, and once it is no longer available the entry says so instead of offering it.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q19: Do Not recognized devices count as “waiting for review” in R15, R60 and the Review backlog measure? Options: no, only New devices count; yes, both count, since both stay in Review (R30).
  - Answer: No. Only New devices count as waiting for review in R15, R60 and the Review backlog measure; a Not recognized device has been reviewed (Terms) and is counted separately (R15, the Not recognized filter). Mock 06 shows 3 waiting with the oldest at 3 days, which includes the Not recognized device; it should read 2, as the mock 01 stat does.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z
- Q20: Does the first scan (R1) wait until Chris confirms the network range (Configuration)? Options: yes, nothing is scanned until he confirms; no, the monitor scans the range it found and Chris can correct it afterwards.
  - Answer: Yes. At first start the monitor shows the network range it found from its own address and scans nothing until Chris confirms or corrects it; the first scan (R1) then runs on the confirmed range. Until then the header (R9) states that the monitor is waiting for the range to be confirmed.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-23T01:31:42Z

# Scope

| | |
| --- | --- |
| Status | Draft for review by Chris Antenesse |
| Date | December 22, 2026 |
| Author | Chris Antenesse |
| Product | Outpost (working name, Q1). A new product in its own repository, `command_control`. It is not part of PunchERP and has no tenants. |
| Follows | None. This is the first PRD for this product and covers its first module, Network. |

Outpost watches Chris’s home network and tells him when a device goes down, when it comes back, and when a device that has never been on the network joins. He can ask it questions and give it instructions in a chat, and he can see and do the same things in a web interface.

This PRD covers the first release: one network, one user, monitoring only. Outpost does not block, restart or otherwise act on devices yet. The product is laid out as modules so later PRDs can add more to command; Network is the first and only module here.

# Terms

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
| Down after | How long must pass since a watched device last answered a check before it counts as Down. |
| New | A device whose hardware address has not been on this network before and that Chris has not reviewed. |
| Kept | A device Chris has named and accepted. |
| Not recognized | A device Chris reviewed and does not know. It stays flagged. |
| No data | A period when the monitor was off or had lost the network, so nothing is known about devices. |
| Outage | One continuous Down period for a watched device, from the first missed check to the first answer. |
| Alert | A message about a change, sent to chat and to the notification channel. |

# Obligations on the implementation plan

This PRD does not choose how devices are found, how notifications are delivered, which language model chat uses or how records are stored. The plan chooses, inside these limits:

- Finding and checking devices needs no software installed on the devices.
- Checks are light: no port scans and nothing that disturbs a device.
- A check of 100 devices finishes inside the check interval.
- The monitor starts on its own when its host starts, and records its own off time.
- Records stay on the machine the monitor runs on. Two things leave it: the alert notification, and what chat sends to the language model (Q7).
- A second module can be added later without changing the Network module’s records.

# Configuration

Nothing about Chris’s network is built in. Each value below is a setting on the Settings screen (mock 06). The product has no tenants, so this section takes the place of tenant configuration.

| Setting | Default | Notes |
| --- | --- | --- |
| Network range | Found from the monitor’s own address | Chris confirms or corrects it at first start; nothing is scanned until he does. The mocks use 192.168.1.0/24. |
| Check interval | 60 seconds | |
| Down after | 3 minutes | Counted from the last answered check. Can be set per device. |
| Repeated-outage limit | 3 outages in a rolling 60 minutes, per device | After that, one combined alert. |
| Watch new devices before they are named | Off | |
| Alert when a Not recognized device rejoins | On | |
| Notification channel | A notification on Chris’s phone | Chat always receives alerts and cannot be turned off as a destination. |
| Quiet hours | Off | The mocks show Chris’s value, 11:00 PM to 7:00 AM. |
| Chat | On | Off hides the chat panel and stops questions and commands. Alerts are still stored as chat messages. |
| Keep history for | 12 months | |

# Data

- **Device**: Chris’s name and notes, review state (New, Kept, Not recognized), watched or not, down-after time, mute end time, first seen, last seen, current state.
- **Address**: a hardware address that belongs to a device, whether it is a private address, the maker, the reported name, the current IP address and past IP addresses. A device has one or more.
- **State period**: for one device, a stretch of time in one state (Up, Down, Online, Away), with start and end. Outages are the Down periods.
- **No data period**: a stretch when the monitor was off or had lost the network, with the reason.
- **Activity entry**: when, what kind, which device, the detail, and for a change Chris made, whether it came from the web interface or chat and the values before and after.
- **Alert**: which activity entry it is for, when it was sent, where it was sent, whether it was held for quiet hours or combined, and whether Chris marked it a false alarm.
- **Chat message**: who said it, when, the text, the records an answer came from, and the changes it made.
- **Settings**: the values in Configuration, with when each last changed, and the hash of the sign-in password.

# Decisions

These are settled in this draft. D11 is visual design. The rest are product behavior, and Chris can overrule any of them in review.

| | Decision | Options considered | Why |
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

# Assumptions

- “My network” is Chris’s home network: one address range and fewer than 100 devices.
- An always-on machine on that network can run the monitor, on the same address range as the devices it watches.
- Chris is the only person who signs in.
- Phones, tablets and laptops in the house use private addresses, so a known device will sometimes show up as New.
- When the monitor’s own host is off, nothing alerts Chris. He sees it afterwards as a No data period. A watcher outside the house is not part of this release.
- Outpost is a separate product from PunchERP. It shares the factory and the look of the mocks, and nothing else.
- Every device, address and time in the mocks is invented.

# Mocks

Six screens, each as a PNG and as the self-contained HTML it was rendered from. The files sit in the `mocks` folder.

| Screen | Picture | Source | Shows |
| --- | --- | --- | --- |
| 01 Overview | [01-overview.png](attachments/PRD-0001/mocks/01-overview.png), [dark](attachments/PRD-0001/mocks/01-overview-dark.png) | [01-overview.html](attachments/PRD-0001/mocks/01-overview.html) | Counts, Down now, Needs your review, the device list, the chat panel |
| 02 Device | [02-device.png](attachments/PRD-0001/mocks/02-device.png) | [02-device.html](attachments/PRD-0001/mocks/02-device.html) | Uptime with its reasons, the 7-day timeline, outages, what the monitor sees, Chris’s settings |
| 03 Review | [03-review.png](attachments/PRD-0001/mocks/03-review.png) | [03-review.html](attachments/PRD-0001/mocks/03-review.html) | A new device being named, a private address, a Not recognized device, and the first-scan state |
| 04 Chat | [04-chat.png](attachments/PRD-0001/mocks/04-chat.png), [phone](attachments/PRD-0001/mocks/04-chat-phone.png) | [04-chat.html](attachments/PRD-0001/mocks/04-chat.html) | Alerts, a sourced answer, a change with Undo, two matching devices, a question it cannot answer |
| 05 Activity | [05-activity.png](attachments/PRD-0001/mocks/05-activity.png) | [05-activity.html](attachments/PRD-0001/mocks/05-activity.html) | The record of changes, No data periods, and what happened to each alert |
| 06 Settings | [06-settings.png](attachments/PRD-0001/mocks/06-settings.png) | [06-settings.html](attachments/PRD-0001/mocks/06-settings.html) | Every setting in Configuration and the 30-day measures |

Not built in release 1, though the mocks hint at it: the “Module” label in the header does not open a list of modules (R63).

Mock 06 differs from R60 in two places, and R60 holds. Its single “Change to alert” tile is two figures, time to a Down alert and time to a new-device alert. Its count of 3 devices waiting for review includes the Not recognized device and should read 2, as the mock 01 stat does.

# Source material

Ingested from [PRD.md](attachments/PRD-0001/PRD.md), kept verbatim. This PRD is the
numbered, checkable form; the source is authoritative for detail it does not repeat.
Planners and builders: read the source and the files below (images included) first.

- [mocks/01-overview-dark.png](attachments/PRD-0001/mocks/01-overview-dark.png)
- [mocks/01-overview.html](attachments/PRD-0001/mocks/01-overview.html)
- [mocks/01-overview.png](attachments/PRD-0001/mocks/01-overview.png)
- [mocks/02-device.html](attachments/PRD-0001/mocks/02-device.html)
- [mocks/02-device.png](attachments/PRD-0001/mocks/02-device.png)
- [mocks/03-review.html](attachments/PRD-0001/mocks/03-review.html)
- [mocks/03-review.png](attachments/PRD-0001/mocks/03-review.png)
- [mocks/04-chat-phone.png](attachments/PRD-0001/mocks/04-chat-phone.png)
- [mocks/04-chat.html](attachments/PRD-0001/mocks/04-chat.html)
- [mocks/04-chat.png](attachments/PRD-0001/mocks/04-chat.png)
- [mocks/05-activity.html](attachments/PRD-0001/mocks/05-activity.html)
- [mocks/05-activity.png](attachments/PRD-0001/mocks/05-activity.png)
- [mocks/06-settings.html](attachments/PRD-0001/mocks/06-settings.html)
- [mocks/06-settings.png](attachments/PRD-0001/mocks/06-settings.png)
