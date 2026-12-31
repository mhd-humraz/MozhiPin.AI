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
    result = metrics.score({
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
    })
    assert result["wer"] == 0
    assert result["cer"] == 0
    assert result["task_precision"] == 1
    assert result["task_recall"] == 1
    assert result["task_f1"] == 1
    assert result["real_time_factor"] == 0.4


def test_missing_predictions():
    result = metrics.score({
        "recording_id": "fictional-02",
        "split": "validation",
        "language": "ml",
        "kind": "meeting",
        "reference_transcript": "one two",
        "predicted_transcript": "",
        "gold_tasks": ["a"],
        "predicted_tasks": [],
    })
    assert result["wer"] == 1
    assert result["task_precision"] == 0
    assert result["task_recall"] == 0
    assert result["task_f1"] == 0
    assert result["real_time_factor"] is None
