"""
Subgroup Meta-Analysis for Neonatal Antibiotic Stewardship RCTs (Paper 1).
Stratifies by:
1. Stewardship Strategy:
   - Biomarker-guided (PCT / CRP / IL-8)
   - Clinical Prediction Rule / Sepsis Calculator / Remote ASP
   - Fixed Short-Course / Culture-Negative Discontinuation (48-72h)
2. Gestational Maturity (Preterm vs Term / Mixed)
3. Infection Presentation (Culture-Negative EOS vs Culture-Proven Sepsis / Focal)
"""

import argparse
import csv
import hashlib
import io
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.check_phase_gate import atomic_text_writer
from src.forest_plot_builder import log_risk_ratio, mean_difference, random_effects_pool

OUT_DIR = ROOT / "results/neonatal_ab_stewardship"
DATA_DIR = ROOT / "data/wiki/neonatal_ab_stewardship"


def _summarize(pairs, logarithmic):
    if not pairs:
        raise ValueError("No estimable studies")
    effects, variances = zip(*pairs)
    if len(pairs) == 1:
        estimate, variance, i2 = effects[0], variances[0], None
    else:
        estimate, variance, _, i2, _, _, _ = random_effects_pool(effects, variances)
    se = math.sqrt(variance)
    bounds = (estimate - 1.96 * se, estimate + 1.96 * se)
    p_value = math.erfc(abs(estimate / se) / math.sqrt(2))
    if logarithmic:
        return math.exp(estimate), tuple(map(math.exp, bounds)), i2, p_value
    return estimate, bounds, i2, p_value


def _rr_pair(study):
    a, n, c, m = (study[k] for k in ("e_i", "t_i", "e_c", "t_c"))
    if all(math.isfinite(x) and float(x).is_integer() for x in (a, n, c, m)) and min(n, m) > 0:
        if (a == c == 0) or (a == n and c == m):
            return None
    return log_risk_ratio(a, n, c, m)


def _md_pair(study):
    args = tuple(study[k] for k in ("m_i", "sd_i", "n_i", "m_c", "sd_c", "n_c"))
    if (args[1] == args[4] == 0 and all(math.isfinite(v) for v in args)
            and all(n >= 2 and float(n).is_integer() for n in (args[2], args[5]))):
        return None
    return mean_difference(*args)


def pool_rr_subgroup(studies):
    return _summarize([pair for s in studies if (pair := _rr_pair(s)) is not None], True)


def pool_md_subgroup(studies):
    return _summarize([pair for s in studies if (pair := _md_pair(s)) is not None], False)


def _read_endpoint(path, mortality):
    source = path.read_bytes()
    reader = csv.DictReader(io.StringIO(source.decode("utf-8-sig")))
    groups = defaultdict(list)
    identities = set()
    cohorts = set()
    numeric = ({"e_i": "events_i", "t_i": "total_i", "e_c": "events_c", "t_c": "total_c"}
               if mortality else {"m_i": "mean_i", "m_c": "mean_c", "n_i": "n_i", "n_c": "n_c",
                                  "sd_i": "sd_i", "sd_c": "sd_c"})
    for row in reader:
        try:
            sid = (row["study_id"] or "").strip()
            outcome = (row.get("outcome", "All-cause mortality") if mortality else row["outcome"]).strip()
            key = (outcome.casefold(), sid.casefold())
            if not sid or not outcome or key in identities:
                raise ValueError("missing or duplicate study/outcome")
            identities.add(key)
            if "cohort_database_id" in row:
                cohort = (row["cohort_database_id"] or "").strip().casefold()
                if not cohort or (key[0], cohort) in cohorts:
                    raise ValueError("missing or duplicate cohort for outcome")
                cohorts.add((key[0], cohort))
            values = {k: float(row[col]) for k, col in numeric.items()}
            if not mortality:
                unit = row["unit"].strip().casefold()
                if unit not in ("hours", "days"):
                    raise ValueError(f"unsupported duration unit {unit!r}")
                if unit == "hours":
                    for k in ("m_i", "m_c", "sd_i", "sd_c"):
                        values[k] /= 24.0
            pair = _rr_pair(values) if mortality else _md_pair(values)
            n = int(values["t_i"] + values["t_c"] if mortality else values["n_i"] + values["n_c"])
            for field in ("strategy_subgroup", "maturity_subgroup", "infection_subgroup"):
                if field in row:
                    label = (row[field] or "").strip() or "Unreported"
                    groups[(field, label, outcome)].append((sid, n, pair))
            if not (row.get("strategy_subgroup") or "").strip():
                raise ValueError("missing strategy_subgroup")
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"{path.name}, row {reader.line_num}: {exc}") from exc
    if not groups:
        raise ValueError(f"Empty endpoint export: {path}")
    return groups, hashlib.sha256(source).hexdigest()


def run_subgroups(input_dir=DATA_DIR, output_dir=OUT_DIR):
    report = ["# Neonatal antibiotic stewardship subgroup analysis", ""]
    for filename, mortality in (("meta_analysis_mortality.csv", True), ("meta_analysis_duration.csv", False)):
        groups, digest = _read_endpoint(Path(input_dir) / filename, mortality)
        measure = "RR" if mortality else "MD (days)"
        report.extend([f"## {measure}", f"Source: {filename} · SHA-256: {digest}", ""])
        for (field, label, outcome), members in groups.items():
            contributing = [(sid, n, pair) for sid, n, pair in members if pair is not None]
            excluded = [sid for sid, _, pair in members if pair is None]
            report.extend([f"### {field} · {label} · {outcome}",
                           f"Eligible studies: {len(members)}; estimable: {len(contributing)}.",
                           "Estimable study IDs: " + (", ".join(r[0] for r in contributing) or "none"),
                           f"Participants in estimable studies: {sum(r[1] for r in contributing)}."])
            if excluded:
                report.append("No estimable variance or event contrast: " + ", ".join(excluded))
            if len(contributing) >= 3:
                estimate, (low, high), i2, p_value = _summarize([r[2] for r in contributing], mortality)
                report.append(f"Pooled {measure}: {estimate:.4g} [95% CI {low:.4g}, {high:.4g}]; "
                              f"I² = {i2:.1f}%; p = {p_value:.4g}.")
            else:
                report.append("Below the GP3 minimum of three estimable studies.")
            report.append("")
    output = Path(output_dir) / "SUBGROUP_ANALYSIS_REPORT.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    with atomic_text_writer(str(output)) as stream:
        stream.write("\n".join(report))
    print(f"Subgroup analysis report written to {output}")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default=DATA_DIR)
    parser.add_argument("--output-dir", default=OUT_DIR)
    args = parser.parse_args()
    try:
        run_subgroups(args.input_dir, args.output_dir)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Subgroup analysis failed: {exc}\n")
