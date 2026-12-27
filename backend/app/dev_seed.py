"""Development fixtures, loaded on `api` start when `DEV_SEED=true` (set in compose.yaml only).

Idempotent: running it again changes nothing. `outpost-dev` is a dev fixture, not a secret.
It sets the dev password, confirms the mock range, adds the mock devices that are kept
or marked Not recognized, and adds Activity history with an alert and a restart summary
(written while no web or chat change exists), and connects the fake Discord when no
connection exists, with the printer's alert posted and muted from its Discord button, and
the latest daily summary posted. The
two New devices in `dev/fake_network.json` are left for the monitor's fake scanner to find,
as it would on a real network.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import get_account, hash_password
from app.chat.models import ChatMessage
from app.config import get_settings
from app.db import engine
from app.discord.client import FakeDiscordClient
from app.discord.daily_summary import build, day_words, due
from app.discord.models import DailySummary, DiscordConnection, DiscordMessage
from app.network.alerts import clock
from app.network.checks import monitor_state
from app.network.devices import mute_device
from app.network.models import (
    Activity,
    Address,
    Alert,
    Device,
    IpHistory,
    NoDataPeriod,
    StatePeriod,
)
from app.network.scanner import Host, normalize_mac
from app.network.settings import NetworkSettingsUpdate, read_settings, update_settings

DEV_PASSWORD = "outpost-dev"
DEV_RANGE = "192.168.1.0/24"
# The dev UI's address, for Open in Outpost links from the fake Discord connection.
DEV_WEB_URL = "http://localhost:5176"
# The Discord id of the seeded posted message; the fake client's own ids are nanosecond times.
SEEDED_MESSAGE_ID = "900000000000000001"
SEEDED_CHAT_MESSAGE_ID = "900000000000000002"
SEEDED_SUMMARY_MESSAGE_ID = "900000000000000003"


@dataclass(frozen=True)
class MockDevice:
    hardware_address: str
    name: str | None
    watched: bool
    review_state: str
    state: str
    # Minutes since it last answered; 0 means it answers now.
    silent_minutes: int = 0
    down_after_minutes: int | None = None
    first_seen_days: int = 30


# Chris's side of each mock device, by hardware address; the rest is in the fake network file.
MOCK_DEVICES = (
    MockDevice("74:83:c2:10:00:01", "Router", True, "kept", "up"),
    MockDevice("00:11:32:aa:20:10", "Basement NAS", True, "kept", "up"),
    MockDevice("ec:71:db:3c:61:61", "Front door camera", True, "kept", "up"),
    MockDevice("44:61:32:35:00:35", "Thermostat", True, "kept", "up", down_after_minutes=10),
    MockDevice("00:80:77:42:42:42", "Office printer", True, "kept", "down", silent_minutes=15),
    MockDevice("3c:22:fb:24:24:24", "Chris's laptop", False, "kept", "online"),
    MockDevice("a8:23:fe:70:70:70", "Living room TV", False, "kept", "away", silent_minutes=180),
    MockDevice(
        "7c:9e:bd:55:01:3a",
        None,
        False,
        "not_recognized",
        "away",
        silent_minutes=90,
        first_seen_days=4,
    ),
)


def fake_network_hosts() -> dict[str, Host]:
    """The devices in the fake network file, by hardware address, whether answering or not."""
    data = json.loads(Path(get_settings().fake_network_file).read_text())
    return {
        normalize_mac(d["hardware_address"]): Host(
            normalize_mac(d["hardware_address"]),
            IPv4Address(d["ip_address"]),
            d.get("maker"),
            d.get("reported_name"),
        )
        for d in data["devices"]
    }


def _seed_device(session: Session, mock: MockDevice, host: Host, now: datetime) -> None:
    first_seen = now - timedelta(days=mock.first_seen_days)
    last_seen = now - timedelta(minutes=mock.silent_minutes)
    missed = last_seen + timedelta(minutes=1) if mock.silent_minutes else None
    device = Device(
        name=mock.name,
        review_state=mock.review_state,
        watched=mock.watched,
        down_after_minutes=mock.down_after_minutes,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
        first_missed_at=missed,
        state=mock.state,
    )
    session.add(device)
    session.flush()
    address = Address(
        device_id=device.id,
        hardware_address=host.hardware_address,
        is_private=host.is_private,
        maker=host.maker,
        reported_name=host.reported_name,
        ip_address=host.ip_address,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
    )
    session.add(address)
    session.flush()
    session.add(
        IpHistory(
            address_id=address.id,
            ip_address=address.ip_address,
            first_seen_at=first_seen,
            last_seen_at=last_seen,
        )
    )
    if missed is None:
        session.add(StatePeriod(device_id=device.id, state=mock.state, started_at=first_seen))
    else:
        answering = "up" if mock.watched else "online"
        session.add(
            StatePeriod(
                device_id=device.id, state=answering, started_at=first_seen, ended_at=missed
            )
        )
        session.add(StatePeriod(device_id=device.id, state=mock.state, started_at=missed))


def seed(session: Session, now: datetime, discord: bool = True) -> bool:
    """Write whatever is missing. Returns whether anything was written. `discord` connects
    the fake Discord when no connection exists; it is off when the real client is in use."""
    wrote = False
    if get_account(session) is None:
        session.add(
            Account(password_hash=hash_password(DEV_PASSWORD), created_at=now, updated_at=now)
        )
        wrote = True
    if read_settings(session).values.network_range is None:
        update_settings(session, NetworkSettingsUpdate(network_range=DEV_RANGE), now)
        state = monitor_state(session)
        state.range_found = DEV_RANGE
        state.range_confirmed_at = now
        wrote = True
    if not session.scalar(select(exists().where(Device.id.is_not(None)))):
        hosts = fake_network_hosts()
        for mock in MOCK_DEVICES:
            _seed_device(session, mock, hosts[mock.hardware_address], now)
        wrote = True
    if not session.scalar(select(exists().where(Activity.source.in_(("web", "chat"))))):
        session.flush()
        _seed_history(session, now)
        wrote = True
    if discord and session.scalar(select(DiscordConnection)) is None:
        _seed_discord(session, now)
        wrote = True
    if discord and not session.scalar(select(exists().where(DiscordMessage.kind == "alert"))):
        wrote = _seed_posted_alert(session) or wrote
    if discord and not session.scalar(select(exists().where(Activity.source == "discord"))):
        wrote = _seed_discord_change(session) or wrote
    if discord and not session.scalar(select(exists().where(ChatMessage.origin == "discord"))):
        wrote = _seed_discord_chat(session, now) or wrote
    if discord and not session.scalar(select(exists().where(DailySummary.id.is_not(None)))):
        wrote = _seed_daily_summary(session, now) or wrote
    session.flush()
    return wrote


def _seed_daily_summary(session: Session, now: datetime) -> bool:
    """The latest daily summary that was due, as written and posted on time, so chat shows
    it with its Review button and Activity's Discord filter lists it (mocks 06, 07)."""
    session.flush()
    if session.scalar(select(DiscordConnection)) is None:
        return False
    day, due_at = due(now, read_settings(session).values.daily_summary_time)
    if now < due_at:
        day, due_at = day - timedelta(days=1), due_at - timedelta(days=1)
    built = build(session, day, due_at)
    message = ChatMessage(at=due_at, author="outpost", kind="daily_summary", text=built.text)
    entry = Activity(
        at=due_at, kind="daily_summary", detail=f"Summary for {day_words(day)}.", source="monitor"
    )
    session.add_all([message, entry])
    session.flush()
    posted_at = due_at + timedelta(seconds=2)
    summary = DailySummary(
        day=day,
        due_at=due_at,
        title=built.title,
        body=built.body,
        fields=[list(field) for field in built.fields],
        text=built.text,
        waiting=built.waiting,
        status="posted",
        posted_at=posted_at,
        chat_message_id=message.id,
        activity_id=entry.id,
    )
    session.add(summary)
    session.flush()
    session.add(
        DiscordMessage(
            kind="daily_summary",
            daily_summary_id=summary.id,
            status="posted",
            discord_message_id=SEEDED_SUMMARY_MESSAGE_ID,
            queued_at=due_at,
            posted_at=posted_at,
        )
    )
    return True


