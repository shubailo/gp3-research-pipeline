#!/usr/bin/env python3
"""
forest_plot_builder.py — Statistical Execution Layer
=====================================================
GP3 Medical Research Pipeline — Evidence Synthesis Engine

Performs meta-analysis calculations and produces a text-based forest plot
from a CSV data extraction file. Uses only Python standard library + scipy
(optional for exact confidence intervals) and optionally matplotlib.

INPUT CSV FORMAT:
    author,year,n_treatment,events_treatment,n_control,events_control[,weight_override]
    Shankaran,2014,65,12,70,20
    Gluckman,2005,102,19,106,31
    ...

    OR for continuous outcomes:
    author,year,n_treatment,mean_treatment,sd_treatment,n_control,mean_control,sd_control

USAGE:
    # Dichotomous (OR/RR):
    python src/forest_plot_builder.py data/extraction.csv --outcome odds-ratio
    python src/forest_plot_builder.py data/extraction.csv --outcome risk-ratio

    # Continuous (MD):
    python src/forest_plot_builder.py data/extraction.csv --outcome mean-diff

    # Save plot image (requires matplotlib):
    python src/forest_plot_builder.py data/extraction.csv --plot forest_plot.png

    # Generate GRADE heterogeneity assessment:
    python src/forest_plot_builder.py data/extraction.csv --grade
"""

import sys
import csv
import math
import os
import argparse
from typing import Optional

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.math_stats import calculate_odds_ratio
from src.utils.console import configure_utf8_console
configure_utf8_console()

# ─── Constants ────────────────────────────────────────────────────────────────
Z_95  = 1.95996   # z for 95% CI
Z_975 = 1.95996
PLOT_WIDTH = 60   # characters wide for text forest plot

# ─── Dichotomous Calculations ─────────────────────────────────────────────────

def log_odds_ratio(a: float, b: float, c: float, d: float):
    """
    Compute log(OR) and its variance.
    a = events_treatment, b = n_treatment-events_treatment
    c = events_control,   d = n_control-events_control
    Adds 0.5 continuity correction to zero cells.
    """
    result = calculate_odds_ratio(a, a + b, c, c + d)
    return result["log_or"], result["var"]


def log_risk_ratio(a: float, n1: float, c: float, n2: float):
    """Log RR with a four-cell 0.5 correction when an event count is zero."""
    if (any(not math.isfinite(x) or not float(x).is_integer() for x in (a, n1, c, n2))
            or min(n1, n2) <= 0 or not 0 <= a <= n1 or not 0 <= c <= n2):
        raise ValueError("Invalid event counts or denominators for RR")
    if (a == 0 and c == 0) or (a == n1 and c == n2):
        raise ValueError("Risk ratio has no estimable contrast")
    if a == 0 or c == 0:
        a, c, n1, n2 = a + 0.5, c + 0.5, n1 + 1, n2 + 1
    return math.log((a / n1) / (c / n2)), (1/a - 1/n1) + (1/c - 1/n2)


# ─── Continuous Calculations ──────────────────────────────────────────────────

def mean_difference(m1, sd1, n1, m2, sd2, n2):
    """Mean difference and variance."""
    if (not all(math.isfinite(v) for v in (m1, sd1, n1, m2, sd2, n2))
            or not all(float(n).is_integer() and n >= 2 for n in (n1, n2))
            or min(sd1, sd2) < 0 or max(sd1, sd2) == 0):
        raise ValueError("Invalid means, standard deviations or sample sizes for MD")
    md  = m1 - m2
    var = (sd1**2 / n1) + (sd2**2 / n2)
    return md, var


# ─── Pooling (Random-Effects DerSimonian-Laird) ───────────────────────────────

