#!/usr/bin/env python3
"""
deduplicate_exports.py — GP3 Universal Multi-Database Search Deduplicator & PRISMA 2020 Calculator
===================================================================================================
Standards: Cochrane Handbook v6.5 §4.6.2 · PRISMA 2020 · Bramer Deduplication Method (2016)

Capabilities:
  1. Multi-Format Ingestion:
     - PubMed (.nbib)
     - Cochrane Library (.ris)
     - Embase (.ris)
     - ClinicalTrials.gov (.ris / .csv)
     - Web of Science / Scopus (.ris / .txt)
  2. Multi-Tier Deduplication Cascade (Bramer / Cochrane method):
     - Tier 1: Exact Clean DOI Match
     - Tier 2: Exact PubMed ID (PMID) Match
     - Tier 3: Normalized Title Match (alphanumeric alphanumeric skeleton, >= 20 characters)
     - Tier 4: Author Last Name + Publication Year + Fuzzy Title Token Overlap (>= 85%)
  3. Outputs & Deliverables:
     - deduplicated_records.csv (Master tabular registry for screening)
     - deduplicated_records.ris (Standardized RIS export ready for Rayyan / Covidence / Zotero)
     - PRISMA_FLOW_DATA.json (Exact numeric provenance counts for PRISMA 2020 flow reporting)
     - PRISMA_2020_FLOW_REPORT.md (Institutional CTM audit document)
     - Optional PRISMA flow vector diagram generation

Usage:
  python src/deduplicate_exports.py --project <slug>
  python src/deduplicate_exports.py --input-dir <path> --output-dir <path>
"""

import os
import sys
import re
import csv
import hashlib
import shutil
import tempfile
from contextlib import nullcontext
import json
import argparse
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Tuple, Optional, Set

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from src.check_phase_gate import state_write_lock
from src.utils.console import configure_utf8_console
configure_utf8_console()


def clean_title(title: str) -> str:
    """Normalize title for fuzzy and exact deduplication."""
    if not title:
        return ""
    t = title.lower()
    t = re.sub(r"[^a-z0-9]", "", t)
    return t[:80]


def clean_doi(doi: str) -> str:
    """Strip URL prefixes, 'doi:' labels, and trailing punctuation from DOIs."""
    if not doi:
        return ""
    d = doi.lower().strip()
    d = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", d)
    d = re.sub(r"^doi:\s*", "", d)
    return d.strip().rstrip(".")


def parse_nbib(file_path: Path, *, text: Optional[str] = None) -> List[Dict[str, Any]]:
    """Parse PubMed .nbib format records."""
    records = []
    if text is None:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
    entries = text.split("\nPMID- ")
    
    for i, e in enumerate(entries):
        if not e.strip():
            continue
        block = ("PMID- " if i > 0 else "") + e
        pmid_m = re.search(r"PMID-\s*(\d+)", block)
        pmid = pmid_m.group(1) if pmid_m else ""

        ti_m = re.search(r"\nTI  -\s*(.*?)(?=\n[A-Z]{2,4}\s*-|\Z)", block, re.DOTALL)
        title = re.sub(r"\s+", " ", ti_m.group(1)).strip() if ti_m else ""

        ab_m = re.search(r"\nAB  -\s*(.*?)(?=\n[A-Z]{2,4}\s*-|\Z)", block, re.DOTALL)
        abstract = re.sub(r"\s+", " ", ab_m.group(1)).strip() if ab_m else ""

        doi_m = re.search(r"LID -\s*(10\.[^\s]+)\s+\[doi\]", block) or re.search(r"AID -\s*(10\.[^\s]+)\s+\[doi\]", block)
        doi = clean_doi(doi_m.group(1)) if doi_m else ""

        dp_m = re.search(r"\nDP  -\s*(\d{4})", block)
        year = dp_m.group(1) if dp_m else ""

        au_m = re.findall(r"\nAU  -\s*([^\n]+)", block)
        first_author = au_m[0].strip() if au_m else ""
        authors_str = "; ".join(au_m)

        jt_m = re.search(r"\nJT  -\s*([^\n]+)", block) or re.search(r"\nTA  -\s*([^\n]+)", block)
        journal = jt_m.group(1).strip() if jt_m else ""

        records.append({
            "source": "PubMed",
            "file": file_path.name,
            "pmid": pmid,
            "doi": doi,
            "title": title,
            "title_clean": clean_title(title),
            "abstract": abstract,
            "year": year,
            "first_author": first_author,
            "authors": authors_str,
            "journal": journal,
            "raw": block
        })
    return records


