# Phase 2 speech measurements

The measurements folder contains the actual outputs from one CPU run per model and setting. There were **three synthetic source clips and no consented human clips**. Auto reuses the English recording. The files use eSpeak NG voices, including a concatenated Malayalam–English–Malayalam example. These fixtures cannot establish lecture accuracy. Do not extrapolate the short timings to hour-long recordings.

| Input | Audio seconds | Small wall seconds | Tiny wall seconds |
| --- | ---: | ---: | ---: |
| English | 4.758 | 6.460 | 4.701 |
| Malayalam | 4.258 | 16.923 | 1.165 |
| Mixed | 4.303 | 5.613 | 5.184 |
| Auto on English | 4.758 | 6.315 | 2.687 |

Small took 4.228 seconds to load. Tiny took 0.990 seconds. Linux process peak RSS was 703,548 KiB and 348,972 KiB respectively. CTranslate2 reported zero CUDA devices. Both ran CPU int8 with four inference threads. Times include PCM conversion, speech detection and decoding, excluding upload, media validation, model load and queue time. Runs were sequential within each process. This shared environment had other activity. RTF is processing time divided by clip length.

Small reproduced the English sentence with both the English hint and automatic detection. On Malayalam it emitted Devanagari instead of Malayalam script. The mixed clip retained the central English request and misheard the Malayalam phrases. Tiny was faster on the short examples but made substantial errors in every group. Keep Small as the initial model and manually check words and names. No WER, CER or target-language accuracy claim follows from these tests.

The baseline files use default temperature retries. Small spent 96.123 seconds on the Malayalam fixture and returned no segment. The second runs use temperature zero, a five-token repetition constraint and a 1.08 repetition penalty. They reduced repeated decoding but did not resolve the script issue. The current code flags missing Malayalam script for review and omits a probability when the language is forced. Historical JSON reflects the metadata at measurement time.

## Reproduce locally

Use the application venv and the root directory. Keep the generated fixtures private. The generator writes en.wav, ml.wav and mixed.wav in research/data/synthetic/. Keep participant recordings outside this generated directory.

```bash
.venv/bin/python -m pip install espeakng-loader==0.2.4
.venv/bin/hf download Systran/faster-whisper-small --local-dir private/models/small
.venv/bin/hf download Systran/faster-whisper-tiny --local-dir private/models/tiny
.venv/bin/python research/synthetic_speech.py
mkdir -p research/results
for model in small tiny; do
  WHISPER_DEVICE=cpu PYTHONPATH=backend .venv/bin/python research/compare_models.py "$model" > "research/results/$model.json"
done
```

## Independent feasibility check

This script never reads application sessions or calls the application API. The original preflight.json records the Phase 1 environment before model installation. No recordings or model files are bundled.

### Preflight

```bash
python3 research/feasibility.py
```

A null device count means the CUDA runtime was unavailable for inspection. The memory value is the Linux process high-water mark for this command, not model memory or VRAM.

### Optional experiments

Use a separate environment. Install a supported CTranslate2 multilingual Faster-Whisper model directory and a multilingual GGUF instruction model with an embedded chat template locally. Record their versions, licenses and fingerprints privately. Supply only consented clips under the ignored research/data directory. Replace the example paths below with actual local paths.

```bash
sudo apt install -y build-essential cmake libopenblas-dev
python3 -m venv .venv-research
.venv-research/bin/python -m pip install -r research/requirements.txt
umask 077
mkdir -p research/results
.venv-research/bin/python research/feasibility.py \
  --device both --confirm-permission \
  --whisper research/data/whisper-small \
  --english research/data/en.wav --malayalam research/data/ml.wav \
  --mixed research/data/mixed.wav \
  --gguf research/data/instruct.gguf > research/results/first-run.json
```

Repeat a language flag to add clips and preserve input order. The first decode is cold after load. Repeat the same clip as the next input for a warm comparison. Model loading is reported separately. Use a new process per model and device for comparable peak RSS. GPU runs require compatible NVIDIA drivers and runtime libraries, and a GPU-enabled llama.cpp build for GGUF offload. Check actual utilization separately before reporting acceleration. A request for offload alone is not proof of GPU utilization.

The ASR probe uses CPU int8 or CUDA float16, transcribes without translation and leaves the mixed group on automatic language detection. Raw transcripts are omitted unless --include-text is explicitly supplied. The LLM receives only three built-in multilingual echo prompts. Its response tests that it can run and emit text. This gives no translation, summary or task-quality score. Missing inputs and unavailable devices are reported as skipped. Failures include the exception type. Review consent-and-annotation.md before collecting data.

