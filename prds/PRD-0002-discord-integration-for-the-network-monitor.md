---
type: PRD
id: PRD-0002
title: Discord integration for the network monitor
status: approved
created: '2026-12-27T17:14:26Z'
source: attachments/PRD-0002/PRD.md
approved:
  by: human:chrisantenesse
  at: '2026-12-27T17:23:09Z'
  digest: 0177c99883bea599
verified:
- by: human:chrisantenesse
  at: '2026-12-27T17:23:09Z'
---

# Problem

- Away from home, an alert is a dead end. ntfy delivers the notification, but the web interface answers only on the home network (PRD-0001 R62), so the owner cannot mute the device, mark a false alarm, name a new device or ask a follow-up until they are home.
- Chris asked to talk to the system directly through a chat interface. The only chat built so far is inside the web interface (PRD-0001 Q2).
- Each Down and each Up is a separate notification. An old Down alert on the phone does not say whether the device ever came back.
- Nothing tells the owner that the monitor itself has stopped. PRD-0001 lists this under Assumptions.
- Chris wants Outpost in Discord, and Outpost does not show up there at all today.

# Users

- **Chris Antenesse**, owner of his Outpost instance. He connects Discord, reads alerts in the channel on his phone, presses the buttons and chats with Outpost there.
- **The second person now working on Outpost with Chris.** Assumed to run their own instance on their own network (the `batcaveltd` fork). They connect their own Discord server, channel and account. Nothing is shared between instances.
- **Other people in the Discord channel**, such as family. They can read what Outpost posts. They cannot change anything and Outpost does not answer them.

PRD-0001 gives an instance one account (R66), and the built app already addresses that person as “you”. The requirements below say “the owner” for that person, so they hold for both instances.

# Goals

- Half of all alerts are in the Discord channel within 30 seconds of being sent, whenever Discord can be reached.
- The owner can mute a device, mark a false alarm, keep and name a new device or mark it Not recognized from the alert itself, from anywhere.
- The owner can ask Outpost questions and change devices by typing in the channel, with the same answers and rules as chat in Outpost.
- Every outage is one message that ends up saying whether the device came back and how long it was down.
- One post every morning says what happened the day before. Its arrival shows the monitor is running.
- Nobody but the owner can change anything through Discord.
- No alert is lost when Discord cannot be reached.
- The web interface stays reachable only on the home network.

# Non-goals

- Removing ntfy. It stays as built, with its own switch. A later PRD if wanted (Q1).
- Direct messages from Outpost. Chris chose one server channel (D2). A later PRD if wanted.
- More than one channel, or different kinds of message in different channels. A later PRD.
- More than one linked Discord account, or other people acting from the channel. Depends on Q2.
- Slash commands. The channel takes plain messages only in this release. A later PRD if wanted (Q3).
- Removing a device, merging devices and changing settings from Discord. They stay in the web interface, as PRD-0001 D6 decided for chat.
- Acting on a device from Discord, such as blocking or waking it. Follows the later device-actions PRD named in PRD-0001.
- Posting what is typed in chat in Outpost to Discord (D9).
- Other messaging apps such as Slack. Each is a later PRD.
- Reaching the web interface from outside the home network. Still PRD-0001 Q4. “Open in Outpost” links work at home only.
- A watcher that alerts when the monitor is off. The daily summary is a sign of life, not an alarm.

# Requirements

