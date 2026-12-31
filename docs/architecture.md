# MozhiPin AI technical notes

The baseline is the 29 December 2026 SRS v1.0 and Project Guide v1.0. Phase 1 implemented file intake under FR-01–03, FR-07, the saved source portion of FR-08, history under FR-21, and applicable retention and audit controls under FR-23–24.

## Repository map

| Directory | Responsibilities |
| --- | --- |
| extension/public | MV3 manifest, toolbar icons, audio-pin SVG and local font licenses |
| extension/src | Chrome service worker, offscreen recorder, IndexedDB, React popup and workspace entry points, page modules, shared forms, locally adapted shadcn/ui button, Tailwind styles, typed HTTP and upload clients, storage and theme hooks |
| backend/app | FastAPI lifespan, error handling, Pydantic configuration and validation, SQLAlchemy models and session factory, local provisioning, auth and session routers, FFmpeg and storage services |
| backend/migrations | Alembic online migration and reverse migration, revision constraints and timestamp trigger |
| infra | Compose-managed PostgreSQL and Redis and Linux setup, database and startup helpers |
| research | Independent ASR and LLM feasibility checks, permission and annotation protocol, environment report |
| tests and extension/tests | PostgreSQL integration tests, synthetic media, API process restart, packaged UI and standalone browser smoke check |

## API contract

All paths below are relative to https://127.0.0.1:8443/api/v1. All private routes require an Authorization header with a Bearer token. Browser origins are checked against EXTENSION_ID. Clients without an Origin header still require authentication for private routes. The extension uses activeTab, storage, tabCapture, offscreen and alarms for periodic cleanup. No microphone, scripting or blanket site permissions are requested. The host permission covers HTTPS on 127.0.0.1. The client and extension CSP pin port 8443.

| Method and path | Contract |
| --- | --- |
| GET /health | Service and database schema check |
| POST /auth/login | Username and password return a random opaque token, expiry and public profile |
| GET or PATCH /auth/me | Read profile or change retention_days for new sessions |
| POST /auth/password | Verify current password, change password and revoke other logins |
| POST /auth/logout | Revoke current login |
| POST /sessions | JSON metadata, notice_version "2" (legacy imports also allow "1"), boolean consent and UUID Idempotency-Key return a session ID |
| PUT /sessions/{id}/media?format=wav | Raw bytes, one immutable source per session. The response contains the media ID, validation status, format, codec, sample rate, channels, byte length and duration |
| GET /sessions | List newest first. Optional q and mode filters |
| GET /sessions/{id} | Owner metadata, consent confirmation, status and media attributes |
| GET /sessions/{id}/media | Authenticated binary source with byte ranges. Original encoded bytes |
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

The schema contains 17 application tables. The users, logins, sessions, consent_records, media_files and audit_events tables serve Phase 1. Processing uses processing_jobs, model_runs, transcript_revisions and transcript_segments. Drafts group outputs by transcript revision and edition. Evidence, actions, task events, notes and export receipts support review. Segment offsets are checked against media duration. Both ends of an evidence link must share a revision. The revision determines the session. An output holds the approval state and its task holds work progress separately.

For local development Uvicorn terminates HTTPS directly. PostgreSQL and Redis run in Compose. The host-side Celery worker uses locally installed weights. The optional DATABASE_URL environment variable overrides generated connection settings for testing against another PostgreSQL instance. It must use the postgresql+psycopg dialect. Set STORAGE_DIR only to a dedicated private directory.

## Recording and recovery

The service worker serializes commands, checks the account and rechecks the selected tab and URL around acquisition of the stream ID. It never stores the URL. Only the source host and title enter the draft. Chrome 116 or newer allows the worker to obtain an ID for redemption in the offscreen document. It requests audio only with the tab source constraint and video disabled. The Web Audio graph feeds both the output and a level analyzer. A one-second MediaRecorder timeslice stores WebM Opus chunks in extension-origin IndexedDB. The IDB transaction updates the draft and ordered chunk together. The offscreen document remains the authority across worker restarts.

There is one live capture per installation and one unfinished draft per owner. A restarted browser cannot resume a live media stream. Any committed chunks become an incomplete draft. Chunks expire 24 hours from Start, checked at worker wake and every 15 minutes while Chrome runs. User approval, a validated upload receipt and a durable process request precede removal. The retry operation freezes metadata and checks the server before re-upload. Imported files use the existing two-step upload and must be reselected if their form was closed.

