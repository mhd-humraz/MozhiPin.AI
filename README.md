# MozhiPin AI

**Every insight, pinned to its source.**

Phase 3 adds evidence-linked lecture notes, meeting minutes, action items, private notes and reviewed PDF and DOCX exports. Record a permitted tab or import media, check the transcript, generate a local draft, listen to each citation and approve only supported content. The extension never requests microphone access or initiates external actions from speech.

**Validation status** — A local Whisper Small → Qwen3 0.6B job completed on synthetic English audio. Both tested language models made classification errors. The review panel uses verbatim excerpts and conservative task rules. Malayalam ASR on synthetic audio still has serious errors. Correct source text before approving claims. See [development status](DEVELOPMENT_STATUS.md), [draft measurements](docs/phase-3.md) and [speech measurements](research/README.md).

## Install on Ubuntu 24.04 LTS

Use Bash and current desktop Chrome (minimum 116). If Docker Engine and Compose v2 already work, omit docker.io and docker-compose-v2 below.

```bash
sudo apt update
sudo apt install -y git python3 python3-venv ffmpeg openssl libnss3-tools mkcert docker.io docker-compose-v2 nodejs npm curl zstd fonts-noto-core fonts-noto-extra libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 poppler-utils
sudo systemctl enable --now docker
git clone --branch phase-7-ui-acceptance https://github.com/mhd-humraz/MozhiPin.AI.git
cd MozhiPin.AI
```

For an existing clone, run `git fetch origin` then `git switch phase-7-ui-acceptance` and `git pull --ff-only origin phase-7-ui-acceptance` instead of cloning. Install the new font, Pango, HarfBuzz, zstd and Poppler packages above. Keep the original .env, PostgreSQL volume and private media directory. Stop the previous API before upgrading.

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

Setup creates random credentials for new installations and adds a Redis password to a Phase 1 .env. It uses mkcert to install a development CA in your trust stores and issue an HTTPS certificate for 127.0.0.1. Keep its private key, .env and private directory out of shared storage. Restart Chrome to load trust. The database wrapper uses sudo for Docker only when needed. Migrations through 0005 preserve existing accounts, imports, transcripts and consent records. Back up your database before migrating. Phase 3 adds review editions and task edit history. Use a dedicated local directory and keep private data out of automatic cloud backups.

### Get the local model

```bash
.venv/bin/hf download Systran/faster-whisper-small --local-dir private/models/small
```

This one-time download needs Internet access. Runtime inference uses local files only. Use the multilingual weights, including tokenizer.json, config.json and model.bin. Optionally compare Tiny with `.venv/bin/hf download Systran/faster-whisper-tiny --local-dir private/models/tiny`. Change WHISPER_MODEL in .env to the installed directory name, then restart the worker. Small is the default. See [configuration](docs/architecture.md) for CPU, GPU and vocabulary settings.

### Install Ollama and the draft model

