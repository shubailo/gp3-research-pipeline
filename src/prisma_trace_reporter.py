#!/usr/bin/env python3
"""
prisma_trace_reporter.py — PRISMA-trAIce Compliance Engine (v2)
===============================================================
GP3 Medical Research Pipeline — AI Transparency Reporter

Generates a PRISMA-trAIce declaration table from a PROTOCOL.md or manuscript file.
Enforces P0 Rule #11: never fabricates past-tense human verification ("performed",
"completed", "Kappa reported") for screening, extraction, RoB, or GRADE stages
when run in protocol planning mode (--stage protocol, default) or when physical
screening/extraction artifacts do not exist on disk (--stage completed).

Usage:
    python src/prisma_trace_reporter.py PROTOCOL.md
    python src/prisma_trace_reporter.py PROTOCOL.md --stage protocol --output PRISMA_trAIce_REPORT.md
    python src/prisma_trace_reporter.py PROTOCOL.md --stage completed --project-dir projects/<slug>
"""

import argparse
import csv
import json
import math
import shutil
import tempfile
from pathlib import Path
from zipfile import BadZipFile
from contextlib import closing
from xml.etree.ElementTree import ParseError
import os
import re
import sys
from datetime import datetime

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console

configure_utf8_console()

# ─── Stage Detection Patterns ─────────────────────────────────────────────────

