"""AC1: one message per outage. When a Down device answers again its Down message is edited
to say it is back (R19) and the Up alert is posted as a reply to it (R20); no second Down
message is posted while the outage goes on (R21); a device muted during the outage gets the
edit and no reply (R22)."""

from tests.network.conftest import at, check, device_for, host

from .conftest import NETWORK, buttons, embed, link, outbox, service

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")


def printer_down_and_posted(db, channel, api) -> dict[str, object]:
    """Office printer, watched; misses from 60 s, Down at 240 s, posted at 241 s."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    [down] = service(db, api, at(241))
    return down


def test_the_down_message_is_edited_to_say_the_device_is_back(db, discord_on, discord_api):
    printer_down_and_posted(db, discord_on, discord_api)
    [down_row] = outbox(db)

    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    service(db, discord_api, at(1021))

    [(channel_id, message_id, body)] = discord_api.edited
    assert (channel_id, message_id) == (NETWORK, down_row.discord_message_id)
    e = embed(body)
    assert e["title"] == "Office printer is back up."
    # When it came back and how long it was down.
    assert e["description"] == "It was down for 16 minutes, from 12:01 PM to 12:17 PM."
    # An edit mentions no one, and loses Mute (R19); False alarm stays (PRD-0002 mock 01).
    assert (body["content"], body["allowed_mentions"]) == ("", {"parse": []})
    assert "flags" not in body
    assert buttons(body) == ["False alarm", "Open in Outpost"]
    assert link(body) == f"http://192.168.1.10:8080/devices/{device_for(db, PRINTER).id}"
    down_row = outbox(db)[0]
    assert (down_row.edit_pending, down_row.edited_at) == (False, at(1021))


def test_the_up_alert_is_posted_as_a_reply_to_the_down_message(db, discord_on, discord_api):
    printer_down_and_posted(db, discord_on, discord_api)

    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    [reply] = service(db, discord_api, at(1021))

    down_row, up_row = outbox(db)
    assert embed(reply)["title"] == "Office printer is back up."
    assert reply["message_reference"] == {
        "message_id": down_row.discord_message_id,
        "fail_if_not_exists": False,
    }
    assert up_row.reply_to_id == down_row.id


def test_a_device_muted_during_the_outage_gets_the_edit_and_no_reply(db, discord_on, discord_api):
    printer_down_and_posted(db, discord_on, discord_api)
    device_for(db, PRINTER).muted_until = at(3600)

    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    posted = service(db, discord_api, at(1021))

    assert posted == []
    [(_, _, body)] = discord_api.edited
    assert embed(body)["title"] == "Office printer is back up."
    assert len(outbox(db)) == 1


def test_no_second_down_message_is_posted_while_the_outage_goes_on(db, discord_on, discord_api):
    printer_down_and_posted(db, discord_on, discord_api)

    for second in (300, 360, 420, 480):
        check(db, discord_on, second, TV_HERE)
        assert service(db, discord_api, at(second + 1)) == []

    assert len(discord_api.posted) == 1
    assert discord_api.edited == []


def test_a_down_message_posted_after_the_device_came_back_is_then_edited(
    db, discord_on, discord_api
):
    check(db, discord_on, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, discord_on, second, TV_HERE)
    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)

    down, reply = service(db, discord_api, at(1021))

    assert embed(down)["title"] == "Office printer is down."
    assert reply["message_reference"]["message_id"] == outbox(db)[0].discord_message_id
    [(_, _, body)] = discord_api.edited
    assert embed(body)["title"] == "Office printer is back up."
