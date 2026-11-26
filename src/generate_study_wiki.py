#!/usr/bin/env python3
"""
generate_study_wiki.py — GP3 Study Wiki Dossier Generator
=========================================================
Generates human- and AI-readable Markdown dossiers for each study/cohort
between raw PDFs and the structured extraction template.

Standard: PRISMA 2020 · Cochrane Handbook v6.5 · CTM BoostR
Project: neonatal_antibiotics (Pilot on 97 cohorts)
"""

import argparse
import hashlib
import io
from pathlib import Path
import tempfile
from html import escape
import os
import sys
import json
import re
import urllib.request
import urllib.parse
import pandas as pd

# Ensure workspace root is in sys.path
WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from src.check_phase_gate import atomic_text_writer, state_write_lock
from src.utils.console import configure_utf8_console
configure_utf8_console()


def _clean(val, fallback="NR"):
    """Convert pandas nan / 'nan' / 'NaN' strings to a readable fallback."""
    s = str(val).strip()
    if s.lower() in ("nan", "none", "", "<na>"):
        return fallback
    return re.sub(r"^([0-9]+)\.0$", r"\1", s)


PROJECT_SLUG = "neonatal_antibiotics"
EXCEL_PATH = os.path.join(WORKSPACE_DIR, "results", PROJECT_SLUG, "Data_Extraction_Template_Neonatal_ABX.xlsx")
SCREENING_XLSX = os.path.join(WORKSPACE_DIR, "results", PROJECT_SLUG, "full_screening_review.xlsx")
OUTPUT_DIR = os.path.join(WORKSPACE_DIR, "data", "wiki", PROJECT_SLUG, "studies")

# Cache for online PubMed PMID lookups
SEED_PMIDS = {
    "10.1159/000505853": "33022683",  # Polin 2020
    "10.3390/antibiotics15030308": "41892467",  # Capone 2026
    "10.1542/peds.2024-066367": "39999320",  # Paul 2025
    "10.1186/s13052-015-0117-7": "25887621",  # Tzialla 2015
    "10.1002/14651858.cd005251.pub2": "16235397",  # Inglis 2005
    "10.3109/14767058.2016.1171312": "27094535",  # Illia 2017
}

def _doi(value):
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", _clean(value, "").casefold())


def lookup_pmid(doi: str, title: str, author: str, year: str, *, doi_to_scr=None, title_to_scr=None, cache=None) -> tuple[str, str]:
    """Use an unambiguous identifier and keep an unresolved title independent of the lookup."""
    doi = _doi(doi)
    title = _clean(title, "")
    cache = dict(SEED_PMIDS) if cache is None else cache
    rows = (doi_to_scr or {}).get(doi, []) if doi else []
    if not rows and title:
        rows = (title_to_scr or {}).get(re.sub(r"\W+", "", title.casefold()), [])
        rows = [row for row in rows if not doi or not _doi(row.get("DOI")) or _doi(row.get("DOI")) == doi]
        if len({_doi(row.get("DOI")) for row in rows if _doi(row.get("DOI"))}) > 1:
            return "", title
    ids = {_clean(row.get("PMID"), "") for row in rows}
    ids.discard("")
    if len(ids) > 1 or any(not re.fullmatch(r"[1-9][0-9]*", i) for i in ids):
        return "", title
    title = next((_clean(row.get("Title"), "") for row in rows if _clean(row.get("Title"), "")), title)
    if ids:
        return ids.pop(), title
    if doi in cache:
        return cache[doi], title
    if doi:
        params = urllib.parse.urlencode({"db": "pubmed", "term": doi + "[AID]", "retmode": "json"})
        url = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?" + params
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "GP3-Researcher/1.0"})
            with urllib.request.urlopen(req, timeout=5) as response:
                result = json.load(response)["esearchresult"]
            hits = result["idlist"]
            if str(result.get("count", len(hits))) == "1" and len(hits) == 1 and str(hits[0]).isdigit():
                cache[doi] = str(hits[0])
                return cache[doi], title
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(f"PubMed lookup unavailable for {doi}: {exc}", file=sys.stderr)
    return "", title


