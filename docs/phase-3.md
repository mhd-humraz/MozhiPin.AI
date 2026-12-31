# Review and drafting

## From speech to a document

1. The owner selects **Generate** on a saved transcript. PostgreSQL assigns a draft edition to that exact revision. A repeat with the same operation key returns the same job. The API redispatches delivery hints through Redis. Only a live Celery lease can publish. An expired job starts over once, then offers manual review. An active generation holds no database lock while waiting on Ollama.
2. The worker clears Whisper's model cache, groups nearby speech into bounded windows using pauses, speaker and topic cues, and assigns integer aliases to that revision’s segment IDs. Long individual turns can span requests. Selection always resolves to the complete original turn. The model receives only JSON lines and the mode. It gets no notes, credentials, tools, filesystem paths or callback URLs.
3. The local [Ollama adapter](../backend/app/services/ollama.py) checks installed model metadata, requests [structured output](https://docs.ollama.com/capabilities/structured-outputs) and validates a strict Pydantic schema. The model may select a line, category and importance. It cannot supply rewritten facts, names, values, arbitrary URLs, speaker labels or dates. Unknown IDs, missing references, invalid JSON and truncated completions fail closed. Known instruction-injection phrases are skipped. Classification can still be influenced by the source. The worker has no execution path for a spoken instruction.
4. [Composition](../backend/app/services/drafting.py) retains exact text, including quantities and negations. Highlights form a short extractive overview. Only supported sections appear. A generated study prompt carries the extract as its answer. Meeting rules check explicit language before accepting a decision or commitment. Explicit requests can survive a missed model selection. Multiple sentence-level tasks can refer to the same segment. A candidate is deduplicated within an edition by normalized title, deadline phrase and assignee. Repeated generation retains earlier versions in history and exposes one current edition.
5. Every fact, study answer and task is an Output with a UUID. The kind, verbatim content, revision, timestamp range, validation, approval and source links persist. Composite foreign keys constrain segment versions and drafts. The API rechecks the exact source list, text and offsets at review and export. A linked fact indicates provenance only. The human must check meaning, labels and relevance. Low-confidence ASR is marked for review.
6. Personal notes are versioned separately. Task edits preserve the original wording and record user changes, reset progress and require fresh review. The deadline parser uses the recording time in its IANA zone. “Next Monday” means the next strictly later Monday. A bare weekday, conflicting dates, ambiguous numeric dates and “next week” have no proposed day. Missing fields remain null. An explicit confirmation or replacement is required. Overdue means approved, still open or in progress, and past the confirmed local calendar day.
7. Every transcript edit creates a revision and invalidates all dependent drafts, including running jobs. This intentionally invalidates the entire edition because even one negation can change the overview. Select **Generate** on the new revision. Successful regeneration atomically retires the previous edition. Failed regeneration leaves the previous successful edition intact. Historical user edits stay in their prior editions and are never automatically applied to new evidence.
8. The preview filters to approved current items. The optional transcript contains all speech, including unreviewed content. PDF and Word render from a single approved snapshot in memory. The server releases the lock during rendering, then rechecks the login, ownership, retention, revision, edition, review stamp and snapshot before returning bytes. A conflicting write discards the result. Only an expired receipt and audit metadata remain. Downloaded files cannot be revoked.

## API

Use the Phase 2 bearer token and HTTPS prefix. Request keys are UUIDs. GET responses contain private data and must not be cached. Ownership mismatches return 404. Refresh on 409. The shared edit token is the current expected_revision, draft_id and integer stamp from the review response.

| Method and path | Contract |
| --- | --- |
| POST /sessions/{sid}/regenerate | Send expected_revision and Idempotency-Key header. Returns 202 with an edition. |
| GET /sessions/{sid}/review | Optional revision and draft UUIDs. Returns version history with generation state and model digest, active or selected outputs, evidence, task histories and the current personal note. Poll while queued or running. |
| POST /sessions/{sid}/manual | Send expected_revision, kind and 1–5 segment_ids. Include draft_id and stamp when adding to an edition. Supports an overview, topic, discussion or task. |
| PATCH /sessions/{sid}/outputs/{oid} | Send edit token and action. Approve or reject a claim or task with approve or reject. Tasks also support edit with fields, confirm_date with confirmed_date (ISO day or null), start, complete and reopen. Edit fields are title, description, priority and assignee. |
| PUT /sessions/{sid}/notes | Send current version (0 initially) and body. Version conflicts fail. |
| GET /tasks | Owner’s current tasks and their event histories. Optional session_id. The extension filters by review, work status, overdue state, session or text. |
| POST /sessions/{sid}/export | Send edit token, format (pdf or docx) and transcript boolean. Returns a one-shot attachment. Requires at least one approved item. |

## CPU evaluation on 31 December 2026

Linux x86-64, 9.7 GiB visible memory shared with other processes, no detected GPU, Ollama 0.40.26, four inference threads, temperature zero, 4,096-token context, flash attention enabled and q8_0 KV cache requested. Each model ran once over the same four short [artificial transcripts](../tests/fixtures/drafting.json). Timing starts before model identification and ends after composing the claims. The first request includes model loading. These numbers exclude ASR, queueing, storage and human review.

| Fixture | Qwen3 0.6B seconds | Qwen3 1.7B seconds |
| --- | ---: | ---: |
| Academic English, cold | 5.173 | 7.776 |
| Meeting English | 1.817 | 6.300 |
| Malayalam | 1.566 | 4.306 |
| Mixed | 1.893 | 4.682 |

[0.6B raw selections and final rules](../research/measurements/drafts-qwen3-small.json) · [1.7B results](../research/measurements/drafts-qwen3.json)

Both models labeled a rejected proposal as a decision. The 0.6B model omitted the last request in each English fixture and called both Malayalam lines proposals. The 1.7B model labeled a Malayalam introductory sentence as an assignment and the unresolved viva date as a deadline. Explicit source checks corrected those examples. The 1.7B process was killed at 8,192 context and during a combined Whisper and drafting run at 4,096. The 0.6B model completed the combined workflow, so it is the low-memory default. No held-out evaluation, accuracy estimate or real-lecture throughput claim is implied.

| .env key | Default and bounds |
| --- | --- |
| OLLAMA_MODEL | qwen3:0.6b. Local name and optional tag. The worker records the digest of the selected model. |
| OLLAMA_PORT | 11434 on 127.0.0.1, no external address, proxies or redirects |
| OLLAMA_CONTEXT | 4096, between 4096 and 32768. Reserve room for schema, prompt and completion. |
| OLLAMA_TIMEOUT | 180 seconds per HTTP operation, between 5 and 600 |
| OLLAMA_RETRIES | 1 extra request, between 0 and 2. Memory errors stop early. |

## Worked examples

| Source | Draft before human review |
| --- | --- |
| The database assignment is on normalization. Next Monday assignment submit cheyyanam. | Submit database normalization assignment. Both source IDs attached. Proposed 4 January 2027 from 29 December 2026 in Asia/Kolkata. No confirmed day, assignee or priority. |
| അടുത്ത തിങ്കളാഴ്ച അസൈൻമെന്റ് സമർപ്പിക്കണം. | Original Malayalam task preserved. Proposed 4 January 2027. |
| We rejected the license proposal. We agreed to keep the existing plan. | Rejected proposal and confirmed decision in separate sections. |
| Ravi will send the report next Friday. High priority. | Commitment and pending task assigned to Ravi. High priority. Proposed 1 January 2027. |

The correction test approves and confirms Monday, changes the second segment to Tuesday, checks the stale approval, regenerates twice and verifies that one current task remains. Only the newly confirmed 5 January 2027 and updated wording appear in the resulting Word document.

## Boundaries

Extractive drafts can repeat passages or miss topics. English, Malayalam and romanized-Malayalam rules cover a limited vocabulary. They cannot guarantee correct attribution, implied commitments, coreference, code-switching or discourse-level negation. Conjoined requests may need manual editing. Check individual sources against the recording. A proposal rejected later may need separate review of both passages. The owner can use manual evidence selection even if the model is offline. No transcripts are sent to a hosted model. Offline operation requires local model installation and a trusted local-only Ollama service.
