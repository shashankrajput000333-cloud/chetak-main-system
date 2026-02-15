"""Add audit_log table for compliance.

Revision ID: 001
Revises: None
Create Date: 2025-06-15
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id              BIGSERIAL PRIMARY KEY,
            action          VARCHAR(64) NOT NULL,
            user_id         INTEGER,
            username        VARCHAR(128),
            ip_address      VARCHAR(45),
            resource_type   VARCHAR(64),
            resource_id     VARCHAR(256),
            old_value       JSONB,
            new_value       JSONB,
            result          VARCHAR(32) DEFAULT 'success',
            details         TEXT,
            request_id      VARCHAR(64),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );

        CREATE INDEX idx_audit_log_action ON audit_log(action);
        CREATE INDEX idx_audit_log_user_id ON audit_log(user_id);
        CREATE INDEX idx_audit_log_created_at ON audit_log(created_at DESC);
        CREATE INDEX idx_audit_log_resource ON audit_log(resource_type, resource_id);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS audit_log CASCADE;")