def generate_dossiers(excel_path=EXCEL_PATH, screening_path=SCREENING_XLSX, output_dir=OUTPUT_DIR):

    print("=" * 72)
    print("  GP3 STUDY WIKI DOSSIER GENERATOR — PILOT")
    print("=" * 72)

    # Load master extraction workbook
    print(f"Loading Master Extraction: {excel_path}")
    with pd.ExcelFile(excel_path) as xl:
        df_primary = xl.parse("Primary_Data_Extraction")
        df_rob = xl.parse("Risk_of_Bias_Assessment")

    # Load screening records for PMID/Title cross-reference
    print(f"Loading Screening Records: {screening_path}")
    with pd.ExcelFile(screening_path) as xl_scr:
        df_scr = xl_scr.parse("All_Screened_Records")

    doi_to_scr = {}
    title_to_scr = {}
    for _, row in df_scr.iterrows():
        doi = _doi(row.get("DOI"))
        if doi and doi != "nan":
            doi_to_scr.setdefault(doi, []).append(row)
        title = str(row.get("Title", "")).lower().strip()
        if title and title != "nan":
            title_to_scr.setdefault(re.sub(r"\W+", "", title), []).append(row)

    rob_index = {}
    for row_num, (_, row) in enumerate(df_rob.iterrows(), 2):
        key = _clean(row.get("Study_ID"), "")
        if key:
            if key in rob_index:
                raise ValueError(f"Duplicate Risk_of_Bias_Assessment Study_ID: {key}")
            rob_index[key] = (row_num, row)
    cache = dict(SEED_PMIDS)
    seen_slugs = {}
    generated_files = []

    os.makedirs(output_dir, exist_ok=True)
    for idx, p_row in df_primary.iterrows():
        excel_row_num = idx + 2  # Excel is 1-indexed, header is row 1
        study_id = _clean(p_row.get("Study_ID"), "")
        if not study_id:
            raise ValueError(f"Missing Study_ID at extraction row {excel_row_num}")
        first_author = str(p_row.get("First_Author", "Unknown")).strip()
        year = _clean(p_row.get("Year"), "ND")
        journal = str(p_row.get("Journal", "Journal")).strip()
        doi = _doi(p_row.get("DOI"))

        # Filename slugification with disambiguation for multiple cohorts per study
        clean_fa = re.sub(r"[^\w\-]", "", first_author.replace(" ", "_"))
        safe_year = re.sub(r"[^\w-]", "_", year)
        base_slug = f"{clean_fa}_{safe_year}"
        if base_slug in seen_slugs:
            seen_slugs[base_slug] += 1
            file_slug = f"{base_slug}_c{seen_slugs[base_slug]}"
        else:
            seen_slugs[base_slug] = 1
            file_slug = base_slug

        out_filename = f"{file_slug}.md"
        out_filepath = os.path.join(output_dir, out_filename)

        # Risk of bias row match
        rob_number, rob_row = rob_index.get(study_id, (None, {}))
        rob_source = f"Risk_of_Bias_Assessment!Row{rob_number}" if rob_number else "NR"

        # Bibliographic resolution
        pmid, verified_title = lookup_pmid(doi, str(p_row.get("Title", "")), first_author, year,
                                           doi_to_scr=doi_to_scr, title_to_scr=title_to_scr, cache=cache)
        if not verified_title:
            verified_title = _clean(p_row.get("Title"))

        if pmid:
            pmid_display = f"[PMID: {pmid}](https://pubmed.ncbi.nlm.nih.gov/{pmid}/)"
            canonical_cite = f"**{first_author}** et al. ({year}). {verified_title}. *{journal}*. [PMID: {pmid}]"
        else:
            pmid_display = "NR (PMID unresolved)"
            canonical_cite = f"**{first_author}** et al. ({year}). {verified_title}. *{journal}*."
            if doi:
                canonical_cite += f" DOI: [{doi}](https://doi.org/{doi})"

        # Extraction values
        country = _clean(p_row.get("Country_Setting"), "Not reported")
        design = _clean(p_row.get("Study_Design"))
        total_n = _clean(p_row.get("Total_N"))
        criteria = _clean(p_row.get("Population_Criteria"))
        ga = _clean(p_row.get("Mean_GA_weeks"))
        bw = _clean(p_row.get("Mean_BW_grams"))
        culture = _clean(p_row.get("Culture_Confirmation"))
        excl_sepsis = _clean(p_row.get("Excluded_Proven_Sepsis"), "NR")
        abx_regimen = _clean(p_row.get("Antibiotic_Regimen"))

        short_def = _clean(p_row.get("Short_Duration_Def"))
        short_n = _clean(p_row.get("Short_N"))
        prolonged_def = _clean(p_row.get("Prolonged_Duration_Def"))
        prolonged_n = _clean(p_row.get("Prolonged_N"))

        # Outcomes
        nec_def = _clean(p_row.get("NEC_Definition"))
        nec_short_a = _clean(p_row.get("NEC_Short_a"))
        nec_short_tot = _clean(p_row.get("NEC_Short_Total"))
        nec_prol_c = _clean(p_row.get("NEC_Prolonged_c"))
        nec_prol_tot = _clean(p_row.get("NEC_Prolonged_Total"))
        nec_crude = _clean(p_row.get("NEC_Crude_OR_95CI"))
        nec_adj_effect = _clean(p_row.get("NEC_Adj_Effect"))
        nec_adj_low = _clean(p_row.get("NEC_Adj_95CI_Low"), "")
        nec_adj_high = _clean(p_row.get("NEC_Adj_95CI_High"), "")
        nec_adj_ci = f"{nec_adj_low}\u2013{nec_adj_high}" if nec_adj_low and nec_adj_high else "NR"
        nec_confounders = _clean(p_row.get("NEC_Confounders_List"))

        mort_timing = _clean(p_row.get("Mort_Timing"))
        mort_short_a = _clean(p_row.get("Mort_Short_a"))
        mort_short_tot = _clean(p_row.get("Mort_Short_Total"))
        mort_prol_c = _clean(p_row.get("Mort_Prolonged_c"))
        mort_prol_tot = _clean(p_row.get("Mort_Prolonged_Total"))
        mort_crude = _clean(p_row.get("Mort_Crude_OR_95CI"))
        mort_adj_effect = _clean(p_row.get("Mort_Adj_Effect"))
        mort_adj_low = _clean(p_row.get("Mort_Adj_95CI_Low"), "")
        mort_adj_high = _clean(p_row.get("Mort_Adj_95CI_High"), "")
        mort_adj_ci = f"{mort_adj_low}\u2013{mort_adj_high}" if mort_adj_low and mort_adj_high else "NR"
        mort_confounders = _clean(p_row.get("Mort_Confounders_List"))

        los_effect = _clean(p_row.get("LOS_Adj_Effect_95CI"))

        # Risk of bias fields
        rob_tool = _clean(rob_row.get("Tool_Used"))
        rob_verdict = _clean(rob_row.get("OVERALL_RISK_OF_BIAS"))
        d1 = _clean(rob_row.get("Domain 1: Confounding (Baseline characteristics)"))
        d2 = _clean(rob_row.get("Domain 2: Selection of participants into study"))
        d3 = _clean(rob_row.get("Domain 3: Classification of Interventions / Exposure"))
        d4 = _clean(rob_row.get("Domain 4: Deviations from intended interventions"))
        d5 = _clean(rob_row.get("Domain 5: Missing outcome data (Attrition bias)"))
        d6 = _clean(rob_row.get("Domain 6: Measurement of outcomes (Blinding/Objective staging)"))
        d7 = _clean(rob_row.get("Domain 7: Selection of the reported result (Selective reporting)"))
        strengths = _clean(rob_row.get("Key Methodological Strengths"))
        limitations = _clean(rob_row.get("Key Methodological Limitations / Confounder Concerns"))
        status_val = _clean(p_row.get("Extraction_Status"))
        pdf_filename = _clean(p_row.get("PDF_Filename"))
        legacy_pdf = _clean(p_row.get("Reviewer_1"), "")
        if pdf_filename == "NR" and legacy_pdf.lower().endswith(".pdf"):
            pdf_filename = legacy_pdf
        legacy_status = _clean(p_row.get("RoB_Overall_Verdict"), "")
        if status_val == "NR" and re.match(r"^Tier [A-C]\b", legacy_status, re.I):
            status_val = legacy_status

        # Build Markdown Content
        md_content = f"""# {first_author} et al., {year} — Study Extraction Dossier

> **GP3 Study Wiki Layer** · Projekt: `neonatal_antibiotics`  
> **Master Study ID:** `{study_id}` · **Forrás Sor:** `Primary_Data_Extraction!Row{excel_row_num}`  
> **Csatolt PDF Fájl:** `{pdf_filename}`

---

## 1. BIBLIOGRÁFIAI ADATOK & CITATION VERIFIER

- **PMID:** {pmid_display}
- **DOI:** `{doi or "NR"}`
- **Kanonikus Hivatkozás (citation_verifier kompatibilis):**  
  {canonical_cite}
- **Ország / Környezet:** {country}
- **Tanulmányterv:** {design}

---

## 2. PICO ILLESZKEDÉS & POPULÁCIÓ

| PICO Elem | Tanulmányban Riportált Érték (Excel adat) |
|---|---|
| **Populáció (P)** | {criteria} · Átlag GA: {ga} · Átlag BW: {bw} |
| **Kultúra Státusz** | {culture} · Igazolt szepszis kizárva: {excl_sepsis} |
| **Expozíció (I)** | Nyújtott empirikus antibiotikum ({prolonged_def}) · Rezsiv: {abx_regimen} |
| **Komparátor (C)** | Rövid empirikus antibiotikum ({short_def}) |
| **Kimenetelek (O)** | NEC ({nec_def}), Halálozás ({mort_timing}), Kórházi tartózkodás (LOS) |

---

## 3. KINYERT STATISZTIKAI ADATOK (ELSŐDLEGES EXTRAKCIÓ)
*(Közvetlenül a `Data_Extraction_Template_Neonatal_ABX.xlsx`-ből kiolvasva, nincs újraszámolva)*

### 3.1 Nyers Betegszámok és 2x2 Kontingencia
- **Teljes mintanagyság (Total N):** {total_n}
- **Rövid expozíciós csoport (Short N):** {short_n}
- **Nyújtott expozíciós csoport (Prolonged N):** {prolonged_n}

| Végpont | Rövid Terápia (a / Total) | Nyújtott Terápia (c / Total) | Nyers OR (95% CI) |
|---|:---:|:---:|:---:|
| **NEC ({nec_def})** | {nec_short_a} / {nec_short_tot} | {nec_prol_c} / {nec_prol_tot} | **{nec_crude}** |
| **Halálozás ({mort_timing})** | {mort_short_a} / {mort_short_tot} | {mort_prol_c} / {mort_prol_tot} | **{mort_crude}** |

### 3.2 Korrigált Hatásbecslések (Multivariable Adjusted Models)
- **NEC aOR / aHR:** **{nec_adj_effect}** (95% CI: `{nec_adj_ci}`)
  - *Illesztett zavaró változók:* {nec_confounders}
- **Halálozás aOR / aHR:** **{mort_adj_effect}** (95% CI: `{mort_adj_ci}`)
  - *Illesztett zavaró változók:* {mort_confounders}
- **Másodlagos Végpont (Kórházi tartózkodás / LOS):** {los_effect}

---

## 4. RISK OF BIAS ÉRTÉKELÉS
*(Forrás: `{rob_source}`)*

- **Alkalmazott Eszköz:** `{rob_tool}`
- **Összminősítés (Overall RoB):** **{rob_verdict}**

| Domén | Minősítés és Riportált Részletek |
|---|---|
| **D1: Confounding** | {d1} |
| **D2: Selection of participants** | {d2} |
| **D3: Classification of exposures** | {d3} |
| **D4: Deviations from interventions** | {d4} |
| **D5: Missing outcome data** | {d5} |
| **D6: Measurement of outcomes** | {d6} |
| **D7: Selection of reported result** | {d7} |

- **Főbb Módszertani Erősségek:** {strengths}
- **Főbb Módszertani Korlátok:** {limitations}

---

## 5. EXTRACTION NOTES & ÁLLAPOT

- **Extrakció Státusza:** {status_val}
- **Csatolt Fájl:** `{pdf_filename}`
"""

        digest = hashlib.sha256(md_content.encode()).hexdigest()
        generated = md_content + f"<!-- GP3 generated SHA-256: {digest} -->\n"
        with state_write_lock(out_filepath):
            if os.path.isfile(out_filepath):
                with open(out_filepath, encoding="utf-8") as old:
                    previous = old.read()
                identity = re.search(r"\*\*Master Study ID:\*\* `([^`]+)`", previous)
                if not identity or identity.group(1) != study_id:
                    raise ValueError(f"Existing dossier belongs to a different or unknown study: {out_filename}")
                marker = re.search(r"(?m)^<!-- GP3 generated SHA-256: ([0-9a-f]{64}) -->\n?", previous)
                if marker:
                    if hashlib.sha256(previous[:marker.start()].encode()).hexdigest() != marker[1]:
                        raise ValueError(f"Edited dossier requires manual merge: {out_filename}")
                    generated += previous[marker.end():]
                else:
                    # Keep reviewer sections following the historical five generated sections.
                    tail = re.search(r"(?m)^## (?:[6-9]|[1-9][0-9]+)\.", previous)
                    old_prefix = previous[:tail.start()] if tail else previous
                    if old_prefix.rstrip().removesuffix("---").rstrip() != md_content.rstrip():
                        raise ValueError(f"Legacy dossier needs review before first refresh: {out_filename}")
                    if tail:
                        generated += "\n" + previous[tail.start():]
            with atomic_text_writer(out_filepath) as f:
                f.write(generated)

        generated_files.append((excel_row_num, study_id, out_filename, pmid))

    print(f"\n[OK] Sikeresen generálva: {len(generated_files)} db wiki-lap a '{output_dir}' könyvtárban.")

    return generated_files


