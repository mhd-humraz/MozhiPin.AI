"""evidence_review

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-31 04:41:36.070303

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "drafts",
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("edition", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("stamp", sa.Integer(), server_default="1", nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column(
            "parameters",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("lease", sa.Uuid(), nullable=True),
        sa.Column(
            "due",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("attempt", sa.Integer(), server_default="0", nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("state in ('queued','running','ready','failed','stale')"),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["transcript_revisions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", "edition"),
        sa.UniqueConstraint("revision_id", "id"),
        sa.UniqueConstraint("revision_id", "request_id"),
    )
    op.create_index(op.f("ix_drafts_due"), "drafts", ["due"], unique=False)
    op.create_index(
        op.f("ix_drafts_revision_id"), "drafts", ["revision_id"], unique=False
    )
    op.create_index(
        "one_ready_draft",
        "drafts",
        ["revision_id"],
        unique=True,
        postgresql_where=sa.text("state = 'ready'"),
    )
    op.add_column("outputs", sa.Column("draft_id", sa.Uuid(), nullable=True))
    op.add_column(
        "outputs",
        sa.Column(
            "validation", sa.String(), server_default="unchecked", nullable=False
        ),
    )
    op.add_column(
        "outputs",
        sa.Column(
            "details",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )
    op.create_index(op.f("ix_outputs_draft_id"), "outputs", ["draft_id"], unique=False)
    op.create_foreign_key(
        "fk_output_draft",
        "outputs",
        "drafts",
        ["revision_id", "draft_id"],
        ["revision_id", "id"],
        ondelete="CASCADE",
    )
    op.add_column(
        "task_events",
        sa.Column(
            "changes",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("task_events", "changes")
    op.drop_constraint("fk_output_draft", "outputs", type_="foreignkey")
    op.drop_index(op.f("ix_outputs_draft_id"), table_name="outputs")
    op.drop_column("outputs", "details")
    op.drop_column("outputs", "validation")
    op.drop_column("outputs", "draft_id")
    op.drop_index(
        "one_ready_draft",
        table_name="drafts",
        postgresql_where=sa.text("state = 'ready'"),
    )
    op.drop_index(op.f("ix_drafts_revision_id"), table_name="drafts")
    op.drop_index(op.f("ix_drafts_due"), table_name="drafts")
    op.drop_table("drafts")
