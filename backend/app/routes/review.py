from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Header
from pydantic import Field
from sqlalchemy import select

from ..db import now
from ..errors import Problem, missing
from ..models import (
    ActionItem,
    Audit,
    Draft,
    Note,
    Output,
    Revision,
    Segment,
    Session,
    TaskEvent,
)
from ..schemas import Input
from ..services.auth import DB, Auth
from ..services.drafting import Claim, task_fields
from ..services.generation import add_claim, new_draft
from ..services.review import conflict, current, edition, review_rows, verify
from ..services.storage import visible
from .sessions import owned

router = APIRouter()


class Expected(Input):
    expected_revision: UUID


class Edition(Expected):
    draft_id: UUID
    stamp: int = Field(ge=1)


class Manual(Expected):
    segment_ids: list[UUID] = Field(min_length=1, max_length=5)
    kind: Literal["overview", "task", "topic", "discussion"]
    draft_id: UUID | None = None
    stamp: int = 0


class NoteEdit(Input):
    version: int = Field(ge=0)
    body: str = Field(max_length=20000, pattern=r"^[^\x00]*$")


class TaskFields(Input):
    title: str = Field(min_length=1, max_length=220, pattern=r"^[^\x00]+$")
    description: str | None = Field(
        default=None, max_length=26000, pattern=r"^[^\x00]*$"
    )
    assignee: str | None = Field(default=None, max_length=120, pattern=r"^[^\x00]*$")
    priority: str | None = Field(default=None, max_length=60, pattern=r"^[^\x00]*$")


class Change(Edition):
    action: Literal[
        "approve", "reject", "edit", "confirm_date", "start", "complete", "reopen"
    ]
    fields: TaskFields | None = None
    confirmed_date: date | None = None


def audit(db, item, event):
    db.add(Audit(actor_id=item.owner_id, session_id=item.id, event=event))
    db.commit()


def info(d):
    return (
        dict(
            id=d.id,
            edition=d.edition,
            state=d.state,
            stamp=d.stamp,
            model=d.model,
            parameters=d.parameters,
            error=d.error,
            created_at=d.created_at,
        )
        if d
        else None
    )


def busy(db, rid):
    return db.scalar(
        select(Draft).where(
            Draft.revision_id == rid, Draft.state.in_(["queued", "running"])
        )
    )


@router.post("/sessions/{sid}/regenerate", status_code=202)
def regenerate(
    sid: UUID, body: Expected, auth: Auth, db: DB, idempotency_key: UUID = Header()
):
    item = owned(db, auth.user_id, sid, True)
    rid = current(db, sid, body.expected_revision).id
    if (
        not item.consent
        or not item.media
        or not db.scalar(select(Segment.id).where(Segment.revision_id == rid).limit(1))
    ):
        raise Problem(422, "empty", "A consented recording with speech is required.")
    existing = db.scalar(
        select(Draft).where(
            Draft.revision_id == rid, Draft.request_id == idempotency_key
        )
    )
    if existing:
        return info(existing)
    if busy(db, rid):
        raise Problem(409, "busy", "Generation is already running.")
    d = new_draft(db, rid, idempotency_key)
    audit(db, item, "generate")
    return info(d)


@router.get("/sessions/{sid}/review")
def review(
    sid: UUID,
    auth: Auth,
    db: DB,
    revision: UUID | None = None,
    draft: UUID | None = None,
):
    item = owned(db, auth.user_id, sid, True)
    latest = current(db, sid)
    rid = revision or latest.id
    r = db.get(Revision, rid)
    if not r or r.session_id != sid:
        raise missing()
    versions = list(
        db.scalars(
            select(Draft).where(Draft.revision_id == rid).order_by(Draft.edition.desc())
        )
    )
    selected = (
        next((d for d in versions if d.id == draft), None)
        if draft
        else next((d for d in versions if d.state in ("ready", "stale")), None)
    )
    if draft and not selected:
        raise missing()
    note = db.scalar(
        select(Note)
        .where(Note.session_id == sid)
        .order_by(Note.version.desc())
        .limit(1)
    )
    response = dict(
        session_id=sid,
        title=item.title,
        mode=item.mode,
        recorded_at=item.recorded_at,
        time_zone=item.time_zone,
        duration_ms=item.media.duration_ms,
        revision_id=rid,
        number=r.number,
        current=rid == latest.id,
        history=[info(d) for d in versions],
        draft=info(selected),
        outputs=review_rows(db, item, selected),
        note=(
            dict(version=note.version, body=note.body)
            if note
            else dict(version=0, body="")
        ),
    )
    audit(db, item, "read_review")
    return response


