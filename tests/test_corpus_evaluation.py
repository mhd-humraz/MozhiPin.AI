"""Offline evaluation tools, using fictional fixture inputs (not research results)."""

import hashlib
import json
import os
import wave
from pathlib import Path

import pytest


@pytest.fixture
def corpus(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "research"))
    import evaluate_corpus

    return evaluate_corpus


def fixture_item(path, **changes):
    return (
        dict(
            recording_id="test-1",
            split="development",
            language="ml",
            kind="lecture",
            speaker_group="fictional-group",
            consent_confirmed=True,
            audio_path=str(path),
        )
        | changes
    )


def test_empty_manifest_stays_pending(corpus, tmp_path):
    output = tmp_path / "pending.json"
    assert corpus.run([], tmp_path, "development", output) == 0
    result = json.loads(output.read_text())
    assert result["status"] == "pending"
    assert result["observations"] == []
    assert output.stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError, match="fresh"):
        corpus.run([], tmp_path, "development", output)


def test_duplicate_audio_rejected(corpus, tmp_path):
    f = tmp_path / "fictional.wav"
    f.write_bytes(b"same fixture")
    with pytest.raises(ValueError, match="Duplicate"):
        corpus.prepare(
            [fixture_item(f), fixture_item(f, recording_id="test-2")],
            tmp_path,
            "development",
        )
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="Duplicate"):
        corpus.prepare(
            [
                fixture_item(f, audio_sha256=sha),
                fixture_item(
                    "not-read.wav",
                    recording_id="test-2",
                    split="validation",
                    speaker_group="other-fictional-group",
                    audio_sha256=sha,
                ),
            ],
            tmp_path,
            "development",
        )


def test_real_media_conversion_fixture_recognition(
    service, corpus, tmp_path, monkeypatch
):
    from app.services import speech

    # Real media validation + FFmpeg conversion, simulated recognition only.
    source = tmp_path / "fictional.wav"
    with wave.open(str(source), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 16000)
    monkeypatch.setattr(speech, "windows", lambda _: [(0, 12000)])
    monkeypatch.setattr(speech, "choose_device", lambda: "cpu")
    monkeypatch.setattr(
        speech,
        "recognize",
        lambda *args: [dict(start_ms=0, end_ms=750, text="fictional fixture")],
    )
    row = corpus.evaluate_one(fixture_item(source))
    assert row["failed"] is False
    assert row["audio_seconds"] == 1
    assert row["predicted_transcript"] == "fictional fixture"
    assert row["processing_seconds"] > 0
    assert row["peak_memory_mb"] > 0
    assert row["stage_seconds"]["convert_seconds"] > 0
    monkeypatch.setattr(speech, "recognize", lambda *args: [])
    failed = corpus.evaluate_one(fixture_item(source))
    assert failed["failed"] is True and failed["predicted_transcript"] is None


def test_fingerprint_actual_bytes(corpus, tmp_path):
    with pytest.raises(ValueError, match="missing"):
        corpus.model_fingerprint(tmp_path)
    for name in ("model.bin", "config.json", "tokenizer.json"):
        (tmp_path / name).write_text("fictional", encoding="utf-8")
    before, files = corpus.model_fingerprint(tmp_path)
    assert len(files) == 3
    (tmp_path / "model.bin").write_text("changed", encoding="utf-8")
    assert corpus.model_fingerprint(tmp_path)[0] != before


def test_study_pairs_by_participant(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "research"))
    import user_study

    row = dict(
        participant_id="p1",
        trial_id="trial1",
        manual_recording_id="m",
        assisted_recording_id="a",
        order="manual_first",
        consent_confirmed=True,
        manual_minutes=20,
        assisted_minutes=10,
        manual_errors=2,
        assisted_errors=1,
    )
    rows, summary = user_study.summarize(
        [
            row,
            row | {"trial_id": "trial2"},
            row
            | {"participant_id": "p2", "manual_minutes": 12, "order": "assisted_first"},
        ]
    )
    assert summary["participant_count"] == 2
    assert summary["paired_time_trials"] == 3
    assert summary["participant_mean_minutes_saved"] == 6
    assert summary["participant_mean_errors_reduced"] == 1
    with pytest.raises(ValueError, match="Duplicate"):
        user_study.summarize([row, row])
    assert user_study.summarize([])[1]["status"] == "pending"


def test_no_charts_for_pending(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "research"))
    import plot_results

    output = tmp_path / "pending.png"
    assert plot_results.render({"status": "pending"}, "held_out", output) is False
    assert not output.exists()


def test_chart_observed_fixture(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "research"))
    import plot_results

    pytest.importorskip("matplotlib")
    result = {
        "status": "observed",
        "groups": {"development/en/asr_only": {"wer_micro": 0.2}},
    }
    dest = tmp_path / "fixture-only.png"
    assert plot_results.render(result, "development", dest)
    assert dest.read_bytes().startswith(b"\x89PNG")
    assert dest.stat().st_mode & 0o777 == 0o600
