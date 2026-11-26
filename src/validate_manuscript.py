"""
validate_manuscript.py
Deterministic CTM Linter for Systematic Review and Meta-Analysis Manuscripts.
Standard: Centre for Translational Medicine (CTM) - Template & vA-vG Staging Protocol,
          Cochrane Handbook v6.5, PRISMA 2020, and SHUBAIL_ACADEMIC_STYLE.md.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console

configure_utf8_console()

VALID_STAGES = ("vA", "vB", "vC", "vD", "vE", "vF", "vG")
EARLY_STAGES = {"vA", "vB", "vC"}
STRICT_STAGES = {"vD", "vE", "vF", "vG"}
STAGE_PRIORITY = {s: idx for idx, s in enumerate(VALID_STAGES)}

PRISMA_METHODS_SUBHEADINGS: List[Tuple[str, str]] = [
    ("Eligibility criteria", r"eligibility\s+criteria"),
    ("Information sources", r"information\s+sources"),
    ("Search strategy", r"search\s+strategy"),
    ("Selection process", r"selection\s+process"),
    ("Data collection process", r"data\s+collection(?:\s+process)?"),
    ("Data items", r"data\s+items"),
    ("Study risk of bias assessment", r"(?:study\s+)?risk\s+of\s+bias\s+assessment"),
    ("Synthesis methods", r"synthesis\s+methods"),
]

LEGACY_BOILERPLATE_PATTERNS: List[Tuple[str, str]] = [
    ("Stata 15.1", r"\bstata\s*15\.1\b"),
    ("Comprehensive Meta-Analysis", r"\bcomprehensive\s+meta-analysis\b"),
    ("DerSimonian-Laird", r"\bdersimonian[\s\-–]+laird\b"),
]

BANNED_AI_CLICHES: List[str] = [
    "crucial",
    "pivotal",
    "delve",
    "tapestry",
    "furthermore",
    "moreover",
    "consequently",
    "notably",
]

PLACEHOLDER_PATTERNS: List[Tuple[str, str]] = [
    ("[INSERT ...]", r"\[INSERT\b[^\]]*\]"),
    ("CRTNXXXXXX", r"\bCRTNX+\b"),
    ("CRD4202X+", r"\bCRD420\d*X+\b"),
    ("e-mail@tm-centre.org", r"e-mail@tm-centre\.org"),
    ("XY et al.", r"\bXY\s+et\s+al\."),
]


def normalize_stage(value: Optional[str]) -> Optional[str]:
    """Normalize stage strings such as 'va' or 'vA-1' to canonical 'vA'..'vG'."""
    if not value:
        return None
    match = re.match(r"^\s*(v[A-Ga-g])(?:-\d+)?\s*$", str(value))
    if not match:
        raise argparse.ArgumentTypeError(
            f"Invalid stage '{value}'. Expected one of: {', '.join(VALID_STAGES)}"
        )
    return "v" + match.group(1)[1].upper()


def strip_html_comments(text: str) -> str:
    """Remove HTML comments from markdown text."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def strip_code_blocks(text: str) -> str:
    """Remove fenced markdown code blocks from text."""
    return re.sub(r"```.*?```", "", text, flags=re.DOTALL)


def detect_stage(
    filepath: str, content: str, explicit_stage: Optional[str] = None
) -> Tuple[Optional[str], bool]:
    """
    Detect the CTM manuscript stage (vA..vG) and verify filename convention.

    Precedence: explicit_stage > filename > document metadata.
    """
    basename = os.path.basename(filepath)
    fname_match = re.search(
        r"(?:^|[_\-\s])(v[A-G])(?:-\d+)?(?:\.|$)", basename, re.IGNORECASE
    )
    filename_matches_convention = fname_match is not None

    if explicit_stage:
        return normalize_stage(explicit_stage), filename_matches_convention

    if fname_match:
        return "v" + fname_match.group(1)[1].upper(), True

    clean_meta = strip_code_blocks(strip_html_comments(content))
    meta_match = re.search(
        r"(?im)^\s*(?:[-*]\s*)?\*{0,2}(?:CTM\s+)?Stage\*{0,2}\s*:\s*`?\*{0,2}(v[A-G])(?:-\d+)?\*{0,2}`?",
        clean_meta,
    )
    if meta_match:
        return "v" + meta_match.group(1)[1].upper(), False

    return None, False