def random_effects_pool(effects: list[float], variances: list[float]):
    """
    DerSimonian-Laird random-effects pooling.
    Returns: pooled_effect, pooled_variance, tau2, I2, Q, df, weights
    """
    k = len(effects)
    if (k < 2 or k != len(variances) or not all(map(math.isfinite, effects))
            or not all(math.isfinite(v) and v > 0 for v in variances)):
        raise ValueError("Pooling requires at least two paired finite effects with positive variances")
    # Fixed-effects weights
    w_fe = [1/v for v in variances]
    W    = sum(w_fe)
    WW   = sum(w**2 for w in w_fe)

    # Weighted mean (FE)
    theta_fe = sum(w*e for w, e in zip(w_fe, effects)) / W

    # Q statistic
    Q  = sum(w * (e - theta_fe)**2 for w, e in zip(w_fe, effects))
    df = k - 1

    # I² (%)
    I2 = max(0.0, (Q - df) / Q * 100) if Q > 0 else 0.0

    # τ² (DerSimonian-Laird estimator)
    c_denom = W - WW / W
    tau2 = max(0.0, (Q - df) / c_denom) if c_denom > 0 else 0.0

    # Random-effects weights
    w_re = [1 / (v + tau2) for v in variances]
    W_re = sum(w_re)

    # Pooled estimate
    pooled = sum(w * e for w, e in zip(w_re, effects)) / W_re
    pooled_var = 1 / W_re

    return pooled, pooled_var, tau2, I2, Q, df, w_re


# ─── Data Loading ─────────────────────────────────────────────────────────────

def load_csv(filepath: str, outcome_type: str) -> list[dict]:
    """Load extraction CSV and parse into study records."""
    studies = []
    seen = set()
    cohorts = set()
    outcomes = set()
    with open(filepath, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("Empty extraction CSV")

        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"CSV line {reader.line_num}: wrong number of fields")
            row = {k.strip().lower(): v.strip() for k, v in row.items()}
            try:
                label = f"{row.get('author', '')} {row.get('year', '')}".strip()
                study_id = row.get("study_id") or (label if row.get("author") and row.get("year") else "")
                key = " ".join(study_id.casefold().split())
                if not key or key in seen:
                    raise ValueError("Missing or duplicate study identifier; supply a distinct study_id for independent studies")
                seen.add(key)
                if "cohort_database_id" in row:
                    cohort = " ".join(row["cohort_database_id"].casefold().split())
                    if not cohort or cohort in cohorts:
                        raise ValueError("Missing or repeated cohort_database_id")
                    cohorts.add(cohort)
                if "outcome" in row:
                    outcome = " ".join(row["outcome"].casefold().split())
                    outcomes.add(outcome)
                    if not outcome or len(outcomes) != 1:
                        raise ValueError("The extraction must contain one named outcome")
                s = {"label": label or study_id}
                if outcome_type in ("odds-ratio", "risk-ratio"):
                    s["n1"]  = float(row["n_treatment"])
                    s["a"]   = float(row["events_treatment"])
                    s["n2"]  = float(row["n_control"])
                    s["c"]   = float(row["events_control"])
                elif outcome_type == "mean-diff":
                    s["m1"]  = float(row["mean_treatment"])
                    s["sd1"] = float(row["sd_treatment"])
                    s["n1"]  = float(row["n_treatment"])
                    s["m2"]  = float(row["mean_control"])
                    s["sd2"] = float(row["sd_control"])
                    s["n2"]  = float(row["n_control"])
                studies.append(s)
            except (KeyError, ValueError) as e:
                raise ValueError(f"CSV line {reader.line_num}: {e}") from e

    return studies


def compute_effects(studies: list[dict], outcome_type: str):
    """Compute per-study effects and variances."""
    for s in studies:
        if outcome_type == "odds-ratio":
            b = s["n1"] - s["a"]
            d = s["n2"] - s["c"]
            log_e, var = log_odds_ratio(s["a"], b, s["c"], d)
        elif outcome_type == "risk-ratio":
            log_e, var = log_risk_ratio(s["a"], s["n1"], s["c"], s["n2"])
        elif outcome_type == "mean-diff":
            log_e, var = mean_difference(s["m1"], s["sd1"], s["n1"],
                                          s["m2"], s["sd2"], s["n2"])
        else:
            raise ValueError(f"Unknown outcome type: {outcome_type}")

        s["effect"] = log_e
        s["variance"] = var
        s["se"]     = math.sqrt(var)
        s["ci_lo"]  = log_e - Z_95 * math.sqrt(var)
        s["ci_hi"]  = log_e + Z_95 * math.sqrt(var)
    return studies


