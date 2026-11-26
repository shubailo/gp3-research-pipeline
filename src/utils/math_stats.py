"""Statistical and epidemiological mathematical utilities."""
from typing import Dict, Any, List, Optional
import math
from collections import Counter

def interpret_cohens_kappa(kappa: float) -> str:
    """Returns canonical Landis & Koch (1977) interpretation for Cohen's Kappa."""
    if kappa >= 0.81:
        return "Almost Perfect Agreement (PRISMA Gold Standard)"
    elif kappa >= 0.61:
        return "Substantial Agreement (Standard Methodological Rigor)"
    elif kappa >= 0.41:
        return "Moderate Agreement (Reviewer Calibration Recommended)"
    elif kappa >= 0.21:
        return "Fair Agreement (Significant Inter-Reviewer Divergence)"
    elif kappa >= 0.00:
        return "Slight Agreement (High Discrepancy)"
    else:
        return "Poor Agreement / Disagreement"


def calculate_cohens_kappa(
    both_include: int,
    both_exclude: int,
    r1_only: int,
    r2_only: int
) -> Dict[str, Any]:
    """
    Calculates Cohen's Kappa for 2 reviewers from a 2x2 contingency table.
    
    Matrix:
                 Reviewer 2 Include    Reviewer 2 Exclude
    R1 Include   both_include (A)      r1_only (B)
    R1 Exclude   r2_only (C)           both_exclude (D)
    """
    counts = (both_include, both_exclude, r1_only, r2_only)
    if any(type(count) is not int or count < 0 for count in counts):
        raise ValueError("Cohen's kappa requires nonnegative integer counts.")
    total = sum(counts)
    same_category = total == 0 or both_include == total or both_exclude == total
    if same_category:
        agreement = 1.0 if total else None
        return {
            "both_include": both_include, "both_exclude": both_exclude,
            "r1_only": r1_only, "r2_only": r2_only, "total": total,
            "kappa": None, "po": agreement, "pe": agreement,
            "observed_agreement": agreement, "percent_agreement": "100.0%" if total else "N/A",
            "interpretation": "Undefined: no observations or only one category.",
            "category": "Not estimable", "action": "Report the observed counts.",
        }

    po = (both_include + both_exclude) / total
    expected_pairs = ((both_include + r1_only) * (both_include + r2_only)
                      + (both_exclude + r2_only) * (both_exclude + r1_only))
    pe = expected_pairs / total ** 2
    kappa = ((both_include + both_exclude) * total - expected_pairs) / (total ** 2 - expected_pairs)

    # CTM Guidebook categorization (Page 17)
    if kappa < 0.01:
        category = "Poor / No agreement (< 0.01)"
    elif kappa <= 0.20:
        category = "Slight agreement (0.01 - 0.20)"
    elif kappa <= 0.40:
        category = "Fair agreement (0.21 - 0.40)"
    elif kappa <= 0.60:
        category = "Moderate agreement (0.41 - 0.60)"
    elif kappa <= 0.80:
        category = "Substantial agreement (0.61 - 0.80)"
    else:
        category = "Almost perfect or perfect agreement (0.81 - 1.00)"

    interp = interpret_cohens_kappa(kappa)

    action = "Folytatható a teljes szöveges fázis."
    if kappa < 0.60:
        action = "Konszenzusos megbeszélés és a szelekciós kritériumok újrakalibrálása szükséges!"

    return {
        "both_include": both_include,
        "both_exclude": both_exclude,
        "r1_only": r1_only,
        "r2_only": r2_only,
        "total": total,
        "po": round(po, 4),
        "pe": round(pe, 4),
        "kappa": round(kappa, 4),
        "observed_agreement": round(po, 4),
        "percent_agreement": f"{po * 100:.1f}%",
        "category": category,
        "interpretation": interp,
        "action": action
    }


