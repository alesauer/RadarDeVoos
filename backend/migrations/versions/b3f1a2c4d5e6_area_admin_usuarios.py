"""área admin: último acesso, bloqueio, limite por usuário, configurações, auditoria e cliques

Revision ID: b3f1a2c4d5e6
Revises: 7b652c546ecb
Create Date: 2026-12-03 19:45:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'b3f1a2c4d5e6'
down_revision = '7b652c546ecb'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('is_blocked', sa.Boolean(), server_default='false', nullable=False))
        batch_op.add_column(sa.Column('blocked_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('blocked_reason', sa.String(length=300), nullable=True))
        batch_op.add_column(sa.Column('max_active_radars', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_users_last_seen_at'), ['last_seen_at'], unique=False)
    # Quem já entrou antes desta versão: o último login vira o último acesso.
    op.execute("UPDATE users SET last_seen_at = last_login_at WHERE last_seen_at IS NULL")

    op.create_table(
        'user_activity_days',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('day', sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'day', name='uq_user_activity_day'),
    )
    with op.batch_alter_table('user_activity_days', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_user_activity_days_day'), ['day'], unique=False)
        batch_op.create_index(batch_op.f('ix_user_activity_days_user_id'), ['user_id'], unique=False)

    op.create_table(
        'app_settings',
        sa.Column('key', sa.String(length=80), nullable=False),
        sa.Column('value', sa.JSON(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_by', sa.String(length=320), nullable=True),
        sa.PrimaryKeyConstraint('key'),
    )

    op.create_table(
        'admin_audit_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('admin_id', sa.Integer(), nullable=True),
        sa.Column('admin_email', sa.String(length=320), nullable=False),
        sa.Column('action', sa.String(length=40), nullable=False),
        sa.Column('target_user_id', sa.Integer(), nullable=True),
        sa.Column('target_label', sa.String(length=320), nullable=True),
        sa.Column('detail', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['admin_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('admin_audit_logs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_action'), ['action'], unique=False)
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_admin_id'), ['admin_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_created_at'), ['created_at'], unique=False)
        batch_op.create_index(batch_op.f('ix_admin_audit_logs_target_user_id'), ['target_user_id'], unique=False)

    op.create_table(
        'tracked_links',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('token', sa.String(length=32), nullable=False),
        sa.Column('url', sa.Text(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('radar_id', sa.Integer(), nullable=True),
        sa.Column('run_id', sa.Integer(), nullable=True),
        sa.Column('opportunity_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('clicks', sa.Integer(), server_default='0', nullable=False),
        sa.Column('first_clicked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_clicked_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['radar_id'], ['radars.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['run_id'], ['radar_runs.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['opportunity_id'], ['opportunities.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('tracked_links', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_tracked_links_token'), ['token'], unique=True)
        batch_op.create_index(batch_op.f('ix_tracked_links_user_id'), ['user_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_tracked_links_radar_id'), ['radar_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_tracked_links_created_at'), ['created_at'], unique=False)


def downgrade():
    op.drop_table('tracked_links')
    op.drop_table('admin_audit_logs')
    op.drop_table('app_settings')
    op.drop_table('user_activity_days')
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_users_last_seen_at'))
        batch_op.drop_column('max_active_radars')
        batch_op.drop_column('blocked_reason')
        batch_op.drop_column('blocked_at')
        batch_op.drop_column('is_blocked')
        batch_op.drop_column('last_seen_at')
