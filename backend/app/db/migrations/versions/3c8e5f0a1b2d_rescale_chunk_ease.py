"""rescale chunk ease to hundredths

Revision ID: 3c8e5f0a1b2d
Revises: 2b7f4d9c1e33
Create Date: 2026-12-17 23:30:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "3c8e5f0a1b2d"
down_revision: str | Sequence[str] | None = "2b7f4d9c1e33"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Older rows were written with a thousandths conversion and are clamped at 1300.
    # The current column stores hundredths, so those rows reset to the default 2.50.
    op.execute("UPDATE chunk SET ef = 250 WHERE ef >= 1000")


def downgrade() -> None:
    op.execute("UPDATE chunk SET ef = ef * 10")
