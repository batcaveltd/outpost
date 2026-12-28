"""The daily summary (PLAN-0002 work order F).

- `network_daily_summaries`: one row per day summarized (`day` is unique), with what it said
  (`title`, `body` for the one-line form after a quiet day, `fields` otherwise), how many New
  devices waited when it was written (`waiting`, for the Review button), when it was due and
  what became of it in Discord (`status`, `posted_at`, `note`). It points at its chat message
  and its Activity entry.
- `network_discord_messages` gains the kind `daily_summary` and `daily_summary_id`.
- `network_activity` and `chat_messages` gain the kind `daily_summary`.

All new columns on existing tables are nullable, so no backfill is needed.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0014"
down_revision = "0013"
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
)
NEW_ACTIVITY_KINDS = OLD_ACTIVITY_KINDS + ("daily_summary",)
OLD_CHAT_KINDS = ("alert", "summary", "first_scan", "question", "answer")
NEW_CHAT_KINDS = OLD_CHAT_KINDS + ("daily_summary",)
OLD_MESSAGE_KINDS = (
    "alert",
    "test",
    "restart_summary",
    "no_data",
    "quiet_summary",
    "catch_up",
    "chat_reply",
    "chat_notice",
)
NEW_MESSAGE_KINDS = OLD_MESSAGE_KINDS + ("daily_summary",)
SUMMARY_STATUSES = ("pending", "posted", "posted_late", "skipped")


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def _replace_check(table: str, name: str, condition: str) -> None:
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, condition)


def upgrade() -> None:
    op.create_table(
        "network_daily_summaries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("fields", JSONB(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("waiting", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "chat_message_id",
            sa.Uuid(),
            sa.ForeignKey(
                "chat_messages.id",
                ondelete="SET NULL",
                name="network_daily_summaries_chat_message_id_fkey",
            ),
            nullable=True,
        ),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey(
                "network_activity.id",
                ondelete="SET NULL",
                name="network_daily_summaries_activity_id_fkey",
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("day", name="network_daily_summaries_day_key"),
        sa.CheckConstraint(
            _check("status", SUMMARY_STATUSES), name="network_daily_summaries_status"
        ),
        sa.CheckConstraint(
            "(status IN ('posted', 'posted_late')) = (posted_at IS NOT NULL)",
            name="network_daily_summaries_posted",
        ),
        sa.CheckConstraint("waiting >= 0", name="network_daily_summaries_waiting"),
    )
    op.create_index(
        "ix_network_daily_summaries_chat_message_id", "network_daily_summaries", ["chat_message_id"]
    )
    op.create_index(
        "ix_network_daily_summaries_activity_id", "network_daily_summaries", ["activity_id"]
    )
    op.create_index("ix_network_daily_summaries_due_at", "network_daily_summaries", ["due_at"])

    op.add_column(
        "network_discord_messages",
        sa.Column(
            "daily_summary_id",
            sa.Uuid(),
            sa.ForeignKey(
                "network_daily_summaries.id",
                ondelete="CASCADE",
                name="network_discord_messages_daily_summary_id_fkey",
            ),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_network_discord_messages_daily_summary_id",
        "network_discord_messages",
        ["daily_summary_id"],
    )
    _replace_check(
        "network_discord_messages",
        "network_discord_messages_kind",
        _check("kind", NEW_MESSAGE_KINDS),
    )
    op.create_check_constraint(
        "network_discord_messages_daily_summary",
        "network_discord_messages",
        "(kind = 'daily_summary') = (daily_summary_id IS NOT NULL)",
    )
    _replace_check("network_activity", "network_activity_kind", _check("kind", NEW_ACTIVITY_KINDS))
    _replace_check("chat_messages", "chat_messages_kind", _check("kind", NEW_CHAT_KINDS))


def downgrade() -> None:
    op.execute("DELETE FROM network_discord_messages WHERE kind = 'daily_summary'")
    op.execute("DELETE FROM network_activity WHERE kind = 'daily_summary'")
    op.execute("DELETE FROM chat_messages WHERE kind = 'daily_summary'")
    _replace_check("chat_messages", "chat_messages_kind", _check("kind", OLD_CHAT_KINDS))
    _replace_check("network_activity", "network_activity_kind", _check("kind", OLD_ACTIVITY_KINDS))
    op.drop_constraint(
        "network_discord_messages_daily_summary", "network_discord_messages", type_="check"
    )
    _replace_check(
        "network_discord_messages",
        "network_discord_messages_kind",
        _check("kind", OLD_MESSAGE_KINDS),
    )
    op.drop_index("ix_network_discord_messages_daily_summary_id", "network_discord_messages")
    op.drop_column("network_discord_messages", "daily_summary_id")
    op.drop_table("network_daily_summaries")