@router.put("/sessions/{sid}/notes")
def notes(sid: UUID, body: NoteEdit, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid, True)
    last = db.scalar(
        select(Note)
        .where(Note.session_id == sid)
        .order_by(Note.version.desc())
        .limit(1)
    )
    if body.version != (last.version if last else 0):
        raise conflict()
    db.add(Note(session_id=sid, note_key=sid, version=body.version + 1, body=body.body))
    audit(db, item, "edit_note")
    return {"version": body.version + 1}


@router.post("/sessions/{sid}/manual")
def manual(sid: UUID, body: Manual, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid, True)
    rid = current(db, sid, body.expected_revision).id
    if busy(db, rid):
        raise conflict()
    rows = list(
        db.scalars(
            select(Segment)
            .where(Segment.revision_id == rid, Segment.id.in_(body.segment_ids))
            .order_by(Segment.position)
        )
    )
    if len(rows) != len(body.segment_ids):
        raise Problem(422, "evidence", "Choose valid segments in this revision.")
    d = edition(db, rid)
    if d or body.draft_id:
        d = verify(db, sid, body)
    else:
        d = new_draft(db, rid, uuid4(), True)
    task = task_fields(item, rows) if body.kind == "task" else None
    for o in review_rows(db, item, d):
        if o["kind"] == body.kind and (
            [s["id"] for s in o["sources"]] == [s.id for s in rows]
            or task
            and o["task"]
            and (
                o["task"]["title"] == task["title"]
                or o["sources"][-1]["id"] == rows[-1].id
            )
        ):
            raise Problem(409, "duplicate", "This source already has that item.")
    add_claim(db, item, d, Claim(body.kind, rows, task), manual=True)
    d.stamp += 1
    audit(db, item, "manual_draft")
    return info(d)


@router.patch("/sessions/{sid}/outputs/{oid}")
def change(sid: UUID, oid: UUID, body: Change, auth: Auth, db: DB):
    item = owned(db, auth.user_id, sid, True)
    d = verify(db, sid, body)
    if busy(db, d.revision_id):
        raise Problem(
            409,
            "busy",
            "Generation in progress. Reopen the current draft when it finishes.",
        )
    o = db.get(Output, oid)
    if not o or o.draft_id != d.id:
        raise missing()
    row = next(r for r in review_rows(db, item, d) if r["id"] == oid)
    if row["validation"] == "invalid" or o.approval == "stale":
        raise Problem(
            409, "invalid", "Source evidence is incomplete. Regenerate the draft."
        )
    task = db.scalar(select(ActionItem).where(ActionItem.output_id == oid))
    action = body.action
    old = o.approval + ("/" + task.progress if task else "")
    log = {"action": action, "revision": str(d.revision_id)}
    if action == "approve" and o.approval != "approved":
        o.approval = "approved"
    elif action == "reject" and o.approval != "rejected":
        o.approval = "rejected"
        if task:
            task.confirmed_date = None
            task.progress = "open"
    elif task and action == "edit" and body.fields and body.fields.title.strip():
        log["fields"] = body.fields.model_dump()
        for k, v in log["fields"].items():
            setattr(task, k, v.strip() or None if v else None)
        task.progress = "open"
        task.confirmed_date = None
        o.approval = "pending"
    elif (
        task
        and action == "confirm_date"
        and "confirmed_date" in body.model_fields_set
        and o.approval != "rejected"
    ):
        log["confirmed_date"] = (
            body.confirmed_date.isoformat() if body.confirmed_date else None
        )
        task.confirmed_date = body.confirmed_date
    elif (
        task
        and o.approval == "approved"
        and (task.progress, action)
        in {
            ("open", "start"),
            ("open", "complete"),
            ("in_progress", "complete"),
            ("completed", "reopen"),
        }
    ):
        task.progress = "completed" if action == "complete" else "in_progress"
    else:
        raise Problem(422, "transition", "Choose a valid review or work status.")
    if task:
        db.add(
            TaskEvent(
                task_id=task.id,
                actor_id=auth.user_id,
                prior_state=old,
                next_state=o.approval + "/" + task.progress,
                changes=log,
            )
        )
    d.stamp += 1
    audit(db, item, action + "_" + o.kind)
    return info(d)


