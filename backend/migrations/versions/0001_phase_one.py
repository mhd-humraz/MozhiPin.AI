"""phase_one

Revision ID: 0001
Revises:
Create Date: 2026-12-29 07:47:09.799033

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.create_table(
        "users",
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("retention_days", sa.Integer(), server_default="30", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("retention_days between 1 and 365"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "logins",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        op.f("ix_logins_expires_at"), "logins", ["expires_at"], unique=False
    )
    op.create_index(op.f("ix_logins_user_id"), "logins", ["user_id"], unique=False)
    op.create_table(
        "sessions",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("request_hash", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("time_zone", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False),
        sa.Column("retention_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(), server_default="pending", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("language in ('auto','en','ml','mixed')"),
        sa.CheckConstraint("mode in ('academic','meeting')"),
        sa.CheckConstraint(
            "state in ('pending','imported','incomplete','queued','running','failed','ready')"
        ),
        sa.CheckConstraint("char_length(title) between 1 and 160"),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "owner_id"),
        sa.UniqueConstraint("owner_id", "request_id"),
    )
    op.create_index(
        "history_by_owner", "sessions", ["owner_id", "created_at"], unique=False
    )
    op.create_index(
        op.f("ix_sessions_owner_id"), "sessions", ["owner_id"], unique=False
    )
    op.create_index(
        op.f("ix_sessions_retention_until"),
        "sessions",
        ["retention_until"],
        unique=False,
    )
    op.create_table(
        "audit_events",
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("event", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), server_default="success", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_audit_events_actor_id"), "audit_events", ["actor_id"], unique=False
    )
    op.create_index(
        op.f("ix_audit_events_session_id"), "audit_events", ["session_id"], unique=False
    )
    op.create_table(
        "consent_records",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("notice_version", sa.String(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "actor_id"],
            ["sessions.id", "sessions.owner_id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id"),
    )
    op.create_table(
        "media_files",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.Uuid(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("codec", sa.String(), nullable=False),
        sa.Column("sample_rate", sa.Integer(), nullable=False),
        sa.Column("channels", sa.Integer(), nullable=False),
        sa.Column("validated", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("duration_ms between 1 and 3600000"),
        sa.CheckConstraint("size_bytes between 1 and 262144000"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(
        op.f("ix_media_files_session_id"), "media_files", ["session_id"], unique=True
    )
    op.create_table(
        "personal_notes",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("note_key", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "note_key", "version"),
    )
    op.create_index(
        op.f("ix_personal_notes_session_id"),
        "personal_notes",
        ["session_id"],
        unique=False,
    )
    op.create_table(
        "processing_jobs",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "id"),
        sa.UniqueConstraint("session_id", "request_id"),
    )
    op.create_index(
        op.f("ix_processing_jobs_session_id"),
        "processing_jobs",
        ["session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_processing_jobs_state"), "processing_jobs", ["state"], unique=False
    )
    op.create_table(
        "transcript_revisions",
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("editor_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("number >= 0"),
        sa.ForeignKeyConstraint(["editor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("session_id", "id"),
        sa.UniqueConstraint("session_id", "number"),
    )
    op.create_index(
        op.f("ix_transcript_revisions_editor_id"),
        "transcript_revisions",
        ["editor_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_transcript_revisions_session_id"),
        "transcript_revisions",
        ["session_id"],
        unique=False,
    )
    op.create_table(
        "exports",
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.Uuid(), nullable=False),
        sa.Column("format", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("format in ('pdf','docx')"),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["transcript_revisions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(
        op.f("ix_exports_expires_at"), "exports", ["expires_at"], unique=False
    )
    op.create_index(
        op.f("ix_exports_revision_id"), "exports", ["revision_id"], unique=False
    )
    op.create_table(
        "model_runs",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("input_revision", sa.Uuid(), nullable=True),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("model_version", sa.String(), nullable=False),
        sa.Column(
            "parameters", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "attempt >= 0 AND (finished_at IS NULL OR finished_at >= started_at)"
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "input_revision"],
            ["transcript_revisions.session_id", "transcript_revisions.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["session_id", "job_id"],
            ["processing_jobs.session_id", "processing_jobs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_model_runs_job_id"), "model_runs", ["job_id"], unique=False
    )
    op.create_table(
        "outputs",
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("approval", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version >= 1"),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["transcript_revisions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", "id"),
    )
    op.create_index(
        op.f("ix_outputs_revision_id"), "outputs", ["revision_id"], unique=False
    )
    op.create_table(
        "transcript_segments",
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("speaker", sa.String(), nullable=True),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("uncertain", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "position >= 0 AND start_ms >= 0 AND end_ms > start_ms AND end_ms <= 3600000"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["transcript_revisions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("revision_id", "id"),
        sa.UniqueConstraint("revision_id", "position"),
        sa.UniqueConstraint("revision_id", "source_id"),
    )
    op.create_index(
        op.f("ix_transcript_segments_revision_id"),
        "transcript_segments",
        ["revision_id"],
        unique=False,
    )
    op.create_table(
        "action_items",
        sa.Column("output_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("assignee", sa.String(), nullable=True),
        sa.Column("raw_deadline", sa.String(), nullable=True),
        sa.Column("proposed_date", sa.Date(), nullable=True),
        sa.Column("confirmed_date", sa.Date(), nullable=True),
        sa.Column("priority", sa.String(), nullable=True),
        sa.Column("progress", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("progress in ('open','in_progress','completed')"),
        sa.ForeignKeyConstraint(["output_id"], ["outputs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_action_items_output_id"), "action_items", ["output_id"], unique=True
    )
    op.create_table(
        "evidence_references",
        sa.Column("output_id", sa.Uuid(), nullable=False),
        sa.Column("segment_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["revision_id", "output_id"],
            ["outputs.revision_id", "outputs.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["revision_id", "segment_id"],
            ["transcript_segments.revision_id", "transcript_segments.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("output_id", "segment_id"),
    )
    op.create_index(
        op.f("ix_evidence_references_segment_id"),
        "evidence_references",
        ["segment_id"],
        unique=False,
    )
    op.create_table(
        "task_events",
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=False),
        sa.Column("prior_state", sa.String(), nullable=True),
        sa.Column("next_state", sa.String(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["action_items.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_task_events_actor_id"), "task_events", ["actor_id"], unique=False
    )
    op.create_index(
        op.f("ix_task_events_task_id"), "task_events", ["task_id"], unique=False
    )

    # A CHECK cannot read another table. Validate end offsets against the stored source.
    op.execute("""
    CREATE FUNCTION check_segment_duration() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM transcript_revisions AS r
            JOIN media_files AS m ON m.session_id = r.session_id
            WHERE r.id = NEW.revision_id AND NEW.end_ms <= m.duration_ms
        ) THEN RAISE EXCEPTION 'Segment outside source duration' USING ERRCODE='23514';
        END IF;
        RETURN NEW;
    END
    $$;
    """)
    op.execute("""
    CREATE TRIGGER valid_segment BEFORE INSERT OR UPDATE ON transcript_segments
    FOR EACH ROW EXECUTE FUNCTION check_segment_duration()
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP TRIGGER valid_segment ON transcript_segments")
    op.execute("DROP FUNCTION check_segment_duration()")

    op.drop_index(op.f("ix_task_events_task_id"), table_name="task_events")
    op.drop_index(op.f("ix_task_events_actor_id"), table_name="task_events")
    op.drop_table("task_events")
    op.drop_index(
        op.f("ix_evidence_references_segment_id"), table_name="evidence_references"
    )
    op.drop_table("evidence_references")
    op.drop_index(op.f("ix_action_items_output_id"), table_name="action_items")
    op.drop_table("action_items")
    op.drop_index(
        op.f("ix_transcript_segments_revision_id"), table_name="transcript_segments"
    )
    op.drop_table("transcript_segments")
    op.drop_index(op.f("ix_outputs_revision_id"), table_name="outputs")
    op.drop_table("outputs")
    op.drop_index(op.f("ix_model_runs_job_id"), table_name="model_runs")
    op.drop_table("model_runs")
    op.drop_index(op.f("ix_exports_revision_id"), table_name="exports")
    op.drop_index(op.f("ix_exports_expires_at"), table_name="exports")
    op.drop_table("exports")
    op.drop_index(
        op.f("ix_transcript_revisions_session_id"), table_name="transcript_revisions"
    )
    op.drop_index(
        op.f("ix_transcript_revisions_editor_id"), table_name="transcript_revisions"
    )
    op.drop_table("transcript_revisions")
    op.drop_index(op.f("ix_processing_jobs_state"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_session_id"), table_name="processing_jobs")
    op.drop_table("processing_jobs")
    op.drop_index(op.f("ix_personal_notes_session_id"), table_name="personal_notes")
    op.drop_table("personal_notes")
    op.drop_index(op.f("ix_media_files_session_id"), table_name="media_files")
    op.drop_table("media_files")
    op.drop_table("consent_records")
    op.drop_index(op.f("ix_audit_events_session_id"), table_name="audit_events")
    op.drop_index(op.f("ix_audit_events_actor_id"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index(op.f("ix_sessions_retention_until"), table_name="sessions")
    op.drop_index(op.f("ix_sessions_owner_id"), table_name="sessions")
    op.drop_index("history_by_owner", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(op.f("ix_logins_user_id"), table_name="logins")
    op.drop_index(op.f("ix_logins_expires_at"), table_name="logins")
    op.drop_table("logins")
    op.drop_table("users")
