"""Network monitoring: the monitor's own state, devices and their hardware and IP addresses,
checks, state periods, No data periods and activity (work order B).

One open state period per device and one open No data period per reason are partial unique
indexes; a hardware address belongs to exactly one device (R29).

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _timestamps(updated: bool = False) -> list[sa.Column]:
    columns = [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        )
    ]
    if updated:
        columns.append(
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            )
        )
    return columns


def upgrade() -> None:
    op.create_table(
        "network_monitor_state",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("singleton", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_check_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_check_finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("range_found", sa.String(18), nullable=True),
        sa.Column("range_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(updated=True),
        sa.CheckConstraint("singleton", name="network_monitor_state_singleton_true"),
        sa.UniqueConstraint("singleton", name="network_monitor_state_singleton_key"),
    )

    op.create_table(
        "network_devices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("review_state", sa.String(16), nullable=False),
        sa.Column("watched", sa.Boolean(), nullable=False),
        sa.Column("down_after_minutes", sa.Integer(), nullable=True),
        sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_missed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("state", sa.String(8), nullable=False),
        *_timestamps(updated=True),
        sa.CheckConstraint(
            "review_state IN ('new', 'kept', 'not_recognized')", name="network_devices_review_state"
        ),
        sa.CheckConstraint(
            "state IN ('up', 'down', 'online', 'away')", name="network_devices_state"
        ),
        sa.CheckConstraint(
            "down_after_minutes IS NULL OR down_after_minutes BETWEEN 1 AND 1440",
            name="network_devices_down_after_minutes",
        ),
    )

    op.create_table(
        "network_addresses",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "device_id",
            sa.Uuid(),
            sa.ForeignKey("network_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("hardware_address", sa.String(17), nullable=False),
        sa.Column("is_private", sa.Boolean(), nullable=False),
        sa.Column("maker", sa.String(200), nullable=True),
        sa.Column("reported_name", sa.String(255), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(updated=True),
        sa.CheckConstraint(
            "hardware_address ~ '^([0-9a-f]{2}:){5}[0-9a-f]{2}$'",
            name="network_addresses_hardware_address_format",
        ),
        sa.UniqueConstraint("hardware_address", name="network_addresses_hardware_address_key"),
    )
    op.create_index("ix_network_addresses_device_id", "network_addresses", ["device_id"])

    op.create_table(
        "network_ip_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "address_id",
            sa.Uuid(),
            sa.ForeignKey("network_addresses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ip_address", postgresql.INET(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("last_seen_at >= first_seen_at", name="network_ip_history_order"),
    )
    op.create_index("ix_network_ip_history_address_id", "network_ip_history", ["address_id"])

    op.create_table(
        "network_checks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("network_range", sa.String(18), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("devices_answering", sa.Integer(), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("outcome IN ('ok', 'gateway_silent')", name="network_checks_outcome"),
        sa.CheckConstraint("finished_at >= started_at", name="network_checks_order"),
        sa.CheckConstraint("devices_answering >= 0", name="network_checks_devices_answering"),
    )
    op.create_index("ix_network_checks_started_at", "network_checks", ["started_at"])

    op.create_table(
        "network_state_periods",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "device_id",
            sa.Uuid(),
            sa.ForeignKey("network_devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("state", sa.String(8), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "state IN ('up', 'down', 'online', 'away')", name="network_state_periods_state"
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at", name="network_state_periods_order"
        ),
    )
    op.create_index("ix_network_state_periods_device_id", "network_state_periods", ["device_id"])
    op.create_index(
        "network_state_periods_one_open",
        "network_state_periods",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )

    op.create_table(
        "network_no_data_periods",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("reason", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "reason IN ('monitor_off', 'gateway_silent')", name="network_no_data_periods_reason"
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at", name="network_no_data_periods_order"
        ),
    )
    op.create_index(
        "ix_network_no_data_periods_started_at", "network_no_data_periods", ["started_at"]
    )
    op.create_index(
        "network_no_data_periods_one_open",
        "network_no_data_periods",
        ["reason"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )

    op.create_table(
        "network_activity",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column(
            "device_id",
            sa.Uuid(),
            sa.ForeignKey("network_devices.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "no_data_period_id",
            sa.Uuid(),
            sa.ForeignKey("network_no_data_periods.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "kind IN ('device_new', 'ip_changed', 'state_changed', 'no_data')",
            name="network_activity_kind",
        ),
        sa.CheckConstraint("source IN ('monitor', 'web', 'chat')", name="network_activity_source"),
    )
    op.create_index("ix_network_activity_at", "network_activity", ["at"])
    op.create_index("ix_network_activity_device_id", "network_activity", ["device_id"])
    op.create_index(
        "ix_network_activity_no_data_period_id", "network_activity", ["no_data_period_id"]
    )


def downgrade() -> None:
    op.drop_table("network_activity")
    op.drop_table("network_no_data_periods")
    op.drop_table("network_state_periods")
    op.drop_table("network_checks")
    op.drop_table("network_ip_history")
    op.drop_table("network_addresses")
    op.drop_table("network_devices")
    op.drop_table("network_monitor_state")