def calculate_cohens_kappa_from_lists(
    r1_decisions: List[str],
    r2_decisions: List[str]
) -> Dict[str, Any]:
    """
    Computes Cohen's kappa (κ) between two lists of decisions.
    Recognized uncertain votes form a separate nominal category.
    """
    if len(r1_decisions) != len(r2_decisions):
        raise ValueError("Reviewers must have paired decisions of equal length.")
    labels = {"INCLUDE": "I", "INCLUDED": "I", "EXCLUDE": "E", "EXCLUDED": "E",
              "UNSURE": "U", "MAYBE": "U", "UNSURE_FULLTEXT": "U"}
    try:
        first = [labels[str(d).strip().upper()] for d in r1_decisions]
        second = [labels[str(d).strip().upper()] for d in r2_decisions]
    except KeyError as exc:
        raise ValueError(f"Unrecognized reviewer decision: {exc}") from exc
    pairs = Counter(zip(first, second))
    n = len(first)
    left, right = Counter(first), Counter(second)
    agreements = sum(pairs[c, c] for c in "IEU")
    expected = sum(left[c] * right[c] for c in "IEU")
    denom = n*n - expected
    kappa = (agreements*n - expected) / denom if denom else None
    po = agreements / n if n else None
    pe = expected / (n*n) if n else None
    result = calculate_cohens_kappa(pairs["I","I"], pairs["E","E"], pairs["I","E"], pairs["E","I"])
    if left["U"] or right["U"]:
        result.update(category="Three-category nominal agreement",
                      action="Review unresolved decisions before final selection.")
    result.update(
        total=n, total_screened=n, kappa=round(kappa, 4) if kappa is not None else None,
        cohens_kappa=round(kappa, 3) if kappa is not None else "N/A",
        interpretation=interpret_cohens_kappa(kappa) if kappa is not None else "Not estimable",
        observed_agreement=po, po=po, pe=pe,
        percent_agreement=f"{100*po:.1f}%" if n else "N/A",
        observed_agreement_pct=round(100*po, 2) if n else None,
        chance_agreement_pct=round(100*pe, 2) if n else None,
        r1_includes=left["I"], r2_includes=right["I"],
        r1_only_include=left["I"] - pairs["I","I"], r2_only_include=right["I"] - pairs["I","I"],
        both_unsure=pairs["U","U"], conflicts=n - agreements,
    )
    return result


def calculate_odds_ratio(
    a: float,
    total_intervention: float,
    c: float,
    total_control: float,
    continuity_correction: float = 0.5,
    z_critical: float = 1.95996
) -> Dict[str, Any]:
    """
    Computes odds ratio, standard error, and 95% confidence interval
    from 2x2 contingency table with standard Woolf continuity correction if zero cell exists.
    
    a: events in intervention
    total_intervention: total in intervention
    c: events in control
    total_control: total in control
    """
    for events, total in ((a, total_intervention), (c, total_control)):
        if not all(isinstance(n, (int, float)) and not isinstance(n, bool)
                   and math.isfinite(n) and float(n).is_integer() for n in (events, total)):
            raise ValueError("Event counts and denominators must be finite integers.")
        if total <= 0 or not 0 <= events <= total:
            raise ValueError("Event counts must lie within a positive denominator.")
    if not all(math.isfinite(v) and v > 0 for v in (z_critical, continuity_correction)):
        raise ValueError("Invalid interval or continuity correction.")
    b = total_intervention - a
    d = total_control - c
    if (a == 0 and c == 0) or (b == 0 and d == 0):
        raise ValueError("This table has no event contrast in either arm.")

    if a == 0 or b == 0 or c == 0 or d == 0:
        a_adj = a + continuity_correction
        b_adj = b + continuity_correction
        c_adj = c + continuity_correction
        d_adj = d + continuity_correction
    else:
        a_adj, b_adj, c_adj, d_adj = a, b, c, d

    log_or = math.log((a_adj * d_adj) / (b_adj * c_adj))
    se = math.sqrt(1 / a_adj + 1 / b_adj + 1 / c_adj + 1 / d_adj)
    odds_ratio = math.exp(log_or)
    ci_min = math.exp(log_or - z_critical * se)
    ci_max = math.exp(log_or + z_critical * se)

    return {
        "or": odds_ratio,
        "log_or": log_or,
        "se": se,
        "var": se ** 2,
        "ci_min": ci_min,
        "ci_max": ci_max,
        "a": a,
        "total_intervention": total_intervention,
        "c": c,
        "total_control": total_control
    }