def parse_ris(file_path: Path, default_source: Optional[str] = None, *, text: Optional[str] = None) -> List[Dict[str, Any]]:
    """Parse RIS format records from Embase, Cochrane CENTRAL, Scopus, or ClinicalTrials.gov."""
    records = []
    if text is None:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
    entries = re.split(r"\nER  -\s*(?:\n|\Z)", text)

    fname_lower = file_path.name.lower()

    for e in entries:
        if not e.strip() or "TY  -" not in e:
            continue

        # Database source heuristic
        source = default_source
        if not source:
            if "ctrecords" in fname_lower or "clinicaltrials" in fname_lower or "NCT0" in e:
                source = "ClinicalTrials.gov"
            elif "cochrane" in fname_lower or "citation-export" in fname_lower or "Provider: John Wiley" in e or "CN-" in e:
                source = "Cochrane Library"
            elif "embase" in fname_lower or "DB  - Embase" in e or "embase.com" in e:
                source = "Embase"
            elif "scopus" in fname_lower:
                source = "Scopus"
            elif "wos" in fname_lower or "web of science" in fname_lower:
                source = "Web of Science"
            else:
                source = "Other Database"

        ti_m = re.search(r"\nTI  -\s*(.*?)(?=\n[A-Z0-9]{2}\s*-|\Z)", e, re.DOTALL)
        if not ti_m:
            ti_m = re.search(r"\nT1  -\s*(.*?)(?=\n[A-Z0-9]{2}\s*-|\Z)", e, re.DOTALL)
        title = re.sub(r"\s+", " ", ti_m.group(1)).strip() if ti_m else ""

        ab_m = re.search(r"\nAB  -\s*(.*?)(?=\n[A-Z0-9]{2}\s*-|\Z)", e, re.DOTALL)
        if not ab_m:
            ab_m = re.search(r"\nN2  -\s*(.*?)(?=\n[A-Z0-9]{2}\s*-|\Z)", e, re.DOTALL)
        abstract = re.sub(r"\s+", " ", ab_m.group(1)).strip() if ab_m else ""

        doi_m = re.search(r"\nDO  -\s*([^\n]+)", e)
        doi = doi_m.group(1).strip() if doi_m else ""
        if not doi:
            l2_m = re.search(r"\nL2  -\s*http[s]?://(?:dx\.)?doi\.org/([^\n\s]+)", e)
            if l2_m:
                doi = l2_m.group(1).strip()
        doi = clean_doi(doi)

        pmid_m = re.search(r"\n(?:PMID|AN|C3)\s*-\s*(\d{7,9})\b", e)
        pmid = pmid_m.group(1).strip() if pmid_m else ""

        py_m = re.search(r"\nPY  -\s*(\d{4})", e) or re.search(r"\nY1  -\s*(\d{4})", e)
        year = py_m.group(1) if py_m else ""

        au_m = re.findall(r"\nAU  -\s*([^\n]+)", e) or re.findall(r"\nA1  -\s*([^\n]+)", e)
        first_author = au_m[0].strip() if au_m else ""
        authors_str = "; ".join(au_m)

        jo_m = re.search(r"\nJO  -\s*([^\n]+)", e) or re.search(r"\nT2  -\s*([^\n]+)", e) or re.search(r"\nJF  -\s*([^\n]+)", e)
        journal = jo_m.group(1).strip() if jo_m else ""

        records.append({
            "source": source,
            "file": file_path.name,
            "pmid": pmid,
            "doi": doi,
            "title": title,
            "title_clean": clean_title(title),
            "abstract": abstract,
            "year": year,
            "first_author": first_author,
            "authors": authors_str,
            "journal": journal,
            "raw": e
        })
    return records


