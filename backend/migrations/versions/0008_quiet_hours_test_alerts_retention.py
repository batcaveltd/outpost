"""Quiet hours, test alerts and retention (work order F).

- `network_alerts.held_at`: the alert went to chat during quiet hours and its phone
  notification was held (R54). `summary_at`: when the end-of-quiet-hours summary took it.
- `network_alerts` kind `test` (R55): a test alert belongs to no Activity entry, so
  `activity_id` becomes nullable, and null exactly for test alerts.
- `network_monitor_state.retention_ran_at`: when retention last deleted old history (R61).

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

OLD_KINDS = ("down", "up", "new_device", "rejoin", "repeated")
NEW_KINDS = OLD_KINDS + ("test",)


def _check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint("network_alerts_kind", "network_alerts", type_="check")
    op.create_check_constraint("network_alerts_kind", "network_alerts", _check(NEW_KINDS))
    op.alter_column("network_alerts", "activity_id", nullable=True)
    op.create_check_constraint(
        "network_alerts_test_has_no_activity",
        "network_alerts",
        "(kind = 'test') = (activity_id IS NULL)",
    )

    op.add_column("network_alerts", sa.Column("held_at", sa.DateTime(timezone=True)))
    op.add_column("network_alerts", sa.Column("summary_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "network_alerts_held_if_sent", "network_alerts", "held_at IS NULL OR sent_at IS NOT NULL"
    )
    op.create_check_constraint(
        "network_alerts_summary_if_held",
        "network_alerts",
        "summary_at IS NULL OR held_at IS NOT NULL",
    )
    # The held alerts still waiting for the summary.
    op.create_index(
        "ix_network_alerts_waiting_for_summary",
        "network_alerts",
        ["held_at"],
        postgresql_where=sa.text("held_at IS NOT NULL AND summary_at IS NULL"),
    )

    op.add_column(
        "network_monitor_state", sa.Column("retention_ran_at", sa.DateTime(timezone=True))
    )
    # Retention deletes closed periods by their end.
    op.create_index("ix_network_state_periods_ended_at", "network_state_periods", ["ended_at"])
    op.create_index("ix_network_no_data_periods_ended_at", "network_no_data_periods", ["ended_at"])


def downgrade() -> None:
    op.drop_index("ix_network_no_data_periods_ended_at", "network_no_data_periods")
    op.drop_index("ix_network_state_periods_ended_at", "network_state_periods")
    op.drop_column("network_monitor_state", "retention_ran_at")

    op.drop_index("ix_network_alerts_waiting_for_summary", "network_alerts")
    op.drop_constraint("network_alerts_summary_if_held", "network_alerts", type_="check")
    op.drop_constraint("network_alerts_held_if_sent", "network_alerts", type_="check")
    op.drop_column("network_alerts", "summary_at")
    op.drop_column("network_alerts", "held_at")

    op.execute("DELETE FROM network_alerts WHERE kind = 'test'")
    op.drop_constraint("network_alerts_test_has_no_activity", "network_alerts", type_="check")
    op.alter_column("network_alerts", "activity_id", nullable=False)
    op.drop_constraint("network_alerts_kind", "network_alerts", type_="check")
    op.create_check_constraint("network_alerts_kind", "network_alerts", _check(OLD_KINDS))
