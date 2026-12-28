"""Chat in the Discord channel (PLAN-0002 work order E).

- `chat_messages.origin`: where a question or answer was asked, `web` or `discord`. Not null
  with the default `web`, so existing rows need no backfill.
- `network_discord_messages` gains two kinds: `chat_reply`, the answer to a question asked in
  the channel (it carries the answer's chat message), and `chat_notice`, a fixed reply that
  is not part of the chat history (chat is off, or the model did not answer), carried in the
  new `body`. `in_reply_to` is the Discord id of the owner's message a reply answers.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

OLD_KINDS = ("alert", "test", "restart_summary", "no_data", "quiet_summary", "catch_up")
NEW_KINDS = OLD_KINDS + ("chat_reply", "chat_notice")


def _check(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{value}'" for value in values) + ")"


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column("origin", sa.String(16), nullable=False, server_default="web"),
    )
    op.create_check_constraint(
        "chat_messages_origin", "chat_messages", "origin IN ('web', 'discord')"
    )
    op.add_column("network_discord_messages", sa.Column("body", sa.Text(), nullable=True))
    op.add_column(
        "network_discord_messages", sa.Column("in_reply_to", sa.String(32), nullable=True)
    )
    op.drop_constraint("network_discord_messages_kind", "network_discord_messages", type_="check")
    op.create_check_constraint(
        "network_discord_messages_kind", "network_discord_messages", _check("kind", NEW_KINDS)
    )
    op.drop_constraint(
        "network_discord_messages_chat_message", "network_discord_messages", type_="check"
    )
    op.create_check_constraint(
        "network_discord_messages_chat_message",
        "network_discord_messages",
        "(kind IN ('restart_summary', 'chat_reply')) = (chat_message_id IS NOT NULL)",
    )
    op.create_check_constraint(
        "network_discord_messages_body",
        "network_discord_messages",
        "(kind = 'chat_notice') = (body IS NOT NULL)",
    )


def downgrade() -> None:
    op.execute("DELETE FROM network_discord_messages WHERE kind IN ('chat_reply', 'chat_notice')")
    op.drop_constraint("network_discord_messages_body", "network_discord_messages", type_="check")
    op.drop_constraint(
        "network_discord_messages_chat_message", "network_discord_messages", type_="check"
    )
    op.create_check_constraint(
        "network_discord_messages_chat_message",
        "network_discord_messages",
        "(kind = 'restart_summary') = (chat_message_id IS NOT NULL)",
    )
    op.drop_constraint("network_discord_messages_kind", "network_discord_messages", type_="check")
    op.create_check_constraint(
        "network_discord_messages_kind", "network_discord_messages", _check("kind", OLD_KINDS)
    )
    op.drop_column("network_discord_messages", "in_reply_to")
    op.drop_column("network_discord_messages", "body")
    op.drop_constraint("chat_messages_origin", "chat_messages", type_="check")
    op.drop_column("chat_messages", "origin")
