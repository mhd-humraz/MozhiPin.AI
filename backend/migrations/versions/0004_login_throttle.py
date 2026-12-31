"""Add durable, bounded sign-in throttling (no changes to existing user data)."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "login_throttle",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("accounts", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint("id = 1"),
        sa.CheckConstraint("failures >= 0"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade():
    op.drop_table("login_throttle")
