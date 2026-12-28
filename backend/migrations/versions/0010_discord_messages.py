"""The Discord outbox (PLAN-0002 work order B).

`network_discord_messages` holds one row per message for the Discord channel: queued by a
check beside the ntfy post, posted by the `discord` service, with what became of it.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

KINDS = "'alert', 'test', 'restart_summary', 'no_data', 'quiet_summary'"
STATUSES = "'pending', 'posted', 'held', 'caught_up', 'failed', 'skipped'"


def upgrade() -> None:
    op.create_table(
        "network_discord_messages",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column(
            "alert_id",
            sa.Uuid(),
            sa.ForeignKey("network_alerts.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "chat_message_id",
            sa.Uuid(),
            sa.ForeignKey("chat_messages.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "no_data_period_id",
            sa.Uuid(),
            sa.ForeignKey("network_no_data_periods.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "reply_to_id",
            sa.BigInteger(),
            sa.ForeignKey("network_discord_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "summary_id",
            sa.BigInteger(),
            sa.ForeignKey("network_discord_messages.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("silent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("mentioned", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("edit_pending", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("discord_message_id", sa.String(32), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(f"kind IN ({KINDS})", name="network_discord_messages_kind"),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="network_discord_messages_status"),
        sa.CheckConstraint(
            "(kind IN ('alert', 'test')) = (alert_id IS NOT NULL)",
            name="network_discord_messages_alert",
        ),
        sa.CheckConstraint(
            "(kind = 'restart_summary') = (chat_message_id IS NOT NULL)",
            name="network_discord_messages_chat_message",
        ),
        sa.CheckConstraint(
            "(kind = 'no_data') = (no_data_period_id IS NOT NULL)",
            name="network_discord_messages_no_data_period",
        ),
        sa.CheckConstraint(
            "(status = 'posted') = (posted_at IS NOT NULL)", name="network_discord_messages_posted"
        ),
        sa.CheckConstraint(
            "discord_message_id IS NULL OR posted_at IS NOT NULL",
            name="network_discord_messages_id_if_posted",
        ),
        sa.CheckConstraint(
            "NOT (silent AND mentioned)", name="network_discord_messages_silent_unmentioned"
        ),
        sa.CheckConstraint(
            "summary_id IS NULL OR summary_id <> id", name="network_discord_messages_summary_other"
        ),
        sa.UniqueConstraint("discord_message_id", name="network_discord_messages_discord_id_key"),
    )
    for column in ("alert_id", "chat_message_id", "no_data_period_id", "reply_to_id", "summary_id"):
        op.create_index(
            f"ix_network_discord_messages_{column}", "network_discord_messages", [column]
        )
    op.create_index(
        "ix_network_discord_messages_pending",
        "network_discord_messages",
        ["id"],
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_table("network_discord_messages")
