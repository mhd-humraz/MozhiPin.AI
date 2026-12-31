"""Score independently annotated observations without converting absent data into success.

The CLI accepts consented, pseudonymous observations. Synthetic cases are only
for regression tests (never a participant or accuracy result). See README.
"""

import argparse
import csv
import json
import math
import os
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from datetime import date

SPLITS = ("development", "validation", "held_out")
LANGUAGES = ("en", "ml", "mixed")
KINDS = ("lecture", "meeting")
TARGET = {"development": 6, "validation": 2, "held_out": 2}


def distance(a, b):
    # Keep the dynamic-programming row on the shorter sequence.
    if len(b) > len(a):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        cur = [i]
        for j, right in enumerate(b, 1):
            cur.append(min(cur[-1] + 1, prev[j] + 1, prev[j - 1] + (left != right)))
        prev = cur
    return prev[-1]


def ratio(n, d):
    return n / d if n is not None and d is not None and d > 0 else None


def number(item, key, integer=False):
    value = item.get(key)
    if value is None:
        return None
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):
        raise ValueError(f"{key} must be a finite nonnegative number or null")
    if integer and not isinstance(value, int):
        raise ValueError(f"{key} must be an integer or null")
    return value


def text_value(item, key):
    value = item.get(key)
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{key} must be text or null")
    return unicodedata.normalize("NFC", value).strip() if value is not None else None


def validate_task_fields(entry):
    for field in ("assignee", "deadline"):
        if field not in entry or entry[field] is None:
            continue
        value = entry[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be nonempty text or null")
        if field == "deadline":
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                raise ValueError(
                    "Deadline annotation must be ISO YYYY-MM-DD or null"
                ) from None
            if parsed.isoformat() != value:
                raise ValueError("Deadline annotation must be ISO YYYY-MM-DD or null")


def tasks(item):
    gold, predicted = item.get("gold_tasks"), item.get("predicted_tasks")
    blank = dict(
        tp=None,
        fp=None,
        fn=None,
        task_precision=None,
        task_recall=None,
        task_f1=None,
        assignee_correct=None,
        assignee_total=None,
        assignee_correctness=None,
        deadline_correct=None,
        deadline_total=None,
        deadline_correctness=None,
        invented_assignee=None,
        invented_deadline=None,
    )
    if gold is None or predicted is None:
        return blank
    if not isinstance(gold, list) or not isinstance(predicted, list):
        raise ValueError("Task annotations must be lists or null")
    # String IDs are retained for the original deterministic test fixtures.
    # Real task annotations use gold dictionaries and blinded, one-to-one IDs.
    refs = {}
    for entry in gold:
        entry = {"id": entry} if isinstance(entry, str) else entry
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("id"), str)
            or not entry["id"]
            or entry["id"] in refs
        ):
            raise ValueError("Gold tasks need distinct nonempty IDs")
        validate_task_fields(entry)
        refs[entry["id"]] = entry
    matched = set()
    correct = Counter()
    totals = Counter()
    invented = Counter()
    for entry in predicted:
        entry = {"matched_gold_id": entry} if isinstance(entry, str) else entry
        if not isinstance(entry, dict) or "matched_gold_id" not in entry:
            raise ValueError(
                "Each predicted task needs a blinded matched_gold_id (or null)"
            )
        validate_task_fields(entry)
        key = entry["matched_gold_id"]
        if key is not None and (not isinstance(key, str) or key not in refs):
            raise ValueError(
                "Predicted task references unknown gold ID; use null for unmatched"
            )
        if key is not None and key not in matched:
            matched.add(key)
            for field in ("assignee", "deadline"):
                if field in refs[key]:
                    totals[field] += 1
                    if field in entry and entry[field] == refs[key][field]:
                        correct[field] += 1
                    if refs[key][field] is None and entry.get(field) is not None:
                        invented[field] += 1
        else:
            # Additional predictions targeting an already-matched action are FP.
            for field in ("assignee", "deadline"):
                if entry.get(field) is not None:
                    invented[field] += 1
    tp, fp, fn = len(matched), len(predicted) - len(matched), len(refs) - len(matched)
    result = dict(
        blank,
        tp=tp,
        fp=fp,
        fn=fn,
        task_precision=ratio(tp, tp + fp),
        task_recall=ratio(tp, tp + fn),
        task_f1=ratio(2 * tp, 2 * tp + fp + fn),
    )
    for field in ("assignee", "deadline"):
        result.update(
            {
                f"{field}_correct": correct[field] if totals[field] else None,
                f"{field}_total": totals[field] if totals[field] else None,
                f"{field}_correctness": ratio(correct[field], totals[field]),
                f"invented_{field}": invented[field],
            }
        )
    return result


