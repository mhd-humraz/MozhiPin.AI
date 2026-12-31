"""Multilingual inference only. The ASR worker never loads remote code or weights."""

from functools import lru_cache

import numpy as np

from ..config import settings
from .audio import RATE


class MissingModel(Exception):
    pass


def windows(audio):
    """Detect speech in bounded blocks. Keep silence inside windows and absolute offsets."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    block = RATE * 180
    options = VadOptions(
        min_speech_duration_ms=150,
        min_silence_duration_ms=500,
        max_speech_duration_s=24,
        speech_pad_ms=250,
    )
    current = None
    for base in range(0, len(audio), block):
        pcm = audio[base : base + block].astype(np.float32) / 32768
        if np.max(np.abs(pcm)) < 0.0001:
            continue
        for interval in get_speech_timestamps(pcm, options):
            start = base + int(interval["start"])
            end = min(len(audio), base + int(interval["end"]))
            if (
                current
                and end - current[0] <= 28 * RATE
                and start - current[1] <= RATE * 2
            ):
                current = (current[0], end)
            else:
                if current:
                    yield current
                current = (start, end)
    if current:
        yield current


def choose_device():
    import ctranslate2

    if settings.whisper_device == "cpu":
        return "cpu"
    try:
        return "cuda" if ctranslate2.get_cuda_device_count() else "cpu"
    except RuntimeError:
        return "cpu"


@lru_cache(maxsize=1)
def load_model(path, device):
    from faster_whisper import WhisperModel

    if not all(
        (path / file).is_file()
        for file in ("model.bin", "tokenizer.json", "config.json")
    ):
        raise MissingModel()
    model = WhisperModel(
        str(path),
        device=device,
        compute_type="float16" if device == "cuda" else "int8",
        local_files_only=True,
        cpu_threads=4,
    )
    if not model.model.is_multilingual:
        raise MissingModel()
    return model


def recognize(samples, offset, limit, language, device):
    model = load_model(settings.model_dir, device)
    segments, info = model.transcribe(
        samples.astype(np.float32) / 32768,
        task="transcribe",
        language=language if language in ("en", "ml") else None,
        multilingual=language == "mixed",
        beam_size=5,
        temperature=0.0,
        no_repeat_ngram_size=5,
        repetition_penalty=1.08,
        condition_on_previous_text=False,
        hotwords=settings.whisper_hotwords or None,
        word_timestamps=True,
    )
    result = []
    for segment in segments:
        start = max(0, round(1000 * (offset / RATE + segment.start)))
        end = min(limit, round(1000 * (offset / RATE + segment.end)))
        if start >= end or not segment.text.strip():
            continue
        result.append(
            dict(
                start_ms=start,
                end_ms=end,
                speaker="Unknown",
                text=segment.text.strip(),
                uncertain=(
                    language == "ml"
                    and not any("\u0d00" <= c <= "\u0d7f" for c in segment.text)
                )
                or (language in ("auto", "mixed") and info.language not in ("en", "ml"))
                or segment.avg_logprob < -0.8
                or segment.no_speech_prob > 0.5
                or segment.compression_ratio > 2.4,
                recognition=dict(
                    model=settings.whisper_model,
                    device=device,
                    language=info.language,
                    language_hint=language,
                    probability=(
                        float(info.language_probability)
                        if language not in ("ml", "en")
                        else None
                    ),
                    avg_logprob=float(segment.avg_logprob),
                    no_speech=float(segment.no_speech_prob),
                    compression=float(segment.compression_ratio),
                    window_start_ms=round(offset * 1000 / RATE),
                ),
            )
        )
    return result
