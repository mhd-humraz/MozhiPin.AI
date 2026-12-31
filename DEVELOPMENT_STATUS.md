# MozhiPin AI · Phase 3

**31 December 2026 · build 0.3.0 · phase-3**

Implemented on the existing Phase 2 tree at 1606953. Baseline discovery matched the earlier GitHub tree with 104 files. Before implementation, 36 Python tests, 10 extension tests and the separate live transcription worker check passed. The SRS and Project Guide v1.0 remain the requirements baseline.

## Acceptance checklist

| Area | Evidence |
| --- | --- |
| Local model | Ollama on loopback with local tag and digest checks, JSON Schema, strict Pydantic validation, bounded context, timeouts and retries. Two model sizes evaluated on synthetic text. |
| Facts and provenance | Source-linked extractive overview and sections, timestamps, validation and review states. Invalid references and partial evidence block approval. Selection never executes tools. |
| Academic and meeting modes | Study prompts with linked answers, assignments and deadlines. Meeting proposals, rejections, explicit decisions and commitments remain distinct. Missing categories are omitted. |
| Tasks | Search, session and status filters, source-backed editing, null fields, confirmation, separate approval and work status, completion, reopening and event history. Only eligible approved tasks become overdue in the session zone. |
| Workspace | Responsive linked transcript and review panes, prior editions, private notes, manual source selection and approved export preview. |
| Revision correction | Both deterministic and real-model tests verified 4 January 2027 becoming stale, 5 January proposed, no duplicate current task after regeneration and no superseded date in the reviewed DOCX. |
| Export | PDF and DOCX snapshots with branding, source times, optional transcript and page numbers. Tests rejected an edit during rendering. Verified embedded Malayalam PDF font, inspected the rendered page and checked Word XML. |
| Recovery | Interrupted worker redispatch, late result fencing, missing and invalid references, bad JSON, memory and timeout errors, zero speech and owner isolation covered. Failed generation retains the previous edition. |

## Recorded test runs

- [Python](docs/pytest.txt) — 63 passed with PostgreSQL, FastAPI, FFmpeg, WeasyPrint and python-docx. Migration 0003 upgraded, rolled back and reapplied in an isolated schema. Alembic metadata comparison and pip check passed.
- [Extension](docs/extension-tests.txt) — 10 passed. [TypeScript and Vite production build](docs/extension-build.txt) passed after npm ci.
- [Chromium review](docs/browser-review.txt) — one opt-in test passed with the built workspace, FastAPI TestClient, fixture speech and model responses, substituted Chrome storage and test transport. Covered linked source highlighting, confirmation, approval, notes, PDF and Word downloads, 390-pixel viewport and task filtering.
- [Worker integration](docs/worker-test.txt) — one live PostgreSQL, Redis, Celery, Whisper Small and Qwen3 0.6B workflow passed using synthetic English audio. Three existing Phase 3 cases were also rerun successfully with live Ollama on synthetic transcripts. Those three are additional runs of existing tests.
- [Evaluation and API](docs/phase-3.md) — four artificial transcripts per model. The 0.6B model was chosen for memory headroom. Model selection omitted relevant requests and misclassified Malayalam and English evidence. Review remains mandatory.

## Remaining checks before release

- Native MV3 loading was attempted. The available headless browser aborted navigation to the extension URL. The full Playwright Chromium download was blocked with HTTP 403. Run the [desktop procedure](docs/testing.md) on Ubuntu with a fresh Chrome profile, check recording, audible playback, crash recovery, keyboard navigation, a 200% zoom pass and 30 timed citation seeks.
- The service checks used local Linux PostgreSQL and Redis processes. Docker Compose startup, the Ubuntu systemd installation and physical GPU execution need target-machine testing. The 1.7B model ran on text alone but its process was killed in the combined workflow. There was no CUDA device.
- Test DOCX shaping and page fields in desktop Word with Noto Sans Malayalam installed. Full one-hour drafting, the SRS timing workload, language-specific recognition errors, task precision and recall, and claim support on consented human samples remain unmeasured. Do not infer real accuracy from these fixture checks.
- Malayalam and mixed-language speech recognition from Phase 2 still needs improvement. Check the transcript first. Task rules have limited language coverage, including names, multiple commitments and ambiguous dates. They can miss or misclassify content. The reviewer can select evidence manually. Generation requires an explicit owner request after a source correction.
- Earlier limits remain. Browser recovery depends on committed chunks, playback buffers a WAV, downloaded copies cannot be revoked, and original media, database and credentials rely on local operating-system protections.

No chatbot, speaker recognition, calendar integration or outbound task execution was added.

## Current development checkpoint — Phase 6 (2026-12-31)

This historical Phase 3 report is preserved. Phase 5 reliability/security
follow-up is documented in [Phase 5](docs/phase-5-progress.md). Current AI
quality rules, reproducible evaluation protocol and regression evidence are
in [Phase 6](docs/phase-6-progress.md). Release acceptance remains incomplete.

## Phase 7 (2026-12-31)

[UI and browser acceptance checkpoint](docs/phase-7-progress.md) records the current development branch, actual workspace tests and citation-seek measurements. Native MV3 and live model/corpus acceptance remain pending.
