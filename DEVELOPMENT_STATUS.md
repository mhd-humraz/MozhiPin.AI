# MozhiPin AI · Phase 1

**29 December 2026 · build 0.1.0**

Implementation and local integration checks are complete. Native Chrome load and the Ubuntu Compose installation are still awaiting verification. This is a development build for a private local demonstration.

## Acceptance checklist

| Phase 1 check | Observed result |
| --- | --- |
| Backend starts | Passed. Uvicorn served health and authenticated HTTPS requests |
| Database migrations | Passed. Fresh PostgreSQL 17 schema, upgrade, model comparison, downgrade and upgrade |
| Extension builds | Passed. Clean npm install, TypeScript check and Vite production bundles |
| Extension loads in Chrome | Pending. Chromium exited before profile creation because the execution sandbox denied its process singleton socket |
| Login and logout | Passed. Local provisioning, Argon2id, rejection of invalid credentials, sign-out and password-change revocation |
| User isolation | Passed. A second owner could neither list nor open, upload, read media, change retention or delete another owner's source |
| Valid file imports | Passed. Synthetic MP3, WAV, M4A, WebM and MP4 with audio, plus a 250 MiB WAV and a 60-minute WAV |
| Invalid files | Passed. Empty, garbage, mismatched container, unsupported suffix, video-only, oversize request and 60-minute-plus-one-second WAV rejected |
| Persistence | Passed. A new Uvicorn process found the existing validated session in PostgreSQL. Native browser restart remains a manual check |
| Consent | Passed. Missing authorization and false, non-boolean and stale notice submissions blocked. Browser form requires fresh permission |
| Deletion and expiry | Passed. Subsequent access denied and files removed. Expired rows are excluded before sweeping |
| Navigation | Passed in JSDOM. Built popup and worker message flow plus every workspace screen, theme, import, history, deletion and logout. Native browser layout, keyboard and zoom checks remain |
| Tests | 25 passed in 43.32 seconds. No failures or skipped pytest tests. The optional native smoke check is separate |

## Verification record

The test host ran Linux x86-64, Python 3.12.16, PostgreSQL 17.12, FFmpeg 7.1.6, Node 24.24.0, npm 11.21.3 and Vite 6.4.6. The clean Python install passed pip check. The test suite used an ephemeral schema and generated tones, silence and video fixtures. A real TLS connection connected the packaged workspace to FastAPI. Chrome APIs were simulated in that suite. Chromium 154.0.8024.0 was installed for the separate native attempt. Docker was absent, so PostgreSQL ran as a native process. Compose YAML and shell syntax were checked separately. The developer machine's mkcert trust installation was not exercised here.

The schema checks also cover duplicate requests, changed payloads, media byte ranges, invalid time zones, out-of-range segment offsets and cross-revision evidence. The size test writes and uploads exactly 262,144,000 bytes. The over-limit check uses a declared length of 262,144,001 bytes and a direct limit check.

## Before the college demonstration

- [ ] Follow the Ubuntu setup, verify trusted HTTPS in Chrome and run the native smoke check in the README.
- [ ] Load the unpacked folder in Chrome, confirm permissions and current tab, then test the popup and all links using the keyboard at 200% zoom. Confirm Malayalam display in both themes.
- [ ] Import a permitted recording, restart Chrome, sign in and verify history. Check a second account and confirm deletion.
- [ ] Obtain documented research permission before collecting speech. No English, Malayalam or mixed recordings, model weights or inference measurements were supplied. The independent preflight ran with zero samples.

## Scope and limits

- A failed binary submission can leave a consented, incomplete metadata entry. It has no saved invalid media and expires within 24 hours. Same-form retries reuse the request key.
- A local OS account with direct filesystem or database privileges is trusted. No remote deployment, encrypted file vault, backups or multi-machine configuration are provided. Cleanup runs while the service is active and on startup.
- Files with multiple audio streams are validated using the first audio stream. The local validation timeout is 180 seconds plus up to 20 seconds for probing. An unusual container or slow machine can require re-encoding.
- The action-items page explains its later availability. No generated examples or simulated recording controls are installed. The complete SRS T01–T10 release matrix remains a later milestone.

## Remaining Phase 2 work

1. Confirm target Chrome builds and whether microphone mixing is required. Add tabCapture and offscreen permissions only when capture is implemented.
2. Add selected-tab consent, source revalidation, single-recording enforcement, badge and elapsed time, audible monitoring, Stop, Discard and interrupted-source recovery. Test popup closure, service-worker restart and track release.
3. Persist owner-bound temporary chunks, finalize media, confirm transfer, remove temporary copies and support explicit Process with job progress, failure handling and idempotent retries.
4. Implement private playback, clock-preserving audio preparation, silence handling and timestamped multilingual Faster-Whisper transcription. Verify consented CPU and available GPU runs before choosing a model.
5. Store raw revision zero and immutable edited transcript revisions. Verify segment seeking and reopen both versions after restart. Keep evidence-based notes, extracted tasks and approved exports for Phase 3.