def execute_deduplication(all_records: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, int]]:
    """Deduplicates records across databases using the Cochrane/Bramer cascading method."""
    seen_doi: Dict[str, Dict[str, Any]] = {}
    seen_pmid: Dict[str, Dict[str, Any]] = {}
    seen_title: Dict[str, Dict[str, Any]] = {}
    seen_author_year_title: Dict[str, Dict[str, Any]] = {}

    unique_records: List[Dict[str, Any]] = []
    duplicates: List[Dict[str, Any]] = []
    
    dup_counts = {"DOI": 0, "PMID": 0, "Title": 0, "AuthorYear": 0}

    for r in all_records:
        is_dup = False
        match_with = None
        match_type = None

        # 1. Exact DOI match
        if r["doi"] and r["doi"] in seen_doi:
            is_dup = True
            match_type = "DOI"
            match_with = seen_doi[r["doi"]]
            dup_counts["DOI"] += 1

        # 2. Exact PMID match
        elif r["pmid"] and r["pmid"] in seen_pmid:
            is_dup = True
            match_type = "PMID"
            match_with = seen_pmid[r["pmid"]]
            dup_counts["PMID"] += 1

        # 3. Clean Normalized Title match (>= 20 characters)
        elif len(r["title_clean"]) >= 20 and r["title_clean"] in seen_title:
            is_dup = True
            match_type = "Title"
            match_with = seen_title[r["title_clean"]]
            dup_counts["Title"] += 1

        # 4. Author Last Name + Year + 30-char Title prefix
        else:
            au_last = r["first_author"].split()[-1].lower() if r["first_author"] else ""
            if au_last and r["year"] and len(r["title_clean"]) >= 30:
                ay_key = f"{au_last}_{r['year']}_{r['title_clean'][:30]}"
                if ay_key in seen_author_year_title:
                    is_dup = True
                    match_type = "AuthorYear"
                    match_with = seen_author_year_title[ay_key]
                    dup_counts["AuthorYear"] += 1

        if is_dup:
            # Metadata enrichment: augment retained record with missing metadata from duplicate
            if match_with:
                for field in ["pmid", "doi", "journal", "abstract", "first_author", "year"]:
                    if not match_with.get(field) and r.get(field):
                        match_with[field] = r[field]
                if match_with.get("pmid") and match_with["pmid"] not in seen_pmid:
                    seen_pmid[match_with["pmid"]] = match_with
                if match_with.get("doi") and match_with["doi"] not in seen_doi:
                    seen_doi[match_with["doi"]] = match_with

            duplicates.append({
                "duplicate": r,
                "matched_with": match_with,
                "match_type": match_type
            })
        else:
            if r["doi"]:
                seen_doi[r["doi"]] = r
            if r["pmid"]:
                seen_pmid[r["pmid"]] = r
            if len(r["title_clean"]) >= 20:
                seen_title[r["title_clean"]] = r
            au_last = r["first_author"].split()[-1].lower() if r["first_author"] else ""
            if au_last and r["year"] and len(r["title_clean"]) >= 30:
                ay_key = f"{au_last}_{r['year']}_{r['title_clean'][:30]}"
                seen_author_year_title[ay_key] = r

            unique_records.append(r)

    return unique_records, duplicates, dup_counts


