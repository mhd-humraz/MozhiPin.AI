"""Render private research charts from actual scored JSON, never fill gaps with zeros."""

import argparse
import json
import os
from pathlib import Path


def chart_data(report, split):
    if report.get("status") != "observed":
        return []
    panels = []
    groups = report.get("groups", {})
    for title, approach, metrics in (
        ("Speech recognition error", "asr_only", ("wer_micro", "cer_micro")),
        ("Task extraction F1", "fact_first", ("task_f1_micro",)),
        ("Evidence correctness", "fact_first", ("evidence_correctness_micro",)),
    ):
        bars = []
        for lang in ("en", "ml", "mixed"):
            group = groups.get(f"{split}/{lang}/{approach}", {})
            for metric in metrics:
                value = group.get(metric)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    bars.append(
                        (f"{lang} · {metric.removesuffix('_micro')}", value * 100)
                    )
        if bars:
            panels.append((title, "%", bars))
    if "paired_time_participants" in report and report["paired_time_participants"] > 0:
        bars = [
            ("Manual", report["manual_minutes_mean"]),
            ("AI-assisted", report["assisted_minutes_mean"]),
        ]
        if all(isinstance(v, (int, float)) for _, v in bars):
            panels.append(
                (
                    f"Paired study • n={report['paired_time_participants']} participants",
                    "minutes",
                    bars,
                )
            )
    return panels


def render(report, split, output):
    panels = chart_data(report, split)
    if not panels:
        return False
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(
        len(panels),
        1,
        figsize=(8, 2.3 * len(panels) + 0.7),
        squeeze=False,
        layout="constrained",
    )
    for ax, (title, unit, bars) in zip(axes[:, 0], panels):
        labels, values = zip(*bars)
        rects = ax.barh(labels, values, color="#4f46e5")
        ax.bar_label(rects, fmt="%.2f", padding=4)
        ax.margins(x=0.18)
        ax.set_title(title, loc="left")
        ax.set_xlabel(unit)
        ax.invert_yaxis()
    fig.suptitle(
        f"MozhiPin research • {split}"
        if "groups" in report
        else "MozhiPin paired user study"
    )
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with os.fdopen(
            os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"
        ) as file:
            fig.savefig(file, format="png", dpi=160)
    finally:
        plt.close(fig)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", type=Path)
    parser.add_argument(
        "--split", choices=["development", "validation", "held_out"], required=True
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not render(
        json.loads(args.summary.read_text(encoding="utf-8")), args.split, args.output
    ):
        print("Charts pending: no measured values for the selected split.")


if __name__ == "__main__":
    main()
