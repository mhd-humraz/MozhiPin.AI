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
