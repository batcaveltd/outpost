"""AC3: the outage that passes the repeated-outage limit sends one combined alert with the
count, and no Up or Down alert follows until the trailing 60 minutes is back at the limit
(R22, Q11)."""

from .conftest import alerts, at, chat, check, configure, device_for, host

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")


def flapping_printer(db, channel) -> None:
    """A watched printer with a 1-minute down-after time, answering at 0 s (the first scan)."""
    configure(db, watch_new_devices=True)
    check(db, channel, 0, PRINTER_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.down_after_minutes = "Office printer", 1


def outage(db, channel, base: int) -> None:
    """Answering at `base`; misses at +30 s; Down at +90 s (outage from +30 s); Up at +120 s."""
    check(db, channel, base + 30)
    check(db, channel, base + 90)
    assert device_for(db, PRINTER).state == "down"
    check(db, channel, base + 120, PRINTER_HERE)


def sent(db) -> list[tuple[str, int | None]]:
    return [(a.kind, a.combined_count) for a in alerts(db) if a.sent_at is not None]


def test_outages_up_to_the_limit_send_their_own_down_and_up_alerts(confirmed, channel):
    flapping_printer(confirmed, channel)

    for base in (0, 120, 240):
        outage(confirmed, channel, base)

    assert sent(confirmed) == [("down", None), ("up", None)] * 3
    assert len(channel.posts) == 6


def test_the_outage_over_the_limit_sends_one_combined_alert_with_the_count(confirmed, channel):
    flapping_printer(confirmed, channel)
    for base in (0, 120, 240):
        outage(confirmed, channel, base)

    check(confirmed, channel, 390)
    check(confirmed, channel, 450)  # the 4th outage in 60 minutes starts at 390 s

    combined = alerts(confirmed)[-1]
    assert (combined.kind, combined.combined_count, combined.sent_at) == ("repeated", 4, at(450))
    assert combined.text == (
        "Office printer has gone down 4 times in the last 60 minutes. It stopped answering "
        "again at 12:06 PM. No separate up or down alerts for it until that is back at 3."
    )
    assert channel.posts[-1][2] == combined.text
    assert chat(confirmed)[-1].alert_id == combined.id


def test_no_up_or_down_alert_follows_while_the_count_stays_over_the_limit(confirmed, channel):
    flapping_printer(confirmed, channel)
    for base in (0, 120, 240, 360, 480):
        outage(confirmed, channel, base)

    assert sent(confirmed) == [("down", None), ("up", None)] * 3 + [("repeated", 4)]
    held = [a for a in alerts(confirmed) if a.sent_at is None and a.kind != "new_device"]
    assert [(a.kind, a.reason_not_sent) for a in held] == [
        (
            "up",
            "No alert. 4 outages in the last 60 minutes; alerts for it are combined until "
            "that is back at 3.",
        ),
        (
            "down",
            "No alert. 5 outages in the last 60 minutes; alerts for it are combined until "
            "that is back at 3.",
        ),
        (
            "up",
            "No alert. 5 outages in the last 60 minutes; alerts for it are combined until "
            "that is back at 3.",
        ),
    ]
    assert len(channel.posts) == 7


def test_alerts_return_once_the_trailing_60_minutes_is_back_at_the_limit(confirmed, channel):
    flapping_printer(confirmed, channel)
    for base in (0, 120, 240, 360):  # outages start at 30, 150, 270 and 390 s
        outage(confirmed, channel, base)
    for second in range(540, 3901, 60):  # answering throughout
        check(confirmed, channel, second, PRINTER_HERE)

    outage(confirmed, channel, 3900)  # starts at 3930 s: only 390 s and 3930 s are in the hour

    assert sent(confirmed)[-2:] == [("down", None), ("up", None)]


def test_the_limit_comes_from_settings(confirmed, channel):
    configure(confirmed, repeated_outage_limit=1)
    flapping_printer(confirmed, channel)

    outage(confirmed, channel, 0)
    outage(confirmed, channel, 120)

    assert sent(confirmed) == [("down", None), ("up", None), ("repeated", 2)]
