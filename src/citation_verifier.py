#!/usr/bin/env python3
"""
citation_verifier.py — PMID Hallucination & Claim Integrity Guard
==================================================================
GP3 Medical Research Pipeline — Gate 8 (Citation Integrity)

Reads markdown file(s), extracts all [PMID: XXXXXXXX] references, and
verifies each against the PubMed E-utilities API:
  - PMID exists (and has non-empty metadata)
  - Author family name matches (plain, italic, or bold citations)
  - Year matches
  - Optional (--check-claims / --strict-claims): verifies adjacent effect sizes
    (aOR/OR/HR/RR) and pediatric/sepsis scope claims against PubMed abstracts

Usage:
    python src/citation_verifier.py PROTOCOL.md
    python src/citation_verifier.py --project <slug> --check-claims --json-out projects/<slug>/protocol/citation_audit_all.json
    python src/citation_verifier.py --dir projects/<slug> --check-claims

Exit codes:
    0 = All citations verified (and claims verified if --strict-claims)
    1 = One or more citation mismatches / PMIDs not found (or claim warnings under --strict-claims)
"""

import argparse
import glob
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console

configure_utf8_console()

# ─── PubMed E-utilities (no API key required for <=3 req/sec) ──────────────────
EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
EFETCH_URL = f"{EUTILS_BASE}/efetch.fcgi"
ESUMMARY_URL = f"{EUTILS_BASE}/esummary.fcgi"
USER_AGENT = "GP3-CitationVerifier/2.0"

NON_AUTHOR_TOKENS = {
    "pmid", "table", "figure", "fig", "phase", "gate", "section", "grade",
    "phoenix", "protocol", "cohort", "study", "meta", "review", "pediatrics",
    "lancet", "cochrane", "journal", "crit", "care", "med", "emerg", "bmc",
    "plos", "jama", "nejm", "bmj", "arch", "dis", "child", "adolesc",
    "health", "respir", "int", "west", "europe", "swiss", "shock", "open",
    "ann", "clin", "infect", "paediatr", "pediatr", "neonatol", "front",
    "surviving", "sepsis", "campaign", "guidelines", "consensus", "criteria",
    "triage", "score", "tier", "outcome", "population", "exposure", "comparator",
    "primary", "secondary", "january", "february", "march", "april", "may",
    "june", "july", "august", "september", "october", "november", "december",
}


def _strip_accents(text: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(ch)
    )


