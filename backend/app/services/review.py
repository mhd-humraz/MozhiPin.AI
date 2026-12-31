"""Read and validate one edition. No trust in timestamps or cached approval alone."""

from zoneinfo import ZoneInfo

from sqlalchemy import select

from ..db import now
from ..errors import Problem, missing
from ..models import ActionItem, Draft, Evidence, Output, Revision, Segment, TaskEvent
from .drafting import LABELS


def conflict():
    return Problem(
        409,
        "stale",
        "This review has changed. Reload the latest revision and try again.",
    )


def current(db, sid, expected=None):
    r = db.scalar(
        select(Revision)
        .where(Revision.session_id == sid)
        .order_by(Revision.number.desc())
        .limit(1)
    )
    if not r:
        raise missing()
    if expected and expected != r.id:
        raise conflict()
    return r


def edition(db, rid):
    return db.scalar(
        select(Draft).where(Draft.revision_id == rid, Draft.state == "ready")
    )


def verify(db, sid, body):
    current(db, sid, body.expected_revision)
    d = edition(db, body.expected_revision)
    if not d or d.id != body.draft_id or d.stamp != body.stamp:
        raise conflict()
    return d


def eligible(approval, task, day):
    return bool(
        approval == "approved"
        and task.confirmed_date
        and task.confirmed_date < day
        and task.progress in ("open", "in_progress")
    )


def review_rows(db, item, d):
    if not d:
        return []
    outputs = list(
        db.scalars(
            select(Output)
            .where(Output.draft_id == d.id)
            .order_by(Output.created_at, Output.id)
        )
    )
    sources = {}
    for oid, s in db.execute(
        select(Evidence.output_id, Segment)
        .join(Segment, Segment.id == Evidence.segment_id)
        .join(Output, Output.id == Evidence.output_id)
        .where(
            Output.draft_id == d.id,
            Evidence.revision_id == d.revision_id,
            Segment.revision_id == d.revision_id,
        )
        .order_by(Segment.position)
    ):
        sources.setdefault(oid, []).append(s)
    tasks = {
        t.output_id: t
        for t in db.scalars(
            select(ActionItem).join(Output).where(Output.draft_id == d.id)
        )
    }
    history = {}
    for event in db.scalars(
        select(TaskEvent)
        .join(ActionItem)
        .join(Output)
        .where(Output.draft_id == d.id)
        .order_by(TaskEvent.created_at)
    ):
        history.setdefault(event.task_id, []).append(
            dict(
                at=event.created_at,
                actor=event.actor_id,
                previous=event.prior_state,
                state=event.next_state,
                **event.changes,
            )
        )
    day = now().astimezone(ZoneInfo(item.time_zone)).date()
    result = []
    for o in outputs:
        refs = sources.get(o.id, [])
        meta = o.details
        valid = bool(
            refs
            and o.kind in LABELS
            and o.validation in ("linked", "uncertain")
            and o.revision_id == d.revision_id
            and o.body == " ".join(s.text for s in refs)
            and meta.get("ids") == [str(s.id) for s in refs]
            and meta.get("start_ms") == min(s.start_ms for s in refs)
            and meta.get("end_ms") == max(s.end_ms for s in refs)
            and all(0 <= s.start_ms < s.end_ms <= item.media.duration_ms for s in refs)
        )
        task = tasks.get(o.id)
        if (o.kind == "task") != bool(task):
            valid = False
        result.append(
            dict(
                id=o.id,
                kind=o.kind,
                label=LABELS.get(o.kind, o.kind),
                content=o.body,
                question=meta.get("question"),
                manual=meta.get("manual", False),
                revision_id=d.revision_id,
                approval=o.approval,
                validation=o.validation if valid else "invalid",
                start_ms=meta.get("start_ms"),
                end_ms=meta.get("end_ms"),
                sources=[
                    dict(id=s.id, start_ms=s.start_ms, end_ms=s.end_ms, text=s.text)
                    for s in refs
                ],
                task=dict(
                    id=task.id,
                    title=task.title,
                    description=task.description,
                    assignee=task.assignee,
                    priority=task.priority,
                    raw_deadline=task.raw_deadline,
                    proposed_date=task.proposed_date,
                    confirmed_date=task.confirmed_date,
                    progress=task.progress,
                    overdue=valid
                    and d.state == "ready"
                    and eligible(o.approval, task, day),
                    history=history.get(task.id, []),
                )
                if task
                else None,
            )
        )
    return sorted(
        result,
        key=lambda r: (
            list(LABELS).index(r["kind"]) if r["kind"] in LABELS else 100,
            r["start_ms"] or 0,
        ),
    )
