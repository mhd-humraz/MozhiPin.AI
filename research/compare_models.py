"""A synthetic pipeline check. Run from the repository root after generating speech."""

import json
import resource
import shutil
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from uuid import uuid4

import ctranslate2
import numpy as np
from app.config import settings
from app.services import speech
from app.services.audio import RATE, decode
from app.services.media import inspect_media
from app.services.storage import media_path


def run(model):
    settings.whisper_model = model
    device = speech.choose_device()
    t = time.perf_counter()
    speech.load_model(settings.model_dir, device)
    report = dict(
        model=model,
        device=device,
        load_s=round(time.perf_counter() - t, 3),
        cuda_devices=ctranslate2.get_cuda_device_count(),
        synthetic=True,
        runs=[],
    )
    with TemporaryDirectory() as tmp:
        settings.storage_dir = Path(tmp)
        for lang in ("en", "ml", "mixed", "auto"):
            media = SimpleNamespace(storage_key=uuid4(), format="wav")
            path = media_path(media.storage_key)
            shutil.copyfile(
                Path(__file__).parent
                / "data"
                / "synthetic"
                / (("en" if lang == "auto" else lang) + ".wav"),
                path,
            )
            media.duration_ms = inspect_media(path, "wav")["duration_ms"]
            start = time.perf_counter()
            file, n = decode(media)
            with file:
                samples = np.fromfile(file, dtype="<i2")
                rows = []
                for a, b in speech.windows(samples):
                    rows.extend(
                        speech.recognize(
                            samples[a:b], a, media.duration_ms, lang, device
                        )
                    )
                elapsed = time.perf_counter() - start
                report["runs"].append(
                    dict(
                        hint=lang,
                        seconds=round(n / (2 * RATE), 3),
                        wall_s=round(elapsed, 3),
                        rtf=round(elapsed / (n / (2 * RATE)), 3),
                        segments=rows,
                    )
                )
    report["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    run(sys.argv[1])
