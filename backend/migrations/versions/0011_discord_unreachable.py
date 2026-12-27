"""Discord unreachable periods and the catch-up message (PLAN-0002 work order C).

`network_discord_unreachable_periods` holds each stretch when Outpost could not reach
Discord; at most one is open. Messages held during a period point to it, and the one
`catch_up` message posted when it ends lists them. Adds the `discord_unreachable` Activity
kind for the entry written when a period ends.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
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
)
NEW_ACTIVITY_KINDS = OLD_ACTIVITY_KINDS + ("discord_unreachable",)
OLD_MESSAGE_KINDS = ("alert", "test", "restart_summary", "no_data", "quiet_summary")
NEW_MESSAGE_KINDS = OLD_MESSAGE_KINDS + ("catch_up",)


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.create_table(
        "network_discord_unreachable_periods",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="network_discord_unreachable_periods_order",
        ),
    )
    op.create_index(
        "ix_network_discord_unreachable_periods_started_at",
        "network_discord_unreachable_periods",
        ["started_at"],
    )
    # At most one open period.
    op.create_index(
        "network_discord_unreachable_periods_one_open",
        "network_discord_unreachable_periods",
        [sa.text("(ended_at IS NULL)")],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )

    op.add_column(
        "network_discord_messages",
        sa.Column(
            "unreachable_period_id",
            sa.Uuid(),
            sa.ForeignKey(
                "network_discord_unreachable_periods.id",
                ondelete="SET NULL",
                name="network_discord_messages_unreachable_period_id_fkey",
            ),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_network_discord_messages_unreachable_period_id",
        "network_discord_messages",
        ["unreachable_period_id"],
    )
    op.create_index(
        "ix_network_discord_messages_edit_pending",
        "network_discord_messages",
        ["id"],
        postgresql_where=sa.text("edit_pending"),
    )
    op.drop_constraint("network_discord_messages_kind", "network_discord_messages", type_="check")
    op.create_check_constraint(
        "network_discord_messages_kind",
        "network_discord_messages",
        _check("kind", NEW_MESSAGE_KINDS),
    )

    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_kind", "network_activity", _check("kind", NEW_ACTIVITY_KINDS)
    )


def downgrade() -> None:
    op.execute("DELETE FROM network_activity WHERE kind = 'discord_unreachable'")
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_kind", "network_activity", _check("kind", OLD_ACTIVITY_KINDS)
    )
    op.execute("DELETE FROM network_discord_messages WHERE kind = 'catch_up'")
    op.drop_constraint("network_discord_messages_kind", "network_discord_messages", type_="check")
    op.create_check_constraint(
        "network_discord_messages_kind",
        "network_discord_messages",
        _check("kind", OLD_MESSAGE_KINDS),
    )
    op.drop_index("ix_network_discord_messages_edit_pending", "network_discord_messages")
    op.drop_index("ix_network_discord_messages_unreachable_period_id", "network_discord_messages")
    op.drop_column("network_discord_messages", "unreachable_period_id")
    op.drop_table("network_discord_unreachable_periods")
