"""Meta-analysis random-effects calculation and forest plot generation."""
import math
import os
import sys
import argparse
from contextlib import closing
from typing import List, Dict, Any, Optional

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

import openpyxl
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from src.utils.console import configure_utf8_console
from src.validate_extraction_integrity import study_key
from src.utils.math_stats import calculate_odds_ratio, calculate_or_from_ci, pool_random_effects

# Set plotting typography
plt.rcParams['font.family'] = 'DejaVu Sans'
plt.rcParams['font.size'] = 9

DEFAULT_WORKBOOK = 'data/Data_extraction_neonatal_antibiotics_v9.xlsx'
DEFAULT_OUT_DIR = 'results/neonatal_antibiotics'


def extract_outcome(ws_or: Any, target_outcome: str) -> List[Dict[str, Any]]:
    """Extracts study effect estimates (adjusted aOR or 2x2 crude counts) for target outcome."""
    return extract_outcomes(ws_or, [target_outcome])[target_outcome]


def extract_outcomes(ws_or, targets):
    """Read all prespecified outcomes in one pass over the streamed worksheet."""
    records = {target: [] for target in targets}
    windows = {}
    seen = set()
    for rownum, row in enumerate(ws_or.iter_rows(min_row=4, max_col=32, values_only=True), 4):
        target_outcome = str(row[0] or "").strip()
        if target_outcome not in records:
            continue
        study = str(row[2] or "").strip()
        key = study_key(study)
        if not key or (target_outcome, key) in seen:
            raise ValueError(f"Row {rownum}: missing or repeated study for {target_outcome}: {study!r}.")
        seen.add((target_outcome, key))
        window = tuple(str(v if v is not None else "").strip().casefold() for v in (row[1], *row[3:12]))
        if not window[0] or not any(window[1:]):
            raise ValueError(f"Row {rownum}: missing outcome definition or assessment window/unit.")
        if target_outcome in windows and window != windows[target_outcome]:
            raise ValueError(f"Row {rownum}: harmonize outcome definition and assessment window/unit before pooling.")
        windows[target_outcome] = window
        a, total_i, c, total_c = row[12:16]
        kind = str(row[23] or "").strip().casefold()
        if kind in ("aor", "or", "adjusted or") and any(v is not None for v in (row[24], row[26], row[27])):
            estimate = calculate_or_from_ci(row[24], row[26], row[27])
            effect_type = "aOR"
        elif str(row[18] or "").strip().casefold() == "or":
            estimate = calculate_or_from_ci(row[19], row[21], row[22])
            effect_type = "crude"
        elif all(x is not None for x in (a, total_i, c, total_c)):
            estimate = calculate_odds_ratio(a, total_i, c, total_c)
            effect_type = "crude"
        else:
            raise ValueError(f"Row {rownum}: no usable odds ratio or complete 2x2 table.")
        records[target_outcome].append(dict(estimate, study=study, type=effect_type, conf=str(row[31] or row[28] or ""),
                            a=a, tot_i=total_i, c=c, tot_c=total_c))
    return records


def poolable_groups(records):
    return {kind: subset for kind in ("aOR", "crude")
            if len(subset := [r for r in records if r["type"] == kind]) >= 3}