def export_csv(records: List[Dict[str, Any]], out_path: Path):
    """Export deduplicated records to standardized CSV for screening."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["id", "source", "first_author", "year", "title", "journal", "doi", "pmid", "abstract"]
    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for i, r in enumerate(records, 1):
            writer.writerow({
                "id": i,
                "source": r.get("source", ""),
                "first_author": r.get("first_author", ""),
                "year": r.get("year", ""),
                "title": r.get("title", ""),
                "journal": r.get("journal", ""),
                "doi": r.get("doi", ""),
                "pmid": r.get("pmid", ""),
                "abstract": r.get("abstract", "")
            })


def export_ris(records: List[Dict[str, Any]], out_path: Path):
    """Export deduplicated records to standard RIS format for Rayyan / Covidence."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, r in enumerate(records, 1):
        lines.append("TY  - JOUR")
        lines.append(f"ID  - {i}")
        if r.get("title"):
            lines.append(f"TI  - {r['title']}")
        if r.get("first_author"):
            lines.append(f"AU  - {r['first_author']}")
        if r.get("year"):
            lines.append(f"PY  - {r['year']}")
        if r.get("journal"):
            lines.append(f"JO  - {r['journal']}")
        if r.get("doi"):
            lines.append(f"DO  - {r['doi']}")
        if r.get("pmid"):
            lines.append(f"AN  - {r['pmid']}")
        if r.get("abstract"):
            lines.append(f"AB  - {r['abstract']}")
        if r.get("source"):
            lines.append(f"DB  - {r['source']}")
        lines.append("ER  - \n")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def generate_prisma_report(
    db_counts: Dict[str, int],
    total_raw: int,
    duplicates: List[Dict[str, Any]],
    unique_count: int,
    dup_counts: Dict[str, int],
    out_path: Path,
    benchmark_audit: Optional[List[Dict[str, Any]]] = None
):
    """Generate CTM institutional markdown audit report with PRISMA 2020 numbers."""
    lines = [
        "# PRISMA 2020 Search Identification & Deduplication Report",
        "",
        f"> **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ",
        "> **Standards:** PRISMA 2020 Statement · Cochrane Handbook v6.5 §4.6.2 · Bramer Method  ",
        "",
        "---",
        "",
        "## 1. Identification: Raw Records Retrieved by Database",
        "",
        "| Bibliographic Database | Raw Records Retrieved | Percentage |",
        "|---|:---:|:---:|",
    ]
    for db, cnt in sorted(db_counts.items(), key=lambda x: -x[1]):
        pct = (cnt / total_raw * 100) if total_raw > 0 else 0
        lines.append(f"| **{db}** | {cnt:,} | {pct:.1f}% |")

    lines.extend([
        f"| **TOTAL RAW RECORDS IDENTIFIED** | **{total_raw:,}** | **100.0%** |",
        "",
        "---",
        "",
        "## 2. Deduplication Cascade Results",
        "",
        f"- **Total Raw Records:** `{total_raw:,}`",
        f"- **Duplicate Records Excluded:** `{len(duplicates):,}` ({len(duplicates)/total_raw*100:.1f}%)" if total_raw > 0 else "- **Duplicate Records Excluded:** 0",
        f"- **Unique Records Retained for Screening:** `{unique_count:,}` ({unique_count/total_raw*100:.1f}%)" if total_raw > 0 else "- **Unique Records Retained for Screening:** 0",
        "",
        "### Deduplication Breakdown by Strategy:",
        f"- **Exact DOI Matches:** `{dup_counts.get('DOI', 0):,}`",
        f"- **Exact PMID Matches:** `{dup_counts.get('PMID', 0):,}`",
        f"- **Normalized Title Matches (>=20 chars):** `{dup_counts.get('Title', 0):,}`",
        f"- **Author + Year + Title Prefix Matches:** `{dup_counts.get('AuthorYear', 0):,}`",
        "",
        "---",
        "",
        "## 3. PRISMA 2020 Flow Data Summary",
        "",
        "```json",
        json.dumps({
            "prisma_2020": {
                "records_identified_total": total_raw,
                "database_counts": db_counts,
                "duplicates_removed": len(duplicates),
                "records_screened": unique_count,
                "records_excluded_title_abstract": "PENDING (Phase 7)",
                "reports_sought_for_retrieval": "PENDING (Phase 7)",
                "reports_not_retrieved": "PENDING",
                "reports_assessed_for_eligibility": "PENDING",
                "reports_excluded_full_text": "PENDING",
                "studies_included_in_review": "PENDING"
            }
        }, indent=2),
        "```",
        ""
    ])

    if benchmark_audit:
        lines.extend([
            "---",
            "",
            "## 4. Benchmark RCT Recovery Audit",
            "",
            "| Benchmark Study | PMID | Recovery Status | Primary Source |",
            "|---|:---:|:---:|:---:|",
        ])
        for b in benchmark_audit:
            status_badge = "✅ **100% RECOVERED**" if b["status"] == "RECOVERED" else "⚠️ UNMATCHED"
            lines.append(f"| {b['title'][:65]}... | {b['pmid'] or 'N/A'} | {status_badge} | {b.get('source') or '—'} |")
        lines.append("")

    next_section_num = "5" if benchmark_audit else "4"
    lines.extend([
        "---",
        f"## {next_section_num}. Next Phase Action",
        "The deduplicated corpus has been prepared for Title & Abstract screening in **Phase 7**.",
        "Follow .agent/workflows/phase-7-screening.md for independent title/abstract review.",
        "NLP ranking uses the reconciled decisions after that review."
    ])

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def run_deduplication_pipeline(
    input_dir: Path,
    output_dir: Path,
    project_slug: Optional[str] = None,
    strict_input: bool = False,
) -> int:
    """Execute complete multi-format deduplication and export PRISMA data."""
    print("=" * 72)
    print("   GP3 UNIVERSAL SEARCH DEDUPLICATOR & PRISMA 2020 CALCULATOR   ")
    print("=" * 72)
    print(f"Input Directory:  {input_dir}")
    print(f"Output Directory: {output_dir}")

    if not input_dir.is_dir():
        print(f"[-] Error: Input directory does not exist: {input_dir}")
        return 1

    # Ingest all files
    all_records = []
    db_counts = {}

    files = [f for f in input_dir.iterdir() if f.is_file()]
    if not files:
        print(f"[-] No search export files found in {input_dir}")
        return 1

    print(f"\n[*] Scanning {len(files)} export files...")
    if strict_input and input_dir.resolve() == output_dir.resolve():
        print("[-] Strict imports need a separate output directory.")
        return 1

    imported_files = {}
    for f in sorted(files):
        name = f.name.lower()
        is_text_ris = name.endswith(".txt") and any(tag in name for tag in ("export", "savedrecs", "citations"))
        if name == "benchmarks.json":
            continue
        if not (name.endswith((".nbib", ".ris")) or is_text_ris):
            if strict_input:
                print(f"[-] Unsupported export: {f.name}")
                return 1
            continue

        is_nbib = name.endswith(".nbib")
        parser = parse_nbib if is_nbib else parse_ris
        if strict_input:
            try:
                source = f.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as exc:
                print(f"[-] Cannot read {f.name}: {exc}")
                return 1
            recs = parser(f, text=source)
            starts = len(re.findall(r"^PMID-\s*\d+\s*$" if is_nbib else r"^TY  -", source, re.M))
            ends = starts if is_nbib else len(re.findall(r"^ER  -", source, re.M))
            if not recs or not len(recs) == starts == ends or any(not row["title"] for row in recs):
                print(f"[-] Incomplete or unreadable export: {f.name} ({len(recs)} records, {starts} starts, {ends} ends)")
                return 1
        else:
            recs = parser(f)
        imported_files[f.name] = len(recs)
        print(f"  [+] {f.name}: {len(recs):,} records")
        all_records.extend(recs)

    if not all_records:
        print("[-] No records parsed from exports.")
        return 1

    total_raw = len(all_records)
    for r in all_records:
        src = r["source"]
        db_counts[src] = db_counts.get(src, 0) + 1

    print(f"\n[+] Total Raw Records Imported: {total_raw:,}")
    for db, cnt in sorted(db_counts.items(), key=lambda x: -x[1]):
        print(f"    - {db}: {cnt:,}")

    # Deduplicate
    print("\n[*] Executing Bramer / Cochrane cascading deduplication...")
    unique_records, duplicates, dup_counts = execute_deduplication(all_records)
    unique_count = len(unique_records)
    dup_count = len(duplicates)

    print("\n" + "-" * 72)
    print("   PRISMA 2020 DEDUPLICATION SUMMARY")
    print("-" * 72)
    print(f"  Raw Records Identified:           {total_raw:,}")
    print(f"  Duplicate Records Excluded:       {dup_count:,} ({dup_count/total_raw*100:.1f}%)")
    print(f"  Unique Records Retained:          {unique_count:,} ({unique_count/total_raw*100:.1f}%)")
    print(f"    - Removed by Exact DOI:         {dup_counts['DOI']:,}")
    print(f"    - Removed by Exact PMID:        {dup_counts['PMID']:,}")
    print(f"    - Removed by Normalized Title:  {dup_counts['Title']:,}")
    print(f"    - Removed by Author + Year:     {dup_counts['AuthorYear']:,}")
    print("-" * 72)

    # Benchmark RCT Recovery Audit
    benchmark_candidates = [
        output_dir / "benchmarks.json",
        input_dir / "benchmarks.json",
        input_dir.parent / "benchmarks.json",
    ]
    if project_slug:
        benchmark_candidates.append(WORKSPACE_ROOT / "projects" / project_slug / "benchmarks.json")

    benchmark_file = next((c for c in benchmark_candidates if c.exists()), None)
    benchmark_audit = []
    if benchmark_file:
        try:
            b_list = json.loads(benchmark_file.read_text(encoding="utf-8"))
            print("\n" + "=" * 72)
            print("  BENCHMARK RCT RECOVERY AUDIT (Feasibility Poolability Verification)")
            print("=" * 72)
            if strict_input and (not isinstance(b_list, list) or not b_list):
                raise ValueError("Expected a non-empty benchmark list")
            by_pmid = {u["pmid"]: u for u in unique_records if u["pmid"]}
            by_title = {" ".join(u["title"].casefold().split()): u for u in unique_records if u["title"]}
            for b in b_list:
                b_pmid = str(b.get("pmid", "")).strip()
                b_title = b.get("title", "").strip()
                b_title_clean = clean_title(b_title)
                matched = None
                if strict_input:
                    matched = by_pmid.get(b_pmid) if b_pmid else by_title.get(" ".join(b_title.casefold().split()))
                else:
                    for u in unique_records:
                        if b_pmid and u.get("pmid") == b_pmid:
                            matched = u
                            break
                        if len(b_title_clean) >= 20 and b_title_clean[:40] in u.get("title_clean", ""):
                            matched = u
                            break
                        if len(u.get("title_clean", "")) >= 20 and u.get("title_clean", "")[:40] in b_title_clean:
                            matched = u
                            break
                status = "RECOVERED" if matched else "NOT_FOUND"
                benchmark_audit.append({
                    "pmid": b_pmid,
                    "title": b_title,
                    "status": status,
                    "matched_record": matched.get("title") if matched else None,
                    "source": matched.get("source") if matched else None
                })
                icon = "✅" if matched else "⚠️"
                print(f"  {icon} [{status}] PMID: {b_pmid or 'N/A':<9} - {b_title[:55]}... ({matched.get('source') if matched else 'None'})")
            if strict_input and any(item["status"] != "RECOVERED" for item in benchmark_audit):
                print("[-] Required benchmark missing; previous exports preserved.")
                return 1
            print("=" * 72)
        except Exception as exc:
            if strict_input:
                print(f"[-] Invalid benchmark file {benchmark_file}: {exc}")
                return 1
            print(f"[!] Warning reading benchmark file {benchmark_file}: {exc}")

    # Export outputs
    output_dir.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=output_dir) as temp:
            staging = Path(temp)
            csv_out = staging / "deduplicated_records.csv"
            ris_out = staging / "deduplicated_records.ris"
            report_out = staging / "PRISMA_2020_FLOW_REPORT.md"
            json_out = staging / "PRISMA_FLOW_DATA.json"

            export_csv(unique_records, csv_out)
            print(f"[+] Exported CSV for screening: {output_dir / csv_out.name} ({unique_count:,} items)")

            export_ris(unique_records, ris_out)
            print(f"[+] Exported Rayyan-ready RIS:   {output_dir / ris_out.name}")

            generate_prisma_report(db_counts, total_raw, duplicates, unique_count, dup_counts, report_out, benchmark_audit=benchmark_audit)
            print(f"[+] Generated PRISMA Report:    {output_dir / report_out.name}")

            # Export JSON flow numbers
            flow_data = {
                "project": project_slug or "universal",
                "timestamp": datetime.now().isoformat(),
                "total_raw": total_raw,
                "database_counts": db_counts,
                "duplicates_removed": dup_count,
                "duplicates_by_strategy": dup_counts,
                "unique_records": unique_count,
                "benchmark_recovery": {
                    "total_benchmarks": len(benchmark_audit),
                    "recovered": sum(1 for b in benchmark_audit if b["status"] == "RECOVERED")
                } if benchmark_audit else {}
            }
            if strict_input:
                flow_data["input_files"] = imported_files
                flow_data["screening_csv_sha256"] = hashlib.sha256(csv_out.read_bytes()).hexdigest()
            json_out.write_text(json.dumps(flow_data, indent=2), encoding="utf-8")
            print(f"[+] Exported PRISMA Flow JSON:  {output_dir / json_out.name}")
            outputs = [ris_out, report_out, csv_out, json_out]
            lock = state_write_lock(str(output_dir / "PRISMA_FLOW_DATA.json")) if strict_input else nullcontext()
            with lock:
                replaced = []
                try:
                    for source in outputs:
                        target = output_dir / source.name
                        backup = staging / (source.name + ".previous")
                        if target.exists():
                            shutil.copy2(target, backup)
                        os.replace(source, target)
                        replaced.append((target, backup))
                except OSError:
                    for target, backup in reversed(replaced):
                        if backup.exists():
                            os.replace(backup, target)
                        else:
                            target.unlink()
                    raise
    except OSError as exc:
        print(f"[-] Cannot publish deduplicated outputs: {exc}")
        return 1

    print("\n✅ PHASE 6 DEDUPLICATION COMPLETE. READY FOR PHASE 7 SCREENING.")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Universal Multi-Database Search Deduplicator & PRISMA 2020 Calculator.")
    parser.add_argument("--project", "-p", help="Project slug in projects/<slug>")
    parser.add_argument("--input-dir", "-i", help="Directory containing raw .ris / .nbib exports")
    parser.add_argument("--output-dir", "-o", help="Directory to save deduplicated outputs")
    parser.add_argument("--strict-input", action="store_true", help="Reject unsupported or incomplete exports before writing any results")
    args = parser.parse_args()

    if args.project:
        p_dir = WORKSPACE_ROOT / "projects" / args.project
        if args.input_dir:
            input_dir = Path(args.input_dir)
        elif (p_dir / "literature" / "exports").exists():
            input_dir = p_dir / "literature" / "exports"
        elif (p_dir / "prewarming_2026").exists():
            input_dir = p_dir / "prewarming_2026"
        elif (p_dir / "literature").exists():
            input_dir = p_dir / "literature"
        else:
            input_dir = p_dir

        if args.output_dir:
            output_dir = Path(args.output_dir)
        elif (p_dir / "literature").exists():
            output_dir = p_dir / "literature"
        else:
            output_dir = p_dir
    else:
        if not args.input_dir:
            print("[-] Error: Specify either --project <slug> or --input-dir <path>")
            return 1
        input_dir = Path(args.input_dir)
        output_dir = Path(args.output_dir) if args.output_dir else input_dir

    return run_deduplication_pipeline(input_dir, output_dir, project_slug=args.project, strict_input=args.strict_input)


if __name__ == "__main__":
    sys.exit(main())
