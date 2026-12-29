# MozhiPin AI · Phase 2

**29 December 2026 · build 0.2.0**

Phase 2 code and local integration checks are in place. The native capture check and multilingual quality gate remain open. The application offers transcript review only. It contains no generated summaries or task extraction.

## Baseline

Development continued from Phase 1 commit 6f5164c. All 73 source files matched the previous tree. The 25 original tests passed before changes. The original SRS and Project Guide v1.0 remain the baseline. Phase 1 had no completed native Chrome load, 200% zoom check, Ubuntu Compose deployment or consented speech evaluation. Those items remain outstanding.

## Phase 2 checklist

| Requirement | Observed result |
| --- | --- |
| Explicit consent and selected audio tab | Implemented. The extension harness checks denied consent, denied capture and source changes. No microphone access. Native user gesture remains to verify. |
| Popup closure, switching, badge, timer and meter | Implemented. The harness checks the original tab ID and meter across a simulated worker restart. Actual playback and badge timing need a desktop. |
| Stop, Discard, source loss and recovery | Implemented. Tested deferred final data, navigation, closure, release calls, account boundaries, stale drafts and interrupted upload receipts. Native 60-minute capture is pending. |
| Import, retention and authentication | Prior API tests pass. Source identity and interruption metadata persist. |
| Durable background jobs | Tested a live Redis broker and Celery solo worker against PostgreSQL with Small. Observed queued, running and completed. Cancellation, stale worker writes, bounded recovery, duplicate requests, checkpoints and failure paths have isolated tests. |
| FFmpeg and playback | Tested real video audio extraction, 16 kHz mono PCM, silence, damaged input and the original file limits. Browser playback uses a private WAV blob. |
| Local multilingual transcription | English synthetic smoke check passed. Malayalam and mixed recordings showed serious recognition errors. Language hints, source offsets, uncertain flags, no-translation mode and simulated GPU fallback were checked. |
| Review workspace | Simulated browser tests cover timestamp seeking, highlight, playback speed, copy, search, editing, manual labels, history and event stream fallback. |
| Revision integrity | PostgreSQL tests cover raw and edited versions, stable source references, concurrent-edit rejection, persistence and cross-account denial. |
| Documentation | Updated setup, configuration, API, native test procedure and raw measurements. |

## Test evidence

- [Python suite](docs/pytest.txt) — 36 passed with live PostgreSQL and FFmpeg. The packaged UI uses JSDOM and the live HTTPS API.
- [Extension suite](docs/extension-tests.txt) — 10 passed using browser substitutes. The harness does not measure actual Chrome audio capture.
- [Worker integration](docs/worker-test.txt) — one separate test passed with real Redis, Celery, PostgreSQL and one eSpeak NG English recording. The test launched a new worker process and read revision zero from the API.
- [Production build](docs/extension-build.txt) — clean npm install, TypeScript and Vite passed. Alembic upgrade, downgrade, re-upgrade and metadata comparison passed.
- [Language runs](research/README.md) — three synthetic fixtures, zero human samples. No accuracy or real-meeting performance estimate.

The host was Linux x86-64 with Python 3.12.16, PostgreSQL 17.12, Redis 6.2.14, Celery 5.7.0, FFmpeg 7.1.6, Faster-Whisper 1.2.1, CTranslate2 4.9.5, Node 24.24.0 and Vite 6.4.6. CTranslate2 detected no CUDA devices. CPU inference used int8 and four threads. Docker was unavailable, so the service tests used local PostgreSQL and Redis processes. The Compose file targets Redis 7 and PostgreSQL 17. YAML parsing and Bash syntax checks passed.

## Known limitations and remaining verification

- Chromium 154.0.8024.0 exited during profile startup with a denied process singleton socket. The extension could not load in this sandbox. Run the [native checks](docs/testing.md) on Ubuntu. Measure speaker audibility, two-second track release, keyboard navigation and Malayalam glyphs at 200% zoom.
- Small returned the wrong script for synthetic Malayalam and misrecognized Malayalam in the mixed clip. Tiny was faster on these samples and made substantial transcription errors. Evaluate additional multilingual or Malayalam-tuned models on documented, consented human recordings. A script warning is a review aid and never proves accuracy.
- Physical GPU execution, sustained hour-long inference, the SRS ten-clip timing workload, real browser crash recovery and the 30-link seeking target remain unmeasured.
- Audio recovery is limited to committed IndexedDB chunks. A broken final container may be unplayable. The first audio track is processed, and workspace playback buffers a complete mono WAV locally. Limit access to the OS account and keep private storage out of automatic backups.
- Run the API and a single worker to make progress. Cancellation prevents late database commits immediately. FFmpeg or inference may finish the current operation before releasing resources. Closing the browser before a transfer is acknowledged requires reopening the preview.

## Next gate

Before moving to Phase 3, complete the native two-tone recording check, verify a transcript correction after a browser restart and evaluate authorized Malayalam and mixed speech. Evidence-based drafting, task review and approved exports remain future scope.
