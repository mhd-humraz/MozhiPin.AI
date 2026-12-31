# Installation (Ubuntu)

The checked-in `README.md` contains detailed Ubuntu setup for the existing Phase 3 deployment. Phase 5 adds a standalone stop, independently supervised retention timer and health script but does **not** replace the partially containerized deployment.

1. On Ubuntu 24.04 install Git, Python 3 and venv, FFmpeg, mkcert, Docker Engine with Compose v2, Node 24/npm 11, font and rendering dependencies; see README.md for exact package and model install steps.
2. Run `./infra/setup.sh` to create private directories, fresh random local database credentials and HTTPS certificates; never commit `.env` or private keys.
3. Run `./infra/db.sh up -d --wait`, install backend Python dependencies from `backend/requirements.lock`, then run `.venv/bin/alembic -c backend/alembic.ini upgrade head`.
4. Download Faster-Whisper Small into `private/models/small` and install local Ollama `qwen3:0.6b` using the README instructions.
5. Build with `npm --prefix extension ci && npm --prefix extension run build`; Chrome Developer mode → Load unpacked → `extension/dist`.

Start API with `./infra/start.sh`; in a second terminal start one worker using `./infra/worker.sh`. Provision local accounts using `PYTHONPATH=backend .venv/bin/python -m app.accounts`. Verify with `./infra/health.sh`. Stop foreground processes with Ctrl+C and run `./infra/stop.sh` to stop service containers **without deleting volumes**. Install the independent retention timer once with `bash infra/retention-service.sh install` and check it with `bash infra/retention-service.sh status`. If systemd is unavailable, supervise `bash infra/retention.sh`. The timer needs an available database and running user manager. Existing host startup remains split-host. Full Docker Compose services for FastAPI, Celery, Nginx, FFmpeg and Ollama remain a release task, as do clean-machine verification and browser permission tests.