def _classify_top_heading(heading_text: str, current_section: str) -> Optional[str]:
    """Map level-1/2 markdown headings to canonical manuscript section keys."""
    clean = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", heading_text).strip().lower()
    clean = re.sub(r"[:\-\s]+$", "", clean)

    if clean.startswith("abstract"):
        return "abstract"
    if clean in {"key points", "keypoints", "highlights"}:
        return "key_points"
    if clean.startswith("introduction") or clean == "background":
        return "introduction"
    if clean in {"methods", "materials and methods", "methodology"}:
        return "methods"
    if clean.startswith("results"):
        return "results"
    if clean.startswith("discussion"):
        return "discussion"
    if clean in {"conclusion", "conclusions"}:
        return "conclusion"
    if clean.startswith("figure legend"):
        return "figure_legends"
    if clean == "tables" or clean.startswith("table "):
        return "tables"
    if clean in {"reference", "references"}:
        return "references"
    if clean.startswith("manuscript stage"):
        return "metadata"

    # Keep numbered or canonical subsections inside their parent IMRaD section
    if current_section == "methods":
        for _, pattern in PRISMA_METHODS_SUBHEADINGS:
            if re.search(pattern, clean):
                return "methods"
    if current_section == "discussion" and (
        "strength" in clean or "limitation" in clean or "implication" in clean
    ):
        return "discussion"

    return None


def parse_sections(content: str) -> Dict[str, str]:
    """Split a markdown manuscript into canonical sections by level-1/2 headings."""
    sections: Dict[str, List[str]] = {
        "front_matter": [],
        "metadata": [],
        "abstract": [],
        "key_points": [],
        "introduction": [],
        "methods": [],
        "results": [],
        "discussion": [],
        "conclusion": [],
        "figure_legends": [],
        "tables": [],
        "references": [],
    }
    current = "front_matter"
    in_code_block = False

    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            sections[current].append(line)
            continue

        if not in_code_block:
            h_match = re.match(r"^(#{1,2})\s+(.+?)\s*$", line)
            if h_match:
                mapped = _classify_top_heading(h_match.group(2), current)
                if mapped:
                    current = mapped
                    continue

        sections[current].append(line)

    return {k: "\n".join(v).strip() for k, v in sections.items()}


def clean_prose_for_word_count(text: str, strip_keywords: bool = False) -> str:
    """Strip non-prose artifacts (comments, tables, code blocks, URLs, markdown symbols)."""
    cleaned = strip_code_blocks(strip_html_comments(text))
    cleaned = re.sub(r"!\[[^\]]*\]\([^\)]*\)", " ", cleaned)
    cleaned = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", cleaned)

    kept_lines: List[str] = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if stripped.startswith("|"):
            continue
        if strip_keywords and re.match(r"^\*{0,2}Keywords\*{0,2}\s*:", stripped, re.IGNORECASE):
            continue
        line_no_heading = re.sub(r"^#{1,6}\s+", "", line)
        kept_lines.append(line_no_heading)

    joined = "\n".join(kept_lines)
    joined = re.sub(r"[`*_>#~]", " ", joined)
    return joined


def count_words(text: str, strip_keywords: bool = False) -> int:
    """Count prose words using Unicode-aware word boundaries."""
    cleaned = clean_prose_for_word_count(text, strip_keywords=strip_keywords)
    return len(re.findall(r"\b\w+(?:['’-]\w+)*\b", cleaned, flags=re.UNICODE))