STAGE_PATTERNS = {
    "PICO Formulation": {
        "phase_group": "protocol",
        "patterns": [r"PICO", r"PEO", r"CoCoPop", r"PIRD", r"Population.*Intervention", r"research.?sage", r"Investigating the effect"],
        "ai_role": "PICO architecture generation and PICO Title Formula derivation",
        "human_verification": "Lead researcher reviewed and confirmed PICO elements",
        "planned_ai_role": "PICO architecture generation and PICO Title Formula derivation",
        "planned_human_verification": "Lead researcher reviewed and confirmed PICO elements",
    },
    "Suffering Narrative": {
        "phase_group": "protocol",
        "patterns": [r"Suffering", r"Szenvedés", r"patient.*suffer", r"family.*burden", r"clinical hope"],
        "ai_role": "Drafting initial Suffering Narrative (patient morbidities, family burden, clinical hope)",
        "human_verification": "Principal investigator reviewed clinical accuracy",
        "planned_ai_role": "Drafting initial Suffering Narrative (patient morbidities, family burden, clinical hope)",
        "planned_human_verification": "Principal investigator reviewed clinical accuracy",
    },
    "Literature Search": {
        "phase_group": "protocol",
        "patterns": [r"PubMed", r"EMBASE", r"Cochrane", r"search.?string", r"3-Step", r"Boolean", r"keresőkulcs"],
        "ai_role": "3-Step Search Key construction (precedent extraction, AI validation, domain ordering)",
        "human_verification": "Lead researcher and information specialist validated syntax and pilot PubMed counts",
        "planned_ai_role": "3-Step Search Key construction (precedent extraction, AI validation, domain ordering)",
        "planned_human_verification": "Lead researcher and information specialist validated protocol syntax; formal multi-database export pending PROSPERO registration",
    },
    "Title & Abstract Screening": {
        "phase_group": "execution",
        "patterns": [r"screen", r"szűrés", r"PRISMA", r"inclusion.*criteria", r"exclusion.*criteria", r"screen_literature"],
        "ai_role": "Hybrid NLP / PICO-filter ranking via ai_screener.py and screen_literature.py",
        "human_verification": "Two independent reviewers completed dual blinded Title/Abstract screening with Cohen's Kappa",
        "planned_ai_role": "Planned: Hybrid NLP / PICO-filter ranking assistance during Title/Abstract screening",
        "planned_human_verification": "Planned: Two independent reviewers will perform blinded dual screening and calculate Cohen's Kappa",
    },
    "Full-Text Assessment": {
        "phase_group": "execution",
        "patterns": [r"full.?text", r"teljes\s+szöveg", r"eligib", r"PRISMA.*flow", r"included.*studi"],
        "ai_role": "AI assistance in structuring eligibility rationale for borderline full-text records",
        "human_verification": "Two independent reviewers completed full-text eligibility assessment; conflicts resolved by consensus",
        "planned_ai_role": "Planned: AI assistance in checking full-text eligibility criteria against protocol",
        "planned_human_verification": "Planned: Two independent reviewers will assess all full texts and resolve conflicts by consensus",
    },
    "Risk of Bias Assessment": {
        "phase_group": "execution",
        "patterns": [r"Risk of Bias", r"Torzításkockázat", r"RoB 2", r"ROBINS", r"QUIPS", r"QUADAS", r"NOS", r"Newcastle"],
        "ai_role": "AI-assisted mapping of study characteristics to validated RoB domains (draft only)",
        "human_verification": "Two independent reviewers completed all RoB assessments with verbatim justification",
        "planned_ai_role": "Planned: AI-assisted preliminary mapping of study methods to RoB domains",
        "planned_human_verification": "Planned: Two independent reviewers will score all RoB domains independently",
    },
    "Data Extraction": {
        "phase_group": "execution",
        "patterns": [r"data.*extract", r"adatkinyer", r"Confounder Matrix", r"effect size", r"\ba?OR\b", r"\bHR\b", r"\bRR\b"],
        "ai_role": "Full-text provenance extraction into Template v9 with verbatim page/table quotes",
        "human_verification": "All numerical data independently verified against primary PDFs by human reviewers",
        "planned_ai_role": "Planned: Full-text provenance extraction template preparation (Template v9) under P0 Rule #10",
        "planned_human_verification": "Planned: Two reviewers will independently extract and cross-check all numerical values against primary full texts",
    },
    "Statistical Synthesis": {
        "phase_group": "execution",
        "patterns": [r"meta.?analys", r"random.?effects", r"I\^?2", r"heterogeneity", r"forest.?plot", r"pooled", r"RVE", r"Robust Variance"],
        "ai_role": "Statistical plan execution support (R metafor / robumeta RVE scripts)",
        "human_verification": "Biostatistician verified all analytical models and forest plots in R/RevMan",
        "planned_ai_role": "Planned: Statistical synthesis plan design (REML, RVE CR2, subgroup pre-specification)",
        "planned_human_verification": "Planned: Biostatistician will verify all analytical models and execute pooling in R/RevMan",
    },
    "GRADE Assessment": {
        "phase_group": "execution",
        "patterns": [r"GRADE", r"certainty of evidence", r"Summary of Findings", r"SoF"],
        "ai_role": "GRADE domain mapping and Summary of Findings table preparation",
        "human_verification": "Two reviewers independently rated all GRADE domains; final certainty by consensus",
        "planned_ai_role": "Planned: GRADE domain template mapping for Summary of Findings table",
        "planned_human_verification": "Planned: Two reviewers will independently rate all GRADE certainty domains by consensus",
    },
    "Protocol Writing": {
        "phase_group": "protocol",
        "patterns": [r"PROTOCOL", r"PROSPERO", r"protocol.*registr", r"pre.?registr"],
        "ai_role": "Protocol drafting using GP3 research pipeline and deterministic compliance linters",
        "human_verification": "Lead researcher and clinical/methodological supervisors reviewed protocol sections prior to PROSPERO registration",
        "planned_ai_role": "Protocol drafting using GP3 research pipeline and deterministic compliance linters",
        "planned_human_verification": "Lead researcher and clinical/methodological supervisors reviewed protocol sections prior to PROSPERO registration",
    },
}

AI_TOOL_INFO = {
    "name": "Antigravity GP3 Medical Research Pipeline",
    "version": "Runtime version requires author confirmation",
    "provider": "Actual provider requires author confirmation",
    "pipeline": "GP3 Multi-Agent Medical Research Pipeline v2.0",
    "scripts": "literature_search.py, citation_verifier.py, validate_protocol.py, check_phase_gate.py",
}


# ─── Evidence & Detection ─────────────────────────────────────────────────────