def _seed_discord_chat(session: Session, now: datetime) -> bool:
    """A question asked in the Discord channel an hour ago and its answer, posted there, so
    chat in Outpost shows both marked From Discord (mock 07)."""
    session.flush()
    printer = _device(session, "00:80:77:42:42:42")
    if printer is None or session.scalar(select(DiscordConnection)) is None:
        return False
    asked = now - timedelta(hours=1)
    session.add(
        ChatMessage(
            at=asked,
            author="chris",
            kind="question",
            text="has the printer done this before?",
            origin="discord",
        )
    )
    reply = ChatMessage(
        at=asked + timedelta(milliseconds=1),
        author="outpost",
        kind="answer",
        text="Office printer is down now. No earlier outage is recorded for it.",
        origin="discord",
        sources=[
            {
                "kind": "outages",
                "label": "1 outage recorded for Office printer",
                "link": f"/devices/{printer.id}",
                "ids": [str(printer.id)],
            }
        ],
    )
    session.add(reply)
    session.flush()
    session.add(
        DiscordMessage(
            kind="chat_reply",
            chat_message_id=reply.id,
            status="posted",
            discord_message_id=SEEDED_CHAT_MESSAGE_ID,
            queued_at=reply.at,
            posted_at=reply.at + timedelta(seconds=2),
        )
    )
    return True


