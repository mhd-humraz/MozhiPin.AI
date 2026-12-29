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
