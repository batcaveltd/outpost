"""Changes made from Discord's buttons (PLAN-0002 work order D).

Adds the Activity source `discord`, the Activity kind `alert_false_alarm` (an alert marked a
false alarm, undoable like a change), and `network_activity.alert_id`: the alert a change was
made from. It is nullable and set to null when the alert is deleted, so existing rows need no
backfill.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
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
)
NEW_ACTIVITY_KINDS = OLD_ACTIVITY_KINDS + ("alert_false_alarm",)
OLD_SOURCES = ("monitor", "web", "chat")
NEW_SOURCES = OLD_SOURCES + ("discord",)


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.add_column(
        "network_activity",
        sa.Column(
            "alert_id",
            sa.Uuid(),
            sa.ForeignKey(
                "network_alerts.id", ondelete="SET NULL", name="network_activity_alert_id_fkey"
            ),
            nullable=True,
        ),
    )
    op.create_index("ix_network_activity_alert_id", "network_activity", ["alert_id"])
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_kind", "network_activity", _check("kind", NEW_ACTIVITY_KINDS)
    )
    op.drop_constraint("network_activity_source", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_source", "network_activity", _check("source", NEW_SOURCES)
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM network_activity WHERE kind = 'alert_false_alarm' OR source = 'discord'"
    )
    op.drop_constraint("network_activity_source", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_source", "network_activity", _check("source", OLD_SOURCES)
    )
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_kind", "network_activity", _check("kind", OLD_ACTIVITY_KINDS)
    )
    op.drop_index("ix_network_activity_alert_id", "network_activity")
    op.drop_column("network_activity", "alert_id")