# ─── Text Forest Plot ─────────────────────────────────────────────────────────

def render_text_forest(studies, pooled_e, pooled_var, I2, Q, df, tau2,
                        outcome_type, label_width=22, is_log=True):
    """Render a unicode text forest plot to stdout."""

    def to_display(x):
        return math.exp(x) if is_log else x

    all_vals = [s["ci_lo"] for s in studies] + [s["ci_hi"] for s in studies]
    x_min = min(all_vals + [pooled_e - Z_95 * math.sqrt(pooled_var)])
    x_max = max(all_vals + [pooled_e + Z_95 * math.sqrt(pooled_var)])
    x_range = x_max - x_min
    null_line = 0.0  # log scale null = log(1) = 0; MD null = 0

    def to_col(x):
        return int((x - x_min) / x_range * PLOT_WIDTH)

    null_col = to_col(null_line)
    pool_col = to_col(pooled_e)
    pool_lo  = to_col(pooled_e - Z_95 * math.sqrt(pooled_var))
    pool_hi  = to_col(pooled_e + Z_95 * math.sqrt(pooled_var))

    unit = "OR" if outcome_type == "odds-ratio" else ("RR" if outcome_type == "risk-ratio" else "MD")

    header = f"\n{'Study':<{label_width}}  {'Effect':>8}  {'95% CI':>20}  Plot"
    sep    = "─" * (label_width + 2 + 8 + 2 + 20 + 2 + PLOT_WIDTH + 4)
    print(header)
    print(sep)

    total_w = 0.0
    for s in studies:
        e_disp  = to_display(s["effect"])
        lo_disp = to_display(s["ci_lo"])
        hi_disp = to_display(s["ci_hi"])
        col_lo  = to_col(s["ci_lo"])
        col_hi  = to_col(s["ci_hi"])
        col_e   = to_col(s["effect"])

        # Build plot line
        row = [" "] * (PLOT_WIDTH + 2)
        for c in range(min(col_lo, col_hi), min(max(col_lo, col_hi) + 1, PLOT_WIDTH + 2)):
            row[c] = "─"
        if 0 <= col_lo < len(row):   row[col_lo] = "├"
        if 0 <= col_hi < len(row):   row[col_hi] = "┤"
        if 0 <= col_e  < len(row):   row[col_e]  = "◆"
        if 0 <= null_col < len(row): row[null_col] = ("|" if row[null_col] == " " else row[null_col])

        label = s["label"][:label_width]
        effect_str = f"{e_disp:8.3f}"
        ci_str     = f"[{lo_disp:.3f}, {hi_disp:.3f}]"
        plot_str   = "".join(row)

        print(f"{label:<{label_width}}  {effect_str}  {ci_str:>20}  {plot_str}")

    # Pooled row
    print(sep)
    p_disp  = to_display(pooled_e)
    p_lo    = to_display(pooled_e - Z_95 * math.sqrt(pooled_var))
    p_hi    = to_display(pooled_e + Z_95 * math.sqrt(pooled_var))

    pool_row = [" "] * (PLOT_WIDTH + 2)
    for c in range(pool_lo, min(pool_hi + 1, PLOT_WIDTH + 2)):
        pool_row[c] = "═"
    if 0 <= pool_lo < len(pool_row):  pool_row[pool_lo] = "╠"
    if 0 <= pool_hi < len(pool_row):  pool_row[pool_hi] = "╣"
    if 0 <= pool_col < len(pool_row): pool_row[pool_col] = "◆"
    if 0 <= null_col < len(pool_row): pool_row[null_col] = ("|" if pool_row[null_col] == " " else pool_row[null_col])

    pool_label = f"Pooled {unit} (RE)"
    print(f"{pool_label:<{label_width}}  {p_disp:8.3f}  [{p_lo:.3f}, {p_hi:.3f}]  {''.join(pool_row)}")
    print(sep)

    # Heterogeneity stats
    p_val_q = _chi2_p(Q, df)
    print(f"\n  Heterogeneity:  Q = {Q:.2f} (df={df}, p={p_val_q:.4f}) | I² = {I2:.1f}% | τ² = {tau2:.4f}")
    print(f"  Pooled {unit}:    {p_disp:.3f}  95% CI [{p_lo:.3f}, {p_hi:.3f}]")



