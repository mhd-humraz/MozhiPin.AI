"""PostgreSQL schema. Composite references keep evidence within a single revision."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint as Check
from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    func,
    text,
)
from sqlalchemy import ForeignKeyConstraint as Reference
from sqlalchemy import UniqueConstraint as Unique
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    relationship,
)
from sqlalchemy.orm import mapped_column as column


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class Record(Base):
    __abstract__ = True
    id: Mapped[UUID] = column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = column(server_default=func.now())


def link(target, **kwargs):
    return column(ForeignKey(target + ".id", ondelete="CASCADE"), index=True, **kwargs)


class User(Record):
    __tablename__ = "users"
    username: Mapped[str] = column(unique=True)
    password_hash: Mapped[str]
    retention_days: Mapped[int] = column(server_default="30")
    sessions: Mapped[list["Session"]] = relationship(
        back_populates="owner", passive_deletes="all"
    )
    __table_args__ = (Check("retention_days between 1 and 365"),)


class Login(Record):
    __tablename__ = "logins"
    user_id: Mapped[UUID] = link("users")
    token_hash: Mapped[str] = column(unique=True)
    expires_at: Mapped[datetime] = column(index=True)
    user: Mapped[User] = relationship()


class LoginThrottle(Base):
    """One bounded, database-backed login failure window for the local service."""

    __tablename__ = "login_throttle"
    id: Mapped[int] = column(primary_key=True, autoincrement=False)
    expires_at: Mapped[datetime]
    failures: Mapped[int]
    accounts: Mapped[dict] = column(JSONB)
    __table_args__ = (Check("id = 1"), Check("failures >= 0"))


class SessionRequestFence(Base):
    """Short-lived opaque idempotency tombstone; no recording or owner fields."""

    __tablename__ = "session_request_fences"
    key: Mapped[str] = column(primary_key=True)
    expires_at: Mapped[datetime] = column(index=True)


class Session(Record):
    __tablename__ = "sessions"
    owner_id: Mapped[UUID] = link("users")
    owner: Mapped[User] = relationship(back_populates="sessions")
    request_id: Mapped[UUID]
    request_hash: Mapped[str]
    source_host: Mapped[str | None]
    interrupted: Mapped[bool] = column(server_default="false")
    title: Mapped[str]
    mode: Mapped[str]
    recorded_at: Mapped[datetime]
    time_zone: Mapped[str]
    language: Mapped[str]
    retention_until: Mapped[datetime] = column(index=True)
    state: Mapped[str] = column(server_default="pending")
    media: Mapped["Media | None"] = relationship(passive_deletes="all")
    consent: Mapped["Consent"] = relationship(passive_deletes="all")
    __table_args__ = (
        Unique("owner_id", "request_id"),
        Unique("id", "owner_id"),
        Index("history_by_owner", "owner_id", "created_at"),
        Check("mode in ('academic','meeting')"),
        Check("language in ('auto','en','ml','mixed')"),
        Check("char_length(title) between 1 and 160"),
        Check(
            "state in ('pending','imported','incomplete','queued','running','failed','ready')"
        ),
    )


class Consent(Record):
    __tablename__ = "consent_records"
    session_id: Mapped[UUID] = column(unique=True)
    actor_id: Mapped[UUID]
    notice_version: Mapped[str]
    source: Mapped[str]
    __table_args__ = (
        Reference(
            ["session_id", "actor_id"],
            ["sessions.id", "sessions.owner_id"],
            ondelete="CASCADE",
        ),
    )


class Media(Record):
    __tablename__ = "media_files"
    session_id: Mapped[UUID] = link("sessions", unique=True)
    storage_key: Mapped[UUID] = column(unique=True)
    sha256: Mapped[str]
    size_bytes: Mapped[int]
    duration_ms: Mapped[int]
    format: Mapped[str]
    codec: Mapped[str]
    sample_rate: Mapped[int]
    channels: Mapped[int]
    validated: Mapped[bool]
    __table_args__ = (
        Check("duration_ms between 1 and 3600000"),
        Check("size_bytes between 1 and 262144000"),
    )


class Revision(Record):
    __tablename__ = "transcript_revisions"
    session_id: Mapped[UUID] = link("sessions")
    number: Mapped[int]
    editor_id: Mapped[UUID | None] = link("users")
    __table_args__ = (
        Unique("session_id", "number"),
        Check("number >= 0"),
        Unique("session_id", "id"),
    )


class Segment(Record):
    __tablename__ = "transcript_segments"
    revision_id: Mapped[UUID] = link("transcript_revisions")
    source_id: Mapped[UUID]
    position: Mapped[int]
    start_ms: Mapped[int]
    end_ms: Mapped[int]
    speaker: Mapped[str | None]
    text: Mapped[str]
    uncertain: Mapped[bool]
    recognition: Mapped[dict] = column(JSONB, server_default="{}")
    __table_args__ = (
        Unique("revision_id", "id"),
        Unique("revision_id", "position"),
        Unique("revision_id", "source_id"),
        Check(
            "position >= 0 AND start_ms >= 0 AND end_ms > start_ms AND end_ms <= 3600000"
        ),
    )


class Output(Record):
    __tablename__ = "outputs"
    revision_id: Mapped[UUID] = link("transcript_revisions")
    kind: Mapped[str]
    body: Mapped[str]
    version: Mapped[int]
    approval: Mapped[str]
    draft_id: Mapped[UUID | None] = column(index=True)
    validation: Mapped[str] = column(server_default="unchecked")
    details: Mapped[dict] = column(JSONB, server_default="{}")
    __table_args__ = (
        Unique("revision_id", "id"),
        Check("version >= 1"),
        Reference(
            ["revision_id", "draft_id"],
            ["drafts.revision_id", "drafts.id"],
            name="fk_output_draft",
            ondelete="CASCADE",
        ),
    )


class Evidence(Base):
    __tablename__ = "evidence_references"
    output_id: Mapped[UUID] = column(primary_key=True)
    segment_id: Mapped[UUID] = column(primary_key=True, index=True)
    revision_id: Mapped[UUID]
    __table_args__ = (
        Reference(
            ["revision_id", "output_id"],
            ["outputs.revision_id", "outputs.id"],
            ondelete="CASCADE",
        ),
        Reference(
            ["revision_id", "segment_id"],
            ["transcript_segments.revision_id", "transcript_segments.id"],
            ondelete="CASCADE",
        ),
    )


class ActionItem(Record):
    __tablename__ = "action_items"
    output_id: Mapped[UUID] = link("outputs", unique=True)
    title: Mapped[str]
    description: Mapped[str | None]
    assignee: Mapped[str | None]
    raw_deadline: Mapped[str | None]
    proposed_date: Mapped[date | None]
    confirmed_date: Mapped[date | None]
    priority: Mapped[str | None]
    progress: Mapped[str]
    __table_args__ = (Check("progress in ('open','in_progress','completed')"),)


class TaskEvent(Record):
    __tablename__ = "task_events"
    task_id: Mapped[UUID] = link("action_items")
    actor_id: Mapped[UUID] = link("users")
    prior_state: Mapped[str | None]
    next_state: Mapped[str]
    changes: Mapped[dict] = column(JSONB, server_default="{}")


class Note(Record):
    __tablename__ = "personal_notes"
    session_id: Mapped[UUID] = link("sessions")
    note_key: Mapped[UUID]
    version: Mapped[int]
    body: Mapped[str]
    __table_args__ = (
        Unique("session_id", "note_key", "version"),
        Check("version >= 1"),
    )


class Export(Record):
    __tablename__ = "exports"
    revision_id: Mapped[UUID] = link("transcript_revisions")
    storage_key: Mapped[UUID] = column(unique=True)
    format: Mapped[str]
    expires_at: Mapped[datetime] = column(index=True)
    __table_args__ = (Check("format in ('pdf','docx')"),)


class Job(Record):
    __tablename__ = "processing_jobs"
    session_id: Mapped[UUID] = link("sessions")
    request_id: Mapped[UUID]
    stage: Mapped[str]
    state: Mapped[str] = column(index=True)
    progress: Mapped[int] = column(server_default="0")
    attempt: Mapped[int] = column(server_default="0")
    error: Mapped[str | None]
    lease: Mapped[UUID | None]
    due: Mapped[datetime] = column(server_default=func.now(), index=True)
    checkpoint: Mapped[dict] = column(JSONB, server_default="{}")
    __table_args__ = (
        Unique("session_id", "request_id"),
        Unique("session_id", "id"),
        Unique("session_id", name="one_transcription"),
        Check("progress BETWEEN 0 AND 100", name="job_progress"),
    )


class ModelRun(Record):
    __tablename__ = "model_runs"
    job_id: Mapped[UUID] = column(index=True)
    session_id: Mapped[UUID]
    input_revision: Mapped[UUID | None]
    stage: Mapped[str]
    model_version: Mapped[str]
    parameters: Mapped[dict] = column(JSONB)
    attempt: Mapped[int]
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    status: Mapped[str]
    __table_args__ = (
        Reference(
            ["session_id", "job_id"],
            ["processing_jobs.session_id", "processing_jobs.id"],
            ondelete="CASCADE",
        ),
        Reference(
            ["session_id", "input_revision"],
            ["transcript_revisions.session_id", "transcript_revisions.id"],
            ondelete="CASCADE",
        ),
        Check("attempt >= 0 AND (finished_at IS NULL OR finished_at >= started_at)"),
    )


class Audit(Record):
    __tablename__ = "audit_events"
    actor_id: Mapped[UUID] = link("users")
    session_id: Mapped[UUID | None] = column(
        ForeignKey("sessions.id", ondelete="SET NULL"), index=True
    )
    event: Mapped[str]
    outcome: Mapped[str] = column(server_default="success")


class Draft(Record):
    """One generation attempt group. Only a complete, current edition is editable."""

    __tablename__ = "drafts"
    revision_id: Mapped[UUID] = link("transcript_revisions")
    request_id: Mapped[UUID]
    edition: Mapped[int]
    state: Mapped[str]
    stamp: Mapped[int] = column(server_default="1")
    model: Mapped[str]
    parameters: Mapped[dict] = column(JSONB, server_default="{}")
    error: Mapped[str | None]
    lease: Mapped[UUID | None]
    due: Mapped[datetime] = column(server_default=func.now(), index=True)
    attempt: Mapped[int] = column(server_default="0")
    finished_at: Mapped[datetime | None]
    __table_args__ = (
        Unique("revision_id", "request_id"),
        Unique("revision_id", "edition"),
        Unique("revision_id", "id"),
        Check("state in ('queued','running','ready','failed','stale')"),
        Index(
            "one_ready_draft",
            "revision_id",
            unique=True,
            postgresql_where=text("state = 'ready'"),
        ),
    )
