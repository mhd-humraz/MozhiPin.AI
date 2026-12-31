"""Synthetic regression cases; not measured multilingual model quality."""

import pytest


@pytest.mark.parametrize(
    "phrase",
    [
        "The system will generate alerts.",
        "The server will send a notification.",
        "Students will learn about normalization.",
        "We will not send the report.",
        "Maya could send the report.",
        "Ravi proposed sending the report.",
        "Please note the new schedule.",
        "Will Maya send the report?",
        "If Ravi will send the file and Maya will upload it.",
    ],
)
def test_non_actions(service, phrase):
    from app.services.drafting import requests

    assert requests(phrase) == []


@pytest.mark.parametrize(
    "phrase, owner",
    [
        ("Maya will upload the report.", "Maya"),
        ("Ravi needs to send the file.", "Ravi"),
        ("Maya, please review the report.", "Maya"),
        ("Please submit the assignment tomorrow.", None),
        ("Next Monday assignment submit cheyyanam.", None),
        ("അടുത്ത തിങ്കളാഴ്ച അസൈൻമെന്റ് സമർപ്പിക്കണം.", None),
        ("ശരി, അസൈൻമെന്റ് സമർപ്പിക്കണം.", None),
    ],
)
def test_explicit_actions(service, phrase, owner):
    from app.services.drafting import requests, task_fields
    from types import SimpleNamespace
    from datetime import UTC, datetime

    item = SimpleNamespace(
        recorded_at=datetime(2026, 12, 29, tzinfo=UTC), time_zone="Asia/Kolkata"
    )
    assert requests(phrase) == [phrase]
    assert task_fields(item, [SimpleNamespace(text=phrase)])["assignee"] == owner


def test_independent_named_commitments(service):
    from app.services.drafting import requests

    assert requests("Ravi will send the file and Maya will upload the report.") == [
        "Ravi will send the file",
        "Maya will upload the report.",
    ]


@pytest.mark.parametrize(
    "language, detected, logprob, uncertain",
    [
        ("mixed", "en", -0.1, False),
        ("ml", "en", -0.1, True),
        ("auto", "hi", -0.1, True),
        ("mixed", "en", -1.0, True),
    ],
)
def test_language_uncertainty(
    service, monkeypatch, language, detected, logprob, uncertain
):
    from types import SimpleNamespace
    import numpy as np
    from app.services import speech

    segment = SimpleNamespace(
        start=0.0,
        end=0.8,
        text="English phrase",
        avg_logprob=logprob,
        no_speech_prob=0.1,
        compression_ratio=1.0,
    )
    info = SimpleNamespace(language=detected, language_probability=0.95)
    monkeypatch.setattr(
        speech,
        "load_model",
        lambda *args: SimpleNamespace(transcribe=lambda *a, **k: ([segment], info)),
    )
    assert (
        speech.recognize(np.zeros(16000), 0, 1000, language, "cpu")[0]["uncertain"]
        is uncertain
    )


@pytest.mark.parametrize(
    "phrase, expected",
    [
        ("Send it the day after tomorrow.", "2027-01-01"),
        ("മറ്റന്നാൾ അയക്കണം.", "2027-01-01"),
        ("Send in 3 days.", "2027-01-02"),
        ("Send after tomorrow.", None),
        ("Send before the day after tomorrow.", None),
        ("Send in 3 days or tomorrow.", None),
    ],
)
def test_relative_deadlines(service, phrase, expected):
    from datetime import UTC, datetime
    from app.services.deadlines import deadline

    raw, proposed = deadline(
        phrase, datetime(2026, 12, 30, 12, tzinfo=UTC), "Asia/Kolkata"
    )
    assert raw
    assert (proposed.isoformat() if proposed else None) == expected


def test_overlapping_asr_dedup_and_repeated_speech(service):
    from app.services.speech import merge_rows

    def row(start, end, text):
        return dict(start_ms=start, end_ms=end, text=text)

    first = row(1000, 2000, "പരീക്ഷണം")
    duplicate = row(1200, 2100, "പരീക്ഷണം")
    later = row(3000, 4000, "പരീക്ഷണം")
    other = row(500, 1300, "next")
    assert merge_rows([first, later], [duplicate, other]) == [other, first, later]


def test_checkpoint_model_identity_changes(service, tmp_path):
    from app.services.speech import model_identity

    weights = tmp_path / "model.bin"
    weights.write_bytes(b"first")
    before = model_identity(tmp_path)
    weights.write_bytes(b"different")
    assert model_identity(tmp_path) != before