Tab intake uses source "tab", source_host, interrupted, notice_version "2", offset-aware confirmed_at, and the regular session fields. The browser records the confirmation at Start. Import uses source "import" by default. A persistent interrupted flag remains available even after successful transcription.

## Phase 2 API

Use the same HTTPS prefix and authorization as Phase 1. Owner checks apply to the job, source, transcript, revision and edit target. A missing or inaccessible object returns 404. A stale edit returns 409.

| Method and path | Contract |
| --- | --- |
| GET /sessions/{id}/audio | Authenticated WAV for playback. FFmpeg selects the first audio stream, aligns to the source clock and emits 16 kHz mono signed PCM. Temporary files close on completion. |
| POST /sessions/{id}/process | Require a UUID Idempotency-Key, existing consent and validated media. Return 202 and the persistent job. One transcription job per source in this phase. |
| GET /sessions/{id}/job | Current job or null for an unprocessed recording |
| GET /jobs/{id} | Job ID, session ID, state, stage, progress, attempt and recovery message |
| GET /jobs/{id}/events | Authenticated server-sent JSON events. Recheck login and ownership per sample. The workspace uses fetch streaming and falls back to three-second polling. |
| POST /jobs/{id}/cancel | Invalidate the lease, clear recognition checkpoints and preserve source media |
| POST /jobs/{id}/retry | Resume a failed job or restart a cancelled one |
| GET /sessions/{id}/transcript | Latest immutable revision with revision history, original text, stable source IDs, recognition metadata and timestamps. Supply ?revision=UUID for history. |
| PATCH /segments/{id} | Send expected_revision (UUID), text and speaker. Append a full revision with the same source IDs and offsets, audit the change and mark prior dependent outputs stale. |

## Job lifecycle

PostgreSQL owns state. API dispatch runs every three seconds. Redis transports only the job UUID. Queued requests remain eligible for redispatch every minute. A worker locks the owning session before the job, claims a random lease and renews it every 20 seconds. A two-minute stale lease triggers bounded recovery. After three interrupted attempts the UI offers manual retry. Duplicate messages cannot claim a running or completed job. Cancellation and deletion prevent late writes. Current inference or FFmpeg work can finish before the next cooperative cancellation check.

FFmpeg uses an anonymous temporary file for PCM. Silero VAD scans bounded blocks. Speech windows keep the original sample offsets, including skipped gaps. Faster-Whisper runs task=transcribe, preserves source times in milliseconds and never requests translation. The worker checkpoints rows after each recognized window, with an input signature for media, model name, language and vocabulary. A retry repeats decode and VAD then skips committed speech windows when settings match. A crash before a checkpoint repeats the current window. The final transaction writes revision zero and marks the job completed. Empty VAD results produce a zero-line transcript. A failed decode of detected speech has a separate message. Review partial transcripts when some windows produced no text.

A revision owns its segment versions. The source_id survives edits. Session identity follows the revision foreign key and is included in API responses. Speaker identity defaults to Unknown. See the [Phase 3 pipeline and review API](phase-3.md) for extraction, review, approval and export routes.

## Environment

| Variable | Purpose |
| --- | --- |
| POSTGRES_PASSWORD / REDIS_PASSWORD | Random local credentials generated by setup. Loopback ports 55432 and 56379. |
| DATABASE_URL / REDIS_URL | Optional service overrides for isolated installations |
| EXTENSION_ID | Exact approved browser origin suffix |
| STORAGE_DIR | Dedicated private directory for original files and anonymous PCM |
| LOGIN_MINUTES | Default 60, range 1–1440. Sign in immediately before longer recordings. |
| WHISPER_MODEL | Local multilingual directory name under private/models, default small |
| WHISPER_DEVICE | auto, cpu or cuda. CPU uses int8 with four threads. CUDA uses float16 on compatible hardware. Runtime GPU errors trigger one CPU fallback. |
| WHISPER_HOTWORDS | Optional technical terms, up to 500 characters. Check hinted words against audio. |

For GPU installation match the CUDA and cuDNN libraries to the installed CTranslate2 version. Inspect `ctranslate2.get_cuda_device_count()` from the project venv. A driver alone does not establish successful inference. See the [Chrome capture reference](https://developer.chrome.com/docs/extensions/reference/api/tabCapture), [offscreen API](https://developer.chrome.com/docs/extensions/reference/api/offscreen) and [Faster-Whisper project](https://github.com/SYSTRAN/faster-whisper).
