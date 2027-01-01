"""add chat tables and scenario goal points

Revision ID: f1a2b3c4d5e6
Revises: 9a3e7c1d5a21
Create Date: 2026-12-27 11:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e6"
down_revision: str | Sequence[str] | None = "9a3e7c1d5a21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scenario", sa.Column("goal_points", sa.JSON(), nullable=False, server_default="[]")
    )
    op.create_table(
        "chat_session",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("scenario_slug", sa.String(), nullable=True),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("rate", sa.Float(), nullable=False),
        sa.Column("goal_points", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("soft_limit_sec", sa.Integer(), nullable=False),
        sa.Column("hard_limit_sec", sa.Integer(), nullable=False),
        sa.Column("turn_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("spoken_ms", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("confusion_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("review_status", sa.String(), nullable=False, server_default="none"),
        sa.Column("review_json", sa.JSON(), nullable=True),
        sa.Column("opened_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("ends_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "chat_turn",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), sa.ForeignKey("chat_session.id"), nullable=False),
        sa.Column("idx", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("utterance_id", sa.String(), nullable=True),
        sa.Column("audio_path", sa.String(), nullable=True),
        sa.Column("audio_ms", sa.Integer(), nullable=True),
        sa.Column("transcript", sa.String(), nullable=True),
        sa.Column("transcript_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reply", sa.String(), nullable=True),
        sa.Column("hint", sa.JSON(), nullable=True),
        sa.Column("asr_conf", sa.Float(), nullable=True),
        sa.Column("interrupted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_version", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_chat_turn_session_id", "chat_turn", ["session_id"])
    op.create_index("ix_chat_turn_utterance_id", "chat_turn", ["utterance_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_turn_utterance_id", table_name="chat_turn")
    op.drop_index("ix_chat_turn_session_id", table_name="chat_turn")
    op.drop_table("chat_turn")
    op.drop_table("chat_session")
    op.drop_column("scenario", "goal_points")
