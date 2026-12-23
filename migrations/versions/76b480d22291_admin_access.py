"""Delegated Telegram operators and time-window reports."""

import sqlalchemy as sa
from alembic import op

revision = "76b480d22291"
down_revision = "224d4d63fb98"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admin_grants",
        sa.Column(
            "uid",
            sa.BigInteger(),
            sa.ForeignKey("users.id"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("role", sa.String(24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_events_kind_created", "events", ["kind", "created"])


def downgrade():
    op.drop_index("ix_events_kind_created", table_name="events")
    op.drop_table("admin_grants")
