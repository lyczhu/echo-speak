"""add chat extension and manual hint counters

Revision ID: b7c2e91f4a10
Revises: f1a2b3c4d5e6
Create Date: 2027-01-01 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7c2e91f4a10"
down_revision: str | Sequence[str] | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "chat_session",
        sa.Column("extended", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "chat_session",
        sa.Column("hint_used", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("chat_session", "hint_used")
    op.drop_column("chat_session", "extended")
