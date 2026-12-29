"""Offline preflight and optional isolated ASR / local GGUF experiments."""

import argparse
import importlib.metadata
import json
import os
import platform
import resource
import shutil
import subprocess
import time
from pathlib import Path

GROUPS = ("english", "malayalam", "mixed")


def version(package):
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return None


def hardware():
    result = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "logical_cpus": os.cpu_count(),
        "architecture": platform.machine(),
        "cuda_devices": None,
        "nvidia": None,
        "packages": {
            p: version(p) for p in ("faster-whisper", "ctranslate2", "llama-cpp-python")
        },
    }
    if shutil.which("nvidia-smi"):
        try:
            result["nvidia"] = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=name,memory.total,driver_version",
                    "--format=csv,noheader",
                ],
                timeout=8,
                text=True,
            ).splitlines()
        except (subprocess.SubprocessError, OSError):
            pass
    try:
        import ctranslate2

        result["cuda_devices"] = ctranslate2.get_cuda_device_count()
    except (ImportError, RuntimeError, OSError):
        pass
    return result


def timed(call):
    start = time.perf_counter()
    value = call()
    return value, round(time.perf_counter() - start, 4)


def asr(args, device):
    from faster_whisper import WhisperModel

    compute = "float16" if device == "cuda" else "int8"
    model, load = timed(
        lambda: WhisperModel(
            str(args.whisper.resolve()),
            device=device,
            compute_type=compute,
            local_files_only=True,
        )
    )
    rows = []
    for group in GROUPS:
        for index, path in enumerate(getattr(args, group)):
            row = {"group": group, "index": index}
            try:

                def decode():
                    segments, info = model.transcribe(
                        str(path),
                        language={"english": "en", "malayalam": "ml"}.get(group),
                        task="transcribe",
                        beam_size=5,
                    )
                    return list(segments), info

                (segments, info), elapsed = timed(decode)
                row.update(
                    seconds=elapsed,
                    audio_seconds=info.duration,
                    detected=info.language,
                    real_time_factor=elapsed / info.duration if info.duration else None,
                    segment_count=len(segments),
                )
                if args.include_text:
                    row["transcript"] = "".join(s.text for s in segments)
            except Exception as exc:
                row["failed"] = type(exc).__name__
            rows.append(row)
    return {
        "model": args.whisper.name,
        "compute": compute,
        "load_seconds": load,
        "runs": rows,
    }


def llm(args, device):
    from llama_cpp import Llama, llama_supports_gpu_offload

    if device == "cuda" and not llama_supports_gpu_offload():
        return {"skipped": "No llama.cpp GPU offload support"}
    layers = -1 if device == "cuda" else 0
    model, load = timed(
        lambda: Llama(
            model_path=str(args.gguf.resolve()),
            n_ctx=1024,
            n_gpu_layers=layers,
            verbose=False,
        )
    )
    rows = []
    for group, prompt in zip(
        GROUPS,
        [
            "Repeat exactly: See you on Monday.",
            "ഇത് ആവർത്തിക്കുക: അടുത്ത തിങ്കളാഴ്ച കാണാം.",
            "Repeat exactly: അടുത്ത Monday കാണാം.",
        ],
        strict=True,
    ):
        answer, elapsed = timed(
            lambda: model.create_chat_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=64,
            )
        )
        rows.append(
            {
                "group": group,
                "seconds": elapsed,
                "reply": answer["choices"][0]["message"]["content"],
                "usage": answer.get("usage"),
            }
        )
    return {
        "model": args.gguf.name,
        "load_seconds": load,
        "requested_gpu_layers": layers,
        "runs": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for group in GROUPS:
        parser.add_argument("--" + group, type=Path, action="append", default=[])
    parser.add_argument(
        "--whisper", type=Path, help="Local multilingual CTranslate2 model directory"
    )
    parser.add_argument(
        "--gguf",
        type=Path,
        help="Local multilingual instruction model with chat template",
    )
    parser.add_argument("--confirm-permission", action="store_true")
    parser.add_argument("--include-text", action="store_true")
    parser.add_argument("--device", choices=["cpu", "cuda", "both"], default="both")
    args = parser.parse_args()
    samples = [path for group in GROUPS for path in getattr(args, group)]
    if samples and not args.confirm_permission:
        parser.error(
            "Document permission for all clips and supply --confirm-permission."
        )
    if samples and not args.whisper:
        parser.error("Supply a local --whisper directory.")
    if args.whisper and not args.whisper.is_dir():
        parser.error("Local model directory unavailable.")
    if args.gguf and not args.gguf.is_file():
        parser.error("Local GGUF unavailable.")
    if not all(path.is_file() for path in samples):
        parser.error("Missing local clip.")
    hw = hardware()
    report = {
        "hardware": hw,
        "counts": {g: len(getattr(args, g)) for g in GROUPS},
        "experiments": {},
    }
    for name, run, enabled in [
        ("asr", asr, bool(args.whisper and samples)),
        ("llm", llm, bool(args.gguf)),
    ]:
        for device in ["cpu", "cuda"] if args.device == "both" else [args.device]:
            key = name + "_" + device
            if not enabled:
                result = {"skipped": "Model or required inputs not supplied"}
            elif device == "cuda" and not (hw["cuda_devices"] or hw["nvidia"]):
                result = {"skipped": "No CUDA device detected"}
            else:
                try:
                    result = run(args, device)
                except Exception as exc:
                    result = {"failed": type(exc).__name__}
            report["experiments"][key] = result
    report["process_peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