def _screening_row(record):
    if not isinstance(record, dict):
        return False
    fields = {str(k).strip().casefold(): v for k, v in record.items()}
    identified = any(fields.get(k) for k in ("pmid", "doi", "record_id", "title", "id"))
    decisions = ("final_decision", "screening_status", "decision", "r1_decision", "r2_decision")
    allowed = {"INCLUDE", "INCLUDED", "EXCLUDE", "EXCLUDED", "UNSURE", "MAYBE", "UNSURE_FULLTEXT"}
    return identified and any(str(fields.get(k, "")).strip().upper() in allowed for k in decisions)


def _has_screening(path):
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return any(_screening_row(r) for r in csv.DictReader(stream))
    if path.suffix.lower() == ".json":
        with path.open(encoding="utf-8-sig") as stream:
            obj = json.load(stream)
        if isinstance(obj, list):
            return any(map(_screening_row, obj))
        if isinstance(obj, dict):
            return any(_screening_row(r) for key in ("records", "included", "excluded", "unsure")
                       for r in (obj.get(key) or []) if isinstance(obj.get(key), list))
        return False
    import openpyxl
    with closing(openpyxl.load_workbook(path, read_only=True, data_only=True)) as wb:
        for sheet in wb:
            rows = sheet.values
            headers = next(rows, ())
            if any(_screening_row(dict(zip(headers, row))) for row in rows):
                return True
    return False


def _has_extraction(path):
    if path.suffix.lower() == ".md":
        text = path.read_text(encoding="utf-8-sig")
        # A dossier needs a source identifier, a location and an actual numeric extraction.
        return all(re.search(pattern, text, re.I) for pattern in (
            r"(?:PMID\s*[:#]?\s*\d+|10\.\d{4,9}/\S+)",
            r"\b(?:table|page|táblázat|oldal)\s*[.:#]?\s*\d+",
            r"\b(?:n|events|mean|sd|a?or|hr|rr)\s*[:=]\s*\d+",
        ))
    import openpyxl
    with closing(openpyxl.load_workbook(path, read_only=True, data_only=True)) as wb:
        for sheet in wb:
            if sheet.title not in ("ORs - RRs", "ORs and RRs", "Mean Difference", "Simple mean", "Ratio",
                                   "Before-After", "Diagnostic test", "Correlations", "Regression coefficient"):
                continue
            start = 3 if sheet.title == "Diagnostic test" else 12
            for row in sheet.iter_rows(min_row=4, values_only=True):
                if len(row) > start and row[0] and row[2] and any(
                    type(v) in (int, float) and math.isfinite(v) for v in row[start:]
                ):
                    return True
    return False


def verify_completed_evidence(project_dir: str) -> tuple[bool, list[str]]:
    """Check for identifiable decision and extraction rows, without attesting human review."""
    project = Path(project_dir).resolve()
    if not project.is_dir():
        return False, [f"Project directory does not exist: {project}"]
    roots = [project]
    if project.parent == (Path(WORKSPACE_ROOT) / "projects").resolve():
        results = Path(WORKSPACE_ROOT) / "results" / project.name
        if results.is_dir():
            roots.append(results)
    screening = extraction = False
    for folder in roots:
        for current, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d != "graphify-out" and "archive" not in d.lower()]
            for name in files:
                path = Path(current) / name
                if name.startswith("~") or not path.resolve().is_relative_to(folder):
                    continue
                low = name.lower()
                try:
                    if not screening and path.suffix.lower() in (".csv", ".xlsx", ".json") and any(
                        k in low for k in ("screen", "decision", "adjudication", "conflict", "rayyan")
                    ):
                        screening = _has_screening(path)
                    if not extraction and ((low.endswith(".xlsx") and any(
                        k in low for k in ("extract", "ctm", "template"))) or
                        (low.endswith(".md") and "study_dossiers" in path.parts)):
                        extraction = _has_extraction(path)
                except (OSError, ValueError, TypeError, KeyError, BadZipFile, ParseError, csv.Error):
                    continue
                if screening and extraction:
                    return True, []
    missing = []
    if not screening:
        missing.append("Missing identifiable title/abstract screening decisions")
    if not extraction:
        missing.append("Missing populated extraction rows or sourced numeric study dossiers")
    return False, missing


def detect_stages(content: str) -> list[str]:
    detected = []
    for stage, info in STAGE_PATTERNS.items():
        for pattern in info["patterns"]:
            if re.search(pattern, content, re.IGNORECASE):
                detected.append(stage)
                break
    return detected


