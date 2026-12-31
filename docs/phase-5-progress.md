# Phase 5 checkpoint — core security and recovery

## Implemented

Earlier Phase 5 changes retained: upload Content-Length validation; cleanup failures do not interrupt the entire retention sweep; independent retention runner `bash infra/retention.sh`.

This checkpoint:

- Durable, atomic login throttling (migration `0004`): 5 failed attempts per normalized username and 30 across the local service per five-minute fixed window. A singleton PostgreSQL lock serializes verification, including unknown accounts. Only opaque username hashes and counters are stored; expired windows are swept. Login returns generic 429 on throttling. Successful authentication resets that account counter, not the global counter. On a single-machine service, a global cap can temporarily deny legitimate users after sustained failures; it is not public-internet abuse protection.
- Deletion fence (migration `0005`): intake and deletion serialize by an opaque request hash. The hash, not recording contents or owner/session UUIDs, is retained for a 24-hour retry window. Duplicate intake during this window returns HTTP 410, including after expiry deletion. Physical removal of expired fence rows depends on the next sweep. Requests repeated after the window are outside this guarantee.
- Faster cooperative worker cancellation: heartbeat checks every two seconds; FFmpeg child polling, termination and fallback kill; no late revision publication. Native Whisper/Ollama calls already in progress are still bounded/cooperative, not forcibly interrupted.
- Recording transfer checks authenticated owner and abort state, persists the backend receipt, reuses frozen metadata, and reconciles a lost creation response before discarding local audio. A deletion fence response confirms that a session is already gone.
- IndexedDB write failures drain failed transactions and preserve only committed chunk metadata, visibly marking recovered audio incomplete. Local data is retained if deletion cannot be confirmed.

## Executed tests (2026-12-31)

Clean working copy reconstructed at the exact previous Phase 5 branch SHA via GitHub file retrieval (direct clone TLS verification blocked). Dependencies installed from the existing Python lock and npm lock. Test database used independent PostgreSQL 16.2 temporary cluster on loopback TCP with SCRAM authentication, isolated schemas and temporary media, no actual project accounts or recordings. No secrets or dependencies are committed. Test environment Debian 13 x86_64, Python 3.12.16, Node 24.24.0, npm 11.21.3, FFmpeg 7.1.6, about 9.7 GiB visible RAM and nine available logical CPUs; no GPU or live model measured.

| Command / scope | Actual outcome |
|---|---|
| `python -m pytest -q` | **71 passed**, 27.24 s; real PostgreSQL, migration upgrade/check/downgrade/upgrade, HTTP endpoints, local HTTPS/workspace JS, media boundaries, export, restart, synthetic/fake model tests and cancellation |
| `npm ci` in extension | 152 packages installed |
| `npm run build` | Passed TypeScript and Vite build; final Vite reported 1.42 s (bundling only, not user startup) |
| `npm test` | **14 passed, 0 failed**; simulated Chrome APIs/IndexedDB, playback and review (0.87 s) |
| Python bytecode compilation | Passed |

The first 66-test backend pass and first 10-test extension baseline passed. A later extension test initially expected a redundant second creation POST; updated the assertion to match the new persisted receipt behavior and reran all tests successfully. These are **not** actual Chrome recording times, real inference processing times, participant results, accuracy scores, or release acceptance metrics.

## Reproduce on Ubuntu / existing installation

Back up your existing database/media first. On the Phase 5 development branch, use the existing README setup and environment, then:

```bash
. .venv/bin/activate
alembic -c backend/alembic.ini upgrade head
npm --prefix extension ci
npm --prefix extension run build
npm --prefix extension test
python -m pytest -q
```

Tests create a dedicated schema and temporary files; use a **test** database with CREATE SCHEMA permission, never production credentials. HTTPS interface tests need free loopback ports 8443 and 18443. The two new migrations are additive and do not alter existing user/session rows.

## Remaining Phase 5 and release work