def _seed_discord_change(session: Session) -> bool:
    """Mute 1 hour, pressed on the printer's Down alert in Discord two minutes after it was
    sent, so Activity shows Changed from Discord and chat shows the alert as handled."""
    session.flush()
    row = session.scalar(
        select(DiscordMessage)
        .where(DiscordMessage.kind == "alert", DiscordMessage.status == "posted")
        .order_by(DiscordMessage.id.desc())
        .limit(1)
    )
    alert = session.get(Alert, row.alert_id) if row is not None and row.alert_id else None
    entry = session.get(Activity, alert.activity_id) if alert and alert.activity_id else None
    if alert is None or alert.sent_at is None or entry is None or entry.device_id is None:
        return False
    mute_device(
        session, entry.device_id, 60, alert.sent_at + timedelta(minutes=2), "discord", alert.id
    )
    return True


def _seed_discord(session: Session, now: datetime) -> None:
    """Connect the fake Discord (`DISCORD_CLIENT=fake`) as if the owner had done all three
    steps a week ago."""
    fake = FakeDiscordClient
    since = now - timedelta(days=7)
    connection = DiscordConnection(
        bot_token=fake.SECRET,
        token_saved_at=since,
        server_id=fake.SERVER.id,
        server_name=fake.SERVER.name,
        channel_id=fake.CHANNEL.id,
        channel_name=fake.CHANNEL.name,
        web_url=DEV_WEB_URL,
        account_id=fake.ACCOUNT.id,
        account_name=fake.ACCOUNT.name,
        connected_at=since,
    )
    session.add(connection)