def extract_title(content: str) -> str:
    m = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
    if m:
        return m.group(1).strip()
    m = re.search(r'(?:Title|title):\s*\*?(.+?)\*?\n', content)
    if m:
        return m.group(1).strip()
    return "Systematic Review / Meta-Analysis"


def extract_pico_title(content: str) -> str | None:
    m = re.search(r'Investigating the effect of (.+)', content, re.IGNORECASE)
    if m:
        return "Investigating the effect of " + m.group(1).strip()[:120]
    return None


# ─── Report Generation ────────────────────────────────────────────────────────

GENERATED_REPORT = re.compile(
    r"\n---\s*\n+## PRISMA-trAIce Declaration\n.*?^> \*Generated by .prisma_trace_reporter\.py.*?\*[^\S\n]*\n?",
    re.DOTALL | re.MULTILINE,
)


def generate_prisma_trace(
    filepath: str,
    stage: str = "protocol",
    project_dir: str | None = None,
) -> str:
    """
    Generate the PRISMA-trAIce declaration.
    In stage='protocol', execution stages (screening, RoB, extraction, synthesis, GRADE)
    are strictly labeled '⏳ Planned (Not yet executed)'.
    In stage='completed', verifies physical screening/extraction files exist on disk.
    """
    if stage not in {"protocol", "completed"}:
        raise ValueError(f"Unknown reporting stage: {stage}")
    resolved_dir = project_dir or os.path.dirname(os.path.abspath(filepath))
    if stage == "completed":
        ok, missing = verify_completed_evidence(resolved_dir)
        if not ok:
            raise RuntimeError(
                "P0 #11 VIOLATION: Cannot generate '--stage completed' PRISMA-trAIce report without "
                f"physical artifacts on disk ({'; '.join(missing)}). Use '--stage protocol' for protocols."
            )

    with open(filepath, encoding="utf-8", errors="replace") as f:
        content = f.read()

    content = GENERATED_REPORT.sub("", content)
    title = extract_title(content)
    pico_title = extract_pico_title(content)
    detected = detect_stages(content)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "",
        "---",
        "",
        "## PRISMA-trAIce Declaration",
        "> *Transparent Reporting of Artificial Intelligence in Comprehensive Evidence-synthesis*",
        f"> Standard: PRISMA-trAIce 2025 draft | Mode: `{stage}` | Generated: {now}",
        "",
        "### A. AI Tool Identification",
        "",
        "| Field | Value |",
        "|-------|-------|",
        f"| **AI Tool** | {AI_TOOL_INFO['name']} |",
        f"| **Version / Session** | {AI_TOOL_INFO['version']} |",
        f"| **Provider** | {AI_TOOL_INFO['provider']} |",
        f"| **Pipeline** | {AI_TOOL_INFO['pipeline']} |",
        f"| **Supporting Scripts** | {AI_TOOL_INFO['scripts']} |",
        f"| **Reporting Scope** | {'Protocol Planning Stage (Execution Pending)' if stage == 'protocol' else 'Review-stage reporting (screening and extraction records present)'} |",
        f"| **Review Title** | {title} |",
    ]

    if pico_title:
        lines.append(f"| **PICO-Derived Title** | {pico_title} |")

    lines += [
        "",
        "### B. AI Usage by Review Stage",
        "",
        "| Review Stage | AI Role | Human Verification | Stage Status |",
        "|---|---|---|:---:|",
    ]

    for stage_name, info in STAGE_PATTERNS.items():
        is_detected = stage_name in detected
        if not is_detected:
            lines.append(f"| {stage_name} | *(Not detected in document)* | N/A | ⬜ N/A |")
            continue

        if stage == "protocol":
            if info["phase_group"] == "protocol":
                lines.append(
                    f"| **{stage_name}** | {info['planned_ai_role']} | Researcher confirmation pending | Documented in protocol |"
                )
            else:
                lines.append(
                    f"| **{stage_name}** | {info['planned_ai_role']} | {info['planned_human_verification']} | ⏳ Planned (Not yet executed) |"
                )
        else:
            status = ("Populated records found" if stage_name in ("Title & Abstract Screening", "Data Extraction")
                      else "Mentioned in document")
            lines.append(f"| **{stage_name}** | Actual AI use requires confirmation | Human verification unconfirmed | {status} |")

    scope_note = " (Protocol scope; execution stages pending)" if stage == "protocol" else ""
    lines += [
        "",
        "### C. Human Oversight Statement",
        "",
        "> **MANDATORY DECLARATION (PRISMA-trAIce Item 7):**",
        "> All AI-generated content in this review is treated as a *draft* requiring human verification.",
        "> No AI output is accepted without independent expert review.",
        "> Final decisions on inclusion, data extraction, RoB assessment, and interpretation",
        "> belong exclusively to human researchers.",
        "> AI tools assist, and do not replace, human judgment.",
        "",
        "### D. Reproducibility Statement",
        "",
        "> Authors should identify the archived prompts, review decisions and versioned inputs",
        "> before making a reproducibility or data-availability declaration.",
        "> The GP3 pipeline scripts used for validation and synthesis are version-controlled in `src/`.",
        "",
        "### E. PRISMA-trAIce Checklist Summary",
        "",
        "| Item | Requirement | Status |",
        "|------|-------------|--------|",
        "| 1 | Configured tool listed | Runtime version pending |",
        "| 2 | Candidate stages identified from document text | Author confirmation pending |",
        f"| 3 | AI role at each stage described{scope_note} | {'Pending confirmation'} |",
        f"| 4 | Human verification at each stage described{scope_note} | {'Pending confirmation'} |",
        "| 5 | Human-in-the-loop statement included | ✅ |",
        "| 6 | Reproducibility statement included | ✅ |",
        f"| 7 | Final decisions attributed to human researchers{scope_note} | {'Pending confirmation'} |",
        "| 8 | Prompt/log availability | Author confirmation pending |",
        "",
        f"> *Generated by `prisma_trace_reporter.py` v2 (GP3 Pipeline, mode={stage}) on {now}*",
        "",
    ]

    return "\n".join(lines)


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GP3 PRISMA-trAIce Reporter v2 — generates honest AI transparency declaration"
    )
    parser.add_argument("filepath", help="Path to PROTOCOL.md or other markdown file")
    parser.add_argument(
        "--stage", choices=["protocol", "completed"], default="protocol",
        help="Reporting stage: 'protocol' (default, labels screening/extraction as Planned) or 'completed' (verifies artifacts exist)"
    )
    parser.add_argument(
        "--project-dir", default=None,
        help="Project directory to check for physical screening/extraction artifacts in --stage completed mode"
    )
    parser.add_argument(
        "--output", "-o", default=None,
        help="Output file path (default: prints to stdout)"
    )
    parser.add_argument(
        "--append", action="store_true",
        help="Append PRISMA-trAIce section to the source file instead of a new file"
    )
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not os.path.isfile(args.filepath):
        print(f"ERROR: File not found: {args.filepath}", file=sys.stderr)
        sys.exit(1)

    print(f"\nGenerating PRISMA-trAIce declaration ({args.stage} mode) for: {args.filepath}")
    try:
        report = generate_prisma_trace(args.filepath, stage=args.stage, project_dir=args.project_dir)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.append:
        path = Path(args.filepath)
        original = path.read_text(encoding="utf-8")
        body = GENERATED_REPORT.sub("", original)
        updated = body + ("" if body.endswith("\n") else "\n") + report
        tmp_path = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
                tmp_path = tmp.name
                tmp.write(updated)
                tmp.flush()
                os.fsync(tmp.fileno())
            shutil.copymode(path, tmp_path)
            os.replace(tmp_path, path)
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)
        print(f"✅ PRISMA-trAIce section appended to: {args.filepath}")
    elif args.output:
        os.makedirs(os.path.dirname(args.output) if os.path.dirname(args.output) else ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write("# PRISMA-trAIce Report\n")
            f.write(f"**Source File:** `{args.filepath}`  \n")
            f.write(f"**Mode:** `{args.stage}`  \n")
            f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  \n")
            f.write(report)
        print(f"✅ PRISMA-trAIce report saved to: {args.output}")
    else:
        print(report)


if __name__ == "__main__":
    main()
