"""AC5 (R2): the first scan writes one chat message saying how many devices it found and that
none raised an alert; later checks do not."""

from sqlalchemy import select

from app.chat.models import ChatMessage
from app.network.models import Alert

from ..network.conftest import Channel, check, configure, host
from .conftest import URL

HOSTS = (
    host("00:80:77:42:42:42", "192.168.1.42", "Brother"),
    host("a8:23:fe:70:70:70", "192.168.1.70", "LG"),
)


def first_scan_messages(db) -> list[ChatMessage]:
    db.flush()
    return list(db.scalars(select(ChatMessage).where(ChatMessage.kind == "first_scan")))


def test_the_first_scan_states_how_many_devices_it_found_and_that_none_alerted(db):
    configure(db, network_range="192.168.1.0/24", ntfy_topic_url="https://ntfy.example/t")
    channel = Channel()

    check(db, channel, 0, *HOSTS)

    [message] = first_scan_messages(db)
    # The two hosts and the router.
    assert message.text.startswith("The first scan found 3 devices. None of them raised an alert.")
    assert message.author == "outpost"
    assert all(a.sent_at is None for a in db.scalars(select(Alert)))
    assert channel.posts == []


def test_later_checks_write_no_first_scan_message(db):
    configure(db, network_range="192.168.1.0/24")
    channel = Channel()
    check(db, channel, 0, *HOSTS)

    check(db, channel, 60, *HOSTS, host("a4:cf:12:4f:2a:90", "192.168.1.83"))

    assert len(first_scan_messages(db)) == 1


def test_the_first_scan_message_is_in_the_chat_history(db, signed_in):
    configure(db, network_range="192.168.1.0/24")
    check(db, Channel(), 0, *HOSTS)
    db.commit()

    response = signed_in.get(URL)

    assert response.status_code == 200
    [message] = response.json()["messages"]
    assert message["kind"] == "first_scan"
    assert "found 3 devices" in message["text"]