@router.get("/tasks")
def tasks(auth: Auth, db: DB, session_id: UUID | None = None):
    query = (
        select(Session, Draft)
        .join(Revision, Revision.session_id == Session.id)
        .join(Draft, Draft.revision_id == Revision.id)
        .where(Session.owner_id == auth.user_id, visible(), Draft.state == "ready")
        .order_by(Session.recorded_at.desc())
    )
    if session_id:
        owned(db, auth.user_id, session_id)
        query = query.where(Session.id == session_id)
    result = []
    for item, d in db.execute(query):
        if current(db, item.id).id == d.revision_id:
            result.extend(
                dict(session_id=item.id, title=item.title, draft=info(d), output=o)
                for o in review_rows(db, item, d)
                if o["task"]
            )
    db.add(Audit(actor_id=auth.user_id, event="read_tasks"))
    db.commit()
    return result


class ExportRequest(Edition):
    format: Literal["pdf", "docx"]
    transcript: bool = False


def snapshot(db, item, body):
    from ..services.documents import layout

    d = verify(db, item.id, body)
    rows = review_rows(db, item, d)
    approved = [r for r in rows if r["approval"] == "approved"]
    if not approved or any(o["validation"] == "invalid" for o in approved):
        raise Problem(
            409,
            "evidence",
            "Approve at least one valid item and resolve invalid evidence before export.",
        )
    lines = (
        list(
            db.scalars(
                select(Segment)
                .where(Segment.revision_id == d.revision_id)
                .order_by(Segment.position)
            )
        )
        if body.transcript
        else []
    )
    return layout(item, current(db, item.id), d, approved, lines)


@router.post("/sessions/{sid}/export")
def export(sid: UUID, body: ExportRequest, auth: Auth, db: DB):

    from ..services.private_response import (
        PrivateStreamResponse,
        access_guard,
        bytes_chunks,
    )

    from ..models import Export, Login
    from ..services.documents import render

    item = owned(db, auth.user_id, sid, True)
    actor = auth.user_id
    login = auth.id
    blocks = snapshot(db, item, body)
    db.commit()
    db.expire_all()
    data = render(blocks, body.format)
    if not db.scalar(
        select(Login.id).where(Login.id == login, Login.expires_at > now())
    ):
        raise Problem(401, "authentication", "Sign in again to export.")
    item = owned(db, actor, sid, True)
    if blocks != snapshot(db, item, body):
        raise conflict()
    # One-shot download. Only an expired receipt is retained, never the file.
    db.add(
        Export(
            revision_id=body.expected_revision,
            storage_key=uuid4(),
            format=body.format,
            expires_at=now(),
        )
    )
    audit(db, item, "export_" + body.format)
    mime = (
        "application/pdf"
        if body.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return PrivateStreamResponse(
        bytes_chunks(data),
        guard=access_guard(actor, login, sid),
        media_type=mime,
        headers={
            "Content-Length": str(len(data)),
            "Content-Disposition": "attachment; filename=mozhipin-"
            + str(sid)
            + "."
            + body.format,
        },
    )
