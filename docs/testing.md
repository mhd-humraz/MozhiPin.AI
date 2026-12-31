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

## Phase 3

Install the font, Poppler, Pango and Python dependencies in the root README. Use a dedicated test database and synthetic inputs only. The normal pytest command runs the Phase 3 database and rendering suite with fixed model selections. It needs neither Ollama nor Redis. The following checks are additional, opt-in runs from the repository root. Keep the production API and Celery worker stopped.

### Browser review

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/python -m pytest -q tests/browser_review.py
```

Optionally set CHROMIUM to an installed Chromium executable. This opens the built workspace in Chromium, substitutes Chrome storage and routes HTTPS requests to FastAPI TestClient with a temporary PostgreSQL schema. Speech and model selections use the same deterministic fixtures as the API tests. It checks source highlighting, proposed date confirmation, approval, notes, both downloads, narrow viewport width, search and filtering. Run the native MV3 procedure separately.

### Local inference and correction

Start local-only Ollama and install the model as described in the README. Leave TEST_REDIS_URL unset. These three cases replace deterministic selections with real Ollama requests. Speech still comes from the fixed transcript fixtures. The meeting case deliberately fails the second run to check preservation of the previous approval.

```bash
TEST_DRAFT_MODEL=1 .venv/bin/python -m pytest -q \
  tests/test_review.py::test_correction \
  tests/test_review.py::test_meeting_and_failed_retry \
  tests/test_review.py::test_malayalam_documents
PYTHONPATH=backend OLLAMA_MODEL=qwen3:0.6b .venv/bin/python research/evaluate_drafts.py
ollama pull qwen3:1.7b
PYTHONPATH=backend OLLAMA_MODEL=qwen3:1.7b .venv/bin/python research/evaluate_drafts.py
```

The last two commands are optional and require more RAM. Stop unused models before running other tests. For the live broker check, follow the eSpeak NG steps above, then run the following with a dedicated Redis database 14. Ensure the worker and API have the same .env.

```bash
TEST_REDIS_URL="$(PYTHONPATH=backend .venv/bin/python -c 'from app.config import settings; print(settings.broker.rsplit("/",1)[0]+"/14")')" \
  TEST_OLLAMA=1 WHISPER_MODEL=small .venv/bin/python -m pytest -qs tests/live_worker.py
```

### Manual release checks

1. Use a recording dated 29 December 2026 in Asia/Kolkata. Approve and confirm the mixed-language example in [Phase 3](phase-3.md). Change Monday to Tuesday, check stale status in the historical revision, generate twice, confirm 5 January and check both downloads.
2. Edit a task in another tab. Submit an old approval and confirm the conflict is visible. Inspect the earlier edition for the original and edited task. Confirm with and without a date. Complete and reopen the task after its local due date.
3. Review a Malayalam lecture and a meeting with an explicitly rejected proposal. Verify names, amounts, negation, deadlines, participants and language against audio. Try a spoken instruction to leak notes. Verify there are no external actions.
4. Check PDF and DOCX in desktop viewers with Malayalam fonts, long lines, multiple pages and the transcript switch. Check keyboard-only navigation, focus and 200% zoom. Test deletion while generating and rendering.

## Phase 7 browser acceptance

Run the opt-in built workspace suite using an installed Chromium/Playwright browser and an isolated test database. It now covers 30 distinct source IDs in a 35-second synthetic WAV, real audio element seeking, mobile focus trap, keyboard skip, both themes, 710/390/320 CSS widths, history, correction and delete. This is actual browser rendering but fixture Chrome storage/transport and model responses. Use full desktop Chrome and the earlier native procedure to verify tab capture and actual browser zoom. See [current results](phase-7-progress.md).