def count_main_figures_and_tables(
    content: str, sections: Optional[Dict[str, str]] = None
) -> Tuple[int, int, List[str], List[str]]:
    """
    Count unique main Figures and Tables, excluding Supplementary items.

    Detects captions/headings such as '**Figure 1.** ...', 'Figure 1:', '### Table 1. ...'.
    """
    clean_text = strip_code_blocks(strip_html_comments(content))
    if sections is None:
        sections = parse_sections(content)

    ref_text = sections.get("references", "")
    search_text = clean_text.replace(ref_text, "") if ref_text else clean_text

    fig_ids = set()
    table_ids = set()

    caption_fig_re = re.compile(
        r"^(?:[-*+]\s+\*{0,2}Figure\s+(\d+)\b|\#{1,6}\s+\*{0,2}Figure\s+(\d+)\b|\*\*Figure\s+(\d+)\b|Figure\s+(\d+)\s*[.:—–-])",
        re.IGNORECASE,
    )
    caption_table_re = re.compile(
        r"^(?:[-*+]\s+\*{0,2}Table\s+(\d+)\b|\#{1,6}\s+\*{0,2}Table\s+(\d+)\b|\*\*Table\s+(\d+)\b|Table\s+(\d+)\s*[.:—–-])",
        re.IGNORECASE,
    )

    for line in search_text.splitlines():
        stripped = line.strip()
        if not stripped or re.match(r"^(?:[-*+]\s+|\#{1,6}\s+)?\*{0,2}Supp", stripped, re.IGNORECASE):
            continue
        f_m = caption_fig_re.match(stripped)
        if f_m:
            fig_id = next(g for g in f_m.groups() if g is not None)
            fig_ids.add(int(fig_id))
        t_m = caption_table_re.match(stripped)
        if t_m:
            table_id = next(g for g in t_m.groups() if g is not None)
            table_ids.add(int(table_id))

    sorted_figs = [f"Figure {i}" for i in sorted(fig_ids)]
    sorted_tables = [f"Table {i}" for i in sorted(table_ids)]
    return len(sorted_figs), len(sorted_tables), sorted_figs, sorted_tables


def _check_methods_subheadings(methods_text: str) -> Tuple[List[str], List[str]]:
    """Return (active_found, all_found_including_comments) for the 8 PRISMA Methods subheadings."""
    active_text = strip_code_blocks(strip_html_comments(methods_text))
    active_found: List[str] = []
    any_found: List[str] = []

    for label, pattern in PRISMA_METHODS_SUBHEADINGS:
        active_heading_re = re.compile(
            rf"(?im)^\s*#{{2,6}}\s+(?:\d+(?:\.\d+)*\.?\s*)?{pattern}\b"
        )
        any_heading_re = re.compile(
            rf"(?im)(?:#{{2,6}}\s+(?:\d+(?:\.\d+)*\.?\s*)?|\*\*|<!--\s*){pattern}\b"
        )
        if active_heading_re.search(active_text):
            active_found.append(label)
            any_found.append(label)
        elif any_heading_re.search(methods_text):
            any_found.append(label)

    return active_found, any_found


