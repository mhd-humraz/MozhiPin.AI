# Phase 6 — AI quality and evaluation checkpoint

**2026-12-31** · branch `phase-6-ai-evaluation`, based on the Phase 5 follow-up commit
`eef9e5b156506831a96b6752355b3b6323b111ce`. This is a development checkpoint, not a declaration of SRS completion.

## Fixed in this checkpoint

- The broad future-tense task heuristic identified software predictions and
  educational statements as human action items. English candidates now require
  an explicit action verb or request/commitment form. Known inanimate subjects,
  negative and tentative clauses, questions and injection-like text are rejected.
  Named vocative and obligation forms are recognized; unknown owners remain null.
  Clearly separate named commitments can be split, but not detached from a
  negated or conditional sentence. Malayalam filler expressions are not names.
  The rules remain conservative and can miss unfamiliar verbs, idioms, names
  and implied requests; no claim of improved population-level F1 is made.
- Mixed-language recognition previously marked every English-only segment
  uncertain, even legitimate English code switching. Missing Malayalam script
  now flags a Malayalam-only request, not each mixed-language segment. Language
  mismatches outside English/Malayalam in auto/mixed and existing low-confidence,
  no-speech and compression flags still warrant review. This changes metadata,
  not speech recognition weights or Malayalam transcription accuracy.
- Research metrics distinguish zero from unavailable observations and undefined
  ratios. NFC normalization, word/character edit counts, one-to-one task matches,
  duplicate false positives, explicit null fields, unsupported claims, evidence
  accuracy, failed runs and paired time observations are covered. Validate consent,
  recording identity, declared speaker-group leakage, stratified 36/12/12 corpus
  and matching paired model/transcript/parameters. Results include denominators,
  macro/micro scores and paired deltas, separated by split and language; no
  held-out aggregate is used for model selection.
- `research/compare_summary_approaches.py` provides a paired local Ollama
  experiment on identical transcript input, context and model settings. Direct
  candidates can contain unsupported claims; preserve them for independent
  annotation, never import them into application approvals. Task labels and
  factual correctness require a human rubric. Excludes generated study aids
  from factual comparisons. Explicit consent, split selection and held-out
  freeze confirmation, local model digest verification, private exclusive
  output files, and safe failure handling. No actual model comparison ran here.
- `research/README.md` documents manifest fields, split protocol, private output,
  annotation, metrics and scope. `REQUIREMENTS_TRACEABILITY.md` retains blocked
  real-corpus and native acceptance gates. No real corpus, user data or weights
  are included.

## Executed verification

Use the same isolated PostgreSQL 16.2 / FFmpeg Linux environment as Phase 5.
No production database or project recordings used. The targeted speech/draft/
review regression run passed 55 tests; the first full suite passed 109 tests.
The final full suite passed **110 tests in 30.35 seconds**. Fixture model responses do not
establish actual model quality. Previous Phase 5 Node suite (19 tests),
TypeScript/Vite build and opt-in real Redis/Celery recovery test (1 passed) are
in `docs/phase-5-progress.md`; the extension was unchanged in this checkpoint.

The empty-evaluation CLI was actually invoked with `[]` in a temporary directory.
Its JSON reported `status: pending`, zero observed recordings, zero observations,
and no CSV was produced. The JSON file was created with mode 0600. No accuracy
or participant outcomes were computed.

## Remaining gates

- Run on reference Ubuntu/desktop Chrome: native tab audio, popup closure/reopen,
  19/20 openings within two seconds, resource release within two seconds,
  service-worker restart, keyboard/200% layout, Malayalam visual and 30 seeks
  within one second. Browser unavailable here.
- Run real local Faster-Whisper and Ollama with 60 consented human recordings;
  existing synthetic historical data is not a human corpus. Current task
  heuristics and ASR are not guaranteed accurate. Measure actual recognition
  errors, correct/unsupported/omitted facts, task fields and evidence, peak
  memory/GPU, 10×10-minute workloads and manual vs assisted user study.
- Freeze configuration on development/validation before held-out scoring.
  Research runner does not itself collect independently blinded annotations,
  establish consent truth, record external Ollama peak memory or enforce
  participants' identity grouping. The current scorer supports one observation
  per recording/approach; additional multi-reviewer designs need separate data.
- Complete reference-device native browser, systemd unattended retention,
  target Compose installation and 24-hour purge verification. All prior
  application limitations remain unless specifically resolved.
- No release sign-off or merge to main. The development branch provides actual
  fixes and repeatable tools; external acceptance requirements remain open.
