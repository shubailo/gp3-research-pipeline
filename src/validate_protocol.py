#!/usr/bin/env python3
"""
Medical Research Protocol Compliance Linter (GP3 / CTM Standards)
================================================================
Deterministic CLI tool to audit academic research protocols and plan files against
the Centre for Translational Medicine (CTM) standards and GP3 mentor requirements.

Usage:
    python src/validate_protocol.py <path_to_markdown_file> [--strict] [--poolability-matrix <json>] [--live-recall]

Gates Evaluated:
    1. PICO Title Formula ("Investigating the effect of [E/I] on [O] in [P]")
    2. The Suffering Narrative (Child suffering, Parent burden, Clinical hope)
    3. 6-Point Quantitative Background Completeness (Incidence per 1000, untreated %, etc.)
    4. Search Key Syntax, Comparator Coverage & Live Recall (Forbidden NOT, 3-domain structure)
    5. Feasibility Poolability Gate (>= 3 non-overlapping primary studies with identical outcome)
    6. Methodological Quality & Confounder Matrix (QUIPS / RoB 2, pre-specified covariates, RVE)
    7. Translational Pipeline & Avoidable Mortality (T1-T4 stage, preventable mortality)
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console

configure_utf8_console()

EUTILS_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
USER_AGENT = "GP3-ProtocolValidator/2.0"


class Colors:
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    RESET = '\033[0m'


def _extract_markdown_section(content: str, heading_pattern: str) -> str | None:
    """Extract content of the first markdown section whose heading matches heading_pattern."""
    lines = content.splitlines()
    start_idx = None
    start_level = None
    heading_re = re.compile(r"^(#{1,6})\s+(.+)$")

    for i, line in enumerate(lines):
        m = heading_re.match(line.strip())
        if m and re.search(heading_pattern, m.group(2), re.IGNORECASE):
            start_idx = i
            start_level = len(m.group(1))
            break

    if start_idx is None:
        return None

    end_idx = len(lines)
    for j in range(start_idx + 1, len(lines)):
        m = heading_re.match(lines[j].strip())
        if m and len(m.group(1)) <= start_level:
            end_idx = j
            break

    return "\n".join(lines[start_idx:end_idx])


def _extract_search_query_blocks(content: str) -> list[str]:
    """Extract executable Boolean query blocks from the Search Strategy section (or fenced blocks)."""
    search_sec = _extract_markdown_section(
        content, r"(?:Search\s+Strateg|Keresési\s+Stratég|Szisztematikus\s+Keres|Final\s+Search\s+String|Keresőkulcs)"
    )
    target_text = search_sec if search_sec is not None else content

    blocks: list[str] = []
    for m in re.finditer(r"```[^\n]*\n(.*?)```", target_text, re.DOTALL):
        body = " ".join(line.strip() for line in m.group(1).splitlines() if line.strip())
        if body and ("AND" in body or "OR" in body):
            blocks.append(body)

    if not blocks and search_sec is not None:
        for line in search_sec.splitlines():
            s = line.strip()
            if "AND" in s and "OR" in s and not s.startswith("#"):
                blocks.append(s)

    return blocks


def _extract_pico_title(content: str) -> str:
    m = re.search(r"(investigating\s+the\s+effect\s+of\s+.+)", content, re.IGNORECASE)
    if m:
        return m.group(1).strip().strip("*\"'` ")
    return ""


def check_live_pubmed_recall(query: str, pmids: list[str], delay: float = 0.34) -> tuple[list[str], list[str]]:
    """
    Test each benchmark PMID against live PubMed: (query) AND <pmid>[pmid].
    Returns (captured_pmids, missed_pmids).
    """
    captured: list[str] = []
    missed: list[str] = []
    for idx, pmid in enumerate(pmids):
        if idx > 0 and delay > 0:
            time.sleep(delay)
        term = f"({query}) AND {pmid}[pmid]"
        params = urllib.parse.urlencode({"db": "pubmed", "term": term, "retmode": "json"})
        url = f"{EUTILS_ESEARCH_URL}?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            count = int(data["esearchresult"]["count"])
            if count < 0:
                raise ValueError("negative ESearch count")
            if count > 0:
                captured.append(pmid)
            else:
                missed.append(pmid)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise RuntimeError(f"PubMed recall unavailable for PMID {pmid}: {exc}") from exc
    return captured, missed


def _outcome_label(value: object) -> str:
    return " ".join(value.casefold().split()) if isinstance(value, str) else ""


def validate_poolability_matrix(
    matrix_path: str,
    require_survives_socratic: bool = False,
) -> tuple[str, str, int, list[str]]:
    """
    Validate a structured poolability_matrix.json file and deduplicate by cohort_database_id.
    Returns (status, details, points, warnings).
    """
    warnings: list[str] = []
    if not os.path.isfile(matrix_path):
        return "FAIL", f"Poolability matrix file not found: {matrix_path}", 0, warnings

    try:
        with open(matrix_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return "FAIL", f"Invalid poolability_matrix.json ({exc})", 0, warnings

    if not isinstance(data, dict) or not _outcome_label(data.get("primary_outcome")):
        return "FAIL", "Matrix requires a named primary_outcome", 0, warnings
    primary = _outcome_label(data["primary_outcome"])
    studies = data.get("studies")
    if not isinstance(studies, list) or not studies:
        return "FAIL", "poolability_matrix.json contains no studies", 0, warnings

    required_str = ["pmid", "first_author", "exposure_definition", "primary_outcome_exact", "cohort_database_id"]
    required_bool = [
        "population_matches_pico",
        "abstract_verified",
        "meets_all_eligibility_criteria",
        "captured_by_search_key",
    ]

    cohorts_by_pmid: dict[str, set[str]] = {}
    ineligible_count = 0
    overlap_excluded_count = 0
    socratic_excluded_count = 0

    for idx, st in enumerate(studies, start=1):
        if not isinstance(st, dict):
            ineligible_count += 1
            continue
        pmid = str(st.get("pmid", "")).strip()
        if not pmid.isdigit():
            ineligible_count += 1
            warnings.append(f"Study #{idx} has invalid/non-numeric PMID '{pmid}'")
            continue

        if st.get("overlap_role") == "excluded_overlap":
            overlap_excluded_count += 1
            continue

        missing_str = [k for k in required_str if k != "pmid" and not _outcome_label(st.get(k))]
        failed_bool = [k for k in required_bool if st.get(k) is not True]
        if not re.fullmatch(r"[1-9][0-9]{3}", str(st.get("year", "")).strip()):
            missing_str.append("year")

        if missing_str or failed_bool:
            ineligible_count += 1
            reasons = missing_str + [f"{k}=False" for k in failed_bool]
            warnings.append(f"PMID {pmid} ineligible ({', '.join(reasons)})")
            continue

        if require_survives_socratic and st.get("survives_phase4_socratic") is not True:
            socratic_excluded_count += 1
            warnings.append(f"PMID {pmid} excluded by Phase 4 Socratic constraints")
            continue

        # A reviewed mapping may link a verbatim source endpoint to the protocol label.
        outcome = _outcome_label(st.get("pooling_outcome", st["primary_outcome_exact"]))
        if outcome != primary:
            warnings.append(f"PMID {pmid}: primary endpoint requires an explicit pooling_outcome mapping")
            continue
        cohorts_by_pmid.setdefault(pmid, set()).add(_outcome_label(st["cohort_database_id"]))

    unique_cohorts = set()
    for pmid, cohort_ids in cohorts_by_pmid.items():
        if len(cohort_ids) != 1:
            warnings.append(f"PMID {pmid}: conflicting cohort IDs require review")
            continue
        cohort = next(iter(cohort_ids))
        if cohort in unique_cohorts:
            warnings.append(f"Overlapping cohort_database_id '{cohort}' counted once")
        unique_cohorts.add(cohort)
    n_unique = len(unique_cohorts)
    note_parts = [f"{n_unique} unique verified non-overlapping cohort(s)"]
    if overlap_excluded_count or warnings:
        note_parts.append(f"{len(warnings)} audit note(s)")
    if socratic_excluded_count:
        note_parts.append(f"{socratic_excluded_count} failed Phase 4 Socratic check")
    summary = " | ".join(note_parts)

    if n_unique >= 3:
        return "PASS", f"Poolability Matrix verified: {summary}", 15, warnings
    if n_unique == 2:
        return "WARN", f"Only 2 unique non-overlapping eligible cohorts ({summary}); GP3 requires >= 3", 8, warnings
    pts = 3 if n_unique == 1 else 0
    return "FAIL", f"Poolability Rule FAILED: {summary} (minimum >= 3 required)", pts, warnings


def _extract_matrix_pmids(matrix_path: str | None) -> list[str]:
    if not matrix_path or not os.path.isfile(matrix_path):
        return []
    try:
        with open(matrix_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [
            str(s["pmid"]).strip()
            for s in data.get("studies", [])
            if isinstance(s, dict)
            and str(s.get("pmid", "")).strip().isdigit()
            and s.get("overlap_role") != "excluded_overlap"
        ]
    except Exception:
        return []


def _discover_matrix_path(protocol_path: str | None, explicit_matrix: str | None = None) -> str | None:
    if explicit_matrix:
        return explicit_matrix
    if not protocol_path:
        return None
    base_dir = os.path.dirname(os.path.abspath(protocol_path))
    candidates = [
        os.path.join(base_dir, "protocol", "poolability_matrix.json"),
        os.path.join(base_dir, "poolability_matrix.json"),
    ]
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return None


def check_title_formula(content: str) -> tuple[str, str, int]:
    pattern = r"investigating\s+the\s+effect\s+of\s+.+\s+on\s+.+\s+in\s+.+"
    match = re.search(pattern, content, re.IGNORECASE)
    if match:
        return "PASS", f"Found valid PICO title: '{match.group(0).strip()[:80]}...'", 15

    alt_pattern = r"effect\s+of\s+.+\s+on\s+.+"
    if re.search(alt_pattern, content, re.IGNORECASE):
        return "WARN", "Title contains 'effect of... on...' but lacks standard 'Investigating the effect of [E] on [O] in [P]' formula", 8

    return "FAIL", "Missing mandatory PICO title formula: 'Investigating the effect of [Exposure/Intervention] on [Outcome] in [Population]'", 0


def check_suffering_narrative(content: str) -> tuple[str, str, int]:
    content_lower = content.lower()

    patient_terms = [
        "suffering", "morbidity", "impairment", "disability", "cerebral palsy",
        "cognitive", "motor", "sensory", "blindness", "hearing loss", "organ failure", "death", "mortality",
    ]
    patient_found = sum(1 for t in patient_terms if t in content_lower)

    parent_terms = ["parent", "family", "caregiver", "emotional", "financial", "burden", "strain", "daily care"]
    parent_found = sum(1 for t in parent_terms if t in content_lower)

    hope_terms = ["hope", "relief", "lives saved", "improve survival", "clinical impact", "relieved", "benefit", "preventable"]
    hope_found = sum(1 for t in hope_terms if t in content_lower)

    if patient_found >= 2 and parent_found >= 1 and hope_found >= 1:
        return "PASS", f"Complete Suffering Narrative detected (Patient: {patient_found} refs, Family: {parent_found} refs, Hope: {hope_found} refs)", 15
    if patient_found >= 1 and (parent_found >= 1 or hope_found >= 1):
        missing = []
        if parent_found == 0:
            missing.append("Parent/Family Burden")
        if hope_found == 0:
            missing.append("Clinical Hope")
        return "WARN", f"Partial Suffering Narrative. Missing emphasis on: {', '.join(missing)}", 8
    return "FAIL", "Missing the Suffering Narrative (Must articulate patient morbidities, parental burden, and clinical hope)", 0


def check_background_completeness(content: str) -> tuple[str, str, int]:
    content_lower = content.lower()
    score = 0
    details = []

    if any(k in content_lower for k in ["definition", "pathophysiology", "mechanism", "pathomechanism", "biology", "etiology", "ischemia", "inflammation", "cascade", "pathway"]):
        score += 2
        details.append("Definition/Mechanism")

    if re.search(r"(\d+(\.\d+)?\s*(per|\/)\s*1,?000|\d+(\.\d+)?\s*%|\bincidence\b.*\d+)", content_lower):
        score += 3
        details.append("Numerical Incidence")
    else:
        details.append("MISSING: Numerical Incidence")

    if re.search(r"(mortality|morbidity|untreated|death|adverse).*\b\d+(\.\d+)?\s*%", content_lower):
        score += 3
        details.append("Prognosis Mortality/Morbidity %")
    else:
        details.append("MISSING: Prognosis Numbers")

    if any(k in content_lower for k in ["gold standard", "standard of care", "current therapy", "first-line", "guideline", "clinical practice", "standard treatment"]):
        score += 2
        details.append("Gold Standard")

    if re.search(r"(associated with|prevalence of|occurs in|risk of).*\b\d+(\.\d+)?\s*%", content_lower):
        score += 3
        details.append("Epidemiological Link %")
    else:
        details.append("MISSING: Epidemiological Link %")

    if any(k in content_lower for k in ["knowledge gap", "unanswered", "remains unclear", "aim of this study", "white spot", "unresolved"]):
        score += 2
        details.append("Unanswered Question")

    if score >= 13:
        return "PASS", f"6-Point Background Verified ({score}/15 pts: {', '.join(details[:3])}...)", 15
    if score >= 8:
        return "WARN", f"Partial Quantitative Background ({score}/15 pts). Missing exact numbers for some epidemiological points", 8
    return "FAIL", f"Insufficient Background Completeness ({score}/15 pts). Needs numerical incidence, mortality %, and epidemiological rates", 0


def check_search_syntax(
    content: str,
    live_recall: bool = False,
    benchmark_pmids: list[str] | None = None,
) -> tuple[str, str, int]:
    cochrane_animal_pattern = r"NOT\s*\(\s*(?:exp\s+)?animals?(?:\[\w+\])?\s+NOT\s+humans?(?:\[\w+\])?\s*\)"
    has_cochrane_animal_filter = bool(re.search(cochrane_animal_pattern, content, re.IGNORECASE))

    content_clean = re.sub(cochrane_animal_pattern, "", content, flags=re.IGNORECASE)
    query_blocks = _extract_search_query_blocks(content_clean)

    unauthorized_not_lines = []
    for line in content_clean.splitlines():
        if "AND" in line and "OR" in line and re.search(r"\bNOT\b", line):
            unauthorized_not_lines.append(line.strip())
    for blk in query_blocks:
        if re.search(r"\bNOT\b", blk):
            unauthorized_not_lines.append(blk)

    if unauthorized_not_lines:
        bad_sample = unauthorized_not_lines[0][:60]
        return "FAIL", f"CRITICAL VIOLATION: Arbitrary Boolean 'NOT' found ('{bad_sample}...'). Only Cochrane animal filter ('NOT (animals NOT humans)') is permitted!", 0

    has_population = any(k in content.lower() for k in ["population", "participant", "patient", "cohort", "subject", "mesh", "infant", "neonate", "pediatric", "child", "adult"])
    has_exposure = any(k in content.lower() for k in ["exposure", "intervention", "treatment", "therapy", "drug", "agent", "regimen", "procedure", "biomarker", "dose", "duration", "hypothermia", "temperature"])
    has_and = " AND " in content or "AND" in content

    if not (has_population and has_exposure and has_and):
        return "WARN", "Search strategy present but missing explicit 3-domain structure (Population AND Exposure AND Therapy)", 8

    # Comparator coverage check against PICO title
    comparator_warn: str | None = None
    title_lower = _extract_pico_title(content).lower()
    joined_queries = " ".join(query_blocks).lower()
    if title_lower and joined_queries:
        if re.search(r"\b(fever|febrile)\b", title_lower) and not re.search(
            r"\b(fever|febrile|hypertherm\w*|pyrexi\w*|afebrile)\b", joined_queries
        ):
            comparator_warn = "Missing comparator term in search query: title specifies 'fever', but query block lacks fever/hyperthermia/afebrile terms"
        elif re.search(r"\bhypertherm\w*\b", title_lower) and not re.search(
            r"\b(hypertherm\w*|fever|febrile|pyrexi\w*)\b", joined_queries
        ):
            comparator_warn = "Missing comparator term in search query: title specifies 'hyperthermia', but query block lacks hyperthermia/fever terms"

    if live_recall:
        if not query_blocks:
            return "FAIL", "Live recall FAILED: no executable search query block found", 5
        pmids_to_test = list(benchmark_pmids or [])
        if not pmids_to_test:
            pool_sec = _extract_markdown_section(
                content, r"(?:Poolab|Poolozhat|Kulcstanulm|Key\s+Primary\s+Studies)"
            )
            if pool_sec:
                pmids_to_test = list(dict.fromkeys(re.findall(r"PMID:\s*(\d+)", pool_sec)))
        if not pmids_to_test:
            return "FAIL", "Live recall FAILED: no benchmark PMIDs found in poolability_matrix.json or Poolability section", 5
        try:
            captured, missed = check_live_pubmed_recall(query_blocks[0], pmids_to_test)
        except RuntimeError as exc:
            return "FAIL", str(exc), 0
        if missed:
            extra = f" | {comparator_warn}" if comparator_warn else ""
            return "FAIL", f"Live recall FAILED: search key missed benchmark PMID(s): {', '.join(missed)} ({len(captured)}/{len(pmids_to_test)} captured){extra}", 5

    if comparator_warn:
        return "WARN", comparator_warn, 10

    if has_cochrane_animal_filter:
        return "PASS", "Search syntax follows 3-domain ordering with standard Cochrane animal exclusion filter (documented exception)", 15
    return "PASS", "Search syntax follows domain ordering without forbidden 'NOT' operator", 15


def check_poolability_rule(
    content: str,
    protocol_path: str | None = None,
    matrix_path: str | None = None,
    strict: bool = False,
) -> tuple[str, str, int]:
    resolved_matrix = _discover_matrix_path(protocol_path, matrix_path)
    if resolved_matrix:
        status, details, pts, warnings = validate_poolability_matrix(resolved_matrix)
        if warnings:
            details = f"{details} [{warnings[0]}]"
        return ("FAIL" if status == "WARN" else status), details, pts

    pool_sec = _extract_markdown_section(
        content, r"(?:Poolab|Poolozhat|Kulcstanulm|Key\s+Primary\s+Studies)"
    )
    if pool_sec is None:
        return "FAIL", "Missing dedicated Poolability section and poolability_matrix.json (background PMIDs are not counted)", 0

    pmids = list(dict.fromkeys(re.findall(r"PMID:\s*(\d+)", pool_sec)))
    study_lines = [
        line.strip()
        for line in pool_sec.splitlines()
        if re.search(r"\b(?:[A-Z][a-z]+(?:\s+et\s+al\.?|\s+and\s+[A-Z][a-z]+)?,?\s+(?:19|20)\d{2}|PMID:\s*\d+)\b", line)
    ]

    k_studies = len(pmids) if pmids else len(study_lines)

    if k_studies >= 3:
        if strict:
            return "FAIL", f"Found {k_studies} studies in Poolability section, but --strict requires verified poolability_matrix.json", 8
        return "PASS", f"Poolability Rule satisfied: {k_studies} key studies in Poolability section (recommend poolability_matrix.json)", 15
    if k_studies == 2:
        return "FAIL", "Found exactly 2 studies in Poolability section. GP3 requires at least 3 studies with identical primary outcome", 8
    if k_studies == 1:
        return "FAIL", "Only 1 primary study identified in Poolability section (minimum 3 required)", 3
    return "FAIL", "No key primary studies identified in Poolability section. Poolability Rule requires at least 3 studies", 0


def check_methodological_rigor(content: str) -> tuple[str, str, int]:
    content_lower = content.lower()
    score = 0
    details = []
    warnings = []

    rob_tools = ["rob 2", "rob2", "quips", "robins-i", "robins", "quadas", "newcastle-ottawa", "nos"]
    found_tools = [t.upper() for t in rob_tools if t in content_lower]
    if found_tools:
        score += 5
        details.append(f"RoB Tool ({', '.join(set(found_tools))})")
    else:
        details.append("MISSING: Validated RoB Tool")

    if any(k in content_lower for k in ["confounder matrix", "confounder", "adjusted odds", "multivariable", "covariate"]):
        score += 5
        details.append("Confounder Matrix / Covariates")
    else:
        details.append("MISSING: Confounder Matrix")

    has_rve = any(k in content_lower for k in ["robust variance estimation", "rve"])
    has_meta = any(k in content_lower for k in ["multilevel", "heterogeneity", "random-effects", "i2", "i^2"])
    if has_rve or has_meta:
        score += 5
        details.append("Synthesis/RVE Strategy")
    else:
        details.append("MISSING: Heterogeneity/RVE")

    if "meta-regression" in content_lower or "meta-regresszi" in content_lower:
        small_study_match = re.search(
            r"(?:meta-regress\w*\s+(?:of|with|on)?\s*(\b[1-9]\b)\s+(?:tanulmány|studies|trials)|(\b[1-9]\b)\s+(?:tanulmány|studies|trials)\b[^\n]*(?:meta-regress))",
            content_lower,
        )
        if small_study_match:
            k_val = small_study_match.group(1) or small_study_match.group(2)
            score = max(0, score - 3)
            warnings.append(f"Alulmintázott meta-regresszió ({k_val} tanulmány < 10/kovariáns szabály, Cochrane 10.11.4)")

    if ("ökológiai" in content_lower or "ecological" in content_lower) and any(w in content_lower for w in ["egyéni", "patient-level", "közvetlen okoz", "csökkenti a beteg"]):
        if not any(ipd in content_lower for ipd in ["ipd", "individual participant", "korlát", "fallacy", "csapda", "óvatossággal"]):
            score = max(0, score - 3)
            warnings.append("Ökológiai torzítás: tanulmányszintű átlagból nem vonható le egyéni szintű kauzális következtetés IPD nélkül!")

    if has_rve:
        if not any(k in content_lower for k in ["cr2", "satterthwaite", "tipton", "pustejovsky", "small-sample", "kis mintás"]):
            warnings.append("RVE kis mintás korrekció (CR2 / Satterthwaite) nincs specifikálva (<40 tanulmány esetén I. fajú hiba infláció)")
            score = max(0, score - 2)

    if score >= 12 and not warnings:
        return "PASS", f"Methodological Rigor Verified ({score}/15 pts: {', '.join(details)})", 15
    if score >= 8:
        warn_str = f" | Figyelmeztetések: {'; '.join(warnings)}" if warnings else ""
        return "WARN", f"Partial Methodological Spec ({score}/15 pts: {', '.join(details)}{warn_str})", score
    warn_str = f" | Hibák: {'; '.join(warnings)}" if warnings else ""
    return "FAIL", f"Methodological rigor insufficient ({score}/15 pts: {', '.join(details)}{warn_str})", score


def check_translational_stage(content: str) -> tuple[str, str, int]:
    content_lower = content.lower()

    has_stage = bool(re.search(r"\bt[0-4]\b|translational\s+stage|t1|t2|t3|t4", content_lower))
    has_avoidable_mortality = any(k in content_lower for k in ["avoidable mortality", "kerülhető mortalitás", "lives saved", "daly", "preventable", "clinical practice guideline"])

    if has_stage and has_avoidable_mortality:
        return "PASS", "Translational Stage (T0-T4) and Avoidable Mortality goals explicitly declared", 10
    if has_stage or has_avoidable_mortality:
        return "WARN", "Translational relevance mentioned, but should explicitly declare T1-T4 stage and targeted avoidable mortality", 6
    return "WARN", "Recommended to add explicit T1-T4 translational stage and avoidable mortality impact", 4


def run_protocol_validation(
    filepath: str,
    strict: bool = False,
    poolability_matrix: str | None = None,
    live_recall: bool = False,
) -> int:
    if not os.path.exists(filepath):
        print(f"{Colors.RED}Error: File not found: {filepath}{Colors.RESET}")
        return 1

    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    resolved_matrix = _discover_matrix_path(filepath, poolability_matrix)
    benchmark_pmids = _extract_matrix_pmids(resolved_matrix)

    print(f"\n{Colors.BOLD}{Colors.BLUE}========================================================================{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}   GP3 / CTM MEDICAL PROTOCOL COMPLIANCE LINTER   {Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}========================================================================{Colors.RESET}")
    print(f"Target File: {Colors.BOLD}{filepath}{Colors.RESET}")
    print(f"File Size:   {len(content):,} characters | {len(content.splitlines())} lines\n")

    gates = [
        ("Gate 1: PICO Title Formula", check_title_formula(content), True),
        ("Gate 2: The Suffering Narrative", check_suffering_narrative(content), True),
        ("Gate 3: 6-Point Quantitative Background", check_background_completeness(content), False),
        ("Gate 4: Search Key Syntax (No NOT)", check_search_syntax(content, live_recall=live_recall, benchmark_pmids=benchmark_pmids), True),
        ("Gate 5: Feasibility Poolability Gate", check_poolability_rule(content, protocol_path=filepath, matrix_path=poolability_matrix, strict=strict), True),
        ("Gate 6: Methodological Quality & RoB", check_methodological_rigor(content), False),
        ("Gate 7: Translational Pipeline & Impact", check_translational_stage(content), False),
    ]

    total_score = 0
    max_score = 100
    critical_failure = False

    print(f"{Colors.BOLD}{'Gate':<42} | {'Status':<6} | {'Details'}{Colors.RESET}")
    print("-" * 85)

    for name, (status, details, pts), is_critical in gates:
        if status == "PASS":
            status_color = f"{Colors.GREEN}PASS{Colors.RESET}"
        elif status == "WARN":
            status_color = f"{Colors.YELLOW}WARN{Colors.RESET}"
        else:
            status_color = f"{Colors.RED}FAIL{Colors.RESET}"
            if is_critical:
                critical_failure = True

        total_score += pts
        print(f"{name:<42} | {status_color:<15} | {details}")

    print("-" * 85)

    score_color = Colors.GREEN if total_score >= 80 else (Colors.YELLOW if total_score >= 60 else Colors.RED)
    print(f"\n{Colors.BOLD}Overall Compliance Score: {score_color}{total_score} / {max_score} ({total_score}%){Colors.RESET}")

    if critical_failure:
        print(f"\n{Colors.RED}{Colors.BOLD}❌ PROTOCOL VERDICT: REJECTED BY MENTOR GATES{Colors.RESET}")
        print(f"{Colors.RED}One or more CRITICAL GP3 gates failed. Resolve the critical gate findings before committee review.{Colors.RESET}")
        return 1
    if strict and total_score < 90:
        print(f"\n{Colors.YELLOW}{Colors.BOLD}⚠️ PROTOCOL VERDICT: STRICT MODE REVISION NEEDED (<90%){Colors.RESET}")
        return 1
    if total_score >= 75:
        print(f"\n{Colors.GREEN}{Colors.BOLD}✅ PROTOCOL VERDICT: APPROVED FOR DEFENSE / REGISTRATION{Colors.RESET}")
        print(f"{Colors.GREEN}Meets Translational Medicine rigor and mentor poolability criteria.{Colors.RESET}")
        return 0
    print(f"\n{Colors.YELLOW}{Colors.BOLD}⚠️ PROTOCOL VERDICT: REVISION RECOMMENDED (<75%){Colors.RESET}")
    return 1


def main():
    parser = argparse.ArgumentParser(description="Audit research protocols against GP3 / CTM standards.")
    parser.add_argument("file", help="Path to markdown protocol file (e.g. PROTOCOL.md)")
    parser.add_argument("--strict", action="store_true", help="Enforce strict 90%%+ score threshold and matrix check")
    parser.add_argument("--poolability-matrix", help="Path to verified poolability_matrix.json")
    parser.add_argument("--live-recall", action="store_true", help="Verify live PubMed recall for benchmark PMIDs")
    args = parser.parse_args()

    sys.exit(
        run_protocol_validation(
            args.file,
            strict=args.strict,
            poolability_matrix=args.poolability_matrix,
            live_recall=args.live_recall,
        )
    )


if __name__ == "__main__":
    main()