def validate_manuscript(
    filepath: str, stage: Optional[str] = None
) -> Dict[str, Any]:
    """Validate a CTM systematic review & meta-analysis manuscript against GP3 rules."""
    print("=" * 72)
    print(f"CTM META-ANALYSIS MANUSCRIPT VALIDATOR: {filepath}")
    print("=" * 72)

    if not os.path.isfile(filepath):
        msg = f"Manuscript file not found: {filepath}"
        print(f"[FAIL] {msg}")
        return {
            "passed": False,
            "stage": normalize_stage(stage) if stage else None,
            "word_counts": {},
            "errors": [msg],
            "warnings": [],
            "passed_checks": [],
        }

    with open(filepath, "r", encoding="utf-8") as fh:
        content = fh.read()

    detected_stage, filename_ok = detect_stage(filepath, content, stage)
    is_strict_stage = detected_stage in STRICT_STAGES

    errors: List[str] = []
    warnings: List[str] = []
    passed_checks: List[str] = []

    def record_stage_gated(ok: bool, pass_msg: str, fail_msg: str) -> None:
        if ok:
            passed_checks.append(pass_msg)
        elif is_strict_stage:
            errors.append(fail_msg)
        else:
            warnings.append(fail_msg)

    # 1. Stage & Filename Convention
    basename = os.path.basename(filepath)
    if detected_stage:
        passed_checks.append(f"Detected CTM Stage: {detected_stage}")
    else:
        warnings.append(
            "No CTM stage (vA-vG) detected in filename or metadata; using <=3500 word ceiling and early-stage checks (specify --stage vA..vG)."
        )

    if filename_ok:
        passed_checks.append(f"CTM versioned filename verified: {basename}")
    else:
        warnings.append(
            f"Filename '{basename}' omits CTM stage suffix (recommended: MANUSCRIPT_<slug>_vA-1.md through _vG.md)."
        )

    # 2. Parse Sections & Compute Word Counts
    sections = parse_sections(content)
    word_counts: Dict[str, int] = {
        "abstract": count_words(sections["abstract"], strip_keywords=True),
        "introduction": count_words(sections["introduction"]),
        "methods": count_words(sections["methods"]),
        "results": count_words(sections["results"]),
        "discussion": count_words(sections["discussion"]),
        "conclusion": count_words(sections["conclusion"]),
    }
    body_words = (
        word_counts["introduction"]
        + word_counts["methods"]
        + word_counts["results"]
        + word_counts["discussion"]
        + word_counts["conclusion"]
    )
    word_counts["body_total"] = body_words

    required_sections = [
        "abstract",
        "introduction",
        "methods",
        "results",
        "discussion",
        "conclusion",
    ]
    missing_sections = [
        s.capitalize() for s in required_sections if not sections[s].strip()
    ]
    if missing_sections:
        errors.append(
            f"Missing required core manuscript section(s): {', '.join(missing_sections)}"
        )
    else:
        passed_checks.append("All core IMRaD + Abstract sections present")

    # 3. Dual-Tier Main Body Word Count Check
    if body_words == 0:
        errors.append("Main body word count is 0 (Introduction through Conclusion).")
    elif detected_stage == "vA":
        if body_words <= 5000:
            passed_checks.append(
                f"Stage vA main body word count: {body_words} words (Limit: <= 5000 words)"
            )
            if body_words > 3500:
                warnings.append(
                    f"Stage vA body is {body_words} words (>3500); trim to <=3000-3500 words in Stage vB."
                )
        else:
            errors.append(
                f"Stage vA main body word count EXCEEDS 5000-word limit: {body_words} words!"
            )
    else:
        if body_words <= 3000:
            passed_checks.append(
                f"Main body word count (GREEN): {body_words} words (Target: <= 3000; Ceiling: <= 3500)"
            )
        elif body_words <= 3500:
            passed_checks.append(
                f"Main body word count (YELLOW): {body_words} words (Within < 3500 CTM ceiling)"
            )
            warnings.append(
                f"Main body word count is {body_words} words (3001-3500 YELLOW zone): fits CTM <3500 limit, but trimming <=3000 eases journal resubmission."
            )
        else:
            errors.append(
                f"Main body word count EXCEEDS CTM 3500-word ceiling (RED): {body_words} words!"
            )

    # 4. Abstract Word Count & Structured Subheadings
    abs_words = word_counts["abstract"]
    abs_text = sections["abstract"]
    if abs_words == 0:
        record_stage_gated(
            False, "", "Abstract prose word count is 0."
        )
    elif 200 <= abs_words <= 300:
        passed_checks.append(
            f"Abstract word count: {abs_words} words (CTM Target: ~250-300 words)"
        )
    elif abs_words > 350:
        if detected_stage and detected_stage != "vA":
            errors.append(
                f"Abstract word count EXCEEDS 350-word limit: {abs_words} words (Target: 250-300)."
            )
        else:
            warnings.append(
                f"Abstract word count is {abs_words} words (>350; trim to 250-300 in Stage vB)."
            )
    else:
        warnings.append(
            f"Abstract word count ({abs_words} words) is outside target ~250-300 word window."
        )

    abs_missing = [
        lbl
        for lbl, pat in [
            ("Introduction/Background", r"(?:introduction|background)"),
            ("Methods", r"methods"),
            ("Results", r"results"),
            ("Conclusion", r"conclusion"),
        ]
        if not re.search(rf"(?im)^(?:#{{2,6}}\s+|\*{{0,2}}){pat}\b(?:\s*[:\*]|$)", abs_text)
    ]
    record_stage_gated(
        len(abs_missing) == 0,
        "Structured Abstract headings (Intro/Methods/Results/Conclusion) verified",
        f"Abstract missing structured subheadings: {', '.join(abs_missing)}",
    )

    # 5. Figures + Tables Visual Budget (<= 5-7 combined main items)
    n_figs, n_tables, fig_labels, table_labels = count_main_figures_and_tables(
        content, sections
    )
    total_visuals = n_figs + n_tables
    word_counts["main_figures"] = n_figs
    word_counts["main_tables"] = n_tables
    word_counts["main_visuals_total"] = total_visuals

    if total_visuals > 7:
        errors.append(
            f"Main visual budget EXCEEDED: {n_figs} Figure(s) + {n_tables} Table(s) = {total_visuals} (Limit: <= 5-7). Move extras to Supplementary Material."
        )
    else:
        passed_checks.append(
            f"Main visual budget: {n_figs} Figure(s) + {n_tables} Table(s) = {total_visuals} (Limit: <= 5-7)"
        )
        if 6 <= total_visuals <= 7:
            warnings.append(
                f"Main visual count ({total_visuals}) is at the upper edge (6-7) of the CTM <=5-7 budget; verify target journal limits."
            )

    # 6. Core Reporting Standards (Always Required)
    clean_content = strip_code_blocks(strip_html_comments(content))
    lower_clean = clean_content.lower()

    if "prisma" in lower_clean:
        passed_checks.append("PRISMA reporting standard referenced")
    else:
        errors.append("Missing mandatory PRISMA 2020 reference in manuscript.")

    if "cochrane" in lower_clean:
        passed_checks.append("Cochrane Handbook compliance referenced")
    else:
        errors.append("Missing mandatory Cochrane Handbook reference in manuscript.")

    # 7. Stage-Gated CTM Governance & Content Checks
    has_ctm_credit = (
        "systems education program" in lower_clean
        and (
            "academia europaea" in lower_clean
            or "translational medicine" in lower_clean
        )
    )
    record_stage_gated(
        has_ctm_credit,
        "CTM Institutional Credit (Systems Education Program / Academia Europaea) verified",
        "Missing mandatory CTM Institutional Credit sentence (Systems Education Program at Semmelweis University / Academia Europaea).",
    )

    has_prospero_id = bool(re.search(r"\bCRD\d{8,}\b", clean_content))
    record_stage_gated(
        has_prospero_id,
        "Valid PROSPERO registration ID (CRD...) verified",
        "Missing valid PROSPERO registration number (expected CRD followed by 8+ digits).",
    )

    has_hegyi_cite = (
        "34312557" in clean_content
        or "10.1038/s41591-021-01458-8" in lower_clean
    )
    record_stage_gated(
        has_hegyi_cite,
        "Mandatory CTM translational implementation citation (Hegyi et al. 2021; PMID: 34312557) verified",
        "Missing mandatory CTM translational citation (Hegyi et al., Nat Med 2021; PMID: 34312557) in Discussion.",
    )

    missing_front = []
    if "credit" not in lower_clean:
        missing_front.append("CRediT author contribution")
    if "funding" not in lower_clean:
        missing_front.append("Funding")
    if "conflict of interest" not in lower_clean and "competing interest" not in lower_clean:
        missing_front.append("Conflict of interest")
    if "ethical approval" not in lower_clean and "ethics" not in lower_clean:
        missing_front.append("Ethical approval")
    if not sections["key_points"].strip():
        missing_front.append("Key Points")

    record_stage_gated(
        len(missing_front) == 0,
        "Mandatory CTM front-matter blocks (CRediT, Funding, COI, Ethics, Key Points) verified",
        f"Missing CTM front-matter element(s): {', '.join(missing_front)}",
    )
    if "funding" in lower_clean and "sponsors had no role" not in lower_clean:
        warnings.append(
            "Consider adding the standard CTM sponsor disclaimer: 'Sponsors had no role in the design, data collection, analysis, interpretation, and manuscript preparation.'"
        )

    disc_lower = strip_html_comments(sections["discussion"]).lower()
    missing_disc = []
    if not re.search(r"strengths?\s+and\s+limitation", disc_lower):
        missing_disc.append("Strengths and limitations")
    if not re.search(r"implications?\s+for\s+practice", disc_lower):
        missing_disc.append("Implications for practice and research")
    record_stage_gated(
        len(missing_disc) == 0,
        "Discussion subsections (Strengths and limitations, Implications for practice) verified",
        f"Discussion missing required subsection(s): {', '.join(missing_disc)}",
    )

    found_placeholders: List[str] = []
    for label, pat in PLACEHOLDER_PATTERNS:
        if re.search(pat, clean_content):
            found_placeholders.append(label)
    record_stage_gated(
        len(found_placeholders) == 0,
        "Zero unfilled template placeholders remaining",
        f"Unfilled template placeholder(s) detected: {', '.join(found_placeholders)}",
    )

    # 8. Phase-Aware Hybrid PRISMA Methods Subheadings (Decision A3)
    active_subs, all_subs = _check_methods_subheadings(sections["methods"])
    missing_active_subs = [
        lbl for lbl, _ in PRISMA_METHODS_SUBHEADINGS if lbl not in active_subs
    ]
    if is_strict_stage:
        if len(active_subs) == 8:
            passed_checks.append(
                f"All 8 active PRISMA 2020 Methods subheadings verified for Stage {detected_stage}"
            )
        else:
            errors.append(
                f"Stage {detected_stage} requires all 8 active PRISMA 2020 Methods subheadings (found {len(active_subs)}/8; missing: {', '.join(missing_active_subs)})."
            )
    else:
        passed_checks.append(
            f"Hybrid PRISMA/ZeroGPT Methods check (Stage {detected_stage or 'early'}): {len(active_subs)}/8 active, {len(all_subs)}/8 total (HTML-commented subheadings allowed in vA-vC)."
        )

    # 9. Legacy Boilerplate & Anti-AI Cliche Warnings (WARN only)
    prose_without_refs = clean_content.replace(sections["references"], "") if sections["references"] else clean_content
    for label, pat in LEGACY_BOILERPLATE_PATTERNS:
        if re.search(pat, prose_without_refs, re.IGNORECASE):
            warnings.append(
                f"Legacy CTM statistical boilerplate detected ('{label}'); verify alignment with GP3 R/REML+HKSJ/RVE standard."
            )

    found_cliches: List[str] = []
    for word in BANNED_AI_CLICHES:
        hits = re.findall(rf"\b{word}\b", prose_without_refs, re.IGNORECASE)
        if hits:
            found_cliches.append(f"{word} ({len(hits)}x)")
    if found_cliches:
        warnings.append(
            f"SHUBAIL_ACADEMIC_STYLE Section 5 banned AI cliche(s) detected: {', '.join(found_cliches)}"
        )

    # Print Report
    print("\n--- WORD COUNT & VISUAL SUMMARY ---")
    print(f"  Stage:         {detected_stage or 'Unspecified'}")
    print(f"  Abstract:      {word_counts['abstract']} words (Target: ~250-300)")
    print(f"  Introduction:  {word_counts['introduction']} words (Target: ~350-400)")
    print(f"  Methods:       {word_counts['methods']} words (Target: ~750)")
    print(f"  Results:       {word_counts['results']} words (Target: ~750)")
    print(f"  Discussion:    {word_counts['discussion']} words (Target: ~1100-1200)")
    print(f"  Conclusion:    {word_counts['conclusion']} words")
    print(f"  BODY TOTAL:    {word_counts['body_total']} words")
    print(
        f"  Main Visuals:  {n_figs} Fig(s) {fig_labels} + {n_tables} Table(s) {table_labels} = {total_visuals} (Limit: <= 5-7)"
    )

    print("\n--- PASSED CHECKS ---")
    for chk in passed_checks:
        print(f"  [PASS] {chk}")

    if warnings:
        print("\n--- WARNINGS ---")
        for w in warnings:
            print(f"  [WARN] {w}")

    passed = len(errors) == 0
    if not passed:
        print("\n--- ERRORS ---")
        for err in errors:
            print(f"  [FAIL] {err}")
        print("\n" + "=" * 72)
        print(f"FAILED: {len(errors)} error(s) found. Manuscript check failed.")
        print("=" * 72)
    else:
        print("\n" + "=" * 72)
        print("CTM MANUSCRIPT AUDIT PASSED")
        print("=" * 72)

    return {
        "passed": passed,
        "stage": detected_stage,
        "word_counts": word_counts,
        "errors": errors,
        "warnings": warnings,
        "passed_checks": passed_checks,
    }


