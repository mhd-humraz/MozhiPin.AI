# Editable Mermaid diagrams (source-based, provisional)

These diagrams are editable text using Mermaid and reflect current Phase 3 code boundaries; they are not a claim of Phase 4 functional verification.

## Use case
```mermaid
flowchart LR
  Owner[Owner] --> Login[Sign in]
  Owner --> Consent[Confirm permission]
  Owner --> Capture[Record tab or import media]
  Owner --> Review[Review transcript and source-linked notes]
  Owner --> Tasks[Edit and approve tasks]
  Owner --> Export[Export PDF or DOCX]
  Owner --> Delete[Delete session]
```

## DFD Level 0
```mermaid
flowchart LR
  Owner[Owner] -->|recording and edits| MozhiPin((MozhiPin AI))
  MozhiPin -->|transcript, claims, tasks, exports| Owner
```

## DFD Level 1
```mermaid
flowchart LR
  Owner[Owner] --> Capture[1 Capture and import]
  Capture --> Media[(Private media)]
  Capture --> ASR[2 Transcribe]
  ASR --> Transcripts[(Revisions)]
  Transcripts --> Draft[3 Generate source-linked facts]
  Draft --> Review[4 Review and export]
  Review --> Results[(Drafts outputs tasks)]
  Review --> Owner
```

## DFD Level 2
```mermaid
flowchart LR
  Media[(Media)] --> Decode[2.1 Decode FFmpeg]
  Decode --> VAD[2.2 Detect speech]
  VAD --> ASR[2.3 Faster-Whisper]
  ASR --> Checkpoint[(Lease and checkpoint)]
  Checkpoint --> Segments[2.4 Persist immutable segments]
  Segments --> Revision[(Transcript revision)]
```

## Entity relationship
```mermaid
erDiagram
  USERS ||--o{ SESSIONS : owns
  USERS ||--o{ LOGINS : authenticates
  SESSIONS ||--|| CONSENT_RECORDS : requires
  SESSIONS ||--o| MEDIA_FILES : contains
  SESSIONS ||--o{ PROCESSING_JOBS : schedules
  SESSIONS ||--o{ TRANSCRIPT_REVISIONS : versions
  TRANSCRIPT_REVISIONS ||--o{ TRANSCRIPT_SEGMENTS : contains
  TRANSCRIPT_REVISIONS ||--o{ DRAFTS : drafts
  DRAFTS ||--o{ OUTPUTS : proposes
  OUTPUTS ||--o{ EVIDENCE_REFERENCES : cites
  OUTPUTS ||--o| ACTION_ITEMS : details
  ACTION_ITEMS ||--o{ TASK_EVENTS : changes
```

## Class diagram
```mermaid
classDiagram
  class Session { id; owner_id; state; retention_until }
  class Revision { id; session_id; number }
  class Segment { id; revision_id; start_ms; end_ms; text }
  class Draft { id; revision_id; edition; state; stamp }
  class Output { id; revision_id; kind; approval }
  class ActionItem { id; output_id; title; confirmed_date; progress }
  Session "1" --> "*" Revision
  Revision "1" --> "*" Segment
  Revision "1" --> "*" Draft
  Draft "1" --> "*" Output
  Output "1" --> "0..1" ActionItem
```

## Sequence diagram
```mermaid
sequenceDiagram
  actor Owner
  participant UI as Chrome extension
  participant API as FastAPI
  participant DB as PostgreSQL
  participant Q as Redis / Celery
  participant Model as Local Whisper and Ollama
  Owner->>UI: Consent and import
  UI->>API: Create session and upload
  API->>DB: Store consent and media metadata
  Owner->>UI: Process
  UI->>API: POST process (idempotency key)
  API->>DB: Enqueue durable job
  Q->>DB: Claim lease
  Q->>Model: Decode transcribe and generate when requested
  Model-->>Q: Evidence candidates
  Q->>DB: Save revision and draft
  UI->>API: Review and approve by revision
  API->>DB: Validate source and stamp
  API-->>UI: Approved export
```

## Activity diagram
```mermaid
flowchart TD
  A([Start]) --> B[Sign in and confirm consent]
  B --> C{Record or import?}
  C --> D[Validate media]
  D --> E[Process and transcribe]
  E --> F{Transcript accurate?}
  F -->|No| G[Correct and create revision]
  G --> H[Generate linked draft]
  F -->|Yes| H
  H --> I{Evidence supports claim?}
  I -->|No| J[Reject]
  I -->|Yes| K[Approve]
  J --> L[Export approved content]
  K --> L
  L --> M([End])
```

## Architecture diagram
```mermaid
flowchart LR
  Extension[Chrome MV3] -->|TLS| API[FastAPI]
  Extension -->|tabCapture| Offscreen[Offscreen recorder]
  API --> Postgres[(PostgreSQL)]
  API --> Store[(Private media)]
  API --> Redis[(Redis)]
  Redis --> Celery[Celery solo worker]
  Celery --> Whisper[Faster-Whisper]
  Celery --> Ollama[Ollama]
  Celery --> Postgres
```

For draw.io delivery, import Mermaid source or manually recreate and validate against implementation before final signoff.