- **R1**: Settings has a Discord card where the owner connects Outpost to one Discord server, picks one channel in it, and links one Discord account as their own. The channel and the linked account can be changed later. (source §Connecting Discord, mock 05)
- **R2**: The Discord card shows whether Discord is connected and since when, the server, the channel, the linked account, and when the last message was delivered. (source §Connecting Discord, mock 05)
- **R3**: The secret that connects Outpost to Discord is entered once and stored on the machine Outpost runs on. The web interface never shows it or returns it afterwards. It can be replaced. (source §Connecting Discord, mock 05)
- **R4**: Outpost posts and reads in the chosen channel only. It does not read or post in any other channel, and it sends no direct messages. (source §Connecting Discord, mock 05)
- **R5**: Outpost acts on buttons and messages from the linked account only. (source §Connecting Discord, mock 02, mock 03)
- **R6**: Disconnecting in Settings stops every post and reply in Discord. Alerts keep reaching chat in Outpost and ntfy as before. (source §Connecting Discord, mock 05)
- **R7**: Until the owner connects Discord, alerts, chat and ntfy behave exactly as PRD-0001 built them. (source §Connecting Discord, mock 05)
- **R8**: The web interface still answers only on the home network (PRD-0001 R62). Nothing in this PRD makes Outpost reachable from the internet. (source §Connecting Discord, no mock)
- **R9**: “Send alerts to” in Settings lists Discord beside chat and ntfy. Discord and ntfy each have their own switch, and both can be on. (source §Alerts in the channel, mock 05)
- **R10**: With Discord on, every alert that is sent is posted to the channel as well as to chat in Outpost: Down, Up, new device, Not recognized rejoin and the combined repeated-outage alert. The rules that decide whether an alert is sent are those of PRD-0001 and do not change. (source §Alerts in the channel, mock 01)
- **R11**: A Down alert names the device, says when it stopped answering, shows how long ago that was without Outpost posting again, and states how many times the device has been down in the last 7 days. (source §Alerts in the channel, mock 01)
- **R12**: A new-device alert gives the maker, reported name, IP address and first-seen time, and says so when the address is a private address. (source §Alerts in the channel, mock 01)
- **R13**: Every alert has an “Open in Outpost” link to the device in the web interface. The link works on the home network only. (source §Alerts in the channel, mock 01)
- **R14**: Settings chooses which kinds of message mention the linked account. By default Down alerts and new and Not recognized device alerts do. Up alerts and the daily summary do not. (source §Alerts in the channel, mock 05)
- **R15**: The restart summary (PRD-0001 R21) and the message for a No data period are posted to the channel without a mention. (source §Alerts in the channel, no mock)
- **R16**: During quiet hours, alerts are posted to the channel when they happen, without a notification and without a mention. When quiet hours end, one summary that mentions the linked account lists them. (source §Alerts in the channel, mock 04)
- **R17**: With “Show IP and hardware addresses” off, messages in Discord leave out both kinds of address. (source §Alerts in the channel, mock 05)
- **R18**: Send test posts a test message to the channel when Discord is on, and Settings reports the result for chat, Discord and ntfy separately. (source §Alerts in the channel, mock 05)
- **R19**: When a Down device answers again, Outpost edits the original Down message to say the device is back, when, and how long it was down, and removes the Mute button from it. (source §One message per outage, mock 01)
- **R20**: Outpost also posts the Up alert as a reply to the original Down message. (source §One message per outage, mock 01)
- **R21**: While an outage is still going, Outpost posts no second Down message for it. (source §One message per outage, mock 01)
- **R22**: If the device was muted during the outage, the original message is still edited when the device comes back, and no reply is posted. (source §One message per outage, mock 02)
- **R23**: A Down alert has the buttons Mute 1 hour, False alarm and Open in Outpost, the same three actions as in chat in Outpost (PRD-0001 R53). (source §Buttons, mock 01)
- **R24**: A new-device alert has Name and keep, Not recognized and Open in Outpost. A Not recognized rejoin alert has Name and keep and Open in Outpost. (source §Buttons, mock 01)
- **R25**: Name and keep opens a form that asks for a name and whether to watch the device. Submitting it keeps the device. (source §Buttons, mock 02)
- **R26**: After a button is used, Outpost edits the message to say what changed, which account did it and when, and offers Undo. (source §Buttons, mock 02)
- **R27**: Undo in Discord follows PRD-0001 R65: it restores every value the change set, and when Undo is no longer available the message says so instead of offering it. (source §Buttons, mock 02)
- **R28**: After Mute 1 hour, the message shows when the mute ends and the button reads Unmute. (source §Buttons, mock 02)
- **R29**: A button pressed by anyone other than the linked account changes nothing. That person gets an answer that only they can see. (source §Buttons, mock 02)
- **R30**: A button acts on the device as it is now. If the action no longer applies, or the device was removed, Outpost says why and changes nothing. (source §Buttons, mock 02)
- **R31**: Merging a new device into one the owner already has is not offered in Discord. The new-device alert points to Review in Outpost. (source §Buttons, mock 01)
- **R32**: Every message the linked account posts in the channel is a chat message to Outpost, and Outpost replies in the channel. No mention is needed. (source §Chat in the channel, mock 03)
- **R33**: Outpost does not reply to messages from anyone else. (source §Chat in the channel, mock 03)
- **R34**: Chat in the channel is the same chat as in Outpost: the same language model on the home machine and the same rules as PRD-0001 R43 to R49. (source §Chat in the channel, mock 03)
- **R35**: An answer in the channel names the records it came from. (source §Chat in the channel, mock 03)
- **R36**: A change made from the channel lists each value before and after and carries an Undo button. (source §Chat in the channel, mock 03)
- **R37**: When a request matches more than one device, the reply has one button per match and a Neither button, and nothing changes until the owner picks. (source §Chat in the channel, mock 03)
- **R38**: Questions and answers from the channel are part of the one chat history. They appear in chat in Outpost marked “From Discord”. (source §Chat in the channel, mock 07)
- **R39**: Messages typed in chat in Outpost are not posted to Discord. (source §Chat in the channel, mock 07)
- **R40**: When the language model does not answer, Outpost replies in the channel that chat is not available right now. Alerts and buttons still work. (source §Chat in the channel, mock 03)
- **R41**: With chat turned off in Settings, alerts, buttons and the daily summary still work, and a message in the channel gets one reply saying chat is off. (source §Chat in the channel, mock 05)
- **R42**: Outpost posts one summary to the channel each day at the time in settings, 8:00 AM by default. It covers the day before, midnight to midnight in the instance’s time zone. (source §Daily summary, mock 04)
- **R43**: The summary states how many watched devices are up now, each outage of the day before with its start, end and length, the devices that joined, how many New devices wait for review and the age of the oldest, and any No data time. (source §Daily summary, mock 04)
- **R44**: After a day with no outages, no new devices and no No data time, the summary is one line that says so. It is still posted. (source §Daily summary, mock 04)
- **R45**: The summary has a Review button when New devices are waiting, and it also appears in chat in Outpost. (source §Daily summary, mock 04, mock 07)
- **R46**: The daily summary can be turned off in Settings, and it is not posted while Discord is disconnected. (source §Daily summary, mock 05)
- **R47**: When Outpost cannot reach Discord, alerts still reach chat in Outpost and ntfy on time, and are held for Discord. (source §When Discord cannot be reached, mock 06)
- **R48**: When Discord can be reached again, Outpost posts one catch-up message that lists each held alert with the time it happened, in place of posting them one by one. (source §When Discord cannot be reached, mock 04)
- **R49**: A device that is still down when Discord comes back also gets its own outage message with buttons. (source §When Discord cannot be reached, no mock)
- **R50**: While Discord cannot be reached, the web interface says so and since when, under the header and on the Discord card. (source §When Discord cannot be reached, mock 05)
- **R51**: Deleting one of Outpost’s messages in Discord changes nothing in Outpost. (source §When Discord cannot be reached, no mock)
- **R52**: A change made from Discord is recorded in Activity with the source Discord, beside web and chat, and can be undone from Activity. An alert handled from Discord says so on its message in chat in Outpost. (source §Records and measures, mock 06, mock 07)
- **R53**: Each alert in Activity states what happened to it in Discord: when it was posted, that it was posted without a notification, that it was held, or why it was not posted. (source §Records and measures, mock 06)
- **R54**: Activity records each daily summary posted and each time Discord could not be reached. A Discord filter lists these and the changes made from Discord. (source §Records and measures, mock 06)
- **R55**: A false alarm marked in Discord counts in the false-alarm figure of PRD-0001 R60. (source §Records and measures, mock 06)
- **R56**: Settings shows four Discord figures, for the last 30 days or since Discord was connected if that is shorter: alerts posted with the middle time from sent to posted, alerts held, the longest time Discord could not be reached, and alerts handled in Discord. (source §Records and measures, mock 05)
- **R57**: The catch-up message (R48) mentions the linked account when at least one alert it lists is of a kind that “Mention me for” (R14) has on. Otherwise it is posted without a mention. If Discord becomes reachable during quiet hours, it is posted without a notification and without a mention. (Q7)
- **R58**: When Discord cannot be reached at the daily summary’s time, Outpost holds the summary and posts it once when Discord is reachable again, after the catch-up message (R48). It still covers the day before and is marked with the time it was due, and Activity records that it was posted late. If Discord is still unreachable when the next day’s summary is due, the older one is skipped and recorded in Activity as not posted. (Q8)