def project_snapshot(project, extraction=None, *, sheet="Primary_Data_Extraction", id_column="Study_ID", header_row=1):
    """Publish source-labelled workbook rows separately from the reviewed full-text dossiers."""
    from openpyxl import load_workbook
    from src.validate_extraction_data import resolve_project_workbook

    root = Path(WORKSPACE_DIR)
    projects = (root / "projects").resolve()
    directory = (projects / project).resolve()
    if not re.fullmatch(r"[\w-]+", project) or directory.parent != projects or not directory.is_dir():
        raise ValueError("Unknown project")
    source = extraction or resolve_project_workbook(project, str(root))
    if not source:
        raise ValueError("No extraction workbook found; specify --extraction")
    source = Path(source).resolve()
    if not source.is_relative_to(directory) or not source.is_file() or source.suffix.lower() != ".xlsx":
        raise ValueError("Expected an .xlsx file in the selected project")
    if header_row < 1:
        raise ValueError("Expected a positive header row")
    snapshot = source.read_bytes()
    source_name = source.relative_to(root.resolve()).as_posix()
    digest = hashlib.sha256(snapshot).hexdigest()
    settings = json.dumps([source_name, digest, sheet, id_column, header_row], ensure_ascii=False)
    version = hashlib.sha256(settings.encode()).hexdigest()
    wiki = (root / "data/wiki").resolve()
    parent = (wiki / project / "studies/workbook").resolve()
    if not parent.is_relative_to(wiki / project):
        raise ValueError("Workbook pages must belong to the selected wiki")
    parent.mkdir(parents=True, exist_ok=True)
    target = parent / version

    def md(value):
        escaped = escape(str(value), quote=False)
        return re.sub(r"[\\|\[\]*_\x60]", lambda m: f"&#{ord(m[0])};", escaped).replace("\n", "<br>")

    with tempfile.TemporaryDirectory(dir=parent) as temp:
        staged = Path(temp) / "pages"
        staged.mkdir()
        book = load_workbook(io.BytesIO(snapshot), read_only=True, data_only=True)
        try:
            if sheet not in book.sheetnames:
                raise ValueError(f"Missing worksheet {sheet}; available: {book.sheetnames}")
            records = book[sheet].iter_rows(min_row=header_row, values_only=True)
            headers = [str(c).strip() if c is not None else "" for c in next(records, ())]
            named = [h for h in headers if h]
            if len(set(named)) != len(named) or id_column not in named:
                raise ValueError(f"Expected unique column headings including {id_column}")
            id_index = headers.index(id_column)
            pages = {}
            for number, row in enumerate(records, header_row + 1):
                if not any(c is not None and c != "" for c in row):
                    continue
                identity = _clean(row[id_index], "")
                if not identity:
                    raise ValueError(f"{sheet}!{number}: missing {id_column}")
                if any(c is not None and not key for key, c in zip(headers, row)):
                    raise ValueError(f"{sheet}!{number}: value without a column heading")
                if identity not in pages:
                    page = staged / ("study-" + hashlib.sha256(identity.encode()).hexdigest() + ".md")
                    pages[identity] = page
                    page.write_text(f"# {md(identity)}\n\nProjekt: {md(project)}\n\n"
                                    f"Workbook: {md(source_name)} · SHA-256: {digest}\n", encoding="utf-8")
                with pages[identity].open("a", encoding="utf-8") as stream:
                    stream.write(f"\n## {md(sheet)} · Row {number}\n\n| Mező | Munkafüzetérték |\n|---|---|\n")
                    for key, value in zip(headers, row):
                        if key and value is not None:
                            stream.write(f"| {md(key)} | {md(value)} |\n")
        finally:
            book.close()
        if not pages:
            raise ValueError("No study records in the selected worksheet")
        (staged / "INDEX.md").write_text("# " + md(project) + "\n\n" + "\n".join(
            f"- [{md(identity)}]({page.name})" for identity, page in pages.items()
        ) + "\n", encoding="utf-8")
        with state_write_lock(str(target)):
            if target.exists():
                if (set(p.name for p in staged.iterdir()) != set(p.name for p in target.iterdir())
                        or any(p.read_bytes() != (target / p.name).read_bytes() for p in staged.iterdir())):
                    raise ValueError("Existing workbook snapshot has been edited; original pages preserved")
            else:
                staged.rename(target)
    print(f"{len(pages)} study pages: {target / 'INDEX.md'}")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", help="Create a project-scoped workbook snapshot")
    parser.add_argument("--extraction")
    parser.add_argument("--screening", help="Legacy pilot workbook")
    parser.add_argument("--output-dir", help="Legacy pilot output")
    parser.add_argument("--sheet", default="Primary_Data_Extraction")
    parser.add_argument("--id-column", default="Study_ID")
    parser.add_argument("--header-row", type=int, default=1)
    args = parser.parse_args()
    if args.project and (args.screening or args.output_dir):
        parser.error("--screening and --output-dir belong to the legacy pilot")
    if not args.project:
        generate_dossiers(args.extraction or EXCEL_PATH, args.screening or SCREENING_XLSX,
                          args.output_dir or OUTPUT_DIR)
        return
    try:
        project_snapshot(args.project, args.extraction, sheet=args.sheet,
                         id_column=args.id_column, header_row=args.header_row)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Wiki generation failed: {exc}\n")


if __name__ == "__main__":
    main()
