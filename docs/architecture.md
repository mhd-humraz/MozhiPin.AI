# Phase 1 technical notes

The baseline is the 29 December 2026 SRS v1.0 and Project Guide v1.0. This release implements file intake under FR-01–03, FR-07, the saved source portion of FR-08, history under FR-21, and applicable retention and audit controls under FR-23–24.

## Repository map

| Directory | Responsibilities |
| --- | --- |
| extension/public | MV3 manifest, toolbar icons, audio-pin SVG, message worker and local font licenses |
| extension/src | React popup and workspace entry points, page modules, shared forms, locally adapted shadcn/ui button, Tailwind styles, typed HTTP and upload clients, storage and theme hooks |
| backend/app | FastAPI lifespan, error handling, Pydantic configuration and validation, SQLAlchemy models and session factory, local provisioning, auth and session routers, FFmpeg and storage services |
| backend/migrations | Alembic online migration and reverse migration, revision constraints and timestamp trigger |
| infra | Compose-managed PostgreSQL and Linux setup, database and startup helpers |
| research | Independent ASR and LLM feasibility checks, permission and annotation protocol, environment report |
| tests and extension/tests | PostgreSQL integration tests, synthetic media, API process restart, packaged UI and standalone browser smoke check |

## API contract

All paths below are relative to https://127.0.0.1:8443/api/v1. All private routes require an Authorization header with a Bearer token. Browser origins are checked against EXTENSION_ID. Clients without an Origin header still require authentication for private routes. The extension uses activeTab after invocation and storage. The host permission covers HTTPS on 127.0.0.1. The client and extension CSP pin port 8443.

| Method and path | Contract |
| --- | --- |
| GET /health | Service and database schema check |
| POST /auth/login | Username and password return a random opaque token, expiry and public profile |
| GET or PATCH /auth/me | Read profile or change retention_days for new sessions |
| POST /auth/password | Verify current password, change password and revoke other logins |
| POST /auth/logout | Revoke current login |
| POST /sessions | JSON metadata, notice_version "1", boolean consent and UUID Idempotency-Key return a session ID |
| PUT /sessions/{id}/media?format=wav | Raw bytes, one immutable source per session. The response contains the media ID, validation status, format, codec, sample rate, channels, byte length and duration |
| GET /sessions | List newest first. Optional q and mode filters |
| GET /sessions/{id} | Owner metadata, consent confirmation, status and media attributes |
| GET /sessions/{id}/media | Authenticated binary source with byte ranges. No playback UI in Phase 1 |
| PATCH /sessions/{id} | Change retention_days measured from creation |
| DELETE /sessions/{id} | Delete and return a receipt with ID and deletion time |

Example metadata for a permitted test tone follows.

```json
{"title":"Synthetic tone","mode":"academic","recorded_at":"2026-12-29T11:00","time_zone":"Asia/Kolkata","language":"auto","retention_days":30,"consent":true,"notice_version":"1"}
```

Supported languages are auto, en, ml and mixed. Times without offsets are interpreted in the supplied IANA zone. The first occurrence is used for ambiguous wall times. Invalid clock gaps are rejected. Client errors contain code, message, request_id and retry. Typical status codes are 401, 403, 404, 409, 413 and 422.

## Data and privacy

Passwords use Argon2id. Login tokens are stored as SHA-256 digests in PostgreSQL. The public key in the extension manifest fixes its ID and is not an authentication credential. The local account CLI provides the sole provisioning path. The CLI accepts no password arguments. Logs exclude request bodies, tokens, file paths and session titles. Audit rows contain actor, optional session ID, event, outcome and time. The session reference is cleared on purge.

A unique owner and request key protect session creation. Identical retries return the original ID. The source endpoint checks ownership and consent before streaming, enforces the size during writes, then validates the selected container and decodes the first audio stream to a null sink. MP4 and M4A share the MOV demuxer. A different binary for a completed session returns 409. The final write rechecks authorization and holds a row lock. Original files use UUID names, 0600 permissions and a 0700 directory. Files are private to the service operating-system account. Disk encryption and protection from local administrators are outside the prototype.

A deletion commits the cascading row removal before unlinking the source. Expired rows disappear from authorized queries immediately. Startup and 15-minute sweeps purge expired rows and reconcile orphaned source or partial files older than an hour. Keep the service running for scheduled cleanup. The database retains minimal audit metadata. The application cannot remove files the user separately downloaded.

The schema contains 16 application tables. The users, logins, sessions, consent_records, media_files and audit_events tables serve Phase 1. The processing_jobs, model_runs, transcript_revisions, transcript_segments, outputs, evidence_references, action_items, task_events, personal_notes and exports tables remain unused by application features. Segment offsets are checked against media duration. Both ends of an evidence link must share a revision. The revision determines the session. An output holds the approval state and its task holds work progress separately.

For local development Uvicorn terminates HTTPS directly. PostgreSQL runs in Compose. No AI workers, model downloads or external service calls run inside the application. The optional DATABASE_URL environment variable overrides generated connection settings for testing against another PostgreSQL instance. It must use the postgresql+psycopg dialect. Set STORAGE_DIR only to a dedicated private directory.
