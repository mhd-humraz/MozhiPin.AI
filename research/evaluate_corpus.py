"""Measure actual offline media validation, conversion and ASR on consented audio.

Run from the repository root with PYTHONPATH=backend using the project venv.
No application sessions/database required, no model downloads. A fresh process
per recording includes cold model load and isolates process peak RSS. Not T10
full-workflow timing (excludes upload, queue, summary, UI and export).
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import resource
import re
import signal
import subprocess
import sys
from pathlib import Path
from time import monotonic

from evaluation_metrics import validate


def digest_file(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def model_fingerprint(path):
    required = ("model.bin", "config.json", "tokenizer.json")
    if not all((path / name).is_file() for name in required):
        raise ValueError("Configured local Whisper weights are missing")
    files = {
        str(p.relative_to(path)): digest_file(p)
        for p in sorted(path.rglob("*"))
        if p.is_file()
    }
    digest = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return digest, files


def hardware():
    import ctranslate2

    try:
        cuda = ctranslate2.get_cuda_device_count()
    except RuntimeError:
        cuda = None
    cpu = platform.processor()
    if not cpu and Path("/proc/cpuinfo").is_file():
        cpu = next(
            (
                line.split(":", 1)[1].strip()
                for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name") and ":" in line
            ),
            None,
        )
    return dict(
        os=platform.platform(),
        architecture=platform.machine(),
        cpu=cpu or None,
        logical_cpus=len(os.sched_getaffinity(0)),
        visible_ram_bytes=os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"),
        cuda_devices=cuda,
        python=platform.python_version(),
        faster_whisper=importlib.metadata.version("faster-whisper"),
        ctranslate2=importlib.metadata.version("ctranslate2"),
        ffmpeg=subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[
            0
        ],
    )


def evaluate_one(item):
    import gc
    import numpy as np
    from app.services import speech
    from app.services.audio import decode_path
    from app.services.media import check_size, inspect_media

    started = monotonic()
    path = Path(item["audio_path"])
    media_format = path.suffix.lower().lstrip(".")
    timing = {}
    rows = []
    missed = 0
    audio_seconds = None
    device = None
    failure = None
    try:
        check_size(path.stat().st_size)
        stamp = monotonic()
        media = inspect_media(path, media_format)
        audio_seconds = media["duration_ms"] / 1000
        timing["validate_seconds"] = monotonic() - stamp
        stamp = monotonic()
        file, n = decode_path(path, media_format)
        timing["convert_seconds"] = monotonic() - stamp
        with file:
            pcm = np.memmap(file, dtype="<i2", mode="r", shape=(n // 2,))
            stamp = monotonic()
            intervals = list(speech.windows(pcm))
            timing["vad_seconds"] = monotonic() - stamp
            device = speech.choose_device()
            stamp = monotonic()
            try:
                for start, end in intervals:
                    try:
                        batch = speech.recognize(
                            pcm[start:end],
                            start,
                            media["duration_ms"],
                            item["language"],
                            device,
                        )
                    except (RuntimeError, MemoryError):
                        if device != "cuda":
                            raise
                        speech.load_model.cache_clear()
                        gc.collect()
                        device = "cpu"
                        batch = speech.recognize(
                            pcm[start:end],
                            start,
                            media["duration_ms"],
                            item["language"],
                            device,
                        )
                    if batch:
                        rows = speech.merge_rows(rows, batch)
                    else:
                        missed += 1
            finally:
                timing["recognition_seconds_including_load"] = monotonic() - stamp
                del pcm
            if intervals and not rows:
                failure = "DetectedSpeechWithoutText"
    except Exception as exc:
        failure = type(
            exc
        ).__name__  # Never log private paths, filenames or audio content.
    elapsed = monotonic() - started
    return dict(
        failed=failure is not None,
        failure_type=failure,
        predicted_transcript=(
            None if failure else "\n".join(row["text"] for row in rows)
        ),
        segments=[] if failure else rows,
        audio_seconds=audio_seconds,
        processing_seconds=round(elapsed, 6),
        peak_memory_mb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        peak_memory_scope="Linux ASR process peak RSS, excludes separate FFmpeg process/GPU VRAM",
        timing_scope="offline_validation_conversion_vad_asr_cold_load",
        stage_seconds={k: round(v, 6) for k, v in timing.items()},
        actual_device=device,
        speech_windows_without_text=missed,
    )


def isolated(item, timeout):
    started = monotonic()
    with subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--internal-one"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as child:
        try:
            out, _ = child.communicate(json.dumps(item).encode(), timeout=timeout)
            if child.returncode != 0:
                raise ValueError("worker failed")
            result = json.loads(out)
            if not isinstance(result, dict) or type(result.get("failed")) is not bool:
                raise ValueError("worker returned invalid result")
            return result
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.communicate()
            failure = "Timeout"
        except (ValueError, OSError):
            failure = "ChildProcessFailure"
    return dict(
        failed=True,
        failure_type=failure,
        predicted_transcript=None,
        segments=[],
        audio_seconds=None,
        peak_memory_mb=None,
        processing_seconds=round(monotonic() - started, 6),
        timing_scope="offline_process_wall_until_failure",
    )


def prepare(manifest, root, split, complete=False):
    coverage = validate(manifest, complete)
    identities = set()
    selected = []
    seen_hashes = {}
    for item in manifest:
        rid = item["recording_id"]
        if item.get("approach", "asr_only") != "asr_only" or rid in identities:
            raise ValueError("Manifest requires one ASR recording per ID")
        identities.add(rid)
        source = item.get("audio_path")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Missing private audio_path")
        declared = item.get("audio_sha256")
        if complete and declared is None:
            raise ValueError(
                "Complete corpus needs a predeclared SHA-256 for each audio file"
            )
        if declared is not None:
            if not isinstance(declared, str) or not re.fullmatch(
                r"[a-f0-9]{64}", declared
            ):
                raise ValueError("Invalid audio SHA-256")
            if declared in seen_hashes and seen_hashes[declared] != rid:
                raise ValueError(
                    "Duplicate declared audio bytes across recordings/splits"
                )
            seen_hashes[declared] = rid
        # Only read private files for the selected split. Requiring IDs/group
        # consistency across all splits still protects the declared partition.
        if item["split"] != split:
            continue
        path = (root / source).resolve()
        if not path.is_file():
            raise ValueError("Selected audio is missing")
        sha = digest_file(path)
        if declared is not None and declared != sha:
            raise ValueError("Audio does not match its declared fingerprint")
        if sha in seen_hashes and seen_hashes[sha] != rid:
            raise ValueError("Duplicate audio bytes across recordings")
        seen_hashes[sha] = rid
        selected.append(dict(item, audio_path=str(path), audio_sha256=sha))
    return coverage, selected


def write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with os.fdopen(
        os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
        "w",
        encoding="utf-8",
    ) as out:
        json.dump(data, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")


def run(manifest, root, split, output, complete=False, timeout=1800):
    coverage, selected = prepare(manifest, root, split, complete)
    if output.exists():
        raise ValueError("Use a fresh private output path")
    if not selected:
        # No attempt to load a model, no fabricated run.
        write_private(
            output,
            dict(
                status="pending",
                coverage=coverage,
                split=split,
                observations=[],
                hardware=None,
            ),
        )
        return 0
    from app.config import settings
    from app.services.speech import model_identity

    digest, hashes = model_fingerprint(settings.model_dir)
    identity = model_identity(settings.model_dir)
    args = dict(
        device_requested=settings.whisper_device,
        hotwords_sha256=hashlib.sha256(settings.whisper_hotwords.encode()).hexdigest(),
        beam_size=5,
        temperature=0,
        word_timestamps=True,
        cpu_threads=4,
    )
    measured_hardware = hardware()
    results = []
    for item in selected:
        result = isolated(item, timeout)
        if (
            model_identity(settings.model_dir) != identity
            or digest_file(Path(item["audio_path"])) != item["audio_sha256"]
        ):
            raise ValueError(
                "Input or model changed during evaluation; discard results"
            )
        results.append(
            dict(
                **{
                    k: item[k]
                    for k in (
                        "recording_id",
                        "split",
                        "language",
                        "kind",
                        "speaker_group",
                        "consent_confirmed",
                        "audio_sha256",
                    )
                },
                approach="asr_only",
                model=settings.whisper_model,
                model_digest=digest,
                model_parameters=args,
                reference_transcript=item.get("reference_transcript"),
                **result,
            )
        )
    # Final cryptographic check also detects in-place model changes beyond the quick metadata check.
    if model_fingerprint(settings.model_dir)[0] != digest:
        raise ValueError("Model content changed; discard results")
    write_private(
        output,
        dict(
            status="observed",
            coverage=coverage,
            split=split,
            hardware=measured_hardware,
            model_file_hashes=hashes,
            observations=results,
        ),
    )
    return len(results)


def main():
    if sys.argv[1:] == ["--internal-one"]:
        print(
            json.dumps(
                evaluate_one(json.load(sys.stdin)), ensure_ascii=False, allow_nan=False
            )
        )
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument(
        "--split", required=True, choices=["development", "validation", "held_out"]
    )
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--confirm-consent", required=True, action="store_true")
    parser.add_argument("--confirm-frozen-model", action="store_true")
    parser.add_argument("--require-complete-corpus", action="store_true")
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    if args.timeout <= 0 or (
        args.split == "held_out" and not args.confirm_frozen_model
    ):
        parser.error("Positive timeout and held-out freeze confirmation required.")
    try:
        count = run(
            json.loads(args.manifest.read_text(encoding="utf-8")),
            args.manifest.parent,
            args.split,
            args.output,
            args.require_complete_corpus,
            args.timeout,
        )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        raise SystemExit(
            "Evaluation unavailable: check consent, manifest, local model and output."
        ) from None
    print(
        f"Recorded {count} offline ASR attempts."
        if count
        else "Evaluation pending: no selected recordings."
    )


if __name__ == "__main__":
    main()