# Success metrics

The first four are the Discord figures on the Settings screen (R56) and are recorded from the day Discord is connected.

| Measure | How it is measured | Target |
| --- | --- | --- |
| Time to post | From an alert being sent to it appearing in the channel, the middle value over 30 days. | 30 seconds or less when Discord can be reached |
| Handled in Discord | Alerts followed by a button press or a chat change in Discord, out of alerts posted. | Set after 30 days |
| Held alerts | Alerts held because Discord could not be reached, per 30 days. | Set after 30 days |
| Longest time unreachable | The longest single stretch Discord could not be reached in 30 days. | Set after 30 days |
| Daily summary posted | Days the summary was posted out of days it was due, counted from Activity. A summary posted late (R58) counts as posted. | Every day the monitor ran and Discord was connected |
| Changes undone from Discord | Undo presses out of changes made from Discord, counted from Activity. A high share means buttons are being pressed by mistake. | Set after 30 days |

# Open questions

For Q1 to Q5 the first option is the working choice already written into the requirements.

- Q1: (Chris) Should ntfy be removed now that Discord can notify the phone? Options: no, keep ntfy as built with its own switch; yes, remove ntfy and its settings in this PRD.
  - Answer: No. ntfy stays as built with its own switch beside Discord (D3, R9); it is the phone path that still delivers when Discord cannot be reached (R47), and an owner who does not want it turns it off. Removing ntfy is left to a later PRD.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q2: (Chris) Who is the second person, and should more than one Discord account be able to act on one instance? Options: they run their own instance, and each instance has one linked account; they share Chris’s instance, and an instance needs more than one linked account.
  - Deferred: Deferred to Chris: whether the second person runs their own instance or shares his is not in the material. The working choice stays in force until he answers: each instance has one linked Discord account (R1, R5, D5).
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
  - To ask Chris: PRD-0002 Q2: does the second person working on Outpost run their own instance on their own network (the batcaveltd fork), or do they use your instance? The PRD assumes the first, based only on the repository history. (a) Own instance: nothing changes. Each instance has one linked Discord account, and only that account can press buttons or chat (R1, R5, D5). (b) Shared instance: an instance needs more than one linked account. That changes R1, R2, R5, R29, R32, R33 and D5, the 'Mention me for' setting (R14) has to say who gets mentioned, Activity has to record which account made each change, and it reopens PRD-0001 R66 (one account per instance). Which is it? And if (b), should both accounts be able to do everything, or should the second only read?
