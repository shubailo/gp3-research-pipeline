"""
validate_prospero_draft.py
Deterministic CTM Linter for PROSPERO Protocol Registration Drafts.
Standard: Centre for Translational Medicine (CTM) - PROSPERO Guide v6.0/v6.1
"""

import sys
import os
import re
import argparse
from datetime import date
from typing import Dict, Any, List

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console
configure_utf8_console()

DEFAULT_PROSPERO_FILE = os.path.join(WORKSPACE_ROOT, "docs", "PROSPERO-draft-meta_hyperglycaemia.md")


def _sections(content, errors):
    """Index canonical ATX headings. Fenced answer text cannot create sections."""
    sections = {0: []}
    number = 0
    fence = None
    for line in content.splitlines():
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if fence is not None:
            sections[number].append(line)
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
            continue
        if marker:
            fence = marker[1]
        heading = re.match(r"^#{2,3}\s+(?:section\s+(\d+)\b|(\d+)[.)]\s)", line, re.I)
        if heading:
            number = int(heading[1] or heading[2])
            if number in sections:
                errors.append(f"Duplicate section {number}")
            sections[number] = []
        sections[number].append(line)
    return {key: "\n".join(lines) for key, lines in sections.items()}


def _screen_answer(preamble, number):
    answers = []
    for line in preamble.splitlines():
        cells = [c.strip(" *\x60") for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and cells[0].casefold() == f"screen {number}":
            if len(cells) == 3 or re.search(r"\[x\]|✅|\bverified\b", cells[-1], re.I) and not re.search(r"\b(?:not|unverified)\b|\[ \]", cells[-1], re.I):
                answers.append(cells[2])
        else:
            match = re.fullmatch(rf"\s*[-*]?\s*Screen {number}\s*:\s*(.+)", line, re.I)
            if match:
                answers.append(match[1])
    return answers[0] if len(answers) == 1 else ""


def validate_prospero_draft(filepath: str) -> Dict[str, Any]:
    print("=" * 70)
    print(f"CTM PROSPERO DRAFT VALIDATOR: {filepath}")
    print("=" * 70)

    if not os.path.isfile(filepath):
        print(f"[FAIL] Draft file not found: {filepath}")
        return {
            'passed': False,
            'errors': [f"Draft file not found: {filepath}"],
            'warnings': [],
            'passed_checks': []
        }

    try:
        with open(filepath, encoding="utf-8-sig") as stream:
            content = stream.read()
    except (OSError, UnicodeError) as exc:
        return {"passed": False, "errors": [str(exc)], "warnings": [], "passed_checks": []}

    errors: List[str] = []
    warnings: List[str] = []
    passed_checks: List[str] = []
    
    # 1. Check Initial Screens (Screen 1 to 6)
    bodies = _sections(content, errors)
    preamble = re.sub(r"(?ms)^\s*(`{3,}|~{3,})[^\n]*\n.*?^\s*\1\s*$", "", bodies[0])
    if "not being created as part of a student project or training course" in _screen_answer(preamble, 4).lower():
        passed_checks.append("Screen 4 Training Course Embargo Protection Verified")
    else:
        errors.append("Screen 4 MUST specify: 'This record is NOT being created as part of a student project or training course'")
        
    selection = re.sub(r"^(?:select\s+)?[\x60\"* ]*", "", _screen_answer(preamble, 5).strip(), flags=re.I)
    if re.match(r"^(?:intervention review|prognostic(?:\s*/\s*etiology)?(?: review)?|etiology(?: review)?|diagnostic(?: accuracy)?(?: review)?|prevalence(?:\s*/\s*incidence)?(?: review)?|standard)(?=$|[\x60\"(/ *])", selection, re.I) and not selection.lower().startswith("standard of care"):
        passed_checks.append("Screen 5 Review Type Verified (Intervention / Prognostic / Diagnostic / Prevalence / Standard)")
    else:
        errors.append("Screen 5 must specify a valid review type (Intervention review, Prognostic, Diagnostic, Prevalence, or Standard)")

    # Placeholder Guard Check (P0 #11)
    forbidden_placeholders = [
        "Prespecified clinical intervention, medication, or exposure regimen.",
        "[INSERT PROJECT TITLE",
        "[First Author Name",
        "[To be filled",
        "TBD_BEFORE_SUBMISSION",
    ]
    found_ph = [ph for ph in forbidden_placeholders if ph.lower() in content.lower()]
    if found_ph:
        errors.append(f"Unfilled template placeholder(s) detected: {found_ph}")
    else:
        passed_checks.append("Placeholder Guard Verified: zero unfilled template placeholders")
        
    # 2. Check 12 Sections Presence
    sections = [
        ("Section 1: Review Title and Basic Details", ["Review title", "Condition or domain", "Rationale", "Review objectives", "Keywords", "Country"]),
        ("Section 2: Eligibility Criteria", ["Population", "Intervention(s) or exposure(s)", "Comparator(s) or control(s)", "Study design", "Context"]),
        ("Section 3: Similar Reviews", ["similar records"]),
        ("Section 4: Timeline of the Review", ["timeline", "start date", "completion date"]),
        ("Section 5: Availability of Full Protocol", ["full protocol"]),
        ("Section 6: Searching and Screening", ["MEDLINE", "Embase", "Cochrane", "Selection process"]),
        ("Section 7: Data Collection Process", ["Data extraction", "Certainty assessment"]),
        ("Section 8: Outcomes to be Analysed", ["Main outcomes", "Additional outcomes"]),
        ("Section 9: Planned Data Synthesis", ["Strategy for data synthesis"]),
        ("Section 10: Current Review Stage", ["Preliminary searches", "Not started"]),
        ("Section 11: Review Affiliation, Funding and Peer Review", ["funding", "peer review"]),
        ("Section 12: Additional Information", ["conflict of interest", "Medical Subject Headings"])
    ]
    
    for number, (sec_name, keywords) in enumerate(sections, 1):
        body = bodies.get(number, "").lower().replace("-", " ")
        sec_missing = [kw for kw in keywords if kw.lower() not in body]
        if not sec_missing:
            passed_checks.append(f"{sec_name}: All key fields verified")
        else:
            errors.append(f"{sec_name}: Missing expected elements: {sec_missing}")

    # Section 4: Date regex check (Valid 1-year timeline format)
    dates = []
    for label in ("start", "completion"):
        matches = re.findall(rf"\b{label} date[\s:*\x60]*(\d{{4}}[-/]\d{{2}}[-/]\d{{2}})\b", bodies.get(4, ""), re.I)
        try:
            dates.append(date.fromisoformat(matches[0].replace("/", "-")) if len(matches) == 1 else None)
        except ValueError:
            dates.append(None)
    if all(dates) and dates[0] <= dates[1]:
        passed_checks.append(f"Section 4 timeline: {dates[0]} to {dates[1]}")
    else:
        errors.append("Section 4 needs valid, ordered start and completion dates")

    # 3. Word Count Check on Field 28 (Data Synthesis)
    field = re.search(r"^#{3,4}[ \t]+9a\.?[ \t]+Strategy for data synthesis[^\n]*\n(.*?)(?=^#{1,6}[ \t]|\Z)", bodies.get(9, ""), re.I | re.M | re.S)
    match_9a = re.search(r"^ *\x60{3}(?:text)?[ \t]*\n(.*?)^ *\x60{3}[ \t]*$", field[1], re.I | re.M | re.S) if field else None
    if match_9a:
        synth_text = match_9a.group(1).strip()
        word_count = len(synth_text.split())
        if word_count == 0:
            errors.append("Section 9a synthesis text is empty")
        elif word_count <= 400:
            passed_checks.append(f"Section 9a (Field 28) Word Count: {word_count} words (Limit: 400 words) -> PASS")
        else:
            errors.append(f"Section 9a (Field 28) EXCEEDS 400 words: {word_count} words!")
    else:
        errors.append("Section 9a text block not properly delimited by ```text code block!")
        
    # 4. Review Stage Verification (Only preliminary searches = Completed)
    stages = {
        "preliminary searches": "completed",
        "piloting of the study selection process": "not started",
        "formal screening of search results": "not started",
        "data extraction": "not started",
        "risk of bias": "not started",
        "data analysis": "not started",
    }
    statuses = {stage: [] for stage in stages}
    for line in bodies.get(10, "").splitlines():
        if not line.lstrip().startswith("|"):
            continue
        cells = [cell.strip(" *\x60").lower() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2:
            continue
        stage = re.sub(r" \(quality\) assessment$| against eligibility criteria$", "", cells[0])
        if stage not in statuses:
            continue
        if cells[1] in ("yes", "no") and len(cells) >= 3:
            expected_started = "yes" if stages[stage] == "completed" else "no"
            status = cells[2] if cells[1] == expected_started else ""
        else:
            status = cells[1]
        statuses[stage].append(status)
    for stage, expected in stages.items():
        if statuses[stage] == [expected]:
            passed_checks.append(f"Review stage {stage}: {expected}")
        else:
            errors.append(f"Review stage {stage}: expected one row marked {expected}")

    # 5. Supplementary Search Strategy File Check (Field 6f)
    if any(k in bodies.get(6, "").lower() for k in ["upload your search strategy", "search_strategy.pdf", "search strategy"]):
        passed_checks.append("Field 6f Search Strategy upload requirement documented")
    else:
        warnings.append("Field 6f: Ensure search strategy PDF upload reference is specified")
        
    # Print Results
    print("\n--- PASSED CHECKS ---")
    for chk in passed_checks:
        print(f"  [PASS] {chk}")

    if warnings:
        print("\n--- WARNINGS ---")
        for w in warnings:
            print(f"  [WARN] {w}")

    passed = (len(errors) == 0)
    if not passed:
        print("\n--- ERRORS ---")
        for err in errors:
            print(f"  [FAIL] {err}")
        print("\n" + "=" * 70)
        print(f"FAILED: {len(errors)} error(s) found. Draft rejected.")
        print("=" * 70)
    else:
        print("\n" + "=" * 70)
        print("PROSPERO DRAFT: local structural checks passed")
        print("=" * 70)

    return {
        'passed': passed,
        'errors': errors,
        'warnings': warnings,
        'passed_checks': passed_checks
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate PROSPERO Draft Protocol against CTM Guide v6.0/v6.1.")
    parser.add_argument('filepath', nargs='?', help="Path to PROSPERO draft markdown")
    parser.add_argument('--file', '-f', help="Path to PROSPERO draft markdown")
    parser.add_argument('--project', '-p', help="Project slug in projects/<slug>")
    args = parser.parse_args()

    target_file = args.file or args.filepath
    if not target_file and args.project:
        target_file = os.path.join(WORKSPACE_ROOT, "projects", args.project, "protocol", "PROSPERO_DRAFT.md")
    if not target_file:
        target_file = DEFAULT_PROSPERO_FILE

    result = validate_prospero_draft(target_file)
    return 0 if result['passed'] else 1


if __name__ == "__main__":
    sys.exit(main())