def _chi2_p(q: float, df: int) -> float:
    """Approximate chi² p-value using Wilson-Hilferty approximation."""
    if df <= 0: return 1.0
    try:
        import math
        # Normal approximation for chi² p-value
        z = ((q / df) ** (1/3) - (1 - 2/(9*df))) / math.sqrt(2/(9*df))
        # Standard normal survival function (approximation)
        return _norm_sf(z)
    except Exception:
        return float("nan")


def _norm_sf(z: float) -> float:
    """Standard normal survival function P(Z > z) — Horner's method."""
    import math
    return 0.5 * math.erfc(z / math.sqrt(2))


# ─── GRADE Assessment ─────────────────────────────────────────────────────────

def print_grade_table(I2, n_studies, pooled_e, pooled_var, outcome_type):
    """Print a GRADE Summary of Findings table shell."""
    is_log = outcome_type in ("odds-ratio", "risk-ratio")
    p_disp = math.exp(pooled_e) if is_log else pooled_e
    p_lo   = math.exp(pooled_e - Z_95 * math.sqrt(pooled_var)) if is_log else pooled_e - Z_95 * math.sqrt(pooled_var)
    p_hi   = math.exp(pooled_e + Z_95 * math.sqrt(pooled_var)) if is_log else pooled_e + Z_95 * math.sqrt(pooled_var)
    unit   = "OR" if outcome_type == "odds-ratio" else ("RR" if outcome_type == "risk-ratio" else "MD")

    null = 1.0 if is_log else 0.0
    interval = "includes" if p_lo <= null <= p_hi else "excludes"
    rob = "Requires risk-of-bias assessment"
    indir = "Requires comparison to the review PICO"
    imperc = f"95% CI {interval} the null ({null:g}); assess against decision thresholds"
    incons = f"I² = {I2:.1f}%; assess differences across studies"
    pub_b = "Requires assessment"
    print(f"\n{'─'*70}")
    print("  GRADE Summary of Findings (Auto-Generated Shell)")
    print(f"{'─'*70}")
    print(f"  Outcome:          Primary [{unit}]")
    print(f"  Studies (k):      {n_studies}")
    print(f"  Pooled {unit}:       {p_disp:.3f} [{p_lo:.3f}, {p_hi:.3f}]")
    print(f"  Study limitations:{rob}")
    print(f"  Inconsistency:    {incons}")
    print(f"  Indirectness:     {indir}")
    print(f"  Imprecision:      {imperc}")
    print(f"  Publication bias: {pub_b}")
    print(f"  ──────────────────────────────────────────────────")
    print("  Overall certainty: Awaiting reviewer assessment")
    print(f"{'─'*70}")
    print(f"  ⚠️  This is an auto-generated shell. Complete manually before publication.\n")