def create_forest_plot(
    recs: List[Dict[str, Any]],
    pool_res: Dict[str, Any],
    title: str,
    filename: str,
    xlim: tuple = (0.1, 20.0)
) -> None:
    """Renders high-resolution forest plot for primary outcomes."""
    recs_sorted = sorted(recs, key=lambda x: x['study'])
    k = len(recs_sorted)

    fig_height = max(8, k * 0.28 + 2.5)
    fig, ax = plt.subplots(figsize=(10, fig_height))
    y_pos = np.arange(k, 0, -1)

    for i, r in enumerate(recs_sorted):
        y = y_pos[i]
        sz = max(4, min(14, math.sqrt(r['weight']) * 3.5))
        color = '#1f77b4' if r['type'] == 'aOR' else '#2ca02c'
        ax.plot([r['ci_min'], r['ci_max']], [y, y], color='black', lw=1.2)
        ax.plot(r['or'], y, 's', color=color, markersize=sz)

        label = f"{r['study']} ({r['type']})"
        ax.text(xlim[0] * 0.95, y, label, ha='right', va='center', fontsize=8)

        eff_txt = f"{r['or']:.2f} [{r['ci_min']:.2f}, {r['ci_max']:.2f}] ({r['weight']:.1f}%)"
        ax.text(xlim[1] * 1.05, y, eff_txt, ha='left', va='center', fontsize=8)

    diamond_y = -0.5
    d_x = [pool_res['ci_min'], pool_res['or'], pool_res['ci_max'], pool_res['or'], pool_res['ci_min']]
    d_y = [diamond_y, diamond_y + 0.4, diamond_y, diamond_y - 0.4, diamond_y]
    ax.fill(d_x, d_y, color='#d62728', alpha=0.85)

    ax.text(xlim[0] * 0.95, diamond_y, "RE Model (DerSimonian-Laird)", ha='right', va='center', fontsize=9, fontweight='bold')
    d_txt = f"{pool_res['or']:.2f} [{pool_res['ci_min']:.2f}, {pool_res['ci_max']:.2f}] (100.0%)"
    ax.text(xlim[1] * 1.05, diamond_y, d_txt, ha='left', va='center', fontsize=9, fontweight='bold')

    ax.axvline(1.0, color='grey', linestyle='--', lw=1.0)
    ax.set_xscale('log')
    ax.set_xlim(xlim[0], xlim[1])
    ax.set_ylim(-1.5, k + 1)
    ax.set_yticks([])
    ax.set_xlabel("Odds ratio (log scale)", fontsize=9, fontweight='bold')

    from scipy.stats import chi2
    q_p = chi2.sf(pool_res["Q"], pool_res["df"])
    sub_title = (
        f"{title}\n"
        f"Random-Effects: OR = {pool_res['or']:.2f} (95% CI: {pool_res['ci_min']:.2f} - {pool_res['ci_max']:.2f}), "
        f"Z = {pool_res['z']:.2f}, P = {pool_res['p']:.2e}\n"
        f"Heterogeneity: Q = {pool_res['Q']:.1f} (df = {pool_res['df']}, P = {q_p:.3g}), I² = {pool_res['I2']:.1f}%, τ² = {pool_res['tau2']:.4f}"
    )
    ax.set_title(sub_title, fontsize=10, fontweight='bold', pad=15)

    legend_elements = [
        Line2D([0], [0], marker='s', color='w', label='Multivariable Adjusted (aOR)', markerfacecolor='#1f77b4', markersize=8),
        Line2D([0], [0], marker='s', color='w', label='Crude Unadjusted (OR)', markerfacecolor='#2ca02c', markersize=8),
        Line2D([0], [0], marker='D', color='w', label='Pooled Summary Estimate', markerfacecolor='#d62728', markersize=8)
    ]
    ax.legend(handles=legend_elements, loc='upper left', bbox_to_anchor=(0.0, 1.04), frameon=True, fontsize=8)

    plt.tight_layout()
    plt.savefig(filename, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Saved: {filename}")


def create_subgroup_plot(
    nec_recs: List[Dict[str, Any]],
    mort_recs: List[Dict[str, Any]],
    filename: str
) -> None:
    """Renders subgroup forest plots comparing Adjusted vs Crude."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    for ax, records, title in ((ax1, nec_recs, "Necrotizing enterocolitis"),
                               (ax2, mort_recs, "In-hospital mortality")):
        groups = poolable_groups(records)
        ax.set_title(title)
        for y, (kind, subset) in enumerate(groups.items()):
            pooled = pool_random_effects(subset)
            ax.plot([pooled["ci_min"], pooled["ci_max"]], [y, y], color="black")
            ax.plot(pooled["or"], y, "D")
        ax.set_yticks(range(len(groups)), [f"{key} (k={len(rs)})" for key, rs in groups.items()])
        ax.axvline(1, color="grey", linestyle="--")
        ax.set_xscale("log")
        ax.set_xlabel("Odds ratio")
        ax.margins(y=0.4)

    plt.tight_layout()
    plt.savefig(filename, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"Saved: {filename}")


def main(wb_path: Optional[str] = None, out_dir: Optional[str] = None) -> None:
    configure_utf8_console()
    wb_file = wb_path or DEFAULT_WORKBOOK
    output_directory = out_dir or DEFAULT_OUT_DIR
    outcomes = [
        ("Necrotizing Enterocolitis (Bell >= 2)", "nec", (0.1, 30.0)),
        ("All-cause In-Hospital Mortality", "mortality", (0.05, 50.0)),
        ("Late-Onset Sepsis", "los", (0.1, 20.0)),
    ]
    usable = {}
    with closing(openpyxl.load_workbook(wb_file, data_only=True, read_only=True)) as wb:
        sheet = wb["ORs - RRs"] if "ORs - RRs" in wb else wb["ORs and RRs"]
        by_outcome = extract_outcomes(sheet, [name for name, _, _ in outcomes])
        for name, slug, xlim in outcomes:
            records = by_outcome[name]
            groups = poolable_groups(records)
            if groups:
                usable[slug] = (name, xlim, records, next(iter(groups.values())))
            else:
                print(f"Skipped {name}: fewer than three studies of the same estimate type.")
    if not usable:
        raise ValueError("No prespecified outcome has three comparable study estimates.")
    expected_files = {f"forest_plot_{slug}.png" for slug in usable}
    subgroups = "nec" in usable and "mortality" in usable
    if subgroups:
        expected_files.add("forest_plot_subgroups.png")
    known_files = {f"forest_plot_{slug}.png" for _, slug, _ in outcomes} | {"forest_plot_subgroups.png"}
    if any(os.path.isfile(os.path.join(output_directory, name)) for name in known_files - expected_files):
        raise ValueError("Old plots from other outcomes are present. Select a fresh output directory.")
    os.makedirs(output_directory, exist_ok=True)
    for slug, (name, xlim, records, chosen) in usable.items():
        pooled = pool_random_effects(chosen)
        create_forest_plot(chosen, pooled, name, os.path.join(output_directory, f"forest_plot_{slug}.png"), xlim)
    if subgroups:
        create_subgroup_plot(usable["nec"][2], usable["mortality"][2],
                             os.path.join(output_directory, "forest_plot_subgroups.png"))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Run meta-analysis and generate forest plots.")
    parser.add_argument('--workbook', type=str, default=DEFAULT_WORKBOOK, help="Path to extraction workbook")
    parser.add_argument('--outdir', type=str, default=DEFAULT_OUT_DIR, help="Output directory for plots")
    args = parser.parse_args()
    try:
        main(wb_path=args.workbook, out_dir=args.outdir)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Meta-analysis failed: {exc}\n")