- Q3: (Chris) Should Discord have slash commands such as a status command that work without the language model? Options: no, plain messages only in this release; yes, a small set.
  - Answer: No slash commands in this release; the channel takes plain messages only. When the language model does not answer, alerts, buttons and the daily summary still work (R40), and a status command that works without the model is left to a later PRD if that gap proves to matter.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q4: (Chris) May device names, makers and addresses be posted to Discord? Options: yes, with the setting to hide addresses; names only, with addresses never posted.
  - Answer: Yes. Device names, makers and addresses may be posted to Discord, with addresses shown by default and left out of every Discord message when "Show IP and hardware addresses in Discord" is off (R12, R17, D13). No requirement changes.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q5: (Chris) Should the daily summary also notify the phone? Options: no mention by default, with a setting to turn it on; always mention.
  - Answer: No. The daily summary is posted without a mention by default, and the owner can turn a mention on under "Mention me for" in Settings (R14). No requirement changes.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q6: (Chris) Is 30 seconds a target for the middle value over 30 days, as the Time to post measure says, or a limit on every alert, as the first goal reads? Options: the middle value; every alert.
  - Answer: 30 seconds is a target for the middle value over 30 days, measured as R56 and the Time to post measure define it, not a limit on every alert. The first goal reads: half of all alerts are in the Discord channel within 30 seconds of being sent, whenever Discord can be reached. A single alert may take longer when Discord limits how fast Outpost may post; it is posted late, never dropped.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q7: (Chris) Does the catch-up message (R48) mention the linked account? R14 does not list it. Options: mention when it lists a kind of alert that R14 mentions; always mention; never mention.
  - Answer: The catch-up message (R48) mentions the linked account when at least one alert it lists is of a kind that "Mention me for" (R14) has on; otherwise it is posted without a mention. If Discord becomes reachable during quiet hours, the catch-up is posted without a notification or mention, as R16 does for alerts.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z