def score(item):
    reference, hypothesis = text_value(item, "reference_transcript"), text_value(
        item, "predicted_transcript"
    )
    word_edits = char_edits = ref_words = ref_chars = None
    if reference is not None and hypothesis is not None:
        ref_words, ref_chars = len(reference.split()), len(reference)
        word_edits = distance(reference.split(), hypothesis.split())
        char_edits = distance(reference, hypothesis)
    seconds, audio = number(item, "processing_seconds"), number(item, "audio_seconds")
    counts = {
        key: number(item, key, integer=True)
        for key in (
            "supported_claims",
            "unsupported_claims",
            "omitted_important_facts",
            "correct_evidence_links",
            "total_evidence_links",
            "remaining_errors",
        )
    }
    correct, total = counts["correct_evidence_links"], counts["total_evidence_links"]
    if (correct is None) != (total is None):
        raise ValueError(
            "Evidence correct and total counts must both be observed or null"
        )
    if correct is not None and total is not None and correct > total:
        raise ValueError("Correct evidence count exceeds total")
    participant_id = item.get("participant_id")
    if participant_id is not None and (
        not isinstance(participant_id, str) or not participant_id.strip()
    ):
        raise ValueError(
            "participant_id must be a nonempty pseudonymous string or null"
        )
    failed = item.get("failed")
    if failed is not None and not isinstance(failed, bool):
        raise ValueError("failed must be true, false or null")
    return dict(
        recording_id=item["recording_id"],
        split=item["split"],
        language=item["language"],
        kind=item["kind"],
        approach=item.get("approach"),
        model=item.get("model"),
        model_digest=item.get("model_digest"),
        word_edits=word_edits,
        reference_words=ref_words,
        char_edits=char_edits,
        reference_chars=ref_chars,
        wer=ratio(word_edits, ref_words),
        cer=ratio(char_edits, ref_chars),
        **tasks(item),
        **counts,
        evidence_correctness=ratio(correct, total),
        processing_seconds=seconds,
        audio_seconds=audio,
        real_time_factor=ratio(seconds, audio),
        peak_memory_mb=number(item, "peak_memory_mb"),
        failed=failed,
        manual_minutes=number(item, "manual_minutes"),
        assisted_minutes=number(item, "assisted_minutes"),
        participant_id=participant_id,
    )


def validate(observations, complete=False):
    """Require stable split/group membership and fair direct/fact-first pairing."""
    if not isinstance(observations, list):
        raise ValueError("Expected an array of annotated observations")
    recordings, speakers, pairs = {}, {}, defaultdict(dict)
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("Invalid observation")
        if item.get("consent_confirmed") is not True:
            raise ValueError("Every recording must have confirmed consent")
        rid, split, lang, kind = (
            item.get(k) for k in ("recording_id", "split", "language", "kind")
        )
        if (
            not isinstance(rid, str)
            or not rid.strip()
            or split not in SPLITS
            or lang not in LANGUAGES
            or kind not in KINDS
        ):
            raise ValueError("Missing/invalid recording ID, split, language or kind")
        group = item.get("speaker_group")
        if not isinstance(group, str) or not group.strip():
            raise ValueError(
                "A pseudonymous speaker_group is required to check split leakage"
            )
        identity = (split, lang, kind, group)
        if rid in recordings and recordings[rid] != identity:
            raise ValueError("Recording changed split, language, kind or speaker group")
        recordings[rid] = identity
        if group in speakers and speakers[group] != split:
            raise ValueError("Speaker group leaks across corpus splits")
        speakers[group] = split
        approach = item.get("approach", "asr_only")
        if (
            approach not in ("direct", "fact_first", "asr_only")
            or approach in pairs[rid]
        ):
            raise ValueError("Unknown or duplicate recording/approach pair")
        pairs[rid][approach] = item
        score(item)  # Validate metrics before writing any output.
    for pair in pairs.values():
        if "direct" in pair and "fact_first" in pair:
            a, b = pair["direct"], pair["fact_first"]
            for key in ("model", "model_digest", "predicted_transcript"):
                if (
                    not isinstance(a.get(key), str)
                    or not a[key]
                    or a[key] != b.get(key)
                ):
                    raise ValueError(
                        f"Paired approaches must use identical nonempty {key}"
                    )
            for key in (
                "reference_transcript",
                "gold_tasks",
                "model_parameters",
                "transcript_sha256",
                "input_chunks_sha256",
            ):
                if a.get(key) != b.get(key):
                    raise ValueError(f"Paired approaches must share {key}")
    counts = Counter(
        (split, lang, kind) for split, lang, kind, _ in recordings.values()
    )
    balanced = all(
        counts[(s, l, k)] == TARGET[s] for s in SPLITS for l in LANGUAGES for k in KINDS
    )
    if complete and not balanced:
        raise ValueError(
            "Corpus is not the planned 36/12/12 with 6/2/2 per language/mode cell"
        )
    return {
        "recordings": len(recordings),
        "balanced_planned_corpus": balanced,
        "cells": [
            dict(
                split=s,
                language=l,
                kind=k,
                observed=counts[(s, l, k)],
                target=TARGET[s],
            )
            for s in SPLITS
            for l in LANGUAGES
            for k in KINDS
        ],
        "paired_recordings": sum(
            "direct" in p and "fact_first" in p for p in pairs.values()
        ),
    }