def _sha256_file(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ─── Extraction ───────────────────────────────────────────────────────────────

def _extract_local_window(line: str, match: re.Match, before: int = 140, after: int = 120) -> str:
    """Slice a local window around a PMID match without crossing adjacent PMID tokens."""
    win_start = max(0, match.start() - before)
    win_end = min(len(line), match.end() + after)

    pmid_pat = re.compile(r'\[?PMID:\s*\d+\]?', re.IGNORECASE)
    for other in pmid_pat.finditer(line):
        if other.start() == match.start():
            continue
        if other.end() <= match.start() and other.end() > win_start:
            win_start = other.end()
        elif other.start() >= match.end() and other.start() < win_end:
            win_end = other.start()
    return line[win_start:win_end]


def _extract_claimed_author_and_year(window: str, fallback_line: str) -> tuple[str | None, str | None]:
    et_al_pat = re.compile(
        r'[*_]*([A-ZÁÉÍÓÖŐÚÜŰ][A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű\-]+)\s+et\s+al\.?'
    )
    author_year_pat = re.compile(
        r'[*_]*([A-ZÁÉÍÓÖŐÚÜŰ][A-Za-zÁÉÍÓÖŐÚÜŰáéíóöőúüű\-]+)\s*(?:,\s*|\()((?:19|20)\d{2})\)?'
    )
    year_pat = re.compile(r'\b((?:19|20)\d{2})\b')

    def _valid_author(name: str) -> bool:
        norm = _strip_accents(name).lower()
        return len(norm) >= 2 and norm not in NON_AUTHOR_TOKENS

    authors: list[str] = [a for a in et_al_pat.findall(window) if _valid_author(a)]
    years: list[str] = []

    for a, y in author_year_pat.findall(window):
        if _valid_author(a):
            if not authors:
                authors.append(a)
            years.append(y)

    if not years:
        years = year_pat.findall(window)

    # Fallback to full line only when there is a single PMID on the line
    if not authors:
        authors = [a for a in et_al_pat.findall(fallback_line) if _valid_author(a)]
    if not years:
        years = year_pat.findall(fallback_line)

    return (authors[-1] if authors else None), (years[-1] if years else None)


def extract_pmid_contexts(filepath: str, *, source: bytes | None = None) -> list[dict]:
    """
    Extract all [PMID: XXXXXXXX] occurrences from a markdown file,
    along with surrounding context, author/year, effect-size claims, and scopes.
    """
    if source is None:
        with open(filepath, "rb") as f:
            source = f.read()
    lines = source.decode("utf-8-sig", errors="replace").splitlines()

    results: list[dict] = []
    pmid_pattern = re.compile(r'\[?PMID:\s*(\d+)\]?', re.IGNORECASE)
    effect_pattern = re.compile(r'(?:aOR|OR|HR|RR)\s*[:=]\s*(\d+(?:[.,]\d+)?)(?!\w)', re.IGNORECASE)

    for i, line in enumerate(lines, start=1):
        matches = list(pmid_pattern.finditer(line))
        single_pmid_line = len(matches) == 1
        for m in matches:
            pmid = m.group(1)
            author_win = _extract_local_window(line, m, before=140, after=40)
            claim_win = _extract_local_window(line, m, before=160, after=120)
            fallback = line if single_pmid_line else author_win

            claimed_author, claimed_year = _extract_claimed_author_and_year(author_win, fallback)

            raw_effects = effect_pattern.findall(claim_win)
            claimed_effects = []
            for eff in raw_effects:
                norm_eff = eff.replace(",", ".")
                if norm_eff not in claimed_effects:
                    claimed_effects.append(norm_eff)

            scope_text = (line if single_pmid_line else claim_win).lower()
            claimed_scopes = []
            if re.search(r'(pediatric|paediatric|gyermek|child|infant|neonat|picu)', scope_text):
                claimed_scopes.append("pediatric")
            if re.search(r'(sepsis|septic|szepszis|szeptik)', scope_text):
                claimed_scopes.append("sepsis")

            results.append({
                "pmid": pmid,
                "filepath": os.path.normpath(filepath),
                "line_number": i,
                "line_text": line.strip(),
                "claimed_year": claimed_year,
                "claimed_author": claimed_author,
                "claimed_effects": claimed_effects,
                "claimed_scopes": claimed_scopes,
            })

    return results


def discover_project_markdown_files(directory: str) -> list[str]:
    """Collect protocol/phase/manuscript markdown files in a directory, excluding archives & generated reports."""
    patterns = [
        os.path.join(directory, "PROTOCOL.md"),
        os.path.join(directory, "PHASE_*.md"),
        os.path.join(directory, "protocol", "*.md"),
        os.path.join(directory, "manuscript", "*.md"),
        os.path.join(directory, "*.md"),
    ]
    seen: set[str] = set()
    files: list[str] = []
    for pat in patterns:
        for path in sorted(glob.glob(pat)):
            norm = os.path.normpath(path)
            if norm in seen or not os.path.isfile(norm):
                continue
            rel = os.path.relpath(norm, directory)
            rel_lower = rel.lower()
            base_lower = os.path.basename(norm).lower()
            if any(part in rel_lower.split(os.sep)[:-1] for part in ("graphify-out",)) or \
               any("archive" in part or "broken" in part for part in rel_lower.split(os.sep)[:-1]):
                continue
            if base_lower.startswith("prisma_traice") or base_lower.startswith("archive_reason"):
                continue
            seen.add(norm)
            files.append(norm)
    return files


# ─── PubMed Lookup ────────────────────────────────────────────────────────────

class PubMedUnavailable(RuntimeError):
    """PubMed did not provide an interpretable lookup result."""


def fetch_pubmed_summary(pmid: str) -> dict | None:
    """Query PubMed ESummary for a single PMID. Returns summary dict or None if missing/empty."""
    params = urllib.parse.urlencode({
        "db": "pubmed",
        "id": pmid,
        "retmode": "json",
        "rettype": "abstract",
    })
    url = f"{ESUMMARY_URL}?{params}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        result = data["result"]
        uids = result["uids"]
        if not isinstance(uids, list):
            raise ValueError("missing UID list")
        rec = result.get(pmid)
        if not uids or (isinstance(rec, dict) and rec.get("error") == "cannot get document summary"):
            return None
        if not isinstance(rec, dict) or not isinstance(rec.get("title"), str) or not rec["title"].strip():
            raise ValueError("incomplete record")
        return rec
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise PubMedUnavailable(f"PubMed lookup unavailable for PMID {pmid}: {exc}") from exc


def fetch_pubmed_abstracts(pmids: list[str], delay: float = 0.35) -> dict[str, str]:
    """Fetch abstract text for PMIDs in batches of 20 via PubMed efetch XML."""
    unique_pmids = list(dict.fromkeys(pmids))
    abstracts: dict[str, str] = {}
    batch_size = 20
    for idx in range(0, len(unique_pmids), batch_size):
        batch = unique_pmids[idx:idx + batch_size]
        if idx > 0 and delay > 0:
            time.sleep(delay)
        params = urllib.parse.urlencode({
            "db": "pubmed",
            "retmode": "xml",
            "id": ",".join(batch),
        })
        url = f"{EFETCH_URL}?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as resp:
                xml_bytes = resp.read()
            root = ET.fromstring(xml_bytes)
            for art in root.findall(".//PubmedArticle"):
                pmid = art.findtext(".//MedlineCitation/PMID") or art.findtext(".//PMID")
                if not pmid:
                    continue
                abs_parts = ["".join(el.itertext()) for el in art.findall(".//AbstractText")]
                abstracts[pmid.strip()] = " ".join(abs_parts).strip()
        except Exception:
            continue
    return abstracts


def _effect_present_in_text(eff: str, text: str) -> bool:
    # Compare complete numeric tokens; rounding can equate distinct estimates.
    target = Decimal(eff.replace(",", "."))
    return any(Decimal(token.replace(",", ".")) == target
               for token in re.findall(r"(?<![\w.])\d+(?:[.,]\d+)?(?!\w)", text))


def check_claim_alignment(ctx: dict, pubmed_meta: dict, abstract_text: str) -> list[str]:
    """Compare adjacent effect-size and population/disease scope claims against PubMed title/abstract."""
    warnings: list[str] = []
    line_text = ctx.get("line_text", "")
    if "[full-text verified]" in line_text.lower():
        return warnings

    combined = f"{pubmed_meta.get('title', '')} {abstract_text}".strip()
    if (ctx.get("claimed_effects") or ctx.get("claimed_scopes")) and not abstract_text.strip():
        return ["No PubMed abstract available for the stated claim"]

    for eff in ctx.get("claimed_effects", []):
        if not _effect_present_in_text(eff, abstract_text):
            warnings.append(
                f"Effect size '{eff}' not found in PubMed abstract "
                "(verify full text or check for citation conflation)"
            )

    scopes = ctx.get("claimed_scopes", [])
    if "sepsis" in scopes:
        if not re.search(
            r'\b(sepsis|septic|bacterem\w*|bacteraem\w*|infection\w*|meningit\w*|endotox\w*)\b',
            combined,
            re.IGNORECASE,
        ):
            warnings.append(
                "Scope warning: citation context claims sepsis, but PubMed title/abstract "
                "does not mention sepsis or infection"
            )

    if "pediatric" in scopes:
        has_adult = bool(re.search(r'\badults?\b', combined, re.IGNORECASE))
        has_ped = bool(re.search(
            r'\b(pediatric\w*|paediatric\w*|child\w*|infants?|neonat\w*|newborn\w*|adolescen\w*|picu|nicu)\b',
            combined,
            re.IGNORECASE,
        ))
        if has_adult and not has_ped:
            warnings.append(
                "Scope warning: citation context claims pediatric population, but PubMed title/abstract "
                "describes adults without pediatric terms"
            )

    return warnings


def verify_citation(
    ctx: dict,
    delay: float,
    verbose: bool,
    summary_cache: dict[str, dict | None | PubMedUnavailable] | None = None,
    abstracts_map: dict[str, str] | None = None,
    check_claims: bool = False,
    strict_claims: bool = False,
) -> dict:
    """
    Verify one PMID context against PubMed metadata (and optionally abstract claims).
    """
    pmid = ctx["pmid"]
    if summary_cache is not None and pmid in summary_cache:
        summary = summary_cache[pmid]
    else:
        if delay > 0:
            time.sleep(delay)
        try:
            summary = fetch_pubmed_summary(pmid)
        except PubMedUnavailable as exc:
            summary = exc
        if summary_cache is not None:
            summary_cache[pmid] = summary

    result = {
        "pmid": pmid,
        "filepath": ctx.get("filepath", ""),
        "line": ctx["line_number"],
        "status": None,
        "pubmed": {},
        "mismatches": [],
        "claim_warnings": [],
        "line_text": ctx["line_text"],
    }

    if isinstance(summary, PubMedUnavailable):
        result["status"] = "UNAVAILABLE"
        result["mismatches"].append(str(summary))
        return result
    if summary is None:
        result["status"] = "NOT_FOUND"
        result["mismatches"].append(f"PMID {pmid} does not exist or has empty metadata in PubMed")
        return result

    pub_year = summary.get("pubdate", "")[:4]
    pub_journal = summary.get("source", "")
    pub_title = summary.get("title", "")
    authors = summary.get("authors", [])
    first_author_family = authors[0].get("name", "").split(" ")[0] if authors else ""

    result["pubmed"] = {
        "year": pub_year,
        "journal": pub_journal,
        "title": pub_title,
        "first_author": first_author_family,
    }

    if ctx.get("claimed_year") and pub_year and ctx["claimed_year"] != pub_year:
        result["mismatches"].append(
            f"Year mismatch: claimed {ctx['claimed_year']}, PubMed says {pub_year}"
        )

    if ctx.get("claimed_author"):
        c_auth = _strip_accents(ctx["claimed_author"]).lower()
        p_auth = _strip_accents(first_author_family).lower()
        if not p_auth or (c_auth not in p_auth and p_auth not in c_auth):
            result["mismatches"].append(
                f"Author mismatch: claimed '{ctx['claimed_author']}', "
                f"PubMed first author is '{first_author_family}'"
            )

    if check_claims or strict_claims:
        abs_text = (abstracts_map or {}).get(pmid, "")
        warnings = check_claim_alignment(ctx, result["pubmed"], abs_text)
        result["claim_warnings"].extend(warnings)
        if strict_claims and warnings:
            result["mismatches"].extend(warnings)

    result["status"] = "MISMATCH" if result["mismatches"] else "OK"
    return result


# ─── Report ───────────────────────────────────────────────────────────────────

def summarize_results(results: list[dict]) -> dict:
    """Aggregate unique PMID verdicts using worst-case severity across occurrences."""
    rank = {"OK": 0, "MISMATCH": 1, "UNAVAILABLE": 2, "NOT_FOUND": 3}
    per_pmid: dict[str, dict] = {}
    claim_warning_count = 0

    for r in results:
        claim_warning_count += len(r.get("claim_warnings", []))
        pmid = r["pmid"]
        if pmid not in per_pmid or rank.get(r["status"], 0) > rank.get(per_pmid[pmid]["status"], 0):
            per_pmid[pmid] = r

    ok = [r for r in per_pmid.values() if r["status"] == "OK"]
    missing = [r for r in per_pmid.values() if r["status"] == "NOT_FOUND"]
    mismatch = [r for r in per_pmid.values() if r["status"] == "MISMATCH"]
    return {
        "unique_count": len(per_pmid),
        "ok": ok,
        "missing": missing,
        "unavailable": [r for r in per_pmid.values() if r["status"] == "UNAVAILABLE"],
        "mismatch": mismatch,
        "claim_warning_count": claim_warning_count,
    }


def print_report(results: list[dict], target_label: str) -> int:
    """Print formatted verification report. Returns exit code."""
    summary = summarize_results(results)
    ok_occ = [r for r in results if r["status"] == "OK"]
    missing_occ = [r for r in results if r["status"] == "NOT_FOUND"]
    mismatch_occ = [r for r in results if r["status"] == "MISMATCH"]
    warn_occ = [r for r in results if r.get("claim_warnings")]

    print(f"\n{'='*70}")
    print(f"  GP3 Citation Verifier — {target_label}")
    print(f"{'='*70}")
    print(f"  PMIDs checked : {summary['unique_count']} ({len(results)} occurrence(s))")
    print(f"  ✅ Verified   : {len(summary['ok'])}")
    print(f"  ❌ Not Found  : {len(summary['missing'])}")
    print(f"  ⚠️  Mismatched : {len(summary['mismatch'])}")
    if warn_occ:
        print(f"  🔎 Claim Warns: {summary['claim_warning_count']}")
    print(f"{'='*70}\n")

    for r in summary["unavailable"]:
        print(f"Lookup unavailable: {r['filepath']}:{r['line']} — {r['mismatches'][0]}")
    if missing_occ:
        print("── ❌ NON-EXISTENT PMIDs (Potential Hallucinations) ──────────────────")
        for r in missing_occ:
            loc = f"{r['filepath']}:{r['line']}" if r.get("filepath") else f"Line {r['line']:>4}"
            print(f"  {loc}  PMID {r['pmid']}")
            print(f"           Context: {r['line_text'][:100]}")
        print()

    if mismatch_occ:
        print("── ⚠️  METADATA MISMATCHES ────────────────────────────────────────────")
        for r in mismatch_occ:
            loc = f"{r['filepath']}:{r['line']}" if r.get("filepath") else f"Line {r['line']:>4}"
            print(f"  {loc}  PMID {r['pmid']}")
            for m in r["mismatches"]:
                print(f"           ⚠️  {m}")
            print(f"           PubMed title : {r['pubmed'].get('title','')[:80]}")
            print(
                f"           PubMed author: {r['pubmed'].get('first_author','')}, "
                f"{r['pubmed'].get('year','')} | {r['pubmed'].get('journal','')}"
            )
        print()

    if warn_occ:
        print("── 🔎 CLAIM / ABSTRACT ALIGNMENT WARNINGS ─────────────────────────────")
        for r in warn_occ:
            loc = f"{r['filepath']}:{r['line']}" if r.get("filepath") else f"Line {r['line']:>4}"
            print(f"  {loc}  PMID {r['pmid']} ({r['pubmed'].get('first_author','')}, {r['pubmed'].get('year','')})")
            for w in r["claim_warnings"]:
                print(f"           🔎 {w}")
        print()

    if summary["ok"]:
        print("── ✅ VERIFIED CITATIONS ────────────────────────────────────────────")
        for r in summary["ok"]:
            print(
                f"  PMID {r['pmid']:>10}  {r['pubmed'].get('first_author','')}, "
                f"{r['pubmed'].get('year','')} — {r['pubmed'].get('journal','')}"
            )
        print()

    if results and all(r["status"] == "OK" for r in results):
        print("✅  GATE 8 PASSED — All citations verified. No hallucinations detected.\n")
        return 0
    total_issues = len(summary["missing"]) + len(summary["mismatch"]) + len(summary["unavailable"])
    print(f"❌  GATE 8 FAILED — {total_issues} citation issue(s) found. Correct before PROSPERO submission.\n")
    return 1


def _sources_unchanged(paths, digests):
    for path in paths:
        try:
            if digests.get(path) == _sha256_file(path):
                continue
        except OSError:
            pass
        print(f"Unverified source revision: {path}", file=sys.stderr)
        return False
    return True


def write_json_receipt(json_out: str, files_scanned: list[str], results: list[dict], exit_code: int,
                       *, scanned_hashes: dict[str, str] | None = None) -> int:
    """Publish the digest of the bytes actually parsed, even if the file later changes."""
    scanned_hashes = scanned_hashes or {}
    complete = bool(files_scanned and results) and all(r["status"] == "OK" for r in results)
    exit_code = exit_code or int(not complete or not _sources_unchanged(files_scanned, scanned_hashes))
    summary = summarize_results(results)
    payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "files_scanned": [
            {"path": os.path.abspath(p), "sha256": scanned_hashes.get(p)}
            for p in files_scanned
        ],
        "pmids_checked": summary["unique_count"],
        "occurrences_checked": len(results),
        "verified": len(summary["ok"]),
        "not_found": len(summary["missing"]),
        "unavailable": len(summary["unavailable"]),
        "mismatched": len(summary["mismatch"]),
        "claim_warnings": summary["claim_warning_count"],
        "status": "PASSED" if exit_code == 0 else "FAILED",
        "results": results,
    }
    os.makedirs(os.path.dirname(os.path.abspath(json_out)), exist_ok=True)
    pending = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=os.path.dirname(os.path.abspath(json_out)),
                                         delete=False) as f:
            pending = f.name
            json.dump(payload, f, indent=2, ensure_ascii=False)
        os.replace(pending, json_out)
    finally:
        if pending and os.path.exists(pending):
            os.unlink(pending)
    return exit_code


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="GP3 Citation Verifier — verify [PMID: XXXXXXXX] and claims against PubMed"
    )
    parser.add_argument("filepath", nargs="?", help="Path to a .md file to verify")
    parser.add_argument("--dir", dest="directory", help="Directory containing markdown files to scan")
    parser.add_argument("--project", "-p", help="Project slug under projects/<slug>")
    parser.add_argument(
        "--delay", type=float, default=0.35,
        help="Seconds between PubMed requests (default: 0.35, safe for <=3 req/sec)"
    )
    parser.add_argument("--verbose", action="store_true", help="Show all details")
    parser.add_argument(
        "--check-claims", action="store_true",
        help="Fetch PubMed abstracts and check adjacent effect sizes and scope claims"
    )
    parser.add_argument(
        "--strict-claims", action="store_true",
        help="Treat abstract claim/scope mismatches as Gate 8 failures (exit code 1)"
    )
    parser.add_argument("--json-out", help="Write structured JSON audit receipt with file SHA-256 hashes")
    args = parser.parse_args()

    configure_utf8_console()

    files_to_scan: list[str] = []
    if args.project:
        proj_dir = os.path.join(WORKSPACE_ROOT, "projects", args.project)
        if not os.path.isdir(proj_dir):
            print(f"ERROR: Project directory not found: {proj_dir}", file=sys.stderr)
            sys.exit(1)
        files_to_scan = discover_project_markdown_files(proj_dir)
        target_label = f"project:{args.project}"
    elif args.directory:
        if not os.path.isdir(args.directory):
            print(f"ERROR: Directory not found: {args.directory}", file=sys.stderr)
            sys.exit(1)
        files_to_scan = discover_project_markdown_files(args.directory)
        target_label = args.directory
    elif args.filepath:
        if not os.path.isfile(args.filepath):
            print(f"ERROR: File not found: {args.filepath}", file=sys.stderr)
            sys.exit(1)
        files_to_scan = [os.path.normpath(args.filepath)]
        target_label = args.filepath
    else:
        parser.error("Provide a filepath, --dir <path>, or --project <slug>.")

    print(f"\nScanning {len(files_to_scan)} file(s): {target_label}")
    citations: list[dict] = []
    scanned_hashes = {}
    for fpath in files_to_scan:
        with open(fpath, "rb") as f:
            source = f.read()
        scanned_hashes[fpath] = hashlib.sha256(source).hexdigest()
        citations.extend(extract_pmid_contexts(fpath, source=source))

    if not citations:
        print("No [PMID: XXXXXXXX] references found.")
        if args.json_out:
            write_json_receipt(args.json_out, files_to_scan, [], 1, scanned_hashes=scanned_hashes)
        sys.exit(1)

    unique_pmids = list(dict.fromkeys(c["pmid"] for c in citations))
    print(f"Found {len(unique_pmids)} unique PMID(s) across {len(citations)} occurrence(s). Verifying against PubMed...\n")

    abstracts_map: dict[str, str] = {}
    if args.check_claims or args.strict_claims:
        abstracts_map = fetch_pubmed_abstracts(unique_pmids, delay=args.delay)

    summary_cache: dict[str, dict | None | PubMedUnavailable] = {}
    results: list[dict] = []
    for i, ctx in enumerate(citations, start=1):
        cached = ctx["pmid"] in summary_cache
        if not cached:
            print(f"  Checking PMID {ctx['pmid']}...", end=" ", flush=True)
        r = verify_citation(
            ctx,
            args.delay,
            args.verbose,
            summary_cache=summary_cache,
            abstracts_map=abstracts_map,
            check_claims=args.check_claims,
            strict_claims=args.strict_claims,
        )
        if not cached:
            icon = "✅" if r["status"] == "OK" else ("❌" if r["status"] == "NOT_FOUND" else "⚠️")
            print(icon)
        results.append(r)

    exit_code = int(any(r["status"] != "OK" for r in results))
    if args.json_out:
        exit_code = write_json_receipt(args.json_out, files_to_scan, results, exit_code, scanned_hashes=scanned_hashes)
        print(f"JSON audit receipt saved: {args.json_out}")
    elif not _sources_unchanged(files_to_scan, scanned_hashes):
        exit_code = 1
    if exit_code and all(r["status"] == "OK" for r in results):
        print("GATE 8 FAILED: the source revision changed during verification.")
    else:
        print_report(results, target_label)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
