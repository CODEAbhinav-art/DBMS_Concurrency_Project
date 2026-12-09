"""add_admin_role_to_users

Revision ID: 941cd4f2f500
Revises: 4e21f5e477fd
Create Date: 2026-12-08 21:43:57.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "941cd4f2f500"
down_revision: Union[str, Sequence[str], None] = "4e21f5e477fd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Allow ADMIN role on users while preserving CUSTOMER and OPERATOR."""
    op.drop_constraint("ck_user_role", "users", type_="check")
    op.create_check_constraint(
        "ck_user_role",
        "users",
        "role IN ('CUSTOMER', 'OPERATOR', 'ADMIN')",
    )


def downgrade() -> None:
    """Revert ck_user_role to CUSTOMER and OPERATOR."""
    op.execute("UPDATE users SET role = 'OPERATOR' WHERE role = 'ADMIN'")
    op.drop_constraint("ck_user_role", "users", type_="check")
    op.create_check_constraint(
        "ck_user_role",
        "users",
        "role IN ('CUSTOMER', 'OPERATOR')",
    )