- Q8: (Chris) When Discord cannot be reached at the daily summary’s time, what happens to that summary? Options: post it when Discord is reachable again; skip that day and record it in Activity.
  - Answer: When Discord cannot be reached at the daily summary's time, Outpost holds the summary and posts it once when Discord is reachable again, after the catch-up message (R48), still covering the day before and marked with the time it was due. Activity records that it was posted late, and it counts as posted for the Daily summary posted measure. If Discord is still unreachable when the next day's summary is due, the older one is skipped and recorded in Activity as not posted.
  - Resolved by: human:chrisantenesse, accepted the proposal of claude-fable-5-2, 2026-12-27T17:20:58Z

# Summary

Outpost gains a Discord channel as a place to hear from it and talk to it. Every alert is posted to one private channel, with buttons to act on it. The owner can chat with Outpost in that channel, each outage is one message that updates when the device comes back, and one summary is posted every morning.

Nothing that PRD-0001 built is removed. Chat in Outpost, ntfy and the web interface keep working as they do, and Discord is off until the owner connects it. Because the channel works from anywhere, it is also the first way to ask Outpost a question or act on an alert away from home, without making the web interface reachable from the internet.

# Context

|  |  |
| --- | --- |
| Status | Draft for review by Chris Antenesse |
| Date | December 27, 2026 |
| Author | Chris Antenesse |
| Product | Outpost, Network module, in the `outpost` repository. Not part of PunchERP; no tenants. |
| Follows | PRD-0001, Network monitor: device uptime, new-device alerts and chat. Built and merged (work orders WO-0001 to WO-0006). |
| Basis | Chris’s request and scope answers of December 27, 2026; PRD-0001 R21, R41 to R62, R64 to R66 and its Q2, Q4, Q6 and Q15; the `outpost` repository at commit 110da07 (`okf/architecture.md`, `okf/data-model.md`, the Settings screen); the seven mocks listed under Mocks |

# Terms

Terms from PRD-0001 keep their meaning. This PRD adds:

| Term | Meaning in this PRD |
| --- | --- |
| Owner | The one person who holds an instance’s account (PRD-0001 R66). The app calls them “you”. |
| Instance | One running Outpost, watching one home network. Chris has one; the second person has their own. |
| Channel | The one Discord channel the owner picked for Outpost. |
| Linked account | The one Discord account the owner marked as their own. Only it can act. |
| Mention | Naming the linked account in a message so Discord notifies their phone. |
| Post without a notification | A message Discord shows in the channel without sounding or showing a notification. |
| Outage message | The Down alert for one outage. Outpost edits it when the outage ends. |
| Held | An alert that could not be posted to Discord when it was sent and waits for Discord to be reachable. |
| Catch-up message | One message listing the alerts that were held. |
| Daily summary | The one message each morning about the day before. |
| Chat in Outpost | The chat PRD-0001 built in the web interface, as distinct from chatting in the Discord channel. |

# Obligations on the implementation plan

This PRD does not choose how Outpost connects to Discord or which service does it. The plan chooses, inside these limits and the code as it stands:

- Outpost connects out to Discord. No route from the internet into Outpost is added, and the home-network guard (`backend/app/core/home_network.py`) keeps applying to every web request.
- Outpost asks Discord for the least access that does the job: one channel, and no direct messages.
- The connection secret is kept out of `GET network/settings` and out of logs.
- Discord goes in beside ntfy at the existing `Notifier` seam. The rules in `send_alert` that decide whether an alert is sent stay in one place.
- Buttons and chat in Discord call the same service functions the web and chat already call, with a new source value, so Activity and Undo work unchanged.
- Chat in Discord goes through the existing chat service and its guards (`ask`, `pick`), not a second path to the model.
- When Discord limits how fast Outpost may post or edit, Outpost waits and then posts. It does not drop a message.
- What leaves the home machine grows by what is posted to Discord: alert text, summaries, and the owner’s chat questions and Outpost’s answers. The language model still runs on the home machine.
- Each instance has its own connection. Nothing in the build assumes Chris’s server, channel or account.

