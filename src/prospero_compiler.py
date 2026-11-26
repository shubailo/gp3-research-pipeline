#!/usr/bin/env python3
"""
prospero_compiler.py — GP3 Automated PROSPERO Draft Generator & Compiler (v2)
=============================================================================
Standard: Centre for Translational Medicine (CTM) · NIHR PROSPERO Guide v6.0/v6.1
Source: data/wiki/resources/PROSPERO_REGISTRATION_GUIDE_v6.1.md
Template: data/wiki/templates/PROSPERO_REGISTRATION_TEMPLATE.md

Enforces P0 #11: NEVER fabricates generic placeholder PICO drafts when real
Population, Exposure/Intervention, and Outcome definitions are absent.

Usage:
    python src/prospero_compiler.py --project <project_slug> [--review-type auto|intervention|prognostic|diagnostic|prevalence]
    python src/prospero_compiler.py --project <project_slug> --output <custom_path>
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.check_phase_gate import atomic_text_writer
from src.utils.console import configure_utf8_console

configure_utf8_console()

GUIDE_PATH = WORKSPACE_ROOT / "data" / "wiki" / "resources" / "PROSPERO_REGISTRATION_GUIDE_v6.1.md"
TEMPLATE_PATH = WORKSPACE_ROOT / "data" / "wiki" / "templates" / "PROSPERO_REGISTRATION_TEMPLATE.md"
STATE_FILE = WORKSPACE_ROOT / "data" / "project_state.json"

PLACEHOLDER_SNIPPETS = (
    "[target patient",
    "[active intervention",
    "[standard of care",
    "[primary and secondary",
    "[insert project",
    "[name]",
    "tbd",
)


def _is_placeholder(value: str) -> bool:
    low = (value or "").strip().lower()
    if not low:
        return True
    if re.search(r"\[(?:Intervention|Exposure|Outcome|Population|Name)\]", value, re.IGNORECASE):
        return True
    if low.startswith("[") and low.endswith("]"):
        return True
    return any(tok in low for tok in PLACEHOLDER_SNIPPETS)


def _clean_md_value(raw: str) -> str:
    s = raw.strip()
    s = re.sub(r"^\*+|\*+$", "", s).strip()
    return s


def _extract_field(text: str, patterns: List[str]) -> Optional[str]:
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE | re.MULTILINE):
            val = _clean_md_value(m.group(1))
            if val and not _is_placeholder(val):
                return val
    return None


def _detect_review_type(combined_text: str, explicit_type: str) -> str:
    if explicit_type != "auto":
        return explicit_type
    low = combined_text.lower()
    if re.search(r"\b(quips|peo|prognostic|prognosztikai|etiology|etiológiai)\b", low):
        return "prognostic"
    if re.search(r"\b(quadas|pird|diagnostic\s+accuracy|diagnosztikus\s+pontosság)\b", low):
        return "diagnostic"
    if re.search(r"\b(cocopop|prevalence\s+review|jbi)\b", low):
        return "prevalence"
    if re.search(r"\b(intervention review|randomized controlled trials?)\b", low):
        return "intervention"
    return "unspecified"


def _format_screen5(review_type: str) -> str:
    mapping = {
        "intervention": "Intervention review",
        "prognostic": "Prognostic / Etiology review (PEO; registered under PROSPERO Prognostic/Intervention standard per CTM Guide v6.1)",
        "diagnostic": "Diagnostic accuracy review (PIRD; PROSPERO Guide v6.1)",
        "prevalence": "Prevalence / Incidence review (CoCoPop; PROSPERO Guide v6.1)",
    }
    return mapping.get(review_type, "TBD_BEFORE_SUBMISSION")


def parse_project_metadata(
    project_slug: str,
    review_type: str = "auto",
    workspace_root: Path = WORKSPACE_ROOT,
) -> Dict[str, Any]:
    """Extract verified PICO and protocol metadata from PROTOCOL.md, PROJECT.md, and project_state.json."""
    project_root = (workspace_root / "projects").resolve()
    project_dir = (project_root / project_slug).resolve()
    if not project_slug or Path(project_slug).name != project_slug or project_dir.parent != project_root:
        raise ValueError(f"Invalid project slug: {project_slug!r}")
    candidates = [
        project_dir / "PROTOCOL.md",
        project_dir / "protocol" / "PROTOCOL.md",
        project_dir / "PROJECT.md",
    ]
    texts: List[str] = []
    for cand in candidates:
        if cand.is_file():
            texts.append(cand.read_text(encoding="utf-8-sig"))

    state_proj: Dict[str, Any] = {}
    state_path = workspace_root / "data" / "project_state.json"
    if state_path.is_file():
        state_data = json.loads(state_path.read_text(encoding="utf-8-sig"))
        if not isinstance(state_data, dict) or not isinstance(state_data.get("projects"), dict):
            raise ValueError("Invalid project state: expected a projects object")
        state_proj = state_data["projects"].get(project_slug, {})
    if not isinstance(state_proj, dict) or not isinstance(state_proj.get("pico", {}), dict):
        raise ValueError(f"Invalid PICO state for {project_slug}")

    combined = "\n\n".join(texts)
    state_pico = state_proj.get("pico", {})

    pop = None
    exp = None
    comp = None
    out = None
    title = None

    for txt in texts:
        if not pop:
            pop = _extract_field(txt, [
                r"^[ \t]*[-*][ \t]*\*\*P[ \t]*(?:\([^\n)]*\))?:\*\*[ \t]*([^\n]+)",
                r"^[ \t]*(?:[-*][ \t]*)?(?:Population|P)[ \t]*:[ \t]*([^\n]+)",
            ])
        if not exp:
            exp = _extract_field(txt, [
                r"^[ \t]*[-*][ \t]*\*\*(?:I/E|I|E)[ \t]*(?:\([^\n)]*\))?:\*\*[ \t]*([^\n]+)",
                r"^[ \t]*(?:[-*][ \t]*)?(?:Intervention/Exposure|Intervention|Exposure|I/E|I|E)[ \t]*:[ \t]*([^\n]+)",
            ])
        if not comp:
            comp = _extract_field(txt, [
                r"^[ \t]*[-*][ \t]*\*\*C[ \t]*(?:\([^\n)]*\))?:\*\*[ \t]*([^\n]+)",
                r"^[ \t]*(?:[-*][ \t]*)?(?:Comparator|Control|C)[ \t]*:[ \t]*([^\n]+)",
            ])
        if not out:
            out = _extract_field(txt, [
                r"^[ \t]*[-*][ \t]*\*\*O[ \t]*(?:\([^\n)]*\))?:\*\*[ \t]*([^\n]+)",
                r"^[ \t]*(?:[-*][ \t]*)?(?:Outcomes?|O)[ \t]*:[ \t]*([^\n]+)",
            ])
        if not title:
            title = _extract_field(txt, [
                r"(?:PICO\s+Canonical\s+Title|Canonical\s+Title):\*\*\s*\*?\"?([^\n\"*]+)",
                r"^#{1,3}[ \t]+(?:Project:[ \t]*)?(Investigating[ \t]+the[ \t]+effect[ \t]+of[^\n\"*]+)",
            ])

    if not pop and isinstance(state_pico.get("population"), str) and not _is_placeholder(state_pico["population"]):
        pop = state_pico["population"].strip()
    if not exp and isinstance(state_pico.get("intervention_exposure"), str) and not _is_placeholder(state_pico["intervention_exposure"]):
        exp = state_pico["intervention_exposure"].strip()
    if not comp and isinstance(state_pico.get("comparator"), str) and not _is_placeholder(state_pico["comparator"]):
        comp = state_pico["comparator"].strip()
    if not out and isinstance(state_pico.get("outcome"), str) and not _is_placeholder(state_pico["outcome"]):
        out = state_pico["outcome"].strip()
    if not title and isinstance(state_pico.get("title"), str) and not _is_placeholder(state_pico["title"]):
        title = state_pico["title"].strip()

    if not pop or not exp or not out:
        missing = [k for k, v in [("Population (P)", pop), ("Exposure/Intervention (I/E)", exp), ("Outcome (O)", out)] if not v]
        raise ValueError(
            f"🔴 HIÁNYZÓ FORRÁS / PICO ({project_slug}): {', '.join(missing)}. "
            "Nem generálható PROSPERO-tervezet valódi PICO adatok nélkül (P0 #11)."
        )

    if not title:
        title = f"Systematic review of {exp} and {out} in {pop}"

    resolved_type = _detect_review_type(combined + "\n" + title, review_type)

    # Extract review team metadata if explicitly documented; otherwise mark explicit pre-submission TODO
    first_author = _extract_field(combined, [
        r"(?:Lead\s+Author|Lead\s+Reviewer\s*\(R1\)|Vezető\s+Szerző\s*\(R1\)|First\s+Author)[ \t]*:[ \t]*\*{0,2}[ \t]*([^\n*]+)",
    ]) or "TBD_BEFORE_SUBMISSION"
    sms_name = _extract_field(combined, [
        r"(?:Methodological\s+Supervisor(?:\s*\(SMS\))?|Módszertani\s+Szupervízor)[ \t]*:[ \t]*\*{0,2}[ \t]*([^\n*]+)",
    ]) or "TBD_BEFORE_SUBMISSION"
    supervisor = _extract_field(combined, [
        r"(?:Lead\s+PI(?:\s*/\s*Guarantor)?|Translational\s+PI|Principal\s+Investigator)[ \t]*:[ \t]*\*{0,2}[ \t]*([^\n*]+)",
    ]) or "TBD_BEFORE_SUBMISSION"
    prospero_email = _extract_field(combined, [
        r"PROSPERO\s+Account\s+Email[ \t]*:[ \t]*\*{0,2}[ \t]*([^\n*]+)",
    ]) or "TBD_BEFORE_SUBMISSION"

    return {
        "slug": project_slug, "title": title, "review_type": resolved_type,
        "start_date": _extract_field(combined, [r"^[ \t*\-]*(?:Anticipated |Review )?Start Date:[ *\x60]*(\d{4}-\d{2}-\d{2})\b"]),
        "end_date": _extract_field(combined, [r"^[ \t*\-]*(?:Anticipated |Review )?Completion Date:[ *\x60]*(\d{4}-\d{2}-\d{2})\b"]),
        "screen5_value": _format_screen5(resolved_type),
        "population": pop, "exposure": exp, "outcome": out, "comparator": comp,
        "inclusion": state_proj.get("inclusion_criteria"),
        "exclusion": state_proj.get("exclusion_criteria"),
        "first_author": first_author, "sms_name": sms_name,
        "supervisor": supervisor, "prospero_email": prospero_email,
    }


def build_prospero_markdown(meta: Dict[str, Any]) -> str:
    """Fill the registration worksheet with project evidence and mark unanswered fields."""
    pending = "TBD_BEFORE_SUBMISSION"
    return f"""# PROSPERO registration draft — {meta['title']}

