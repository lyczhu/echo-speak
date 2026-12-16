"""add hint columns and assisted turns

Revision ID: 2b7f4d9c1e33
Revises: 559746354586
Create Date: 2026-12-16 17:40:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "2b7f4d9c1e33"
down_revision: str | Sequence[str] | None = "559746354586"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("session", sa.Column("question_zh", sa.String(), nullable=True))
    op.add_column("session", sa.Column("model_answer", sa.String(), nullable=True))
    op.add_column(
        "turn", sa.Column("assisted", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("turn", "assisted")
    op.drop_column("session", "model_answer")
    op.drop_column("session", "question_zh")