def _seed_posted_alert(session: Session) -> bool:
    """The printer's Down alert as posted to the channel, so Activity shows a Discord line."""
    session.flush()
    connection = session.scalar(select(DiscordConnection))
    down = session.scalar(
        select(Alert)
        .where(Alert.kind == "down", Alert.sent_at.is_not(None))
        .order_by(Alert.sent_at.desc())
        .limit(1)
    )
    if connection is None or down is None or down.sent_at is None:
        return False
    posted_at = down.sent_at + timedelta(seconds=2)
    session.add(
        DiscordMessage(
            kind="alert",
            alert_id=down.id,
            status="posted",
            mentioned=True,
            discord_message_id=SEEDED_MESSAGE_ID,
            queued_at=down.sent_at,
            posted_at=posted_at,
        )
    )
    connection.last_delivered_at = connection.last_delivered_at or posted_at
    return True


def _device(session: Session, hardware_address: str) -> Device | None:
    address = session.scalar(select(Address).where(Address.hardware_address == hardware_address))
    return session.get(Device, address.device_id) if address is not None else None


def _seed_history(session: Session, now: datetime) -> None:
    """Activity as in mock 05: the printer's Down alert, the TV going Away, a change Chris
    made in the web, and a restart with its summary in chat."""
    printer = _device(session, "00:80:77:42:42:42")
    if printer is not None and printer.state == "down" and printer.first_missed_at is not None:
        counted = printer.first_missed_at + timedelta(minutes=3)
        down = Activity(
            at=counted,
            kind="state_changed",
            device_id=printer.id,
            detail=f"Stopped answering. Counted as down at {clock(counted)}, after 3 minutes.",
            source="monitor",
            before={"state": "up"},
            after={"state": "down", "since": printer.first_missed_at.isoformat()},
        )
        session.add(down)
        session.flush()
        text = f"Office printer is down. It stopped answering at {clock(printer.first_missed_at)}."
        alert = Alert(
            activity_id=down.id,
            kind="down",
            text=text,
            changed_at=counted,
            sent_at=counted + timedelta(seconds=9),
            channel_note="Not posted: no notification channel is set in Settings.",
        )
        session.add(alert)
        session.flush()
        session.add(
            ChatMessage(
                at=alert.sent_at, author="outpost", kind="alert", text=text, alert_id=alert.id
            )
        )
    tv = _device(session, "a8:23:fe:70:70:70")
    if tv is not None and tv.first_missed_at is not None:
        session.add(
            Activity(
                at=tv.first_missed_at,
                kind="state_changed",
                device_id=tv.id,
                detail="Stopped answering.",
                source="monitor",
                before={"state": "online"},
                after={"state": "away", "since": tv.first_missed_at.isoformat()},
            )
        )
    thermostat = _device(session, "44:61:32:35:00:35")
    if thermostat is not None:
        session.add(
            Activity(
                at=now - timedelta(hours=9),
                kind="device_changed",
                device_id=thermostat.id,
                detail="Thermostat: changed down after minutes.",
                source="web",
                before={"down_after_minutes": None},
                after={"down_after_minutes": 10},
            )
        )
    off_end = now - timedelta(days=1, hours=2)
    off = NoDataPeriod(
        reason="monitor_off", started_at=off_end - timedelta(minutes=22), ended_at=off_end
    )
    session.add(off)
    session.flush()
    entry = Activity(
        at=off_end,
        kind="no_data",
        no_data_period_id=off.id,
        detail="No data for 22 minutes: the monitor was off.",
        source="monitor",
    )
    session.add(entry)
    session.flush()
    session.add(
        ChatMessage(
            at=off_end,
            author="outpost",
            kind="summary",
            text=(
                f"The monitor was off for 22 minutes, until {clock(off_end)}. No up or down "
                "alerts were sent for that time. On restart, nothing had changed."
            ),
            activity_id=entry.id,
        )
    )


def main() -> None:
    if not get_settings().dev_seed:
        return
    with Session(engine()) as session, session.begin():
        discord = get_settings().discord_client == "fake"
        if seed(session, datetime.now(UTC), discord=discord):
            print(
                f"dev seed: password {DEV_PASSWORD!r}, range {DEV_RANGE}, mock devices", flush=True
            )


if __name__ == "__main__":
    main()