# ─── Main CLI ─────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GP3 Forest Plot Builder — meta-analysis calculations + text forest plot"
    )
    parser.add_argument("filepath", help="CSV data extraction file")
    parser.add_argument(
        "--outcome", choices=["odds-ratio", "risk-ratio", "mean-diff"],
        default="odds-ratio", help="Effect measure (default: odds-ratio)"
    )
    parser.add_argument("--grade", action="store_true", help="Show GRADE assessment shell")
    parser.add_argument(
        "--plot", default=None, metavar="FILE.png",
        help="Save matplotlib forest plot to image file (requires matplotlib)"
    )
    args = parser.parse_args()

    configure_utf8_console()

    if not os.path.isfile(args.filepath):
        print(f"ERROR: File not found: {args.filepath}", file=sys.stderr)
        sys.exit(1)

    print(f"\nGP3 Forest Plot Builder")
    print(f"  Input:   {args.filepath}")
    print(f"  Outcome: {args.outcome}")

    # Load & compute
    try:
        studies = load_csv(args.filepath, args.outcome)
        if len(studies) < 3:
            raise ValueError(f"GP3 requires at least 3 studies; loaded {len(studies)}")
        studies = compute_effects(studies, args.outcome)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Extraction rejected: {exc}\n")

    is_log = args.outcome in ("odds-ratio", "risk-ratio")
    effects   = [s["effect"]   for s in studies]
    variances = [s["variance"] for s in studies]

    pooled_e, pooled_var, tau2, I2, Q, df, weights = random_effects_pool(effects, variances)

    # Assign relative weights (for display)
    w_sum = sum(weights)
    for s, w in zip(studies, weights):
        s["weight_pct"] = w / w_sum * 100

    # Render
    render_text_forest(studies, pooled_e, pooled_var, I2, Q, df, tau2, args.outcome, is_log=is_log)

    if args.grade:
        print_grade_table(I2, len(studies), pooled_e, pooled_var, args.outcome)

    # Optional matplotlib plot
    if args.plot:
        fig = None
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            import matplotlib.patches as mpatches

            fig, ax = plt.subplots(figsize=(10, 1.5 + len(studies) * 0.6))
            ax.set_title(f"Forest Plot — {args.outcome.replace('-',' ').title()}", fontsize=13, fontweight="bold")

            y_positions = list(range(len(studies), 0, -1))
            null_x = 1.0 if is_log else 0.0

            for i, (s, y) in enumerate(zip(studies, y_positions)):
                e_d  = math.exp(s["effect"])  if is_log else s["effect"]
                lo_d = math.exp(s["ci_lo"])   if is_log else s["ci_lo"]
                hi_d = math.exp(s["ci_hi"])   if is_log else s["ci_hi"]
                size = max(5, s["weight_pct"] * 2)
                ax.plot([lo_d, hi_d], [y, y], color="#2c7bb6", linewidth=1.5)
                ax.scatter([e_d], [y], s=size, color="#2c7bb6", zorder=5)
                ax.text(-0.02, y, s["label"], ha="right", va="center", fontsize=9, transform=ax.get_yaxis_transform())

            # Pooled diamond
            p_d  = math.exp(pooled_e) if is_log else pooled_e
            p_lo = math.exp(pooled_e - Z_95 * math.sqrt(pooled_var)) if is_log else pooled_e - Z_95 * math.sqrt(pooled_var)
            p_hi = math.exp(pooled_e + Z_95 * math.sqrt(pooled_var)) if is_log else pooled_e + Z_95 * math.sqrt(pooled_var)
            diamond_y = 0
            diamond = mpatches.FancyArrow(
                p_lo, diamond_y, p_hi - p_lo, 0,
                width=0.35, head_width=0.0, head_length=0.0,
                color="#d73027", alpha=0.8
            )
            ax.add_patch(diamond)
            ax.axvline(null_x, color="black", linewidth=0.8, linestyle="--")
            unit = {"odds-ratio": "OR", "risk-ratio": "RR", "mean-diff": "MD"}[args.outcome]
            ax.set_xlabel(f"{unit} (95% CI)")
            ax.set_yticks([])
            ax.text(0, -0.05, f"I² = {I2:.1f}%  |  Pooled = {p_d:.3f} [{p_lo:.3f}, {p_hi:.3f}]",
                    ha="center", fontsize=9, transform=ax.transAxes)
            plt.tight_layout()
            plt.savefig(args.plot, dpi=150, bbox_inches="tight")
            print(f"\n✅ Forest plot saved: {args.plot}")
        except (ImportError, OSError, ValueError, RuntimeError) as exc:
            parser.exit(1, f"Forest plot could not be saved: {exc}\n")
        finally:
            if fig is not None:
                plt.close(fig)

    print()


if __name__ == "__main__":
    main()
