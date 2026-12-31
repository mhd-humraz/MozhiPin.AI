# System architecture

The actual Phase 3 topology is:

```mermaid
flowchart LR
    User[Owner] --> Chrome[Chrome MV3 extension: popup and workspace]
    Chrome --> Recorder[Offscreen tab audio capture and IndexedDB chunks]
    Chrome -->|HTTPS loopback bearer token| API[FastAPI]
    Recorder --> Chrome
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis delivery hints)]
    Redis --> Worker[Celery solo worker]
    Worker --> DB
    Worker --> FFmpeg[FFmpeg and speech windows]
    FFmpeg --> Whisper[Faster-Whisper local model]
    Worker --> Ollama[Ollama local model]
    API --> Storage[(Private media files)]
    Worker --> Storage
    API --> Export[Reviewed PDF/DOCX renderer]
```

The API and worker are currently started from separate host terminals; only PostgreSQL and Redis are Compose services. Nginx is not in the checked-in deployment. Browser origin restrictions and mkcert local TLS are used. Media never needs a cloud processing API. See `docs/architecture.md` and `docs/phase-3.md` for details.