# Configuration

Each value is a setting on the Settings screen (mock 05). Nothing about Chris’s server, channel or account is built in. The product has no tenants, so this section takes the place of tenant configuration.

| Setting | Default | Notes |
| --- | --- | --- |
| Discord connection | Not connected | Server, channel, linked account and the connection secret. |
| Send alerts to: Discord | Off until connected, then on | Beside chat (always on) and ntfy (`phone_notifications`, unchanged). |
| Mention me for | Down alerts; new and Not recognized devices | Up alerts and the daily summary are off. Also decides whether the catch-up message mentions (R57). |
| Daily summary | On, at 8:00 AM | Covers the day before. Posted on quiet days too. |
| Show IP and hardware addresses in Discord | On | Off leaves both out of every Discord message. |
| Quiet hours | Unchanged from PRD-0001 | Now also decides when Discord posts go out without a notification. |
| Chat | Unchanged from PRD-0001 | Off also stops chat in the channel (R41). |

# Data

- **Discord connection**: server, channel, linked account, the stored secret, connected since, last delivery, and whether Discord can be reached now.
- **Discord message**: which alert, summary or chat reply it is, which message in the channel it became, and whether it was posted, posted without a notification, edited, held or failed, with times. This is what lets Outpost edit an outage message and reply to it later.
- **Unreachable period**: a stretch when Discord could not be reached, with start, end and the alerts held in it.
- **Daily summary**: the day it covers, when it was due, when it was posted or that it was skipped, and what it said.
- **Activity entry** (changed): the source of a change gains a fourth value, Discord, beside monitor, web and chat.
- **Alert** (changed): where it was posted is recorded per destination, ntfy and Discord, in place of the single channel outcome kept today.
- **Chat message** (changed): records whether it came from Discord. Kinds gain the daily summary.

# What this changes in PRD-0001

Nothing in PRD-0001 is removed. These items read differently once this PRD is built.

| PRD-0001 | Change |
| --- | --- |
| R41 | Chat has a third place: the Discord channel, beside the panel and the full page. |
| R42 | Alerts in chat in Outpost show when they were handled from Discord (mock 07). |
| R51 | An alert goes to chat and to each phone destination that is on: ntfy, Discord or both. |
| R53 | The same three actions are buttons on the Discord alert. |
| R54 | For Discord, quiet-hours alerts are posted when they happen, without a notification, and the summary is a Discord message. ntfy still holds them and sends one summary. |
| R55 | Send test also posts to Discord and reports each destination. |
| R57 | A change records one of three sources: web, chat or Discord. |
| R59 | A false alarm can also be marked in Discord. |
| R60 | The five figures stay. Four Discord figures are added beside them (R56). |
| R62 | Unchanged, and now also an obligation on this PRD (R8). |
| Q2 | Reopened and answered: chat also lives in a Discord channel. |
| Q4 | Still no. The channel covers asking and acting away from home without opening the web interface to the internet. |
| Q6 | Extended: Discord is a second way alerts reach the phone, beside ntfy. |
| Q15 | The restart summary is still not an alert and is not sent to ntfy. It is posted to the Discord channel without a mention (R15). |
| Configuration, Notification channel | Becomes two switches under “Send alerts to”: ntfy and Discord. |
| Obligations, what leaves the machine | Adds what is posted to Discord. The language model still runs on the home machine. |
| Assumptions, monitor off | Still no alarm. A missing morning summary is now a sign. |

# Decisions

D1 and D2 are Chris’s answers of December 27, 2026. D3 starts from his answer and was adjusted to the built code. D12 is visual design. The rest are product behavior that Chris can overrule in review.

