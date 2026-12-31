"""Score independently measured, consented paired participant trials.

Input is a JSON array; one row per participant/trial, with separate manual and
AI-assisted timing and remaining errors. No recording content is processed.
"""

import argparse
import csv
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median

from evaluation_metrics import number

ORDERS = ("manual_first", "assisted_first")


def summarize(items):
    if not isinstance(items, list):
        raise ValueError("Expected a participant trial array")
    rows, seen = [], set()
    for trial in items:
        if not isinstance(trial, dict) or trial.get("consent_confirmed") is not True:
            raise ValueError(
                "Each participant trial requires confirmed research consent"
            )
        for field in (
            "participant_id",
            "trial_id",
            "manual_recording_id",
            "assisted_recording_id",
        ):
            if not isinstance(trial.get(field), str) or not trial[field].strip():
                raise ValueError(
                    "Pseudonymous participant, trial and recording IDs are required"
                )
        key = (trial["participant_id"], trial["trial_id"])
        if key in seen:
            raise ValueError("Duplicate participant/trial")
        seen.add(key)
        order = trial.get("order")
        if order not in ORDERS:
            raise ValueError("Specify the actual task order")
        row = {
            k: trial[k]
            for k in (
                "participant_id",
                "trial_id",
                "manual_recording_id",
                "assisted_recording_id",
                "order",
            )
        }
        for key in (
            "manual_minutes",
            "assisted_minutes",
            "manual_errors",
            "assisted_errors",
        ):
            row[key] = number(trial, key, integer=key.endswith("_errors"))
        row["paired_minutes_saved"] = (
            row["manual_minutes"] - row["assisted_minutes"]
            if row["manual_minutes"] is not None and row["assisted_minutes"] is not None
            else None
        )
        row["paired_errors_reduced"] = (
            row["manual_errors"] - row["assisted_errors"]
            if row["manual_errors"] is not None and row["assisted_errors"] is not None
            else None
        )
        rows.append(row)
    paired = [r for r in rows if r["paired_minutes_saved"] is not None]
    error_pairs = [r for r in rows if r["paired_errors_reduced"] is not None]

    def average(values):
        return mean(values) if values else None

    def participant_means(subset, key):
        grouped = defaultdict(list)
        for row in subset:
            grouped[row["participant_id"]].append(row[key])
        return [mean(values) for values in grouped.values()]

    time_values = participant_means(paired, "paired_minutes_saved")
    error_values = participant_means(error_pairs, "paired_errors_reduced")
    return rows, dict(
        status="observed" if paired or error_pairs else "pending",
        consented_trials=len(rows),
        participant_count=len({r["participant_id"] for r in rows}) if rows else None,
        paired_time_trials=len(paired),
        paired_time_participants=len(time_values),
        paired_error_trials=len(error_pairs),
        paired_error_participants=len(error_values),
        order_counts=dict(Counter(r["order"] for r in paired)),
        manual_minutes_mean=average(participant_means(paired, "manual_minutes")),
        assisted_minutes_mean=average(participant_means(paired, "assisted_minutes")),
        participant_mean_minutes_saved=average(time_values),
        median_participant_minutes_saved=median(time_values) if time_values else None,
        manual_errors_mean=average(participant_means(error_pairs, "manual_errors")),
        assisted_errors_mean=average(participant_means(error_pairs, "assisted_errors")),
        participant_mean_errors_reduced=average(error_values),
        # A within-trial difference, not a causal estimate without matched
        # difficulty, randomization and a pre-registered protocol.
        analysis_unit="participant mean across paired trials",
    )


def private_open(path):
    return os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
        newline="",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        rows, summary = summarize(json.loads(args.trials.read_text(encoding="utf-8")))
        csv_path, json_path = args.output.with_suffix(".csv"), args.output.with_suffix(
            ".json"
        )
        if csv_path.exists() or json_path.exists():
            raise ValueError("Use a fresh private output prefix")
        args.output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if summary["status"] == "observed":
            with private_open(csv_path) as out:
                writer = csv.DictWriter(out, rows[0].keys())
                writer.writeheader()
                writer.writerows(
                    {
                        k: (
                            "'" + v
                            if isinstance(v, str)
                            and v.lstrip().startswith(("=", "+", "-", "@"))
                            else v
                        )
                        for k, v in row.items()
                    }
                    for row in rows
                )
        with private_open(json_path) as out:
            json.dump(summary, out, indent=2, allow_nan=False)
            out.write("\n")
    except (ValueError, KeyError, TypeError, OSError):
        raise SystemExit(
            "Study unavailable: check consent, trial fields and output prefix."
        ) from None
    print(
        "Study observations scored."
        if summary["status"] == "observed"
        else "Study pending: no complete paired observations."
    )


if __name__ == "__main__":
    main()
