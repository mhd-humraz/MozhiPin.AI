# Developer guide

Stack: FastAPI + SQLAlchemy/Alembic + PostgreSQL + Redis/Celery + local FFmpeg/Faster-Whisper/Ollama + React/TypeScript Chrome MV3 extension. See docs/architecture.md for module boundaries and jobs, and docs/testing.md for isolated schema tests and native browser procedures.

Use a feature branch and preserve existing private data, `.env`, media, and Compose volumes. Add Alembic migrations rather than resetting schemas. Keep authentication and session owner filters on each route. Treat the DB as source of truth; Redis delivery messages are hints. Never let a stale worker update a deleted session or newer transcript revision. Review export snapshots after rendering, keeping approvals tied to exact evidence revision. Use `npm --prefix extension run build` for TS checks, `npm --prefix extension test` for extension harness, `.venv/bin/python -m pytest -q tests` for backend, and explicit native Chrome tests before release.

For reproducible research, keep recordings under ignored private directories, fix evaluation splits before model selection, and report missing measurements as pending. The scorer in `research/evaluation_metrics.py` consumes human annotations without synthesizing any.
