# Phase 4 test report

## Provenance

The following are historical Phase 3 test logs committed in the repository, **not reruns from this change**:

| Recorded suite | Recorded outcome | Source |
| --- | --- | --- |
| Backend pytest | 63 passed | docs/pytest.txt |
| Extension node-based tests | 10 passed | docs/extension-tests.txt |
| Local worker synthetic English integration | 1 passed | docs/worker-test.txt |
| Chromium fixture-based review | 1 passed | docs/browser-review.txt |

The Phase 4 changes in this branch were inspected at source level; no live target Ubuntu environment, database, model weights, desktop Chrome, or network-accessible test runner is attached to this GitHub editing session. **Phase 4 test status: not run.** Do not interpret previous green logs as a Phase 4 validation.

## Release commands

```bash
./infra/db.sh up -d --wait
.venv/bin/python -m pytest -q tests
.venv/bin/alembic -c backend/alembic.ini check
npm --prefix extension ci
npm --prefix extension test
npm --prefix extension run build
.venv/bin/python tests/chromium_smoke.py
.venv/bin/python tests/browser_recording.py
```

For each run, record commit SHA, browser/OS/CPU/RAM/GPU, model and weights hashes, command, exit status, timings, logs and any consent restrictions. Test restart, deletion during processing, owner isolation, interruption, Malayalam shaping, accessible controls and every SRS timing threshold. Mark unavailable systems **blocked**, not passed.

## Phase 5 follow-up (2026-12-31)

See `docs/phase-5-progress.md` for current executed test totals, environment, and the distinction between fixture-model, actual broker, and unavailable native-browser/model acceptance tests. This supersedes the earlier Phase 4 unexecuted-test note for the current development branch only; historical logs are preserved.

## Phase 6 checkpoint (2026-12-31)

See `docs/phase-6-progress.md` for the final executed regression results, the
paired research tool and exact blocked native/browser/model acceptance tests.
No human accuracy results are claimed.

Phase 6 follow-up: **127 passed in 35.40 seconds** using isolated PostgreSQL, FFmpeg, fixture models and the new research-tool regressions. Empty evaluation commands returned pending; no real scores were generated. See the follow-up section in `docs/phase-6-progress.md`.

## Phase 7 checkpoint (2026-12-31)

127 backend tests, 21 extension tests and two opt-in actual headless Chromium workspace tests passed. 30 distinct fixture source links sought within one second (maximum 0.031950 s). The native MV3 smoke failed extension navigation. See `docs/phase-7-progress.md` for exact scope, environment and outstanding gates.
