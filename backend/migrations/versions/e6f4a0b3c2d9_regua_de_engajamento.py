"""régua de engajamento: regras, templates e registro dos envios

Revision ID: e6f4a0b3c2d9
Revises: e6f4a1b2c3d9
Create Date: 2026-12-04 15:10:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'e6f4a0b3c2d9'
down_revision = 'e6f4a1b2c3d9'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'message_templates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('subject', sa.String(length=300), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_by', sa.String(length=320), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'engagement_rules',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('trigger', sa.String(length=30), nullable=False),
        sa.Column('enabled', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('delay_hours', sa.Integer(), nullable=False),
        sa.Column('repeat_every_hours', sa.Integer(), nullable=True),
        sa.Column('max_sends', sa.Integer(), nullable=False),
        sa.Column('max_age_hours', sa.Integer(), nullable=True),
        sa.Column('channel', sa.String(length=20), nullable=False),
        sa.Column('send_hour_start', sa.Integer(), nullable=False),
        sa.Column('send_hour_end', sa.Integer(), nullable=False),
        sa.Column('template_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_by', sa.String(length=320), nullable=True),
        sa.Column('enabled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['template_id'], ['message_templates.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('engagement_rules', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_engagement_rules_trigger'), ['trigger'], unique=False)
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.add_column(sa.Column('engagement_rule_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_notifications_engagement_rule_id'), ['engagement_rule_id'], unique=False)
        batch_op.create_foreign_key('fk_notifications_engagement_rule_id', 'engagement_rules',
                                    ['engagement_rule_id'], ['id'], ondelete='SET NULL')


def downgrade():
    with op.batch_alter_table('notifications', schema=None) as batch_op:
        batch_op.drop_constraint('fk_notifications_engagement_rule_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_notifications_engagement_rule_id'))
        batch_op.drop_column('engagement_rule_id')
    with op.batch_alter_table('engagement_rules', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_engagement_rules_trigger'))
    op.drop_table('engagement_rules')
    op.drop_table('message_templates')
