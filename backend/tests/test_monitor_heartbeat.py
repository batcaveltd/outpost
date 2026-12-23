import os

from app.network.monitor import is_alive


def test_the_monitor_is_alive_with_a_fresh_heartbeat(tmp_path):
    beat = tmp_path / "beat"
    beat.touch()
    os.utime(beat, (1000.0, 1000.0))
    assert is_alive(beat, now=1010.0, stale_after=30)


def test_the_monitor_is_not_alive_with_a_stale_heartbeat(tmp_path):
    beat = tmp_path / "beat"
    beat.touch()
    os.utime(beat, (1000.0, 1000.0))
    assert not is_alive(beat, now=1031.0, stale_after=30)


def test_the_monitor_is_not_alive_without_a_heartbeat(tmp_path):
    assert not is_alive(tmp_path / "missing", now=1000.0)
