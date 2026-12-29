from uuid import UUID

from fastapi import APIRouter
from pydantic import ConfigDict, Field
from sqlalchemy import select, update

from ..errors import Problem, missing
from ..models import Audit, Output, Revision, Segment
from ..schemas import Input
from ..services.auth import DB, Auth
from .sessions import owned

router = APIRouter()


class Edit(Input):
    model_config = ConfigDict(
        str_strip_whitespace=True, extra="forbid", str_max_length=5000
    )
    expected_revision: UUID
    text: str = Field(min_length=1, pattern=r"^[^\x00]+$")
    speaker: str = Field(
        default="Unknown", min_length=1, max_length=100, pattern=r"^[^\x00]+$"
    )


def revisions(db, sid):
    return list(
        db.scalars(
            select(Revision)
            .where(Revision.session_id == sid)
            .order_by(Revision.number.desc())
        )
    )


def segments(db, revision):
    return list(
        db.scalars(
            select(Segment)
            .where(Segment.revision_id == revision)
            .order_by(Segment.position)
        )
    )


@router.get("/sessions/{sid}/transcript")
def transcript(sid: UUID, auth: Auth, db: DB, revision: UUID | None = None):
    owned(db, auth.user_id, sid)
    history = revisions(db, sid)
    if not history:
        raise missing()
    selected = (
        next((r for r in history if r.id == revision), None) if revision else history[0]
    )
    if not selected:
        raise missing()
    original = {s.source_id: s for s in segments(db, history[-1].id)}
    result = dict(
        session_id=sid,
        revision_id=selected.id,
        number=selected.number,
        history=[
            dict(id=r.id, number=r.number, created_at=r.created_at) for r in history
        ],
        segments=[
            dict(
                id=s.id,
                source_id=s.source_id,
                session_id=sid,
                revision_id=s.revision_id,
                start_ms=s.start_ms,
                end_ms=s.end_ms,
                text=s.text,
                original=original[s.source_id].text,
                speaker=s.speaker or "Unknown",
                uncertain=s.uncertain,
                recognition=s.recognition,
            )
            for s in segments(db, selected.id)
        ],
    )
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event="read_transcript"))
    db.commit()
    return result


@router.patch("/segments/{segment_id}")
def edit(segment_id: UUID, body: Edit, auth: Auth, db: DB):
    sid = db.scalar(
        select(Revision.session_id).join(Segment).where(Segment.id == segment_id)
    )
    if not sid:
        raise missing()
    owned(db, auth.user_id, sid, True)
    latest = revisions(db, sid)[0]
    rows = segments(db, latest.id)
    if body.expected_revision != latest.id or not any(s.id == segment_id for s in rows):
        raise Problem(
            409,
            "stale",
            "A newer revision exists. Reload the latest transcript before editing.",
        )
    revision = Revision(
        session_id=sid, number=latest.number + 1, editor_id=auth.user_id
    )
    db.add(revision)
    db.flush()
    for s in rows:
        changed = s.id == segment_id
        db.add(
            Segment(
                revision_id=revision.id,
                source_id=s.source_id,
                position=s.position,
                start_ms=s.start_ms,
                end_ms=s.end_ms,
                speaker=body.speaker if changed else s.speaker,
                text=body.text if changed else s.text,
                uncertain=s.uncertain,
                recognition=s.recognition,
            )
        )
    db.execute(
        update(Output)
        .where(Output.revision_id == latest.id, Output.approval != "rejected")
        .values(approval="stale")
    )
    db.add(Audit(actor_id=auth.user_id, session_id=sid, event="edit_transcript"))
    db.commit()
    return {"revision_id": revision.id, "number": revision.number}
