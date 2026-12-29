# Phase 2 verification

Run commands from the repository root after setup. Only synthetic fixtures belong in tests. The suite creates a unique PostgreSQL schema, checks both migrations, rolls back and reapplies them, then drops only that schema. The API and worker should be stopped for automated checks. Leave PostgreSQL and Redis running. Ports 8443 and 18443 must be free. Allow 1 GiB for temporary files.

## Automated suites

```bash
export PATH="$HOME/.local/mozhipin-tools/node_modules/.bin:$PATH"
./infra/db.sh up -d --wait
npm --prefix extension ci
npm --prefix extension run build
npm --prefix extension test
.venv/bin/python -m pytest -q tests
.venv/bin/alembic -c backend/alembic.ini check
```

The Node suite uses a deterministic Chrome API harness, fake-indexeddb and JSDOM. It loads the compiled service worker, exercises the source recorder and simulates media events. It checks tab changes, popup independence, worker restarts, lack of microphone access, simultaneous Start rejection, Web Audio routing, premature closure, logout isolation, expiration, late final chunks, upload receipt loss and discard. The review tests check click-to-seek, highlighting, speed, search, copy, editing, previous revisions and polling fallback. These checks cannot establish audible output, native popup permission prompts or physical track release time.

Pytest uses real PostgreSQL, FFmpeg, Uvicorn and the built JavaScript. It covers imports and boundaries, source playback, silent and corrupt inputs, video extraction, checkpoint retry, cancellation, lease loss, late writes, simulated GPU failure, permission checks, session persistence, edit conflicts, history and account isolation. Deterministic transcript fixtures exercise data integrity independently of speech recognition quality.

## Live Redis and Celery test

Download Small using the README. The following commands create synthetic speech and run a separate worker process against an isolated schema. Reserve Redis database 14 exclusively for this check. Leave TEST_REDIS_URL unset for the normal suite. The test obtains the configured broker without printing its password.

```bash
.venv/bin/python -m pip install espeakng-loader==0.2.4
.venv/bin/python research/synthetic_speech.py
TEST_REDIS_URL="$(PYTHONPATH=backend .venv/bin/python -c 'from app.config import settings; print(settings.broker.rsplit("/",1)[0]+"/14")')" \
  WHISPER_MODEL=small .venv/bin/python -m pytest -qs tests/live_worker.py
```

The test imports a synthetic English WAV, requests processing, waits for completion and checks that revision zero contains text. It removes the session and terminates its worker. For language timings see [research](../research/README.md).

## Native Chromium tests

These tests are separate to make browser availability explicit. The recording check needs a graphical Linux desktop, a running API, a test account and a real user gesture on the toolbar.

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/python tests/chromium_smoke.py
.venv/bin/python tests/browser_recording.py
```

The smoke script opens the packaged popup and follows the worker's workspace link. The assisted recording script opens two local pages with distinct synthetic tones. Follow its terminal prompts, using the browser extension button on the 440 Hz tab. It switches tabs and closes the original source. It checks the badge, increasing elapsed time, stable capture ID, incomplete state and recovered audio spectrum. Closing the temporary browser profile removes its local data.

## Manual checks in the target Chrome build

| Check | Expected result |
| --- | --- |
| Invoke on a restricted page, then on a permitted tab | No capture on a restricted page. Start requires fresh permission on the chosen page. Chrome never asks for microphone access. |
| Close popup, switch tabs and reopen 20 times | Original source, live meter, timer and REC badge persist. No second Start. Record times against the SRS two-second target. |
| Stop the service worker in the extensions inspector | Reopen the popup. The offscreen recorder still owns the same tab and elapsed time. |
| Stop and Discard in separate runs | Tab remains audible during recording. Confirm track release and badge removal within two seconds. Stop includes final sound. Discard removes all chunks. |
| Reload the source or exit Chrome abruptly | Recover only committed chunks under the same login. Mark incomplete and wait for an explicit decision. Ensure another account cannot access the preview. |
| Disconnect during upload or after sending bytes | Restore the API, reopen preview and retry. Verify one session, one source and one job. |
| Close review during recognition and stop a worker mid-job | Restart the worker. After lease expiry the job resumes from a saved window. Completed sessions must have exactly one original revision. |
| Cancel an active job or delete the session | Late writes must not revive the job or session. A cancelled source can be retried. |
| Confirm a timestamp and edit two open copies | Playback jumps to the proper source time. Latest edit persists. The older copy receives a conflict. Original and edited versions survive restart. |
| Review Malayalam at 200% zoom in both themes | Check glyphs, tab order, focus, speaker edits, copied text and horizontal overflow. Manually check language quality against authorized speech. |

Record the exact browser version, hardware, observed timing and any exceptions. The full SRS timing and language-quality targets require a consented evaluation corpus.
