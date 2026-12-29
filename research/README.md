# Offline feasibility check

This script never reads application sessions or calls the application API. The committed preflight.json contains the environment-only result. No recordings or model files are bundled.

## Preflight

```bash
python3 research/feasibility.py
```

A null device count means the CUDA runtime was unavailable for inspection. The memory value is the Linux process high-water mark for this command, not model memory or VRAM.

## Optional experiments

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
