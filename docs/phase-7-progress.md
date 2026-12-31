# Phase 7 — Workspace UI and browser acceptance checkpoint

**2026-12-31** · development branch `phase-7-ui-acceptance`, parent Phase 6
follow-up `5be1c74ab7be64dc239b8be4776d6fe0f3e81cff`.

## Implemented fixes

- Mobile workspace navigation now has an accessible open/close state, labelled
  dialog, keyboard focus cycling, Escape and backdrop dismissal, focus restored
  to the opener, and an inert page behind the menu. On navigation focus moves
  to the newly mounted main content instead of the previous detached element.
  A focus-visible Skip to content control bypasses navigation. Desktop resizing
  dismisses the mobile menu.
- Added explicit themed button appearance/text color, audio control name and
  narrow-screen reflow rules for the header, player, transcript and long text.
  Kept existing MozhiPin colors, typography and layouts. Desktop light and
  320px dark fixture screens were visually inspected; native browser 200% zoom
  and all-screen accessibility audits are still required.
- Old/malformed saved logins (e.g. token without account identity) now behave
  as signed out, instead of exposing an unusable loading workspace. Updated
  Chrome API fixture login objects to match the actual API contract.
- Successful transcript correction followed by a failed refresh removes
  superseded transcript/review controls, explicitly asks the user to reload
  the latest revision and avoids false fresh-state notices. Stale async
  load failures do not override newer successful requests. Review mutation
  refresh failure hides obsolete approval state rather than displaying it as
  current.
- Playback reload removes old revoked object URL state and resets elapsed time;
  playback errors and seek failures produce actionable feedback. Each evidence
  chip has a descriptive keyboard-accessible label and stable source identity.
- Deletion dialog has accessible title/description and safe focus, with busy
  guards and failure feedback. Retention and deletion buttons cannot be
  resubmitted while a request is in flight.

## Executed verification

Testing used the same isolated PostgreSQL 16.2, FFmpeg and fixture models as
Phase 6. For browser rendering, an actual Chromium headless-shell 158.0.8127.0
binary was obtained from the test-only `@sparticuz/chromium@158.0.1` npm
distribution in a temporary directory, not added to the project dependencies.
Playwright ran the built workspace on a virtual HTTPS origin, routing requests
to real FastAPI TestClient and PostgreSQL; Chrome storage and transport are
substituted. No actual browser extension installation or tab capture was
simulated as though it passed native acceptance.

| Scope | Actual result |
|---|---|
| Full backend pytest | **127 passed in 34.87 s** |
| Node extension harness/component regression | **21 passed, 0 failed**, 1.203 s |
| Production TypeScript/Vite build | Passed, Vite bundling 1.47 s |
| Opt-in Chromium workspace tests | **2 passed in 8.52 s** |
| 30 distinct evidence links, same current revision | **30/30** correct source/highlight and real HTMLMediaElement seek within one second, max absolute error **0.031950 s** |
| Native MV3 smoke using available headless shell | **Failed**: chrome-extension navigation net::ERR_ABORTED; native installation/tab tests blocked |

The full suite was rerun after the final build; earlier checkpoint 127 passed in 35.09 s. Python compilation, pip check and changed-file Prettier checks passed.

The 30 links refer to 30 separate fixture segments, one per second in a
35-second artificial WAV tone. Actual source IDs from the current API revision
were checked for every link; browser sought the actual audio element, then paused
and compared currentTime. Fixture speech and selection were deterministic; the
tone is not real speech, and these results do not validate native Chrome,
semantic alignment or ASR accuracy. The test logs the measured max error on
each run (values may vary). This is meaningful integration evidence for NFR-03
but is not reference-machine release sign-off.

The browser workflow also exercised real API/DB summary, date confirmation,
approval, private Malayalam note, PDF/DOCX downloads, CSS-width reflow at
710/390/320 px (710 is an enlarged-layout proxy, **not** browser zoom), mobile
keyboard focus trap/restore, skip navigation, dark-mode computed colors, task
filter, history reopening, successful transcript correction with invalidation
of old approvals, cancellation of the delete dialog with Escape, confirmed
deletion and immediate API 404.

Observed earlier failures: the pre-existing browser fixture lacked the account
field required after Phase 5 and stalled at loading. Updating it allowed the
real browser test to run. Tightened login validation initially exposed a
similar old recorder harness fixture; corrected its login shape, not the
security rule. Browser assertions initially matched overlapping claim/revision
text or checked color mid-transition; source/output IDs, scoped locators and
auto-waiting computed CSS fixed these test defects. All final stated automated
tests passed. The native URL failure remains unresolved, not papered over.

## Run on a reference machine

Follow `docs/testing.md`, with the app configured and a dedicated test database.
Use the desktop Chrome GUI on Ubuntu or the Windows host for native tab
recording; the WSL shell does not substitute for the browser's extension
manager. If using headless Chromium for the test workspace only:

```bash
npm --prefix extension ci
npm --prefix extension run build
npm --prefix extension test
.venv/bin/python -m pytest -q
CHROMIUM=/path/to/chromium .venv/bin/python -m pytest -qs tests/browser_review.py
```

For native MV3 smoke execute `tests/chromium_smoke.py` with full Chromium
that supports extensions. For tab capture and audio release, perform the
actual popup/extension workflow from `docs/testing.md` and record physical
timing, audio output, OS, browser version and reference hardware.

## Remaining acceptance gates

- Desktop Chrome native tab capture, consent gesture, popup 19/20 within 2s,
  track/audio release within 2s, browser/service worker restart, actual 200%
  browser zoom, all screens keyboard/readability and cross-owner UI walkthrough.
- Consented English, Malayalam and mixed human recordings and local models:
  full SRS 60 corpus and 10×10-minute processing test, blinded annotation and
  user evaluation. Phase 6 provides tools but results are pending.
- Native export visual inspection in actual desktop PDF/Word; long recordings,
  model/GPU/peak-memory/end-to-end benchmarking and unattended 24-hour purge.
- Final clean Ubuntu deployment and archive/demonstration acceptance remain
  separate work. No user data modified and no credentials or private fixtures
  committed. This checkpoint is not production release sign-off.