## Phase 6 — paired evidence research protocol (not yet measured)

The new runner compares **direct free-text summarization** with the application's
**fact-first extractive selection and deterministic composition**. It uses the
same locally installed Ollama model/digest, ordered transcript rows, batch
boundaries, context, seed, temperature and thread settings. Order is determined
by transcript hash, not the outcome. Direct claims may be wrong or cite invalid
IDs; they are research candidates only, never approved application output.
The comparison measures these two complete approaches, **not** an isolated
prompt ablation. Fact-first includes deterministic extraction and composition.
Summary durations include local model requests, not ASR or end-to-end time.
Do not compare those durations with SRS T10.

**No consented corpus or participant data is bundled.** Before running:

1. Obtain recording and research consent. Store recordings, transcripts, gold
   annotation and all outputs in a private, ignored directory outside the
   distributable project. Use pseudonymous recording and speaker-group IDs.
2. Freeze 60 recording identities (10 in each language × lecture/meeting cell).
   Within each cell use 6 development, 2 validation and 2 held-out recordings;
   no speaker group can cross splits. A meeting with multiple speakers must be
   grouped with every recording sharing any of those participants, irrespective
   of the nominal session ID. The checker validates supplied group IDs; it
   cannot discover mislabeled people.
3. Tune rules/model on development; use validation for selection. Freeze the
   weights digest, ASR settings, prompts, scoring normalization and annotation
   rubric before held-out use. Stop the application inference worker so the
   offline experiment does not compete with it or another research run.
4. Create a private JSON array with one object per recording. Required fields:
   `recording_id`, `speaker_group`, `consent_confirmed: true`, `split`
   (`development`, `validation`, `held_out`), `language` (`en`, `ml`,
   `mixed`), `kind` (`lecture`, `meeting`), offset-aware `recorded_at`, IANA
   `time_zone` and ordered `segments` (each `start_ms`, `end_ms`, `text`,
   optional `speaker`). Optional `reference_transcript` and `gold_tasks`
   are independently annotated, not generated by a model.
5. Run the paired program for the chosen split. Use a *new* private output
   filename per run; the program refuses overwrites.

```bash
umask 077
PYTHONPATH=backend .venv/bin/python research/compare_summary_approaches.py \
  /path/to/private/manifest.json --split development --confirm-consent \
  --require-complete-corpus --output /path/to/private/development-candidates.json
# After freezing settings, select held_out and add --confirm-frozen-model.
```

The output includes generated claims, source IDs (1-based transcript positions),
input hashes, candidate fact-first tasks and failures. Direct tasks are not
separately extracted: an independent annotator identifies tasks in both summary
outputs using the same rubric. Before scoring, anonymize/blind the approaches to
reviewers and obtain independent factual-support, important-fact omission and
evidence-correctness annotations. For each observed approach/recording add:

- `gold_tasks`: list of objects with unique `id`, optional explicit `assignee`
  and `deadline` (ISO date or null when no owner/date was stated).
- `predicted_tasks`: list with `matched_gold_id` (gold ID or null if unmatched),
  `assignee` and `deadline`. Use one-to-one matches; additional duplicates count
  as false positives. Missing annotations are null; observed zero tasks is [].
  Fields explicitly unknown in gold are scored against explicit null predictions.
- `supported_claims`, `unsupported_claims`, `omitted_important_facts`,
  `correct_evidence_links`, `total_evidence_links`. Split compound summaries
  consistently into independently checkable facts, and validate revision/time
  against the same transcript. Source ID presence alone is not factual support.
- `reference_transcript`, `predicted_transcript` for WER/CER. The scorer uses
  case-sensitive Unicode NFC, trimmed ends, whitespace word splitting, and
  Unicode code points (not grapheme clusters) for CER. Report this policy.
- For *end-to-end* ASR/performance observations use `approach: "asr_only"`
  with `processing_seconds`, `audio_seconds`, `peak_memory_mb`, `failed`;
  collect actual server/model memory separately. Do not attach audio durations
  to summary-only timings.
- For paired user evaluations supply `participant_id` (pseudonym),
  `manual_minutes`, `assisted_minutes`, `remaining_errors`. Counterbalance
  manual/assisted order and avoid repeated practice bias. The current scorer
  supports one observation per recording/approach; larger multi-reviewer or
  repeated participant designs need a separate study table/aggregation.

The scorer outputs row-level CSV and split/language/approach aggregate JSON,
including denominators and paired comparison deltas. Undefined ratios remain
null (including no reference words or no predicted task); missing data is not
converted to zero. It rejects split leakage and mismatched paired transcripts,
model digests, parameters and supplied source hashes. `--require-complete-corpus`
checks balance, not completeness of every annotation or successful inference.

