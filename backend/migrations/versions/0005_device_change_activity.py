"""Activity kinds for the changes Chris makes to devices (work order C): keep, edit, merge,
mark Not recognized, mute and remove.

A removal entry has no `device_id`: the device and everything that cascades from it is gone,
so the entry keeps the name and hardware addresses in `before`.

Revision ID: 0005
Revises: 0004
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

MONITOR_KINDS = ("device_new", "ip_changed", "state_changed", "no_data")
CHANGE_KINDS = (
    "device_kept",
    "device_changed",
    "device_merged",
    "device_not_recognized",
    "device_muted",
    "device_removed",
)


def _check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint(
        "network_activity_kind", "network_activity", _check(MONITOR_KINDS + CHANGE_KINDS)
    )
    op.create_index("ix_network_activity_kind", "network_activity", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_network_activity_kind", "network_activity")
    op.execute("DELETE FROM network_activity WHERE " + _check(CHANGE_KINDS))
    op.drop_constraint("network_activity_kind", "network_activity", type_="check")
    op.create_check_constraint("network_activity_kind", "network_activity", _check(MONITOR_KINDS))
