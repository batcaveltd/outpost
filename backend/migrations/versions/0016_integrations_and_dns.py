"""Integrations set up in Settings, and the DNS check (PRD-0003).

- `network_integrations`: one row per integration the owner set up, with its settings, its
  secret and whether it works. No row means it was never set up.
- `network_integration_tests`: presses of Test, run by the monitor.
- `network_dns_state`: the DNS check's one row. `network_dns_periods`: each stretch DNS failed.
- `network_activity` gains the kinds `dns_changed` and `dns_muted`; `network_alerts` gains the
  kinds `dns_failing` and `dns_working`, and `retry_until`.

All new columns on existing tables are nullable, so no backfill is needed.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

OLD_ACTIVITY_KINDS = (
    "device_new",
    "ip_changed",
    "state_changed",
    "no_data",
    "device_kept",
    "device_changed",
    "device_merged",
    "device_not_recognized",
    "device_muted",
    "device_removed",
    "device_rejoined",
    "discord_unreachable",
    "alert_false_alarm",
    "daily_summary",
)
NEW_ACTIVITY_KINDS = OLD_ACTIVITY_KINDS + ("dns_changed", "dns_muted")
OLD_ALERT_KINDS = ("down", "up", "new_device", "rejoin", "repeated", "test")
NEW_ALERT_KINDS = OLD_ALERT_KINDS + ("dns_failing", "dns_working")
KEYS = ("dns", "unifi")
FAILURES = ("internet_failing", "not_answering")
STATES = ("working", *FAILURES)


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def _replace_check(table: str, name: str, condition: str) -> None:
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, condition)


def _time(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _stamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "network_integrations",
        sa.Column("key", sa.String(16), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("config", JSONB(), nullable=True),
        sa.Column("secret", sa.Text(), nullable=True),
        _time("secret_saved_at"),
        sa.Column("from_environment", sa.Boolean(), nullable=False),
        _time("last_ok_at"),
        _time("failing_since"),
        sa.Column("failing_note", sa.Text(), nullable=True),
        _stamp("created_at"),
        _stamp("updated_at"),
        sa.CheckConstraint(_check("key", KEYS), name="network_integrations_key"),
        sa.CheckConstraint(
            "config IS NOT NULL OR (NOT enabled AND secret IS NULL)",
            name="network_integrations_removed_is_off",
        ),
    )
    op.create_table(
        "network_integration_tests",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("key", sa.String(16), nullable=False),
        sa.Column("config", JSONB(), nullable=False),
        sa.Column("secret", sa.Text(), nullable=True),
        _time("requested_at", nullable=False),
        _time("finished_at"),
        sa.Column("ok", sa.Boolean(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.CheckConstraint(_check("key", KEYS), name="network_integration_tests_key"),
        sa.CheckConstraint(
            "(finished_at IS NULL) = (ok IS NULL) AND (finished_at IS NULL) = (text IS NULL)",
            name="network_integration_tests_finished",
        ),
        sa.CheckConstraint(
            "finished_at IS NULL OR secret IS NULL", name="network_integration_tests_secret"
        ),
    )
    op.create_table(
        "network_dns_state",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("singleton", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("state", sa.String(16), nullable=True),
        _time("checked_at"),
        sa.Column("server_ms", sa.Integer(), nullable=True),
        _time("server_failing_since"),
        sa.Column("internet_ms", sa.Integer(), nullable=True),
        _time("internet_failing_since"),
        sa.Column("failed_checks", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failing_kind_checks", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failing_kind", sa.String(16), nullable=True),
        _time("failing_kind_since"),
        _time("muted_until"),
        _stamp("created_at"),
        _stamp("updated_at"),
        sa.UniqueConstraint("singleton", name="network_dns_state_singleton_key"),
        sa.CheckConstraint("singleton", name="network_dns_state_singleton_true"),
        sa.CheckConstraint(
            f"state IS NULL OR {_check('state', STATES)}", name="network_dns_state_state"
        ),
        sa.CheckConstraint("failed_checks >= 0", name="network_dns_state_failed_checks"),
    )
    op.create_table(
        "network_dns_periods",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("state", sa.String(16), nullable=False),
        _time("started_at", nullable=False),
        _time("ended_at"),
        _time("failing_from", nullable=False),
        _stamp("created_at"),
        sa.CheckConstraint(_check("state", FAILURES), name="network_dns_periods_state"),
        sa.CheckConstraint(
            "started_at >= failing_from AND (ended_at IS NULL OR ended_at >= started_at)",
            name="network_dns_periods_order",
        ),
    )
    op.create_index("ix_network_dns_periods_started_at", "network_dns_periods", ["started_at"])
    op.create_index("ix_network_dns_periods_ended_at", "network_dns_periods", ["ended_at"])
    op.create_index(
        "network_dns_periods_one_open",
        "network_dns_periods",
        [sa.text("(ended_at IS NULL)")],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.add_column("network_alerts", _time("retry_until"))
    _replace_check("network_activity", "network_activity_kind", _check("kind", NEW_ACTIVITY_KINDS))
    _replace_check("network_alerts", "network_alerts_kind", _check("kind", NEW_ALERT_KINDS))


def downgrade() -> None:
    # A repeated alert about DNS goes with its Activity entry; so do the others.
    op.execute(
        "DELETE FROM chat_messages WHERE alert_id IN (SELECT a.id FROM network_alerts a"
        " JOIN network_activity e ON e.id = a.activity_id WHERE e.kind = 'dns_changed')"
    )
    op.execute("DELETE FROM network_activity WHERE kind IN ('dns_changed', 'dns_muted')")
    _replace_check("network_alerts", "network_alerts_kind", _check("kind", OLD_ALERT_KINDS))
    _replace_check("network_activity", "network_activity_kind", _check("kind", OLD_ACTIVITY_KINDS))
    op.drop_column("network_alerts", "retry_until")
    op.drop_table("network_dns_periods")
    op.drop_table("network_dns_state")
    op.drop_table("network_integration_tests")
    op.drop_table("network_integrations")