Project: {meta['slug']}
Unconfirmed fields require review by the project team.

## Initial screens

- Screen 1: {pending}
- Screen 2: {pending}
- Screen 3: {pending}
- Screen 4: {pending}
- Screen 5: {meta['screen5_value']}
- Screen 6: {pending}

### Section 1: Review Title and Basic Details

#### 1a. Review Title

```text
{meta['title']}
```

#### 1b. Condition or Domain Being Studied

```text
{pending}
```

#### 1c. Rationale for the Review

```text
{pending}
```

#### 1d. Review Objectives

```text
{pending}
```

#### 1e. Keywords

```text
{pending}
```

#### 1f. Country

```text
{pending}
```

### Section 2: Eligibility Criteria

#### 2a. Population

```text
Population: {meta['population']}
Inclusion criteria: {meta['inclusion'] or pending}
Exclusion criteria: {meta['exclusion'] or pending}
```

#### 2b. Intervention(s) or Exposure(s)

```text
{meta['exposure']}
```

#### 2c. Comparator(s) or Control(s)

```text
{meta['comparator'] or pending}
```

#### 2d. Study Design

```text
{pending}
```

#### 2e. Context

```text
{pending}
```

### Section 3: Similar Reviews

#### 3a. Check for Similar Records Already in PROSPERO

