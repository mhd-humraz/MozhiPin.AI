# MozhiPin AI

**Every insight, pinned to its source.**

Phase 2 adds single-tab recording and timestamped transcript review to the Phase 1 import workspace. Run Chrome, FastAPI, PostgreSQL, Redis and one local Celery worker on the same desktop. Original media and transcripts stay on that computer. Capture requires explicit permission each time. There is no microphone capture, translation, summarization or task extraction.

**Validation status** — The integrated worker ran against PostgreSQL, Redis and multilingual Whisper Small. Native Chrome capture still needs desktop verification. Synthetic Malayalam and mixed-language output contained serious errors. Always check it against audio. See [development status](DEVELOPMENT_STATUS.md) and [measured results](research/README.md).

## Install on Ubuntu 24.04 LTS

Use Bash and current desktop Chrome (minimum 116). If Docker Engine and Compose v2 already work, omit docker.io and docker-compose-v2 below.

```bash
sudo apt update
sudo apt install -y git python3 python3-venv ffmpeg openssl libnss3-tools mkcert docker.io docker-compose-v2 nodejs npm curl
sudo systemctl enable --now docker
git clone https://github.com/mhd-humraz/MozhiPin.AI.git
cd MozhiPin.AI
```

For an existing Phase 1 clone, run `git pull --ff-only origin main` from the project root instead of cloning. Keep the original .env, PostgreSQL volume and private media directory. Stop the previous API before upgrading.

### Dependencies and build

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
.venv/bin/python -m pip check
npm install --prefix "$HOME/.local/mozhipin-tools" node@24 npm@11
export PATH="$HOME/.local/mozhipin-tools/node_modules/.bin:$PATH"
npm --prefix extension ci
npm --prefix extension run build
```

Skip the tools installation if you already use Node 24 and npm 11. Repeat the PATH export in new shells when rebuilding or testing. The extension build includes its own dependencies, artwork and fonts.

### Local services and migration

```bash
./infra/setup.sh
./infra/db.sh up -d --wait
.venv/bin/alembic -c backend/alembic.ini upgrade head
.venv/bin/alembic -c backend/alembic.ini current
```

Setup creates random credentials for new installations and adds a Redis password to a Phase 1 .env. It uses mkcert to install a development CA in your trust stores and issue an HTTPS certificate for 127.0.0.1. Keep its private key, .env and private directory out of shared storage. Restart Chrome to load trust. The database wrapper uses sudo for Docker only when needed. Migration 0002 preserves existing accounts, imports and consent records. Use a dedicated local directory and keep private data out of automatic cloud backups.

### Get the local model

```bash
.venv/bin/hf download Systran/faster-whisper-small --local-dir private/models/small
```

This one-time download needs Internet access. Runtime inference uses local files only. Use the multilingual weights, including tokenizer.json, config.json and model.bin. Optionally compare Tiny with `.venv/bin/hf download Systran/faster-whisper-tiny --local-dir private/models/tiny`. Change WHISPER_MODEL in .env to the installed directory name, then restart the worker. Small is the default. See [configuration](docs/architecture.md) for CPU, GPU and vocabulary settings.

### Provision accounts on a new installation

```bash
PYTHONPATH=backend .venv/bin/python -m app.accounts
PYTHONPATH=backend .venv/bin/python -m app.accounts
```

Create two different accounts for isolation tests. Existing users can sign in with their Phase 1 credentials. Usernames allow 3–40 letters, digits, dots, underscores or hyphens. Passwords must contain 12–128 characters.

## Start each day

From the project root, start the API in terminal 1. The script starts PostgreSQL and Redis and upgrades the database.

```bash
./infra/start.sh
```

From the same directory in terminal 2, check the API and start one worker. Keep both terminals open while processing.

```bash
curl --fail https://127.0.0.1:8443/api/v1/health
./infra/worker.sh
```

Health checks the API and schema. A queued job also needs Redis and the worker. Closing Chrome after the job is accepted leaves it running. To shut down, press Ctrl+C in the worker and API terminals, then run `./infra/db.sh stop`. Preserve both named volumes.

## Load and use the extension

1. Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select the built `extension/dist` folder. Pin the extension. Use **Reload** after a rebuild. The expected ID is `diockgjofjblofdpbdghdoemejcffofn`.
2. Open the workspace and sign in. Play audio in an ordinary HTTP or HTTPS tab. Invoke the toolbar icon on that tab. Verify the source, select Academic or Meeting and choose English, Malayalam, Mixed or Auto.
3. Confirm permission and select **Start recording**. Only the selected tab is captured. Your own voice may be absent. **Import recording** accepts a permitted MP3, WAV, M4A, WebM or MP4 instead.
4. Look for the REC badge. Closing the popup or switching tabs keeps the original source. Reopen the popup to check levels, elapsed time, Stop or Discard. Sign-out and source loss interrupt capture. A remaining clip is available to that account for review.
5. Review the title, source, time and audio before choosing **Process recording**. For imported recordings select Process on the details page. Incomplete recordings require a deliberate decision to process the saved portion. Each source is limited to 60 minutes and 250 MiB. Capture stops slightly early to reserve finalization space and also stops on login expiry.
6. Reopen session history to monitor progress. Select a timestamp or transcript text to play from that point. Search, adjust speed, edit a line or speaker and save a new revision. Compare with Original or copy the selected transcript. Correct uncertain words before relying on them.

## Recovery

| Symptom | Action |
| --- | --- |
| Service offline | Check the health command, local certificate and API terminal. Reopen Chrome after changing trust. |
| Start denied | Invoke the toolbar on the intended normal webpage, confirm permission again, or use Import. |
| Browser closed or transfer interrupted | Sign back into the same account, open the popup and choose Review recording. Retry within 24 hours. Only committed chunks can be recovered. |
| Queued indefinitely | Check `./infra/db.sh ps` and the worker terminal. A recovered broker may take up to a minute to receive the next delivery. |
| Worker crash | Restart the worker. An expired two-minute lease is reclaimed automatically. Retry from session details after repeated failures. |
| Missing weights or GPU error | Install the selected multilingual directory or set WHISPER_DEVICE=cpu and restart the worker. Retry on the same session. |
| No speech detected | Listen to the source and verify that the tab produced audio. Use a permitted recording with audible speech. |
| Another editor saved first | Reload latest, compare the intervening edit, then save your correction against that revision. |

## Checks and reference

See [tests and native browser procedure](docs/testing.md), [architecture and API](docs/architecture.md), [research](research/README.md) and [development status](DEVELOPMENT_STATUS.md). The repository excludes credentials, recordings, model weights, dependency directories and extension build output.
