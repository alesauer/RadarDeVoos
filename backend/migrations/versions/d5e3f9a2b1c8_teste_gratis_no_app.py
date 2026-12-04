"""teste grátis de 7 dias contado do primeiro acesso

Revision ID: d5e3f9a2b1c8
Revises: c4d2e8f1a9b7
Create Date: 2026-12-04 14:10:00.000000

"""
import os
from datetime import datetime, timedelta, timezone

from alembic import op
import sqlalchemy as sa


revision = 'd5e3f9a2b1c8'
down_revision = 'c4d2e8f1a9b7'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('trial_ends_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('trial_expired_notified_at', sa.DateTime(timezone=True), nullable=True))
    # Contas que já existem ganham o teste completo a partir de agora.
    days = int(os.getenv("STRIPE_TRIAL_DAYS") or 7)
    ends = datetime.now(timezone.utc) + timedelta(days=days)
    op.get_bind().execute(sa.text("UPDATE users SET trial_ends_at = :ends WHERE trial_ends_at IS NULL"), {"ends": ends})


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('trial_expired_notified_at')
        batch_op.drop_column('trial_ends_at')