```text
{pending}
```

### Section 4: Timeline of the Review

- Anticipated start date: {meta['start_date'] or pending}
- Anticipated completion date: {meta['end_date'] or pending}

### Section 5: Availability of Full Protocol

{pending}

### Section 6: Searching and Screening

#### 6a. Search for Unpublished Studies

```text
{pending}
```

#### 6b. Main Bibliographic Databases

```text
{pending}
```

#### 6c. Search Language Restrictions

```text
{pending}
```

#### 6d. Search Date Restrictions

```text
{pending}
```

#### 6e. Other Methods of Identifying Studies

```text
{pending}
```

#### 6f. Link to Search Strategy

```text
{pending}
```

#### 6g. Selection Process

```text
{pending}
```

### Section 7: Data Collection Process

#### 7a. Data Extraction

```text
{pending}
```

#### 7b. Study Risk of Bias or Quality Assessment

```text
{pending}
```

#### 7c. Reporting Bias Assessment

```text
{pending}
```

#### 7d. Certainty Assessment

```text
{pending}
```

### Section 8: Outcomes to be Analysed

#### 8a. Main Outcomes (Primary Endpoints)

```text
{meta['outcome']}
```

#### 8b. Additional Outcomes (Secondary Endpoints)

```text
{pending}
```

### Section 9: Planned Data Synthesis

