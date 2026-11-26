"""Render a PRISMA flow diagram from the project's recorded counts."""

import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_METRICS = ROOT / "projects/neonatal_ab_stewardship/screening_results/prisma_flow_metrics.json"
DEFAULT_OUTPUT = ROOT / "01_Stewardship_Vegleges_Anyagok/PRISMA_2020_Flow_Diagram.png"


def read_counts(metrics_path):
    with open(metrics_path, encoding="utf-8-sig") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError("Expected a PRISMA metrics object")
    if "prisma_2020" in data:
        source = data["prisma_2020"]
    else:
        try:
            raw = data["database_raw"]
            dedup = data["deduplication"]
            screening = data["screening_tiab"]
            source = {
                "records_identified_total": raw["total_raw"],
                "database_counts": {k: v for k, v in raw.items() if k != "total_raw"},
                "duplicates_removed": dedup["duplicates_removed"],
                "records_screened": dedup["records_screened"],
                "records_excluded_title_abstract": screening["records_excluded"],
                "reports_sought_for_retrieval": screening["reports_sought_for_retrieval"],
            }
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"Incomplete screening metrics: {exc}") from exc

    if not isinstance(source, dict):
        raise ValueError("Expected a prisma_2020 object")

    def count(key, required=False):
        value = source.get(key)
        if not required and (value is None or isinstance(value, str) and value.split(" ", 1)[0] == "PENDING"):
            return None
        if type(value) is not int or value < 0:
            raise ValueError(f"{key}: expected a non-negative integer")
        return value

    counts = {key: count(key, required=True) for key in ("records_identified_total", "duplicates_removed", "records_screened")}
    for key in ("records_excluded_title_abstract", "reports_sought_for_retrieval", "reports_not_retrieved",
                "reports_assessed_for_eligibility", "reports_excluded_full_text", "studies_included_in_review"):
        counts[key] = count(key)
    sources = source.get("database_counts", {})
    if not isinstance(sources, dict) or any(type(v) is not int or v < 0 for v in sources.values()):
        raise ValueError("Invalid database counts")
    if sources and sum(sources.values()) != counts["records_identified_total"]:
        raise ValueError("Database totals do not sum to identified records")
    for total, left, right in (
        ("records_identified_total", "duplicates_removed", "records_screened"),
        ("records_screened", "records_excluded_title_abstract", "reports_sought_for_retrieval"),
        ("reports_sought_for_retrieval", "reports_not_retrieved", "reports_assessed_for_eligibility"),
    ):
        n = counts[total]
        parts = [counts[left], counts[right]]
        known = [v for v in parts if v is not None]
        if n is not None and (sum(known) > n or len(known) == 2 and sum(known) != n):
            raise ValueError(f"Inconsistent flow counts at {total}")
    assessed, excluded = counts["reports_assessed_for_eligibility"], counts["reports_excluded_full_text"]
    if assessed is not None and excluded is not None and excluded > assessed:
        raise ValueError("Full-text exclusions exceed assessed reports")
    return counts


def create_prisma_flow_diagram(output_path, metrics_path=DEFAULT_METRICS):
    counts = read_counts(metrics_path)
    target = Path(output_path)
    if target.resolve() == Path(metrics_path).resolve():
        raise ValueError("The figure and metrics must have different paths")
    target.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 9))
    tmp = None
    try:
        ax.set(xlim=(0, 1), ylim=(0, 1))
        ax.axis("off")
        ax.set_title("PRISMA study selection", fontsize=18, pad=14)
        rows = [
            ("Records identified", "records_identified_total", "Duplicates removed", "duplicates_removed"),
            ("Records screened", "records_screened", "Records excluded", "records_excluded_title_abstract"),
            ("Reports sought for retrieval", "reports_sought_for_retrieval", "Reports not retrieved", "reports_not_retrieved"),
            ("Reports assessed for eligibility", "reports_assessed_for_eligibility", "Full-text reports excluded", "reports_excluded_full_text"),
            ("Studies included", "studies_included_in_review", None, None),
        ]

        def box(x, y, label, key, fill):
            value = counts[key]
            number = "Not reported" if value is None else f"n = {value:,}"
            ax.text(x, y, f"{label}\n{number}", ha="center", va="center", fontsize=11,
                    bbox=dict(boxstyle="round,pad=0.65", facecolor=fill, edgecolor="#38556b"))

        arrows = dict(arrowstyle="->", color="#38556b")
        for index, (label, key, other, other_key) in enumerate(rows):
            y = 0.91 - index * 0.20
            box(0.29, y, label, key, "#e7f1f6")
            if other:
                box(0.78, y, other, other_key, "#f7eee8")
                ax.annotate("", xy=(0.64, y), xytext=(0.47, y), arrowprops=arrows)
            if index:
                ax.annotate("", xy=(0.29, y + 0.055), xytext=(0.29, y + 0.145), arrowprops=arrows)
        with NamedTemporaryFile(dir=target.parent, suffix=target.suffix or ".png", delete=False) as stream:
            tmp = Path(stream.name)
        fig.savefig(tmp, bbox_inches="tight")
        os.replace(tmp, target)
    finally:
        plt.close(fig)
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    print(f"PRISMA flow diagram: {target}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    create_prisma_flow_diagram(args.output, args.metrics)
