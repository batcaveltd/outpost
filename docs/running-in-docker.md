# Running Outpost in Docker

The whole application runs in Docker on the Linux machine that watches the home network,
from one file: `infra/compose.prod.yaml`. Run every command below from the repository root.

## What the host needs

- A Linux machine on the home network, wired if possible, that stays on. The monitor scans
  with ARP from the host's own network interface; Docker Desktop on macOS or Windows cannot
  do that.
- Docker Engine with the Compose plugin (`docker compose version` prints 2.x or later), and
  `git` to fetch and update the code.
- For chat: about 6 GB of free disk for the `qwen3:8b` model (3 GB for `qwen3:4b`) and 8 GB
  of memory or more. Without a GPU the model runs on the CPU and answers slowly.
- With an NVIDIA GPU: the NVIDIA driver and the NVIDIA Container Toolkit
  (`nvidia-ctk runtime configure --runtime=docker`, then restart Docker). Then uncomment the
  `deploy:` block under `ollama` in `infra/compose.prod.yaml`.
- Docker set to start at boot (`sudo systemctl enable docker`). Every service has
  `restart: unless-stopped`, so the application comes back with the host.

## Set the environment values

```sh
cp infra/.env.example infra/.env
openssl rand -hex 24    # paste the output as POSTGRES_PASSWORD
```

Edit `infra/.env`:

| Value | What it is |
| --- | --- |
| `HOME_NETWORK` | The home LAN as a CIDR, such as `192.168.1.0/24`. The site answers only browsers on it. |
| `POSTGRES_PASSWORD` | The database password. Letters and digits only. Set it once: the database keeps the first one. |
| `TZ` | The home's time zone, such as `America/New_York`. Alert times and quiet hours use it. |
| `CHAT_MODEL` | The Qwen size chat uses. `qwen3:4b` is faster without a GPU. |
| `WEB_PORT` | Optional. The port the site answers on, 80 by default. |
| `DB_HOST_PORT` | Optional. The loopback port the monitor reaches the database on, 5432 by default. Change it if the host already runs Postgres. |
| `UNIFI_URL`, `UNIFI_USERNAME`, `UNIFI_PASSWORD` | Optional, and easier to set in Settings, under Integrations. A self-hosted UniFi controller and a local read-only account on it, to show which WiFi network each device is on. Once UniFi is saved in Settings, these are no longer used. |
| `UNIFI_SITE`, `UNIFI_VERIFY_TLS` | Optional. The controller's site (`default`), and `false` to accept its self-signed certificate; do that only when it runs on this same machine. |

`infra/.env` is ignored by git. Never commit it.

## Start

```sh
docker compose -f infra/compose.prod.yaml up -d --build --wait
```

This builds the `prod` images, starts `db`, `api`, `monitor`, `discord`, `ollama` and `web`,
and returns once all of them are healthy. The `api` applies database migrations as it starts.
`discord` posts alerts to the Discord channel once Discord is connected in Settings; until
then it does nothing.

Pull the chat model once into the `ollama` volume (use the value of `CHAT_MODEL`):

```sh
docker compose -f infra/compose.prod.yaml exec ollama ollama pull qwen3:8b
```

Everything except chat works before the model is pulled.

## First start

1. Open `http://<host address>/` from a browser on the home network.
2. Set the password. There is no default password in production; the first visit asks for
   one (R66).
3. Confirm the network range the monitor found. Nothing is scanned until you do.
4. In Settings, set the ntfy topic URL, subscribe to that topic in the ntfy app on your phone
   (see the OKF playbook `okf/playbooks/running-in-production.md`), and press **Send test**.

## Read the logs

```sh
docker compose -f infra/compose.prod.yaml ps
docker compose -f infra/compose.prod.yaml logs -f monitor
docker compose -f infra/compose.prod.yaml logs --since 1h api
docker compose -f infra/compose.prod.yaml logs --since 1h discord
```

The monitor logs `waiting for the network range to be confirmed` until step 3 above, then
`checking`.

## Update

```sh
git pull
docker compose -f infra/compose.prod.yaml up -d --build --wait
```

Containers whose image changed are replaced; data in the `db-data` and `ollama-models`
volumes is kept, and the `api` applies any new migrations as it starts. Back up first (below).

## Stop

```sh
docker compose -f infra/compose.prod.yaml stop     # stop; starts again with `start` or at boot
docker compose -f infra/compose.prod.yaml down     # remove the containers; volumes are kept
```

`down -v` also deletes the database and the model. Do not use it unless you mean to start
over.

## Back up and restore the database

Back up to a file on the host:

```sh
docker compose -f infra/compose.prod.yaml exec -T db pg_dump -U outpost -Fc outpost > outpost-$(date +%F).dump
```

The dump contains the Discord bot token as plain text, because Outpost stores the connection
secret in the database. Keep backup files where only you can read them. If a backup may have
been seen by someone else, reset the token in Discord's Developer Portal and save the new one
with Replace on the Discord card in Settings. The old token then stops working.

Restore into a running stack (replaces what is there):

```sh
docker compose -f infra/compose.prod.yaml stop api monitor discord
docker compose -f infra/compose.prod.yaml exec -T db pg_restore -U outpost -d outpost --clean --if-exists < outpost-2026-12-23.dump
docker compose -f infra/compose.prod.yaml start api monitor discord
```

History older than "Keep history for" in Settings (12 months by default) is deleted by the
monitor once a day; devices, addresses and settings are kept.
