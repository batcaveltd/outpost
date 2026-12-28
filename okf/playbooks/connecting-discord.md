---
type: Playbook
title: Connecting Discord
description: How do I create the Discord bot Outpost connects as, invite it to my server limited to one channel, connect it from the Discord card in Settings, and check by hand against a real server that connecting, linking, replacing, disconnecting, alerts in the channel (mentions, quiet hours, hidden addresses, Send test), the edited Down message with its Up reply, holding and catching up alerts while Discord is unreachable, the buttons on alerts (Mute, False alarm, Name and keep with its form, Not recognized, Undo, presses by others), and the daily summary with its Review button, late posting and the four Discord figures work?
tags: [playbook, discord, settings]
generated: { by: claude-code/claude-opus-5-5, at: '2026-12-27T18:00:00Z' }
status: draft
stale_after: '2027-06-30T00:00:00Z'
---

Outpost connects to Discord as a bot that you create. Its token is the connection secret
(PRD-0002 R3). Outpost only calls out to Discord; nothing in Discord calls into Outpost, so
the web interface stays on the home network (R8). Button presses arrive on the Gateway
websocket that the `discord` service opens out to Discord.

# Create the bot

1. In the Discord Developer Portal (<https://discord.com/developers/applications>), choose
   **New Application** and name it `Outpost`.
2. Under **Bot**, choose **Reset Token** and copy the token. This is the connection secret.
   Discord shows it once.
3. Under **Bot → Privileged Gateway Intents**, turn on **Message Content Intent**. Chat in
   the channel (work order E) reads your messages without a mention and needs it, and the
   Gateway that carries button presses refuses to connect without it. Leave
   **Server Members Intent** off: linking your account uses a one-time code instead.
4. Turn off **Public Bot**, so only you can add it to servers.

# Invite it to one channel

1. Under **OAuth2 → URL Generator**, tick the scope `bot` and the permissions **View
   Channels**, **Send Messages**, **Read Message History** and **Embed Links**. Open the URL
   and add the bot to your server.
2. In the server's settings, under **Roles**, take **View Channels** away from the `Outpost`
   role, so it sees no channel by default.
3. In the channel for Outpost (for example `#network`), under **Edit Channel →
   Permissions**, add the `Outpost` role and allow **View Channels**, **Send Messages**,
   **Read Message History** and **Embed Links**.

Outpost ignores every other channel anyway (R4). The role limit means the bot cannot read
them either.

# Connect from Settings

1. Open Outpost at the address you use at home. The card stores this address for the Open
   in Outpost links (PLAN-0002 Q3); if Outpost moves, choose the channel again from the new
   address.
2. In **Settings → Discord**, paste the token into **Connection secret** and press **Check
   secret**.
3. Pick the server and channel. When the bot is in one server with one channel it can see,
   both are picked for you.
4. The card shows a short code. Post it in the channel from your own Discord account, then
   press **Link**. That account becomes the only one that can press buttons or chat (R5).

The token is stored as plain text in the database on the home machine (PLAN-0002 Q4). A
`pg_dump` backup contains it; `docs/running-in-docker.md` says how to rotate it with
**Replace**.

# Manual check against a real server

Run this before a release that changes the Discord code. `DISCORD_CLIENT=http make up` points
the dev stack at the real Discord. The dev seed then leaves Discord unconnected.

1. Paste a wrong token and press **Check secret**: the card says Discord did not accept it.
2. Paste the real token: the server and channel are offered, then a code. Press **Link**
   before posting the code: the card says no recent message holds it.
3. Post the code and press **Link**: the card reads Connected, since today, with the server,
   channel and your account.
4. Check that no response in the browser's network panel and no line of `make logs` contains
   the token.
5. **Change** the channel to another the bot can see: the account stays linked. **Change**
   the account, post the new code from the same or another account, and press **Link**.
6. Reset the token in the Developer Portal, then press **Replace** and save the new one. The
   card stays Connected.
7. Press **Disconnect**: the card reads Not connected, and `make psql` shows
   `network_discord_connection` empty.

## Alerts in the channel (work order B)

Connect again first. `docker compose logs -f discord` shows what the service posts.

1. Press **Send test** in the Alerts card: one message arrives in the channel and mentions
   you, and Settings reads "Chat: sent. Discord: posted to # network. ntfy: …".
2. Make a watched device stop answering (unplug it) until it is Down: one Down message
   mentions you, with "stopped answering at …, N minutes ago" still counting a few minutes
   later, the week's count, and an Open in Outpost link that opens the device on the home
   network. Plug it back in: one Up message, no mention.
3. Connect a device Outpost has not seen: the new-device message gives maker, reported name,
   IP and hardware address and first seen.
4. Turn off **Show IP and hardware addresses in Discord messages**, save, and repeat step 3
   with another device: no address appears.
5. Set quiet hours to cover the next few minutes and repeat step 2: the messages arrive with
   no notification and no mention. When quiet hours end, one summary that mentions you lists
   them.
6. Turn off **Discord** under Send alerts to and repeat step 2: nothing is posted to the
   channel; chat and ntfy still get the alert.

## One message per outage and Discord unreachable (work order C)

1. Unplug a watched device until it is Down, then plug it back in: the Down message is edited
   to "… is back up. It was down for …", without its mention, and the Up alert arrives as a
   reply to it. Activity's Alert column says "Posted to Discord …" for both, and "Its message
   was edited at …" on the Down.
2. Repeat, but press **Mute 1 hour** on the device in Outpost while it is Down: the message is
   still edited when it returns, and no reply is posted.
3. Delete one of Outpost's messages in Discord, then make that device return: nothing changes
   in Outpost, and `docker compose logs discord` shows no error.
4. Block Discord from the home machine (for example, unplug the uplink while the LAN stays up,
   or add `127.0.0.1 discord.com` to the `discord` container's `/etc/hosts`). Make a device go
   Down: the alert reaches chat and ntfy on time, Activity says "Held for Discord", and within
   a few seconds the notice under the header and the Discord card say "Discord has not been
   reachable since …".
5. Restore access: one catch-up message lists the held alerts with their times and mentions
   you (no notification during quiet hours), followed by an outage message for any device
   still down. The notice goes away and Activity has a Discord could not be reached entry.

## Buttons (work order D)

`docker compose logs -f discord` shows the Gateway connecting; "Discord closed the Gateway
(4014): check the intents" means Message Content Intent is off in the Developer Portal.

1. Make a watched device go Down. Press **Mute 1 hour**: the message now reads "Muted until …
   by <you>", and the button reads **Unmute**. Press **Unmute**: **Mute 1 hour** is back.
2. Press **False alarm**: the message says "Marked as a false alarm. Changed by <you> from
   Discord at …" with **Undo**; Settings' false-alarm figure goes up by one. Press **Undo**:
   **False alarm** is back and the figure drops.
3. Connect a new device. The message has **Name and keep**, **Not recognized** and the line
   pointing to Review. Press **Name and keep**: a form asks for a name and Watch it. Check that
   Watch it shows as a choice (Discord's Label component); if Discord shows the form without
   it or refuses it, record that here: the fallback is a yes or no text field (PLAN-0002
   Risks). Submit: the title reads "Kept as <name>. Not watched." with **Undo**.
4. From another Discord account in the channel, press any button: only that account sees
   "Only the owner of this Outpost can change things from Discord", and nothing changes.
5. Keep a New device in Outpost's Review, then press **Name and keep** on its Discord alert:
   a private answer says it was already kept, and the message is edited to show it kept.
6. In Outpost, Activity tags each of these "Changed from Discord" with Undo, and the alert in
   chat says "… Changed from Discord at …".
7. Restart the `discord` service while a Down alert is showing, then press a button: it still
   works (the Gateway reconnects).

## Chat in the channel (work order E)

Follow the table in [Chat and the local model](chat-and-the-local-model.md#chat-in-the-discord-channel).
It needs the model pulled and Message Content Intent on, since Outpost reads every message
the linked account posts.

## Daily summary and the Discord figures (work order F)

Set the summary time in Settings, In Discord, to two minutes from now and save.

1. At that time the channel gets "Yesterday, …" with the five fields, or the one line after a
   quiet day. Chat in Outpost shows the same summary at the same minute. With New devices
   waiting, both have a Review button that opens Review.
2. Activity, Discord filter: the entry "Summary for …" reads "Posted to Discord … No mention."
   With "The daily summary" on under Mention me for, the next summary mentions you.
3. Turn "Post a summary of the day before" off, or disconnect, and move the time forward: no
   summary appears anywhere.
4. Block the machine's outbound traffic to Discord across the summary time. The summary
   appears in chat in Outpost on time. Unblock it: the catch-up is posted, then the summary
   marked "Due at … Posted late", and Activity says posted late.
5. Settings shows "Discord, since …" with Alerts posted, Held, Longest time unreachable and
   Handled in Discord. A button pressed on an alert raises Handled.