- Native Chrome tab capture, popup timing, real track release and 200%/keyboard checks; document actual reference hardware.
- Authentication renewal/expiry UX, offline sign-out and stale workspace handling; restricted permissions and diagnostic log audit.
- Supervised retention process, unattended 24-hour purge measurements, active streaming/download cancellation limits; native inference calls are cooperative. Previously downloaded files are outside the application's controls.
- Actual Redis/Celery crash/restart with real local Faster-Whisper and Ollama; reference one-solo-worker deployment. Multiple concurrently started workers are not globally fenced for inference execution; publication fences are separate.
- Integrate frontend pagination, full Compose deployment, research and AI quality fixes (evaluation data absent). All remaining SRS targets are recorded in `REQUIREMENTS_TRACEABILITY.md`.
- No release sign-off. Main unchanged; only the Phase 5 development branch is updated.

## Phase 5 follow-up checkpoint (2026-12-31)

- A consented Start requests a 65-minute recording window from a valid login, without storing a second credential or refreshing indefinitely. Absolute upper boundary: 24 hours after original login. This deliberately permits the explicit recording grant to exceed a shorter configured `LOGIN_MINUTES`; idle/general sign-in duration remains unchanged. The existing token remains revocable. Extension Web Locks guard login storage updates, timers and account changes. Even rapid same-owner re-login stops the old capture. Offline sign-out clears local credentials at once and warns if server revocation could not be confirmed; an unreachable service cannot revoke until it receives a request or the token expires. Active capture checks server authorization on a one-minute alarm (offline capture may proceed only within the reserved window).
- One inference slot combines PostgreSQL session advisory locking and local Linux `flock` (shared storage root) for all ASR and generation workers. A busy slot leaves DB-queued work for normal redispatch. Whisper cache is released after each job; Ollama receives a best-effort unload call on close. The trade-off is potential extra model-loading latency, to be measured on the reference machine. A different host with a lost database connection is not guaranteed to hold the DB lock; the target deployment is one local machine.
- Original media (including Range requests), decoded WAV and export streams revalidate the login and visible session before each body chunk. Deletion or logout aborts transmission; already delivered bytes and downloaded files cannot be revoked. Playback conversion checks access while FFmpeg runs and releases temporary resources even on a disconnect. Native model calls already in flight may still take time to return.
- `GET /sessions/stats` provides owner-scoped totals, and the UI loads 5 recent or 25 history rows at a time using server filtering. No fabricated dashboard statistics. Offset pagination uses stable ordering; concurrent list edits can shift page boundaries.
- Cleanup of expired export receipts; independent `app.retention --once`; Ubuntu user systemd timer via `bash infra/retention-service.sh install` runs every 15 minutes with `Persistent=true`. Calendar syntax verified locally. Unit install/elapsed 24-hour timing cannot be verified here (no user systemd manager); database/storage uptime and a running user manager are needed. Browser offline expiry is checked when the browser is active again.
- Added synthetic regression tests for login window, auth races, 20 simulated popup state reads and stop, cross-process inference locking, deletion during streaming, history pagination and aggregates, independent retention, manifest restrictions and log redaction. Explicit real Redis/Celery integration (`tests/broker_recovery.py`) kills one worker and starts a replacement; accelerates durable lease expiry via DB only to avoid 120s wait. Both speech and draft model output are synthetic fixtures. It verifies exactly one revision, interrupted/completed model run records, duplicate delivery and generated evidence, not recognition quality.

**Executed**: final Phase 5 full pytest suite: **81 passed in 34.94s**; native Chromium smoke command failed because `/usr/lib/chromium/chromium` does not exist. Playwright installation returned HTTP 403. No native tab timing or true model-workload results are asserted. Redis 6.2.14 from a test-only distribution, PostgreSQL 16.2, Python 3.12.16, Node 24.24.0, FFmpeg 7.1.6; production Compose targets Redis 7 and PostgreSQL 17, which still require clean Ubuntu acceptance.

- Built extension: passed TypeScript/Vite (Vite 1.67s bundling). Node extension tests: **19 passed**, 0 failed (0.958s). Harness timing is not SRS native timing.
- Opt-in Redis/Celery fixture test: **1 passed in 5.74s** with actual broker and two distinct worker processes. No model weights downloaded or live inference run.
- SRS timing targets, browser-native operation and 24-hour physical wall-time purge remain unverified. The current checkpoint is ready for Phase 6 implementation, not release sign-off.
