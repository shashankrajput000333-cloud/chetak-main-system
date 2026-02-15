"""Add users table for authentication and authorization.

Stores user credentials (hashed), roles, and trading PIN hashes.
Passwords and PINs are NEVER stored in plaintext.

Revision ID: 008
Revises: 007
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

revision: str = "008"
down_revision: Union[str, None] = "007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id                  SERIAL PRIMARY KEY,
            user_id             VARCHAR(128)     NOT NULL,
            username            VARCHAR(128)     NOT NULL,
            email               VARCHAR(256)     NOT NULL,
            role                VARCHAR(32)      NOT NULL DEFAULT 'trader',
            hashed_password     VARCHAR(512)     NOT NULL DEFAULT '',
            trading_pin_hash    VARCHAR(512)     NOT NULL DEFAULT '',
            created_at          BIGINT           NOT NULL DEFAULT (EXTRACT(EPOCH FROM NOW()) * 1000)::BIGINT,

            CONSTRAINT uq_users_user_id    UNIQUE (user_id),
            CONSTRAINT uq_users_username   UNIQUE (username),
            CONSTRAINT uq_users_email      UNIQUE (email),
            CONSTRAINT chk_users_role      CHECK (role IN ('admin', 'trader', 'viewer'))
        );

        -- Auth lookup (hot path: every request)
        CREATE INDEX idx_users_username ON users(username);
        -- User management
        CREATE INDEX idx_users_role ON users(role);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS users CASCADE;")
