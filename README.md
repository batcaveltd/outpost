# Outpost

Outpost watches the devices on your home network. It keeps a list of everything connected,
tracks whether the devices you care about are up, and alerts you when one goes down or a
new device joins. It runs on your own hardware, in Docker, behind a single password.

![The Overview screen: device counts, the printer that is down, devices waiting for review, the device list and the chat panel](docs/images/overview.png)

- [What it does](#what-it-does)
- [Try it with simulated devices](#try-it-with-simulated-devices)
- [Run it on your home network](#run-it-on-your-home-network)
- [Using Outpost](#using-outpost)
- [Settings](#settings)
- [Privacy and security](#privacy-and-security)
- [Troubleshooting](#troubleshooting)
- [How it works](#how-it-works)
- [Development](#development)

## What it does

- **Finds devices.** Every minute it scans the network and records each device's hardware
  address, IP address, maker and reported name. A device keeps its identity and history when
  its IP address changes.
- **Tracks uptime.** For each device you choose to watch, it shows uptime over 24 hours,
  7 days and 30 days, a timeline, and a list of outages.
- **Sends alerts** to its built-in chat and, through [ntfy](https://ntfy.sh), to your phone.
  You can mute a device, set quiet hours, and have repeated outages combined into one alert.
- **Asks you about new devices.** Name a device and keep it, merge it into one you already
  have, or mark it as not recognized.
- **Answers questions in chat**, such as "what is down?" or "has the printer been down
  before?", using a language model that runs on your machine. Chat can also rename, watch
  and mute devices, and you can undo those changes.
- **Is honest about gaps.** Time when the monitor was off or could not reach the router is
  shown as "No data". It never counts as uptime or as an outage.

Outpost only watches. It does not block or restart devices, measure traffic or speed, or scan
for open ports. It supports one user and one IPv4 network range.

## Try it with simulated devices

This is the quickest way to look around, and it works on macOS, Windows (WSL) and Linux. It
runs the development stack, which reads a made-up network from a file and **does not scan your
real one**.

You need Git, `make`, and Docker with Compose.

```sh
git clone https://github.com/cantenesse/outpost.git
cd outpost
make up
```

Open <http://localhost:5176> and sign in with the password `outpost-dev`.

To see an outage, edit `backend/dev/fake_network.json` and set `"answers"` to `false` for a
watched device. It turns Down after about three minutes. Add an entry to the file to see a new
device appear.

Chat needs a model, which is a separate download of about 5 GB:

```sh
docker compose exec ollama ollama pull qwen3:8b
```

`make down` stops the stack and keeps its data. `make reset` also deletes the database.

## Run it on your home network

### What you need

- **A Linux machine that stays on**, connected to the network you want to watch, preferably by
  cable. Docker Desktop on macOS or Windows cannot see the hardware addresses on your network,
  so it cannot do real scans.
- **Docker Engine with the Compose plugin**, and Git.
- **For chat (optional):** 8 GB of memory or more, and about 6 GB of free disk. It works
  without a GPU, but answers slowly.

### 1. Configure

```sh
git clone https://github.com/cantenesse/outpost.git
cd outpost
cp infra/.env.example infra/.env
openssl rand -hex 24    # use the output as POSTGRES_PASSWORD
```

Edit `infra/.env`:

| Value | Required | What it is |
| --- | --- | --- |
| `HOME_NETWORK` | Yes | Your network's range, such as `192.168.1.0/24`. Only browsers on it can open the site. |
| `POSTGRES_PASSWORD` | Yes | The database password, letters and digits only. Set it before the first start; changing it here later does not change it in the database. |
| `TZ` | Recommended | Your time zone, such as `America/New_York`. Used for alert times and quiet hours. The default is UTC. |
| `CHAT_MODEL` | No | The chat model, `qwen3:8b` by default. `qwen3:4b` is smaller and faster without a GPU. |
| `WEB_PORT` | No | The site's port, 80 by default. |
| `DB_HOST_PORT` | No | The local port the monitor uses to reach the database, 5432 by default. Change it if the machine already runs Postgres. |
| `COMPOSE_SUBNET` | No | Docker's internal network, `172.30.57.0/24` by default. Change it only if it conflicts with another network. |
| `SESSION_COOKIE_SECURE` | No | `false` by default. Set it to `true` only if you serve the site over HTTPS. |

### 2. Start

```sh
docker compose -f infra/compose.prod.yaml up -d --build --wait
```

The command returns when every service is healthy. Outpost starts again by itself after a
reboot, as long as Docker starts at boot (`sudo systemctl enable docker`).

### 3. Set it up in the browser

1. From a device on your home network, open `http://<the machine's address>/`. Add the port
   if you changed `WEB_PORT`.
2. Choose a password of at least 8 characters. Do this right away: until a password is set,
   anyone on your network can set it.
3. Confirm the network range that Outpost found. **Nothing is scanned until you do.**
4. Open **Review** to name the devices from the first scan and choose which to watch. The
   first scan sends no alerts.

### 4. Get alerts on your phone (optional)

1. Install the ntfy app and subscribe to a topic with a long, random name, such as the output
   of `openssl rand -hex 12`. On the public server, anyone who knows the name can read the
   topic.
2. In Outpost's **Settings**, set **ntfy topic URL** to `https://ntfy.sh/<your-topic>` and
   save.
3. Press **Send test**.

### 5. Turn on chat (optional)

Download the model you named in `CHAT_MODEL`:

```sh
docker compose -f infra/compose.prod.yaml exec ollama ollama pull qwen3:8b
```

Everything else works without it. If you do not want chat, turn it off in **Settings**.

### Update, back up and stop

To update, back up the database first, then get the new code and rebuild:

```sh
docker compose -f infra/compose.prod.yaml exec -T db pg_dump -U outpost -Fc outpost > outpost-$(date +%F).dump
git pull
docker compose -f infra/compose.prod.yaml up -d --build --wait
```

To stop:

```sh
docker compose -f infra/compose.prod.yaml down
```

Your data is kept. Adding `-v` to `down` **deletes the database and the chat model**.

[Running Outpost in Docker](docs/running-in-docker.md) also covers restoring a backup, reading
logs and using an NVIDIA GPU.

## Using Outpost

| Screen | What it is for |
| --- | --- |
| **Overview** | Device counts and what is down now. |
| **Devices** | Search and filter every device. Open one for its uptime, outages, name, notes, and watch and mute controls. |
| **Review** | Decide what to do with new devices. |
| **Chat** | Read alerts, ask questions and make changes. |
| **Activity** | The history of state changes, new devices, your changes and gaps in monitoring. Undo a change or mark an alert as a false alarm. |
| **Settings** | Change how Outpost checks and alerts, send a test alert, change your password, and see how well monitoring has worked over the last 30 days. |

### Device states

Watching a device decides whether its absence matters. Watch things that should always be on,
such as a NAS or a camera. Leave phones and laptops unwatched, so they do not alert you each
time they leave home.

| | Answering | Not answering |
| --- | --- | --- |
| **Watched** | Up | Down, after 3 minutes by default. Sends an alert. |
| **Not watched** | Online | Away. No alert. |

### Reviewing a new device

![The Review screen: two new devices and one not recognized, each with buttons to keep, merge or flag it](docs/images/review.png)

- **Name it and keep it** if you know what it is. You choose whether to watch it.
- **Same as a device I already have** if it is a known device with another hardware address.
  Phones and laptops often use a private, made-up address, which makes them look new.
- **I do not recognize it** if you cannot place it. It stays in Review, and Outpost alerts you
  when it comes back after being away.

### What you can ask in chat

- "What is down?"
- "What joined today?"
- "Which device is 192.168.1.42?"
- "Name the esp device Garage sensor and watch it"

Answers link to the records they came from. If a request could mean several devices, chat asks
which one before changing anything. It cannot remove devices or change settings.

## Settings

These are changed in the browser, not in `infra/.env`.

| Setting | Default | Allowed |
| --- | --- | --- |
| Network range | The range you confirmed | An IPv4 range from `/16` to `/30` |
| Check every | 60 seconds | 15 to 3600 |
| Down after | 3 minutes | 1 to 1440. Each device can have its own value. |
| Repeated outages | Combine alerts after 3 outages in an hour | 1 to 60 |
| Watch new devices before I name them | Off | |
| Alert when a device I did not recognize rejoins | On | |
| A notification on my phone | On, once a topic URL is set | |
| ntfy topic URL | Not set | An `https://` address |
| Quiet hours | Off | A start and end time. Alerts still reach chat, and your phone gets one summary afterwards. |
| Chat is on | On | |
| Keep history for | 12 months | 1 to 120 |

### Integrations

Settings also has optional integrations. Each is off until you turn it on, and Outpost contacts
nothing for one that is off. **Test** tries the values before you save them.

| Integration | What it does |
| --- | --- |
| DNS check | Asks your DNS server (a Pi-hole, a router or any other) to look names up with every check. Overview shows the result, and you get an alert when it stops working. |
| UniFi | Shows which WiFi network each device is on, read from a self-hosted UniFi Network controller. |

## Privacy and security

- **Home network only.** Requests from addresses outside `HOME_NETWORK` are refused, apart
  from a health check. Do not forward a port to Outpost from the internet.
- **No HTTPS by default.** The site uses plain HTTP on your network.
- **Chat stays on your machine.** The model runs locally, and device notes are never sent to
  it.
- **Phone alerts leave your network.** Their text, which can include device names and
  addresses, goes through the ntfy server you choose. To avoid that, leave the topic URL
  empty; alerts still appear in chat.
- **The DNS check looks up a made-up name** under `example.com` about once a minute, through
  your own DNS server. If your DNS fails, Outpost finds ntfy and Discord through a backup DNS
  server, `1.1.1.1`, so the alert can still reach you. You can change or blank it in Settings.
- **Passwords for integrations** are stored in Outpost's database, so they are also in its
  backups. The site never shows them again.
- **Scans use ARP**, the protocol devices already use to find each other. Outpost also asks
  your router for device names.

## Troubleshooting

Start with the service status and the monitor's log:

```sh
docker compose -f infra/compose.prod.yaml ps
docker compose -f infra/compose.prod.yaml logs -f monitor
```

| Problem | What to do |
| --- | --- |
| "answers only on the home network" (403) | Your browser's address is outside `HOME_NETWORK`. Correct it in `infra/.env` and run the start command again. A VPN or guest network can also cause this. |
| No devices appear | Confirm the network range. The log says `waiting for the network range to be confirmed` until you do. |
| The monitor finds no range, or logs `arp-scan` permission errors | Check that you are on Linux, not Docker Desktop, and using `infra/compose.prod.yaml`. |
| A port is already in use | Change `WEB_PORT` or `DB_HOST_PORT` in `infra/.env`. For the simulated stack, run `make up API_PORT=8010 WEB_PORT=5183`. |
| Alerts do not reach your phone | Press **Send test** in Settings. The result says why an alert was not posted. |
| Chat says the model is not installed | Pull the model named in `CHAT_MODEL`, as in [step 5](#5-turn-on-chat-optional). |
| Chat is slow or runs out of memory | Set `CHAT_MODEL=qwen3:4b`, run the start command again, and pull that model. The first answer after a pause is slowest, because the model has to load. |
| Many devices have no reported name | Your router does not provide names for them. Name them yourself in Review. |

## How it works

```mermaid
flowchart LR
    browser[Browser] --> web["web: React, Caddy"]
    web --> api["api: FastAPI"]
    api --> db[("db: Postgres")]
    api --> ollama["ollama: chat model"]
    monitor["monitor: arp-scan"] --> db
    monitor --> lan[Home network]
    monitor --> ntfy[ntfy]
    api -->|test alert| ntfy
```

The `monitor` scans the network, records what changed and sends alerts. The `api` serves that
data to the `web` interface and runs chat. In production, only `web` is reachable from your
network. See the [architecture page](okf/architecture.md) for the details.

## Development

`make up` starts the stack with hot reload, using the same steps as
[the simulated setup](#try-it-with-simulated-devices). Python and Node run inside the
containers, so you do not need to install them.

| Command | What it does |
| --- | --- |
| `make test` | Run the backend tests (pytest, against a real Postgres) and frontend tests (vitest) |
| `make lint` | Check linting, formatting and types |
| `make fmt` | Format the backend |
| `make logs` | Follow the logs |
| `make psql` | Open the development database |
| `make migration name="..."` | Create a database migration |
| `make migrate` | Apply migrations |
| `make help` | List every command |

| Path | What it holds |
| --- | --- |
| `backend/` | The API, monitor, migrations and tests |
| `frontend/` | The web interface and its tests |
| `infra/` | The production Compose file and example configuration |
| `docs/` | The guide to running Outpost in Docker |
| `okf/` | Project knowledge: architecture, data model, playbooks and lessons learned |
| `prds/`, `plans/`, `work-orders/` | Requirements, plans and records of completed work |

Before contributing, read [CLAUDE.md](CLAUDE.md) for the project's rules and
[local development](okf/playbooks/local-development.md) for the full workflow.
