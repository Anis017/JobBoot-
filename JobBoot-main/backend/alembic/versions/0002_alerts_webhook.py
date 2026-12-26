"""add instant alert channels to candidate_profiles

Revision ID: 0002_alerts_webhook
Revises: 0001_initial
Create Date: 2026-12-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002_alerts_webhook"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("candidate_profiles"):
        return
    cols = {c["name"] for c in inspector.get_columns("candidate_profiles")}
    if "instant_alerts_enabled" not in cols:
        op.add_column(
            "candidate_profiles",
            sa.Column("instant_alerts_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        )
    if "alert_min_score" not in cols:
        op.add_column(
            "candidate_profiles",
            sa.Column("alert_min_score", sa.Integer(), nullable=False, server_default="80"),
        )
    if "alert_webhook_url" not in cols:
        op.add_column(
            "candidate_profiles",
            sa.Column("alert_webhook_url", sa.String(length=512), nullable=False, server_default=""),
        )
    if "telegram_chat_id" not in cols:
        op.add_column(
            "candidate_profiles",
            sa.Column("telegram_chat_id", sa.String(length=64), nullable=False, server_default=""),
        )


def downgrade() -> None:
    op.drop_column("candidate_profiles", "telegram_chat_id")
    op.drop_column("candidate_profiles", "alert_webhook_url")
    op.drop_column("candidate_profiles", "alert_min_score")
    op.drop_column("candidate_profiles", "instant_alerts_enabled")