#### 9a. Strategy for Data Synthesis (Field 28 — Maximum 400 Words)

```text
{pending}
```

#### 9b. Analysis of Subgroups or Subsets

```text
{pending}
```

### Section 10: Current Review Stage

#### 10a. Review Stage Table (Strict Prospective Gate)

| Review stage | Status |
|---|---|
| Preliminary searches | {pending} |
| Piloting of the study selection process | {pending} |
| Formal screening of search results | {pending} |
| Data extraction | {pending} |
| Risk of bias (quality) assessment | {pending} |
| Data analysis | {pending} |

#### 10b. Current Review Status

```text
{pending}
```

#### 10c. Publication of Review Results

```text
{pending}
```

### Section 11: Review Affiliation, Funding and Peer Review

#### 11a. Review Team Members

```text
First author: {meta['first_author']}
Methodological supervisor: {meta['sms_name']}
Senior clinician: {meta['supervisor']}
Contact: {meta['prospero_email']}
```

#### 11b. Review Affiliation

```text
{pending}
```

#### 11c. Funding Source

```text
{pending}
```

#### 11d. Peer Review

```text
{pending}
```

### Section 12: Additional Information

#### 12a. Additional Information

```text
{pending}
```

#### 12b. Review Conflict of Interest

```text
{pending}
```

#### 12c. Medical Subject Headings (MeSH)

```text
{pending}
```

"""


def compile_prospero_draft(
    project_slug: str,
    output_path: Optional[str] = None,
    review_type: str = "auto",
    workspace_root: Path = WORKSPACE_ROOT,
) -> int:
    """Generate or update the PROSPERO draft file for a given project."""
    project_dir = workspace_root / "projects" / project_slug
    if not project_dir.exists():
        print(f"[-] Error: Project directory not found: {project_dir}")
        return 1

    out_file = Path(output_path) if output_path else (project_dir / "protocol" / "PROSPERO_DRAFT.md")

    print(f"[*] Reading project metadata for: {project_slug}")
    try:
        meta = parse_project_metadata(project_slug, review_type=review_type, workspace_root=workspace_root)
    except (OSError, ValueError) as exc:
        print(f"[-] {exc}", file=sys.stderr)
        return 1

    print(f"[*] Compiling CTM PROSPERO draft (review_type={meta['review_type']})...")
    doc = build_prospero_markdown(meta)

    sources = [project_dir / name for name in ("PROJECT.md", "PROTOCOL.md", "protocol/PROTOCOL.md")]
    sources.append(workspace_root / "data/project_state.json")
    if out_file.resolve() in {source.resolve() for source in sources}:
        print("[-] Output path would overwrite project metadata.", file=sys.stderr)
        return 1
    try:
        out_file.parent.mkdir(parents=True, exist_ok=True)
        with atomic_text_writer(str(out_file)) as stream:
            stream.write(doc)
    except OSError as exc:
        print(f"[-] Cannot publish draft: {exc}", file=sys.stderr)
        return 1
    print(f"[+] Successfully compiled PROSPERO draft to: {out_file}")
    print(f"    - File size: {len(doc):,} characters | {len(doc.splitlines())} lines")
    print(f"    - Standards: CTM v6.0/v6.1 (12 sections prepared for review)")
    print(f"    - Ready for deterministic validation: python src/validate_prospero_draft.py --file \"{out_file}\"")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Compile CTM PROSPERO Registration Draft from project metadata.")
    parser.add_argument("--project", "-p", required=True, help="Project slug in projects/<slug>")
    parser.add_argument("--output", "-o", help="Custom output path for PROSPERO_DRAFT.md")
    parser.add_argument(
        "--review-type",
        choices=["auto", "intervention", "prognostic", "diagnostic", "prevalence"],
        default="auto",
        help="PROSPERO review type (default: auto-detect from PROTOCOL.md / PROJECT.md)",
    )
    args = parser.parse_args()

    sys.exit(compile_prospero_draft(args.project, args.output, review_type=args.review_type))


if __name__ == "__main__":
    main()