MACRO = (
    "wer",
    "cer",
    "task_precision",
    "task_recall",
    "task_f1",
    "assignee_correctness",
    "deadline_correctness",
    "evidence_correctness",
    "processing_seconds",
    "real_time_factor",
    "peak_memory_mb",
    "manual_minutes",
    "assisted_minutes",
    "remaining_errors",
)


def aggregate(rows):
    result = {
        "observations": len(rows),
        "recordings": len({x["recording_id"] for x in rows}),
        "failed_runs": sum(r["failed"] is True for r in rows),
        "known_run_outcomes": sum(r["failed"] is not None for r in rows),
    }
    quality_rows = [r for r in rows if r["failed"] is not True]
    result["quality_eligible_rows"] = len(quality_rows)
    for metric in MACRO:
        scope = (
            rows if metric in ("processing_seconds", "peak_memory_mb") else quality_rows
        )
        values = [r[metric] for r in scope if r[metric] is not None]
        result[metric + "_macro"] = ratio(sum(values), len(values))
        result[metric + "_n"] = len(values)
    for numerator, denominator, name in (
        ("word_edits", "reference_words", "wer"),
        ("char_edits", "reference_chars", "cer"),
        ("assignee_correct", "assignee_total", "assignee_correctness"),
        ("deadline_correct", "deadline_total", "deadline_correctness"),
        ("correct_evidence_links", "total_evidence_links", "evidence_correctness"),
    ):
        subset = [
            r
            for r in quality_rows
            if r[numerator] is not None and r[denominator] is not None
        ]
        result[name + "_micro"] = ratio(
            sum(r[numerator] for r in subset), sum(r[denominator] for r in subset)
        )
    task_rows = [r for r in quality_rows if r["tp"] is not None]
    tp, fp, fn = (sum(r[key] for r in task_rows) for key in ("tp", "fp", "fn"))
    result.update(
        task_precision_micro=ratio(tp, tp + fp),
        task_recall_micro=ratio(tp, tp + fn),
        task_f1_micro=ratio(2 * tp, 2 * tp + fp + fn),
        task_annotation_rows=len(task_rows),
    )
    for key in (
        "supported_claims",
        "unsupported_claims",
        "omitted_important_facts",
        "invented_assignee",
        "invented_deadline",
    ):
        values = [r[key] for r in quality_rows if r[key] is not None]
        result[key + "_sum"] = sum(values) if values else None
        result[key + "_n"] = len(values)
    paired = [
        r
        for r in quality_rows
        if r["manual_minutes"] is not None
        and r["assisted_minutes"] is not None
        and r["participant_id"]
    ]
    result["paired_user_observations"] = len(paired)
    result["participant_count"] = (
        len({r["participant_id"] for r in paired}) if paired else None
    )
    result["paired_minutes_saved_mean"] = ratio(
        sum(r["manual_minutes"] - r["assisted_minutes"] for r in paired), len(paired)
    )
    return result


