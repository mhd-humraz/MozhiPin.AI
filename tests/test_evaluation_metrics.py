"""Isolated evaluation mathematics checks (no recordings or database needed)."""

import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "research" / "evaluation_metrics.py"
spec = importlib.util.spec_from_file_location("evaluation_metrics", MODULE)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def test_edit_distance():
    assert metrics.distance("kitten", "sitting") == 3
    assert metrics.distance([], []) == 0
    assert metrics.distance(["one", "two"], ["one", "too"]) == 1


def test_perfect_scores_and_realtime_factor():
    result = metrics.score(
        {
            "recording_id": "fictional-01",
            "split": "development",
            "language": "en",
            "kind": "lecture",
            "reference_transcript": "submit a report",
            "predicted_transcript": "submit a report",
            "gold_tasks": ["a"],
            "predicted_tasks": ["a"],
            "audio_seconds": 10,
            "processing_seconds": 4,
        }
    )
    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["task_precision"] == 1
    assert result["task_recall"] == 1
    assert result["task_f1"] == 1
    assert result["real_time_factor"] == 0.4


def test_missing_predictions():
    result = metrics.score(
        {
            "recording_id": "fictional-02",
            "split": "validation",
            "language": "ml",
            "kind": "meeting",
            "reference_transcript": "one two",
            "predicted_transcript": "",
            "gold_tasks": ["a"],
            "predicted_tasks": [],
        }
    )
    assert result["wer"] == 1
    assert result["task_precision"] is None
    assert result["task_recall"] == 0
    assert result["task_f1"] == 0
    assert result["real_time_factor"] is None


def observation(**changes):
    return (
        dict(
            recording_id="fictional-unit-test",
            split="development",
            language="en",
            kind="lecture",
            speaker_group="fictional-group",
            consent_confirmed=True,
            reference_transcript="one two",
            predicted_transcript="one two",
        )
        | changes
    )


def test_unannotated_empty_and_duplicate_tasks():
    assert metrics.score(observation())["task_f1"] is None
    assert (
        metrics.score(observation(gold_tasks=[], predicted_tasks=[]))["task_f1"] is None
    )
    row = metrics.score(
        observation(
            gold_tasks=[{"id": "a", "assignee": None, "deadline": "2027-01-04"}],
            predicted_tasks=[
                {
                    "matched_gold_id": "a",
                    "assignee": "invented",
                    "deadline": "2027-01-04",
                },
                {"matched_gold_id": "a", "assignee": None},
            ],
        )
    )
    assert (row["tp"], row["fp"], row["fn"]) == (1, 1, 0)
    assert row["task_precision"] == 0.5 and row["task_recall"] == 1
    assert row["assignee_correctness"] == 0 and row["deadline_correctness"] == 1
    assert row["invented_assignee"] == 1


def test_undefined_asr_and_unicode_normalization():
    assert (
        metrics.score(
            observation(reference_transcript="", predicted_transcript="word")
        )["wer"]
        is None
    )
    assert metrics.score(observation(predicted_transcript=None))["cer"] is None
    assert (
        metrics.score(
            observation(reference_transcript="é", predicted_transcript="e\u0301")
        )["cer"]
        == 0
    )


def test_split_leakage_and_paired_consistency():
    import pytest

    a = observation(approach="direct", model="local", model_digest="hash")
    b = observation(approach="fact_first", model="local", model_digest="hash")
    assert metrics.validate([a, b])["paired_recordings"] == 1
    with pytest.raises(ValueError, match="changed split"):
        metrics.validate([a, b | {"split": "held_out"}])
    with pytest.raises(ValueError, match="Speaker group"):
        metrics.validate([a, observation(recording_id="second", split="validation")])
    with pytest.raises(ValueError, match="predicted_transcript"):
        metrics.validate([a, b | {"predicted_transcript": "changed"}])
    with pytest.raises(ValueError, match="consent"):
        metrics.validate([a | {"consent_confirmed": False}])
    with pytest.raises(ValueError, match="planned"):
        metrics.validate([a, b], complete=True)


def test_aggregation_excludes_missing_and_reports_pairs():
    a = observation(
        approach="direct",
        model="local",
        model_digest="hash",
        unsupported_claims=2,
        gold_tasks=["a"],
        predicted_tasks=["a"],
    )
    b = observation(
        approach="fact_first",
        model="local",
        model_digest="hash",
        unsupported_claims=0,
        gold_tasks=["a"],
        predicted_tasks=[],
    )
    rows, summary = metrics.summarize([a, b])
    assert summary["paired_comparison"]["development"]["deltas"][
        "unsupported_claims"
    ] == {"paired_n": 1, "fact_first_minus_direct_mean": -2}
    group = summary["groups"]["development/en/fact_first"]
    assert group["task_precision_macro"] is None and group["task_precision_n"] == 0
    assert group["participant_count"] is None
    assert metrics.summarize([])[1]["status"] == "pending"


def test_failed_quality_not_counted_in_group_or_pair():
    a = observation(
        approach="direct",
        model="local",
        model_digest="hash",
        failed=True,
        unsupported_claims=0,
        processing_seconds=30,
    )
    b = observation(
        approach="fact_first",
        model="local",
        model_digest="hash",
        failed=False,
        unsupported_claims=1,
        processing_seconds=20,
    )
    _, summary = metrics.summarize([a, b])
    group = summary["groups"]["development/en/direct"]
    assert group["failed_runs"] == 1 and group["unsupported_claims_sum"] is None
    assert group["processing_seconds_macro"] == 30
    comparison = summary["paired_comparison"]["development"]
    assert comparison["pairs_with_failure"] == 1
    assert comparison["deltas"]["unsupported_claims"]["paired_n"] == 0
    assert (
        summary["groups_by_kind"]["development/en/lecture/fact_first"][
            "unsupported_claims_sum"
        ]
        == 1
    )


def test_invalid_annotation_fields():
    import pytest

    with pytest.raises(ValueError, match="ISO"):
        metrics.score(
            observation(
                gold_tasks=[{"id": "task", "deadline": "tomorrow"}], predicted_tasks=[]
            )
        )
    with pytest.raises(ValueError, match="Evidence"):
        metrics.score(observation(correct_evidence_links=1))
    assert (
        metrics.summarize(
            [observation(reference_transcript=None, predicted_transcript=None)]
        )[1]["status"]
        == "pending"
    )
