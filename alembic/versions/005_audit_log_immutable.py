"""Make audit_log table append-only for SEBI compliance.

Creates a trigger that prevents UPDATE and DELETE operations on the
audit_log table, ensuring tamper-resistant regulatory audit trail.

Revision ID: 005
Revises: 004
Create Date: 2026-02-14
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "005"
down_revision: Union[str, None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        -- Function that raises an exception on any UPDATE or DELETE attempt,
        -- making the audit_log table effectively append-only.
        CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'audit_log is append-only: UPDATE and DELETE are prohibited for regulatory compliance';
        END;
        $$ LANGUAGE plpgsql;

        -- Attach trigger BEFORE UPDATE or DELETE on audit_log
        CREATE TRIGGER audit_log_immutable
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW
            EXECUTE FUNCTION prevent_audit_log_modification();
    """)


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER IF EXISTS audit_log_immutable ON audit_log;
        DROP FUNCTION IF EXISTS prevent_audit_log_modification();
    """)
