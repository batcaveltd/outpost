"""Chat questions, answers and the first-scan message; Undo links in Activity (work order E).

`chat_messages` gains the kinds `question`, `answer` and `first_scan` (R2), and `matches`: the
devices a request matched and the change waiting for Chris to pick one (R48).
`network_activity.undoes_id` links an Undo to the change it reverses (R65).

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

OLD_KINDS = ("alert", "summary")
NEW_KINDS = OLD_KINDS + ("first_scan", "question", "answer")


def _check(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint("chat_messages_kind", "chat_messages", type_="check")
    op.create_check_constraint("chat_messages_kind", "chat_messages", _check(NEW_KINDS))
    op.add_column("chat_messages", sa.Column("matches", JSONB()))

    op.add_column(
        "network_activity",
        sa.Column(
            "undoes_id",
            sa.Uuid(),
            sa.ForeignKey(
                "network_activity.id", ondelete="SET NULL", name="network_activity_undoes_id_fkey"
            ),
        ),
    )
    op.create_index("ix_network_activity_undoes_id", "network_activity", ["undoes_id"])
    op.create_check_constraint(
        "network_activity_undoes_other", "network_activity", "undoes_id IS NULL OR undoes_id <> id"
    )


def downgrade() -> None:
    op.drop_constraint("network_activity_undoes_other", "network_activity", type_="check")
    op.drop_index("ix_network_activity_undoes_id", table_name="network_activity")
    op.drop_column("network_activity", "undoes_id")
    op.drop_column("chat_messages", "matches")
    op.execute("DELETE FROM chat_messages WHERE kind IN ('first_scan', 'question', 'answer')")
    op.drop_constraint("chat_messages_kind", "chat_messages", type_="check")
    op.create_check_constraint("chat_messages_kind", "chat_messages", _check(OLD_KINDS))
