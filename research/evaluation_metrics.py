"""Reproducible, dependency-free scoring of human-annotated evaluation JSON.

Input is a JSON array. This script does not invent observations or recordings.
Every item must be independently annotated and carry a split and recording ID.
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


def distance(a, b):
    prev = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        cur = [i]
        for j, right in enumerate(b, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (left != right)))
        prev = cur
    return prev[-1]


def score(item):
    reference = item["reference_transcript"].strip()
    hypothesis = item["predicted_transcript"].strip()
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    gold = set(item.get("gold_tasks", []))
    predicted = set(item.get("predicted_tasks", []))
    tp = len(gold & predicted)
    precision = tp / len(predicted) if predicted else (1.0 if not gold else 0.0)
    recall = tp / len(gold) if gold else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    seconds = item.get("processing_seconds")
    audio = item.get("audio_seconds")
    return {
        "recording_id": item["recording_id"], "split": item["split"],
        "language": item["language"], "kind": item["kind"],
        "wer": distance(ref_words, hyp_words) / max(len(ref_words), 1),
        "cer": distance(list(reference), list(hypothesis)) / max(len(reference), 1),
        "task_precision": precision, "task_recall": recall, "task_f1": f1,
        "assignee_correctness": item.get("assignee_correctness"),
        "deadline_correctness": item.get("deadline_correctness"),
        "supported_claims": item.get("supported_claims"),
        "unsupported_claims": item.get("unsupported_claims"),
        "omitted_important_facts": item.get("omitted_important_facts"),
        "correct_evidence_links": item.get("correct_evidence_links"),
        "total_evidence_links": item.get("total_evidence_links"),
        "processing_seconds": seconds,
        "real_time_factor": seconds / audio if seconds is not None and audio and audio > 0 else None,
        "peak_memory_mb": item.get("peak_memory_mb"),
        "failed": item.get("failed"),
        "manual_minutes": item.get("manual_minutes"),
        "assisted_minutes": item.get("assisted_minutes"),
        "remaining_errors": item.get("remaining_errors"),
        "participant_count": item.get("participant_count"),
        "approach": item.get("approach"),
        "model": item.get("model"),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations", type=Path)
    parser.add_argument("--output", type=Path, default=Path("research/results/evaluation"))
    args = parser.parse_args()
    observations = json.loads(args.annotations.read_text(encoding="utf-8"))
    if not isinstance(observations, list) or not observations:
        raise SystemExit("No observations. Evaluation pending; do not publish scores.")
    ids = set()
    required = {"recording_id", "split", "language", "kind", "reference_transcript", "predicted_transcript"}
    for item in observations:
        if not required.issubset(item):
            raise SystemExit("Missing required annotations: " + str(required - item.keys()))
        if item["split"] not in ("development", "validation", "held_out"):
            raise SystemExit("Invalid split")
        if item["language"] not in ("en", "ml", "mixed") or item["kind"] not in ("lecture", "meeting"):
            raise SystemExit("Invalid language or kind")
        key = (item["recording_id"], item.get("approach", "default"))
        if key in ids:
            raise SystemExit("Duplicate recording/approach pair")
        ids.add(key)
    rows = [score(item) for item in observations]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.with_suffix(".csv").open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    summary = {"status": "observed", "recordings": len({r["recording_id"] for r in rows}),
               "observation_rows": len(rows), "splits": {}, "approaches": {}}
    for split in ("development", "validation", "held_out"):
        subset = [r for r in rows if r["split"] == split]
        summary["splits"][split] = {"observations": len(subset)}
        if subset:
            for metric in ("wer", "cer", "task_precision", "task_recall", "task_f1"):
                summary["splits"][split][metric + "_macro"] = sum(x[metric] for x in subset) / len(subset)
    for approach in sorted({r["approach"] or "unspecified" for r in rows}):
        subset = [r for r in rows if (r["approach"] or "unspecified") == approach]
        summary["approaches"][approach] = {"observations": len(subset)}
    args.output.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