def calculate_or_from_ci(
    pe: float,
    ci_min: float,
    ci_max: float,
    z_critical: float = 1.95996
) -> Dict[str, Any]:
    """
    Recovers log_or, se, and variance from point estimate and 95% CI (e.g. reported aOR).
    """
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool)
               and math.isfinite(v) and v > 0 for v in (pe, ci_min, ci_max, z_critical)):
        raise ValueError("Point estimate and confidence bounds must be finite and positive.")
    if not ci_min <= pe <= ci_max or ci_min == ci_max:
        raise ValueError("Confidence bounds must be ordered, distinct and contain the estimate.")

    log_or = math.log(pe)
    se = (math.log(ci_max) - math.log(ci_min)) / (2 * z_critical)

    return {
        "or": pe,
        "log_or": log_or,
        "se": se,
        "var": se ** 2,
        "ci_min": ci_min,
        "ci_max": ci_max
    }


def pool_random_effects(recs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    DerSimonian-Laird random-effects meta-analysis pooling.
    Expects each record in recs to contain 'log_or' and 'var' (variance of log_or).
    Modifies records in-place or sets 'weight' field with percentage weights.
    """
    if not recs:
        return None

    import numpy as np

    y = np.array([r["log_or"] for r in recs], dtype=float)
    v = np.array([r["var"] for r in recs], dtype=float)
    k = len(y)
    if not (np.isfinite(y).all() and np.isfinite(v).all() and (v > 0).all()):
        raise ValueError("Meta-analysis requires finite effects and positive finite variances.")

    # Fixed-effects inverse-variance weights
    w_fe = 1.0 / v
    w_fe_sum = float(np.sum(w_fe))
    theta_fe = float(np.sum(w_fe * y) / w_fe_sum)

    # Cochran's Q
    q_stat = float(np.sum(w_fe * (y - theta_fe) ** 2))
    df = k - 1

    # DerSimonian-Laird between-study variance (tau^2)
    c_val = w_fe_sum - float(np.sum(w_fe ** 2)) / w_fe_sum
    tau2 = max(0.0, (q_stat - df) / c_val) if c_val > 0 else 0.0

    # Random-effects weights
    w_re = 1.0 / (v + tau2)
    w_re_sum = float(np.sum(w_re))
    theta_re = float(np.sum(w_re * y) / w_re_sum)
    se_re = math.sqrt(1.0 / w_re_sum)

    pooled_or = math.exp(theta_re)
    ci_min = math.exp(theta_re - 1.95996 * se_re)
    ci_max = math.exp(theta_re + 1.95996 * se_re)
    z_val = theta_re / se_re if se_re > 0 else 0.0
    p_val = math.erfc(abs(z_val) / math.sqrt(2))

    i2 = max(0.0, (q_stat - df) / q_stat) * 100 if q_stat > 0 else 0.0

    # Study weights (percentage)
    weights = (w_re / w_re_sum) * 100
    for i, r in enumerate(recs):
        r["weight"] = float(weights[i])

    return {
        "k": k,
        "or": pooled_or,
        "ci_min": ci_min,
        "ci_max": ci_max,
        "z": z_val,
        "p": p_val,
        "Q": q_stat,
        "df": df,
        "I2": i2,
        "tau2": tau2,
        "theta_re": theta_re,
        "se_re": se_re
    }
