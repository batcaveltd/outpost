"""The Discord connection (PLAN-0002 work order A).

`network_discord_connection` holds at most one row: the bot token that is the connection
secret, the server and channel, the linked account, and the one-time code that links it.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_discord_connection",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("singleton", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("bot_token", sa.Text(), nullable=False),
        sa.Column("token_saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("server_id", sa.String(32), nullable=True),
        sa.Column("server_name", sa.String(100), nullable=True),
        sa.Column("channel_id", sa.String(32), nullable=True),
        sa.Column("channel_name", sa.String(100), nullable=True),
        sa.Column("web_url", sa.String(2048), nullable=True),
        sa.Column("account_id", sa.String(32), nullable=True),
        sa.Column("account_name", sa.String(100), nullable=True),
        sa.Column("link_code", sa.String(16), nullable=True),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("singleton", name="network_discord_connection_singleton_true"),
        sa.UniqueConstraint("singleton", name="network_discord_connection_singleton_key"),
        sa.CheckConstraint(
            "(server_id IS NULL) = (server_name IS NULL)",
            name="network_discord_connection_server_named",
        ),
        sa.CheckConstraint(
            "(channel_id IS NULL) = (channel_name IS NULL)"
            " AND (channel_id IS NULL) = (web_url IS NULL)"
            " AND (channel_id IS NULL OR server_id IS NOT NULL)",
            name="network_discord_connection_channel_in_server",
        ),
        sa.CheckConstraint(
            "(account_id IS NULL) = (account_name IS NULL)"
            " AND (account_id IS NULL) = (connected_at IS NULL)"
            " AND (account_id IS NULL OR channel_id IS NOT NULL)",
            name="network_discord_connection_account_after_channel",
        ),
    )


def downgrade() -> None:
    op.drop_table("network_discord_connection")
