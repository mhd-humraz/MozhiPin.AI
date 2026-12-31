# Database design

The authoritative SQLAlchemy schema is in `backend/app/models.py` and its migrations are in `backend/migrations/versions/0001_phase_one.py`, `0002_recording_and_transcription.py`, `0003_evidence_review.py`.

Major entities: users and logins; sessions with consent records and private media; processing jobs and model runs; immutable transcript revisions and segments; draft editions; outputs with evidence references; action items with task events; personal notes; exports; audit events. Session ownership is checked on API reads and writes; composite foreign keys bind revisions, drafts, outputs and evidence. PostgreSQL constraints guard version and retention fields. Deleted sessions revoke access and cascade relational data. A separate filesystem sweeper removes private source media. See `docs/architecture.md` for existing relationships and lifecycle.

**Open item:** no new Phase 4 migration was required for these documentation and evaluation additions. Confirm database indexes and sweep behavior with actual EXPLAIN plans on the agreed machine before optimization claims.
