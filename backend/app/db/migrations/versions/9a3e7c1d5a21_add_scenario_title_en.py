"""add scenario english title

Revision ID: 9a3e7c1d5a21
Revises: 7d41c9a2b6e8
Create Date: 2026-12-21 16:40:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9a3e7c1d5a21"
down_revision: str | Sequence[str] | None = "7d41c9a2b6e8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("scenario", sa.Column("title_en", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("scenario", "title_en")