|  | Decision | Options considered | Why |
| --- | --- | --- | --- |
| D1 | This PRD covers alerts, buttons on alerts, chat in Discord, one message per outage, and a daily summary. | Alerts only; any subset of the four additions | Chris picked all four. |
| D2 | One private server channel carries both alerts and chat. | A server channel; direct messages; a channel for alerts and direct messages for chat | Chris picked the channel. |
| D3 | Discord is added as a phone destination beside ntfy. ntfy stays, with its own switch. | Replace the phone notification with Discord; keep both | Chris chose “replace” when the alternative was an unbuilt web push. ntfy has since shipped and a second person runs Outpost. ntfy still delivers when Discord cannot be reached (R47), and an owner who does not want it turns it off. Removing it is left to a later PRD (Q1). |
| D4 | When a device comes back, Outpost edits the Down message and also posts the Up alert as a reply. | Edit only; a new message only; edit and reply | An edit does not notify. A new message alone leaves a stale alarm above it. |
| D5 | One linked Discord account per instance can act. Anyone else is told privately that they cannot. | Anyone in the channel; a Discord role; one linked account | An instance has one account (PRD-0001 R66). A channel may hold family. |
| D6 | In the channel, every message from the linked account is for Outpost. | Require a mention; answer every message from the owner | The channel exists for Outpost. Typing a mention each time is friction. |
| D7 | During quiet hours Discord alerts are posted without a notification, not held. | Hold and summarize, as ntfy does; post without a notification and summarize | The channel stays a complete record in order, and outage messages can still be edited. The summary keeps the morning notification. |
| D8 | The daily summary is posted on quiet days too, as one line. | Skip quiet days; always post | Its arrival is the only sign the monitor is alive that reaches the owner away from home. |
| D9 | There is one chat history. Discord questions and answers show in chat in Outpost marked “From Discord”. Messages typed in Outpost are not posted to Discord. | Two separate conversations; one history shown in both places; one history, mirrored one way | The built chat keeps one history and gives the model the last 8 messages. The web interface is the full record. Mirroring into Discord would double the channel. |
| D10 | Removing, merging and settings stay in the web interface. | Offer them in Discord; keep them web only | Same reasons as PRD-0001 D6. Merge also needs a picker over all devices. |
| D11 | After Discord has been unreachable, held alerts arrive as one catch-up message. | Replay each alert; drop them; one catch-up | Replaying sends a burst of stale alarms. Dropping loses the record. |
| D12 | The Discord mocks are schematics in Outpost’s own look. They show content and controls and do not imitate Discord’s styling. A colored edge marks the kind of message, and the state is always written in words. | Imitate Discord; schematic | The requirements are about what a message says and offers. Discord decides how it looks. |
| D13 | Discord messages show IP and hardware addresses by default, with a setting to hide them. | Always show; never show; a setting | Addresses are what make a new-device alert useful. Some owners will not want them on Discord’s servers. |
| D14 | The restart summary and No data messages are posted to the channel without a mention. | Keep them out of Discord, as PRD-0001 Q15 keeps them out of ntfy; post without a mention | The channel is a chat surface, and away from home it is the only place the owner would see them. |
| D15 | Discord must work with Outpost reachable only on the home network. | Open a route in for Discord; connect out only | PRD-0001 R62 and Q4. This is why chat in Discord is safe to offer at all. |

# Assumptions

- The owner has a Discord account, a server where they can add an app, and Discord on their phone with notifications allowed for the channel.
- The second person runs their own instance from the `batcaveltd` fork. This is read from the repository history, not something Chris said (Q2).
- The machine Outpost runs on can reach the internet. When the home connection is down, Discord posts wait, and alerts still reach chat in Outpost.
- How loudly Discord notifies is set in Discord. Outpost can only choose to mention, or to post without a notification.
- PRD-0001 is built as the repository shows at commit 110da07: ntfy behind the `Notifier` interface, chat on a local model with one history, one account, and the home-network guard.
- This PRD is imported into the `outpost` repository as its second PRD.
- Every device, address, person and time in the mocks is invented.

# Mocks

Seven screens, each as a PNG and as the self-contained HTML it was rendered from. The files sit in the `mocks` folder beside this document. Mocks 01 to 04 are schematics of the Discord channel (D12). Mocks 05 to 07 are Outpost screens that change.