def resolve_project_manuscript(slug: str, stage: Optional[str] = None) -> Optional[str]:
    """Select the highest numbered manuscript revision in the requested stage."""
    projects = (Path(WORKSPACE_ROOT) / "projects").resolve()
    project = (projects / slug).resolve()
    if not slug or project.parent != projects or Path(slug).name != slug:
        return None
    pattern = re.compile(r"(?:^|[_\-\s])(v[A-G])(?:-(\d+))?\.md$", re.I)
    for directory in (project / "manuscript", project):
        ranked = []
        for path in directory.glob("*.md"):
            if not path.name.upper().startswith("MANUSCRIPT") or not path.resolve().is_relative_to(project):
                continue
            match = pattern.search(path.name)
            file_stage = normalize_stage(match[1]) if match else None
            if stage and stage != file_stage:
                continue
            rank = STAGE_PRIORITY[file_stage] if file_stage else -1
            revision = int(match[2] or 0) if match else 0
            ranked.append((rank, revision, path.stat().st_mtime_ns, path.name, path))
        if ranked:
            return str(max(ranked)[-1])
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate CTM Meta-Analysis Manuscript against CTM Template & vA-vG Staging Rules."
    )
    parser.add_argument("filepath", nargs="?", help="Path to manuscript markdown")
    parser.add_argument("--file", "-f", help="Path to manuscript markdown")
    parser.add_argument("--project", "-p", help="Project slug in projects/<slug>")
    parser.add_argument(
        "--stage",
        "-s",
        type=normalize_stage,
        choices=list(VALID_STAGES),
        help="Override CTM manuscript stage (vA..vG)",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print structured JSON summary"
    )
    parser.add_argument("--match-stage", action="store_true", help="Require the versioned filename to match --stage")
    args = parser.parse_args()

    target_file = args.file or args.filepath
    if not target_file and args.project:
        target_file = resolve_project_manuscript(args.project, args.stage)
        if not target_file:
            print(
                f"[FAIL] No manuscript markdown found for project '{args.project}' under projects/{args.project}/"
            )
            return 1

    if not target_file:
        parser.error("Provide a manuscript file path or --project <slug>.")

    if args.match_stage:
        file_stage, versioned = detect_stage(target_file, "")
        if not args.stage or not versioned or file_stage != args.stage:
            print(f"[FAIL] Requested stage {args.stage} differs from filename: {target_file}")
            return 1
    result = validate_manuscript(target_file, stage=args.stage)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
