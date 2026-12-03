"""assinatura do plano Pro pelo Stripe

Revision ID: c4d2e8f1a9b7
Revises: b3f1a2c4d5e6
Create Date: 2026-12-03 22:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'c4d2e8f1a9b7'
down_revision = 'b3f1a2c4d5e6'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('stripe_customer_id', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('stripe_subscription_id', sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column('subscription_status', sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column('subscription_current_period_end', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('subscription_cancel_at_period_end', sa.Boolean(),
                                      server_default='false', nullable=False))
        batch_op.add_column(sa.Column('subscription_updated_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.create_index(batch_op.f('ix_users_stripe_customer_id'), ['stripe_customer_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_users_stripe_subscription_id'), ['stripe_subscription_id'], unique=False)


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_stripe_subscription_id'))
        batch_op.drop_index(batch_op.f('ix_users_stripe_customer_id'))
        batch_op.drop_column('subscription_updated_at')
        batch_op.drop_column('subscription_cancel_at_period_end')
        batch_op.drop_column('subscription_current_period_end')
        batch_op.drop_column('subscription_status')
        batch_op.drop_column('stripe_subscription_id')
        batch_op.drop_column('stripe_customer_id')
