# API documentation

The current API uses `https://127.0.0.1:8443/api/v1` and requires a local authenticated bearer token for private resources. See `docs/architecture.md` and `docs/phase-3.md` for the current route contracts and version-aware review stamps. Core areas:

| Area | Module |
| --- | --- |
| Accounts / login / retention defaults | backend/app/routes/auth.py |
| Session create/list/details/media/upload/delete | backend/app/routes/sessions.py |
| Processing, jobs, cancellation, events, audio playback | backend/app/routes/processing.py |
| Transcript reads, corrections, immutable revisions | backend/app/routes/transcripts.py |
| Draft generation, source-linked review, tasks, exports | backend/app/routes/review.py |

Session lists currently return an array; consumers must not assume page-based response metadata. A dedicated paginated endpoint is a follow-up task. The `/health` route reports API/database availability, not readiness of Ollama or the worker.