```bash
.venv/bin/python research/evaluation_metrics.py /path/to/private/annotated.json \
  --output /path/to/private/scored-v1 --require-complete-corpus
```

Do not put identifying names or spreadsheet formulas in pseudonymous IDs. Use a
new prefix each run. An empty array produces only a JSON report marked pending;
no CSV or quality chart is generated. This is the observed state at the
Phase 6 checkpoint. No accuracy, participant count or real-time factor is
asserted without measured data. The synthetic regression tests verify software
behavior, not language/model quality.

## Phase 6 follow-up — offline audio, participant study and charts

Use the installed project venv, locally configured multilingual Whisper model,
and private data. Stop the inference worker and other model jobs during each
benchmark. No app database is needed for the offline ASR command, but use a
configured application environment (the extension ID is required by settings).
No network model download is performed. To generate plots, install the optional
research plotting dependency (`python -m pip install 'matplotlib>=3.8,<4'`).

### Actual ASR evaluation

Create one private manifest array with the same consent, recording ID, split,
language, mode (`kind`) and speaker-group fields described above. Add
`audio_path` relative to the manifest's directory (or an absolute private path),
`audio_sha256` (lowercase SHA-256 of the frozen file), and an independently
transcribed `reference_transcript`. Declare digests for the full 60-file
manifest; selected-split files are verified against the declaration and duplicate
digests across splits are rejected. The entire partition is validated before
reading the selected split. The program cannot establish that a declared ID
represents a distinct human or that consent is authentic.

```bash
umask 077
PYTHONPATH=backend .venv/bin/python research/evaluate_corpus.py \
  /private/path/manifest.json --split development --confirm-consent \
  --require-complete-corpus --output /private/path/development-asr.json
.venv/bin/python research/evaluation_metrics.py /private/path/development-asr.json \
  --output /private/path/development-asr-score
```

Run validation, select/freeze the model and settings, then use held_out with
`--confirm-frozen-model`. Combine the resulting observation arrays (not the
aggregate JSON) for a complete-corpus score. The offline runner uses the same
media validation, PCM conversion, VAD, recognition settings, CUDA fallback and
ordered duplicate handling as the main worker. Each clip runs in an isolated
process; model load is cold and included in recognition time. Results record
source and model SHA-256, package/hardware versions, actual device, stage times,
failure type, speech-window misses and ASR process peak RSS. CPU RSS excludes
FFmpeg child peak, system-wide memory, independently running Ollama and VRAM.
The timer excludes browser, network, queue, summary and export; this is **not
the SRS T10 full-workflow performance measurement**. Missing weights fail
closed. A completely absent selected split produces a pending report without
initializing the model.

Results contain transcripts and source fingerprints, so keep the private reports
off GitHub. Use a new output prefix; reports are exclusive 0600 files. The
scorer now separates lecture/meeting as well as split/language/approach and
excludes explicitly failed runs from quality aggregates while retaining failure
counts and observed elapsed times. Annotate failed runs honestly; they are not
perfect/no-error runs. Missing and malformed evidence/task fields are rejected.

### Participant study (separate from corpus annotations)

Use matched, comparable recordings of similar length and difficulty, with
randomized/counterbalanced manual-first and AI-assisted-first order. Do not
count software fixture cases as participants. Predefine remaining-error rubric
and measure from the same task start/end boundaries. Store a private JSON array
with `participant_id`, `trial_id`, `manual_recording_id`,
`assisted_recording_id`, `consent_confirmed: true`, `order` (manual_first /
assisted_first), `manual_minutes`, `assisted_minutes`, `manual_errors`,
`assisted_errors` (nonnegative counts). Use null for unmeasured values. Repeat
trials must have distinct IDs; duplicate trial IDs per person are rejected.
The scorer averages within participant before across-participant means rather
than overweighting people with more trials. It reports actual order counts,
paired sample sizes, preparation times and remaining errors. This is a paired
descriptive analysis, not a causal estimate unless the study design supports it.

```bash
.venv/bin/python research/user_study.py /private/path/trials.json \
  --output /private/path/study-score
.venv/bin/python research/plot_results.py /private/path/development-asr-score.json \
  --split development --output /private/path/asr-development.png
.venv/bin/python research/plot_results.py /private/path/study-score.json \
  --split development --output /private/path/study.png
```

The plotter skips unobserved entries and does not produce a file for entirely
pending data. Empty ASR, scoring, study and chart commands were actually run in
the development environment and produced only pending private JSON, not results.
No real consented recording, participant trial or model weights were present.
