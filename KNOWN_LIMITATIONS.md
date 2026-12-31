# Known limitations and release gates

- **Not a validated Phase 4 release.** Native Chrome MV3 tab capture, popup timing, real audio track release and a 200% zoom/keyboard audit require graphical target-hardware testing.
- The published Phase 3 record has 63 Python tests, 10 extension tests, one Chromium fixture review, and one live synthetic worker check. They are historical logs, not new Phase 4 runs.
- No 60-recording consented corpus or user-study measurements exist in the repository. WER, CER, task F1, supported-claim rates and user time-savings remain pending.
- Malayalam ASR made script errors on synthetic input; mixed-language transcripts and deadlines need human correction.
- Current development deployment starts Python services on the host and PostgreSQL/Redis in Compose. Full containerized API/worker/Nginx/Ollama setup is **not yet implemented**.
- Playback buffers WAV instead of byte-range seek. Browser recovery preserves committed chunks only. Downloads cannot be revoked after users save them outside MozhiPin.
- Complete 10-minute processing SLAs, popup 19/20 opening target, 30-link timestamp seeking, physical GPU performance and fresh Ubuntu installation are unverified.
- No original SRS or Project Guide file is present in the inspected repository tree; full FR-01..FR-24 and NFR-01..NFR-08 signoff requires the authoritative documents.