def summarize(observations, complete=False):
    coverage = validate(observations, complete)
    rows = [score(item) for item in observations]
    measured = any(
        any(
            row[k] is not None
            for k in (
                *MACRO,
                "failed",
                "supported_claims",
                "unsupported_claims",
                "omitted_important_facts",
            )
        )
        for row in rows
    )
    summary = {
        "status": "observed" if measured else "pending",
        "coverage": coverage,
        "observation_rows": len(rows),
        "groups": {},
        "paired_comparison": {},
    }
    for split in SPLITS:
        for lang in LANGUAGES:
            for approach in ("direct", "fact_first", "asr_only"):
                subset = [
                    r
                    for r in rows
                    if r["split"] == split
                    and r["language"] == lang
                    and (r["approach"] or "asr_only") == approach
                ]
                summary["groups"][f"{split}/{lang}/{approach}"] = aggregate(subset)
    # Also stratify lecture/meeting (not only language/approach).
    summary["groups_by_kind"] = {
        f"{split}/{lang}/{kind}/{approach}": aggregate(
            [
                row
                for row in rows
                if row["split"] == split
                and row["language"] == lang
                and row["kind"] == kind
                and (row["approach"] or "asr_only") == approach
            ]
        )
        for split in SPLITS
        for lang in LANGUAGES
        for kind in KINDS
        for approach in ("direct", "fact_first", "asr_only")
    }
    pairs = defaultdict(dict)
    for row in rows:
        pairs[row["recording_id"]][row["approach"]] = row
    for split in SPLITS:
        matched = [
            p
            for p in pairs.values()
            if "direct" in p and "fact_first" in p and p["direct"]["split"] == split
        ]
        deltas = {}
        for metric in (
            "task_f1",
            "evidence_correctness",
            "unsupported_claims",
            "omitted_important_facts",
            "processing_seconds",
        ):
            values = [
                p["fact_first"][metric] - p["direct"][metric]
                for p in matched
                if p["fact_first"]["failed"] is not True
                and p["direct"]["failed"] is not True
                and p["fact_first"][metric] is not None
                and p["direct"][metric] is not None
            ]
            deltas[metric] = {
                "paired_n": len(values),
                "fact_first_minus_direct_mean": ratio(sum(values), len(values)),
            }
        summary["paired_comparison"][split] = {
            "pairs": len(matched),
            "pairs_with_failure": sum(
                any(row["failed"] is True for row in p.values()) for p in matched
            ),
            "deltas": deltas,
        }
    return rows, summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("annotations", type=Path)
    parser.add_argument(
        "--output", type=Path, default=Path("research/results/evaluation")
    )
    parser.add_argument("--require-complete-corpus", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.annotations.read_text(encoding="utf-8"))
        observations = data.get("observations") if isinstance(data, dict) else data
        rows, summary = summarize(observations, args.require_complete_corpus)
    except (ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"Evaluation rejected: {exc}") from None
    args.output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    csv_path, json_path = args.output.with_suffix(".csv"), args.output.with_suffix(
        ".json"
    )
    if csv_path.exists() or json_path.exists():
        raise SystemExit("Output prefix already exists; use a fresh private path.")
    if rows and summary["status"] == "observed":
        with os.fdopen(
            os.open(csv_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
            "w",
            newline="",
            encoding="utf-8",
        ) as fp:
            writer = csv.DictWriter(fp, rows[0].keys())
            writer.writeheader()
            writer.writerows(
                {
                    key: (
                        "'" + val
                        if isinstance(val, str)
                        and val.lstrip().startswith(("=", "+", "-", "@"))
                        else val
                    )
                    for key, val in row.items()
                }
                for row in rows
            )
    with os.fdopen(
        os.open(json_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600),
        "w",
        encoding="utf-8",
    ) as fp:
        json.dump(summary, fp, indent=2, ensure_ascii=False)
        fp.write("\n")
    if summary["status"] == "pending":
        print("Evaluation pending: no measured observations. No CSV created.")
    else:
        print(
            f"Scored {len(rows)} annotated observations; planned corpus complete: {summary['coverage']['balanced_planned_corpus']}"
        )


if __name__ == "__main__":
    main()
