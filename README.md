# MozhiPin AI

**Every insight, pinned to its source.**

Phase 1 of a BCA lecture and meeting summarizer. Import a permitted recording, check the validated audio metadata, find it again after restart and control when it is removed. The application runs on one computer. Recording, playback, transcription, generated notes, extraction and exports are outside this build.

## Install on Ubuntu 24.04 LTS

Use Bash and a current desktop Google Chrome installation (manifest minimum 116). The archive includes a prebuilt unpacked extension. The build steps below reproduce it. Use a normal user account in a private directory. Install the distribution packages once. If Docker Engine and Compose v2 are already installed, omit docker.io and docker-compose-v2.

```bash
sudo apt update
sudo apt install -y unzip git python3 python3-venv ffmpeg openssl libnss3-tools mkcert docker.io docker-compose-v2 nodejs npm curl
sudo systemctl enable --now docker
cd ~/Downloads
unzip MozhiPin-AI-Phase1.zip
cd MozhiPin-AI
git init
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.lock
python -m pip check
npm install --prefix "$HOME/.local/mozhipin-tools" node@24 npm@11
export PATH="$HOME/.local/mozhipin-tools/node_modules/.bin:$PATH"
node --version
npm --prefix extension ci
npm --prefix extension run build
```

The local Node installation leaves Ubuntu's Node version untouched. If Node 24 and npm 11 are already on PATH, skip the local tools installation. Keep the export command for new terminals when rebuilding or running tests.

## First run

`setup.sh` creates a random database password in .env if absent. It uses mkcert to install a local development CA in your trust stores and issue a certificate for 127.0.0.1. This changes local trust settings. Keep the CA key private and never share .env, the private directory or any recordings. Fully restart Chrome after installing trust. The DB helper uses sudo for Docker if your user cannot reach the daemon.

```bash
./infra/setup.sh
./infra/db.sh up -d --wait
.venv/bin/alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend .venv/bin/python -m app.accounts
PYTHONPATH=backend .venv/bin/python -m app.accounts
./infra/start.sh
```

Create two different accounts for the isolation demo. Enter the credentials at the prompts. Use 3–40 ASCII letters, digits, dots, underscores or hyphens for a username and 12–128 characters for a password. No accounts are preinstalled. The first startup command for Docker binds PostgreSQL 17 only to 127.0.0.1 on port 55432. Uvicorn serves HTTPS on port 8443.

## Start again

From the extracted directory in a new terminal, run the following. The script waits for PostgreSQL, applies pending migrations and starts FastAPI with TLS. No virtual environment activation is required for the helper.

```bash
cd ~/Downloads/MozhiPin-AI
./infra/start.sh
```

In another terminal, check the service and make a synthetic clip.

```bash
curl --fail https://127.0.0.1:8443/api/v1/health
ffmpeg -v error -f lavfi -i 'sine=frequency=440:duration=5' "$HOME/Downloads/mozhipin-tone.wav"
```

Expected health response is `{"status":"ok"}`. Stop Uvicorn with Ctrl+C. To stop PostgreSQL without losing data, run `./infra/db.sh stop` from the project root. Preserve the Compose volume, .env and private/media across restarts. Keep the project out of synced folders and public repositories containing real data.

## Load in Chrome

1. Open `chrome://extensions` and enable **Developer mode**.
2. Choose **Load unpacked** and select `~/Downloads/MozhiPin-AI/extension/dist`. Pin MozhiPin AI to your toolbar. The packaged public key gives the extension ID `diockgjofjblofdpbdghdoemejcffofn`.
3. Invoke the popup on an ordinary webpage. Check the title and host, choose Academic or Meeting and a language, then select **Import recording**. Chrome may hide information for restricted tabs. Tab recording is unavailable until Phase 2.
4. Sign in and select the synthetic WAV. Confirm its title, recording time, zone and retention. Confirm permission for that source and choose **Save recording**. Leave the tab open during validation.
5. Inspect the session, search by title in history and sign out. Sign in with the other account. The original session and its direct details URL must be unavailable. Return to the owner to delete it.
6. After any rebuild, click **Reload** on the extension card and reopen workspace tabs.

## Automated checks

Keep PostgreSQL running. Stop the API first so ports 8443 and 18443 are free. Tests create and remove a unique PostgreSQL schema, short-lived TLS keys and synthetic fixtures. Allow at least 1 GiB of temporary storage. The JS test runs the built bundles with JSDOM, simulated Chrome APIs, a live Uvicorn server and a real database.

```bash
cd ~/Downloads/MozhiPin-AI
export PATH="$HOME/.local/mozhipin-tools/node_modules/.bin:$PATH"
./infra/db.sh up -d --wait
npm --prefix extension run build
.venv/bin/python -m pytest -q tests
.venv/bin/alembic -c backend/alembic.ini check
.venv/bin/python research/feasibility.py
```

Optional native extension smoke test in an isolated Chromium profile, separate from pytest.

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/python tests/chromium_smoke.py
```

## Troubleshooting

- **Service offline** — Run the health check. If certificate trust fails, fully close Chrome, run the setup script again, restart the API and reopen Chrome. Keep the HTTPS URL and origin restrictions intact.
- **Database unavailable** — Check `./infra/db.sh ps` and `./infra/db.sh logs db`. Existing volumes keep the password used on first initialization. Restore the matching .env if it was lost. Do not delete a database volume to resolve a password error.
- **Upload failed** — Check for a decodable audio track, the actual container and available disk space. An unvalidated entry can be removed in history and otherwise expires within 24 hours. A retry from the same open form reuses its operation key. Closing the form discards the selected file.
- **Sign-in expired** — Sign in again. Credentials live in Chrome session storage for up to 60 minutes by default. Local sign-out clears the browser credential even if the API is unreachable. In that case server revocation waits for expiry.
- **Unexpected extension ID** — Rebuild from the supplied manifest. Set EXTENSION_ID to the actual development ID if you intentionally change the public key, then restart the API.

See DEVELOPMENT_STATUS.md for verified results and the Phase 2 gate, docs/architecture.md for the API and storage contract, and research/README.md for the offline feasibility protocol.
