"""add session opening level

Revision ID: 7d41c9a2b6e8
Revises: 3c8e5f0a1b2d
Create Date: 2026-12-21 16:20:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7d41c9a2b6e8"
down_revision: str | Sequence[str] | None = "3c8e5f0a1b2d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("session", sa.Column("opening_level", sa.Integer(), nullable=True))
    # Old rows predate the split; difficulty is the only level they recorded.
    op.execute("UPDATE session SET opening_level = difficulty WHERE opening_level IS NULL")


def downgrade() -> None:
    op.drop_column("session", "opening_level")
