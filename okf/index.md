---
okf_version: "0.2"
---

# Architecture

* [outpost architecture](architecture.md) - Which services make up outpost, how does a request reach the API, how are sign-in and the home-network guard enforced, how does the monitor loop find the range, scan and record No data, which modules serve devices, uptime and Review, how are alerts decided, held for quiet hours, sent to chat and ntfy, and shown in Activity, how are the Settings measures and retention computed, how does the production compose file differ from dev, how do chat answers, chat changes and Undo work, how is Discord connected from Settings, how are alerts queued, rendered and posted to the Discord channel with mentions, quiet hours and the address switch, how is one Down message kept per outage and edited when the device returns, how are alerts held while Discord is unreachable and caught up after, how do the buttons on Discord alerts reach Outpost over the Gateway, change devices with source discord, and edit the message, how are messages in the Discord channel answered through chat, with Undo, Pick and Neither buttons and the From Discord mark, and how is the daily summary written, held, posted late or skipped, and how are the Discord filter and the four Discord figures computed?

# Reference

* [outpost data model](data-model.md) - Which tables does outpost have (including the Discord messages, unreachable periods and daily summaries), what does each row mean, which invariants does the database enforce, and what does retention delete?
* [outpost overview](overview.md) - What is outpost, how is the repository laid out, and how do I run it?

# Directories

* [learnings](learnings/) - What we learned the hard way
* [playbooks](playbooks/) - Step-by-step procedures
