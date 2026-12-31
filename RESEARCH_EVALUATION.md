# Phase 4 research evaluation

**Status: pending consented human corpus and participant study.** The earlier synthetic speech and model-selection experiments are engineering probes, not lecture/meeting accuracy estimates. Do not report their figures as human-study results.

## Corpus and protocol

Target 60 consented recordings: ten lectures and ten meetings per language group (English, Malayalam and mixed Malayalam-English). Allocate recording IDs to a 36/12/12 development/validation/held-out split before model tuning, stratifying across all six language-by-mode cells. Keep held-out annotations inaccessible during tuning. The same recording, source transcript, ASR model, language model, seed, hardware and decoding settings must be used for a paired direct-vs-fact-first comparison; report per-recording outcomes. Log transcription revisions and evidence timestamps.

## Input format and measured outcomes

Populate a private JSON list based on `research/evaluation_template.json`. Each observation must have recording_id, split (development/validation/held_out), language (en/ml/mixed), kind (lecture/meeting), reference_transcript and predicted_transcript. Optional keys: gold_tasks and predicted_tasks (lists of stable, manually matched action identifiers), assignee_correctness, deadline_correctness, supported_claims, unsupported_claims, omitted_important_facts, correct_evidence_links, total_evidence_links, processing_seconds, audio_seconds, peak_memory_mb, failed, manual_minutes, assisted_minutes, remaining_errors, participant_count, approach and model. Use an annotation protocol with multiple reviewers and adjudication for tasks and factual support. Treat unknown fields as missing, not zero.

The scorer computes edit-distance WER/CER, exact matched task precision/recall/F1 and real-time factor (processing time / audio duration). Task IDs must be aligned by a human adjudicator before scoring. Other fields are preserved as measured; assignee/deadline correctness and evidence support require manual adjudication. Record actual process memory with a documented measurement tool. A task not assigned an owner or date is not automatically wrong. Compare paired observations only where both approaches have the same recording IDs, transcript and model; do not compare unmatched aggregate rows.

```bash
python3 research/evaluation_metrics.py research/data/consented_annotations.json --output research/results/evaluation
```

This produces observation-level CSV and split-level JSON **only when input observations exist**. No real-data result CSV, accuracy score, research chart or participant claim has been generated. For charts, use the resulting CSV only after validating sample counts, missingness and split boundaries. Never place private recordings or identifiable transcripts in distributable archives.
