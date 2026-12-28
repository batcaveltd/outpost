"""The WiFi network each hardware address is on, read from the UniFi controller.

- `network_addresses.ssid`: the network it was on when it last answered; null when it was
  not a WiFi client, or no controller is set up.
- `network_monitor_state.wifi_read_at`: when the controller was last read; null means never.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("network_addresses", sa.Column("ssid", sa.String(32)))
    op.add_column("network_monitor_state", sa.Column("wifi_read_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("network_monitor_state", "wifi_read_at")
    op.drop_column("network_addresses", "ssid")
