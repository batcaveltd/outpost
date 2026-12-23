"""Alerts and chat messages (work order D).

`network_alerts` holds one row per Activity entry an alert was considered for: sent (to chat,
and to the notification channel when one is set) or not sent with the reason (R58).
`chat_messages` holds what chat shows: alerts and the restart summary (R21) for now; work
order E adds Chris's questions and the answers. Adds the `device_rejoined` Activity kind for a
Not recognized device's return (R31).

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

OLD_KINDS = (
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
)
NEW_KINDS = OLD_KINDS + ("device_rejoined",)


def _check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint("network_activity_kind", "network_activity", _check(NEW_KINDS))

    op.create_table(
        "network_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("network_activity.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("reason_not_sent", sa.Text()),
        sa.Column("channel_posted_at", sa.DateTime(timezone=True)),
        sa.Column("channel_note", sa.Text()),
        sa.Column("combined_count", sa.Integer()),
        sa.Column("false_alarm_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("activity_id", name="network_alerts_activity_id_key"),
        sa.CheckConstraint(
            "kind IN ('down', 'up', 'new_device', 'rejoin', 'repeated')",
            name="network_alerts_kind",
        ),
        # Sent, or not sent with a reason: never both, never neither.
        sa.CheckConstraint(
            "(sent_at IS NULL) <> (reason_not_sent IS NULL)", name="network_alerts_sent_or_reason"
        ),
        sa.CheckConstraint(
            "channel_posted_at IS NULL OR sent_at IS NOT NULL", name="network_alerts_posted_if_sent"
        ),
        sa.CheckConstraint(
            "false_alarm_at IS NULL OR sent_at IS NOT NULL",
            name="network_alerts_false_alarm_if_sent",
        ),
        sa.CheckConstraint(
            "(kind = 'repeated') = (combined_count IS NOT NULL)",
            name="network_alerts_combined_count",
        ),
        sa.CheckConstraint(
            "combined_count IS NULL OR combined_count >= 2", name="network_alerts_count"
        ),
    )
    op.create_index("ix_network_alerts_sent_at", "network_alerts", ["sent_at"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("author", sa.String(16), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("sources", JSONB()),
        sa.Column("changes", JSONB()),
        sa.Column("alert_id", sa.Uuid(), sa.ForeignKey("network_alerts.id", ondelete="SET NULL")),
        sa.Column(
            "activity_id", sa.Uuid(), sa.ForeignKey("network_activity.id", ondelete="SET NULL")
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("author IN ('outpost', 'chris')", name="chat_messages_author"),
        sa.CheckConstraint("kind IN ('alert', 'summary')", name="chat_messages_kind"),
        sa.UniqueConstraint("alert_id", name="chat_messages_alert_id_key"),
    )
    op.create_index("ix_chat_messages_at", "chat_messages", ["at"])
    op.create_index("ix_chat_messages_activity_id", "chat_messages", ["activity_id"])


def downgrade() -> None:
    op.drop_table("chat_messages")
    op.drop_table("network_alerts")
    op.execute("DELETE FROM network_activity WHERE kind = 'device_rejoined'")
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint("network_activity_kind", "network_activity", _check(OLD_KINDS))
