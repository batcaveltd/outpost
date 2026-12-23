from datetime import UTC, datetime

from sqlalchemy import func, select

from app.dev_seed import DEV_RANGE, MOCK_DEVICES, seed
from app.network.models import Device
from app.network.settings import read_settings

from .conftest import device_for


def test_the_dev_seed_confirms_the_range_and_adds_the_mock_devices_once(db):
    now = datetime(2026, 12, 23, tzinfo=UTC)

    assert seed(db, now) is True
    assert seed(db, now) is False

    assert read_settings(db).values.network_range == DEV_RANGE
    assert db.scalar(select(func.count()).select_from(Device)) == len(MOCK_DEVICES)
    printer = device_for(db, "00:80:77:42:42:42")
    assert (printer.name, printer.watched, printer.state) == ("Office printer", True, "down")