| Screen | Picture | Source | Shows |
| --- | --- | --- | --- |
| 01 Alerts in the channel | [01-discord-alerts.png](attachments/PRD-0002/mocks/01-discord-alerts.png), [dark](attachments/PRD-0002/mocks/01-discord-alerts-dark.png) | [01-discord-alerts.html](attachments/PRD-0002/mocks/01-discord-alerts.html) | A new-device alert, an outage message after the device came back with its reply, and an outage still going |
| 02 Buttons | [02-discord-buttons.png](attachments/PRD-0002/mocks/02-discord-buttons.png) | [02-discord-buttons.html](attachments/PRD-0002/mocks/02-discord-buttons.html) | Name and keep with its form, Mute, False alarm, a press by someone else, and a button that no longer applies |
| 03 Chat in the channel | [03-discord-chat.png](attachments/PRD-0002/mocks/03-discord-chat.png) | [03-discord-chat.html](attachments/PRD-0002/mocks/03-discord-chat.html) | A sourced answer, a change with Undo, two matching devices, a web-only request, another person ignored, a question it cannot answer |
| 04 Summaries | [04-discord-summaries.png](attachments/PRD-0002/mocks/04-discord-summaries.png) | [04-discord-summaries.html](attachments/PRD-0002/mocks/04-discord-summaries.html) | The daily summary on a busy day and on a quiet day, the end of quiet hours, and the catch-up message |
| 05 Settings | [05-settings-discord.png](attachments/PRD-0002/mocks/05-settings-discord.png) | [05-settings-discord.html](attachments/PRD-0002/mocks/05-settings-discord.html) | The changed Alerts and Chat cards, the new Discord cards and figures, the card before connecting, and the unreachable notice |
| 06 Activity | [06-activity.png](attachments/PRD-0002/mocks/06-activity.png) | [06-activity.html](attachments/PRD-0002/mocks/06-activity.html) | Changes from Discord, what happened to each alert in Discord, the Discord filter |
| 07 Chat in Outpost | [07-chat-outpost.png](attachments/PRD-0002/mocks/07-chat-outpost.png) | [07-chat-outpost.html](attachments/PRD-0002/mocks/07-chat-outpost.html) | The daily summary, an alert handled from Discord, and messages marked From Discord |

Not built, though the mocks show it: the New and Changed tags in mock 05 and the side notes in mocks 01 and 03 are notes for the reader. The Discord mocks do not specify Discord’s layout.

# Source material

Ingested from [PRD.md](attachments/PRD-0002/PRD.md), kept verbatim. This PRD is the
numbered, checkable form; the source is authoritative for detail it does not repeat.
Planners and builders: read the source and the files below (images included) first.

- [mocks/01-discord-alerts-dark.png](attachments/PRD-0002/mocks/01-discord-alerts-dark.png)
- [mocks/01-discord-alerts.html](attachments/PRD-0002/mocks/01-discord-alerts.html)
- [mocks/01-discord-alerts.png](attachments/PRD-0002/mocks/01-discord-alerts.png)
- [mocks/02-discord-buttons.html](attachments/PRD-0002/mocks/02-discord-buttons.html)
- [mocks/02-discord-buttons.png](attachments/PRD-0002/mocks/02-discord-buttons.png)
- [mocks/03-discord-chat.html](attachments/PRD-0002/mocks/03-discord-chat.html)
- [mocks/03-discord-chat.png](attachments/PRD-0002/mocks/03-discord-chat.png)
- [mocks/04-discord-summaries.html](attachments/PRD-0002/mocks/04-discord-summaries.html)
- [mocks/04-discord-summaries.png](attachments/PRD-0002/mocks/04-discord-summaries.png)
- [mocks/05-settings-discord.html](attachments/PRD-0002/mocks/05-settings-discord.html)
- [mocks/05-settings-discord.png](attachments/PRD-0002/mocks/05-settings-discord.png)
- [mocks/06-activity.html](attachments/PRD-0002/mocks/06-activity.html)
- [mocks/06-activity.png](attachments/PRD-0002/mocks/06-activity.png)
- [mocks/07-chat-outpost.html](attachments/PRD-0002/mocks/07-chat-outpost.html)
- [mocks/07-chat-outpost.png](attachments/PRD-0002/mocks/07-chat-outpost.png)
