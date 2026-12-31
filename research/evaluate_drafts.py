"""Run against local Ollama on fixed artificial text. Never reads user sessions."""

import json
from datetime import datetime
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from app.config import settings
from app.services.ollama import Ollama
from app.services.drafting import compose, batches

fixtures = json.loads(
    (Path(__file__).parents[1] / "tests/fixtures/drafting.json").read_text()
)
model = Ollama()
report = {"model": model.model, "context": settings.ollama_context, "fixtures": {}}
try:
    for key, texts in fixtures.items():
        item = SimpleNamespace(
            mode="meeting" if key == "meeting" else "academic",
            recorded_at=datetime.fromisoformat("2026-12-29T12:00:00+05:30"),
            time_zone="Asia/Kolkata",
        )
        rows = [
            SimpleNamespace(
                text=t, speaker="Unknown", start_ms=i * 2000, end_ms=i * 2000 + 1900
            )
            for i, t in enumerate(texts)
        ]
        start = monotonic()
        picks = [
            p
            for batch in batches(rows, settings.ollama_context)
            for p in model.extract(item.mode, batch)
        ]
        claims = compose(item, rows, picks)
        report["fixtures"][key] = dict(
            wall_seconds=round(monotonic() - start, 3),
            selections=[p.model_dump() for p in picks],
            after_rules=[
                dict(
                    section=c.kind,
                    lines=[rows.index(s) + 1 for s in c.sources],
                    task=c.task,
                )
                for c in claims
            ],
        )
    print(
        json.dumps(
            dict(report, digest=model.version, retries=model.retries),
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )
finally:
    model.close()
