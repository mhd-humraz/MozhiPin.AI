"""Prevent retries from restoring a recently deleted session."""

from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "session_request_fences",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index(
        "ix_session_request_fences_expires_at", "session_request_fences", ["expires_at"]
    )


def downgrade():
    op.drop_index(
        "ix_session_request_fences_expires_at", table_name="session_request_fences"
    )
    op.drop_table("session_request_fences")
