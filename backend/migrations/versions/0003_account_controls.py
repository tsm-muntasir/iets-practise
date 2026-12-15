"""account controls: allow the cancel-deletion token purpose

Revision ID: 0003_account_controls
Revises: 0002_plans
Create Date: 2026-12-15
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_account_controls"
down_revision: str | None = "0002_plans"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_auth_tokens_purpose_valid", "auth_tokens", type_="check")
    op.create_check_constraint(
        "ck_auth_tokens_purpose_valid",
        "auth_tokens",
        "purpose IN ('verify_email', 'reset_password', 'cancel_deletion')",
    )


def downgrade() -> None:
    op.execute("DELETE FROM auth_tokens WHERE purpose = 'cancel_deletion'")
    op.drop_constraint("ck_auth_tokens_purpose_valid", "auth_tokens", type_="check")
    op.create_check_constraint(
        "ck_auth_tokens_purpose_valid", "auth_tokens", "purpose IN ('verify_email', 'reset_password')"
    )