Install the Linux service once using the [Ollama instructions](https://docs.ollama.com/linux). The commands below configure a dedicated local-only service. The drop-in changes settings for this computer's Ollama service. If another application manages it, configure an isolated local Ollama instance instead and set OLLAMA_PORT in .env.

```bash
curl -fsSL https://ollama.com/install.sh -o /tmp/mozhipin-ollama-install.sh
less /tmp/mozhipin-ollama-install.sh
sh /tmp/mozhipin-ollama-install.sh
sudo mkdir -p /etc/systemd/system/ollama.service.d
printf '%s\n' '[Service]' 'Environment="OLLAMA_HOST=127.0.0.1:11434"' 'Environment="OLLAMA_NO_CLOUD=1"' 'Environment="OLLAMA_FLASH_ATTENTION=1"' 'Environment="OLLAMA_KV_CACHE_TYPE=q8_0"' | sudo tee /etc/systemd/system/ollama.service.d/mozhipin.conf
sudo systemctl daemon-reload
sudo systemctl enable ollama
sudo systemctl restart ollama
ollama pull qwen3:0.6b
ollama list
fc-match "Noto Sans Malayalam"
```

The API and worker use defaults for missing .env keys on upgrade. Optional settings are in [.env.example](.env.example). Install `qwen3:1.7b` and set `OLLAMA_MODEL=qwen3:1.7b` only if there is enough memory. Restart the API and worker after changing configuration. Model downloads require Internet access. Use the [local-only setting](https://docs.ollama.com/faq) for inference. No API key or paid account is required. Install Noto Sans Malayalam on machines opening Word documents as well.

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

For independent retention on Ubuntu (after DB migration and while services are available), install a user-level systemd timer once:

```bash
bash infra/retention-service.sh install
bash infra/retention-service.sh status
```

The timer runs every 15 minutes, including catch-up after downtime when the user manager starts. On headless systems, consult your administrator about keeping the user manager running after logout. The database and storage must remain available; a powered-off machine cannot purge data until it starts. Without systemd, run `bash infra/retention.sh` in a separately supervised process. Disable/remove the timer with `bash infra/retention-service.sh remove` if uninstalling. Retention is also swept by the running API.

Health checks the API and schema. A queued job also needs Redis and the worker. Closing Chrome after the job is accepted leaves it running. To shut down, press Ctrl+C in the worker and API terminals, then run `./infra/db.sh stop`. Preserve both named volumes.

## Load and use the extension

1. Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked** and select the built `extension/dist` folder. Pin the extension. Use **Reload** after a rebuild. The expected ID is `diockgjofjblofdpbdghdoemejcffofn`.
2. Open the workspace and sign in. Play audio in an ordinary HTTP or HTTPS tab. Invoke the toolbar icon on that tab. Verify the source, select Academic or Meeting and choose English, Malayalam, Mixed or Auto.
3. Confirm permission and select **Start recording**. Only the selected tab is captured. Your own voice may be absent. **Import recording** accepts a permitted MP3, WAV, M4A, WebM or MP4 instead.
4. Look for the REC badge. Closing the popup or switching tabs keeps the original source. Reopen the popup to check levels, elapsed time, Stop or Discard. Sign-out and source loss interrupt capture. A remaining clip is available to that account for review.
5. Review the title, source, time and audio before choosing **Process recording**. For imported recordings select Process on the details page. Incomplete recordings require a deliberate decision to process the saved portion. Each source is limited to 60 minutes and 250 MiB. Capture stops slightly early to reserve finalization space and also stops on login expiry.
6. Reopen session history to monitor progress. Select a timestamp or transcript text to play from that point. Search, adjust speed, edit a line or speaker and save a new revision. Compare with Original or copy the selected transcript. Correct uncertain words before relying on them.

7. Open **Summary → Generate** after checking the transcript. Compare each item with the highlighted source. Approve or reject each claim separately. When Ollama is unavailable, select **Add from transcript** and choose source lines.
8. Open **Tasks**. Check the assignee, priority and original deadline. Confirm or correct a date explicitly. Approving a task alone never confirms a date. **Action items** lets you search, filter, complete and reopen work. **Notes** stays private to your account.
9. **Export** previews approved items. Download PDF or DOCX. Include the full transcript only if the recipient should see all recorded speech. After correcting a transcript, select **Generate** on its new revision. Inspect the prior edition in revision history. Old approvals never carry forward.

## Recovery

| Symptom | Action |
| --- | --- |
| Service offline | Check the health command, local certificate and API terminal. Reopen Chrome after changing trust. |
| Start denied | Invoke the toolbar on the intended normal webpage, confirm permission again, or use Import. |
| Browser closed or transfer interrupted | Sign back into the same account, open the popup and choose Review recording. Retry within 24 hours. Only committed chunks can be recovered. |
| Draft failed | Check `ollama list`, RAM, model selection and the local worker. Retry or create manual source-linked items. The transcript and previous successful edition remain available. |
| Queued indefinitely | Check `./infra/db.sh ps` and the worker terminal. A recovered broker may take up to a minute to receive the next delivery. |
| Worker crash | Restart the worker. An expired transcription lease is reclaimed automatically. Retry from session details after repeated failures. |
| Missing weights or GPU error | Install the selected multilingual directory or set WHISPER_DEVICE=cpu and restart the worker. Retry on the same session. |
| No speech detected | Listen to the source and verify that the tab produced audio. Use a permitted recording with audible speech. |
| Another editor saved first | Reload latest, compare the intervening edit, then save your correction against that revision. |

## Checks and reference

Phase 7 UI/browser verification: [checkpoint](docs/phase-7-progress.md). Phase 6 AI quality/evaluation work: [checkpoint](docs/phase-6-progress.md). Phase 5 checks and outstanding gates: [checkpoint report](docs/phase-5-progress.md) and [requirements matrix](REQUIREMENTS_TRACEABILITY.md). See [tests and native browser procedure](docs/testing.md), [architecture and API](docs/architecture.md), [research](research/README.md) and [development status](DEVELOPMENT_STATUS.md). The repository excludes credentials, recordings, model weights, dependency directories and extension build output.
