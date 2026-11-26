#!/usr/bin/env python3
"""
extraction_assistant.py — GP3 AI-Assisted Full-Text Extraction & Highlight Scaffold
===================================================================================
SLOW & STEADY PROTOCOL — Verbatim Provenance & Native Highlight Engine

Funkciók:
1. --study és --project paraméterek alapján üres sablon létrehozása, vagy meglévő tanulmány feldolgozása.
2. --highlight kapcsoló:
   - Forrás-prioritás ellenőrzése: Élő PMC XML API -> Helyi PDF fallback.
   - CTM BoostR 6+1 színkódolás:
       Sárga:   POPULATION_DEMO (GA, BW, N_total, diagnózis)
       Zöld:    INTERVENTION_EXPOSURE (hűtés, dózis, időablak)
       Lila:    COMPARATOR_CONTROL (normotermia, kontroll protokoll)
       Kék:     OUTCOME_EVENTS (halálozás, NDO, eseményszámok)
       Narancs: STAT_EFFECT_ESTIMATE (aOR, crude OR, 95% CI, p-érték)
       Piros:   ROB_ATTRITION (lost to follow-up, hiányzó adatok)
       Szürke:  AMBIGUOUS_UNCONFIRMED (alacsony konfidencia, belső ellentmondás)
   - Fiziológiai plauzitás-ellenőrzés a data/wiki/<project>/plausibility_ranges.json alapján.
   - Döntés-napló (data/wiki/<project>/studies/_resolutions/<study_id>.json) beolvasása és karbantartása.
   - Egyszeri összesített jóváhagyási jelentés a kutatónak KIZÁRÓLAG az alacsony konfidenciájú tételekre.
   - Vektoros natív PDF annotáció PyMuPDF-fel: data/wiki/<project>/studies/annotated_pdfs/<study_id>_annotated.pdf
   - Markdown dosszié (data/wiki/<project>/studies/<study_id>.md) Section 8: Provenance Log frissítése.

Kanonikus Szabályok:
    AGENTS.md §3.4 Rule 6 — Full-Text AI Extraction Mandate & Blind Automation Ban
    AGENTS.md §5.9 — Slow & Steady metodika
    GEMINI.md Rule 10 — Full-Text Reading Mandate (P0)
    EXTRACTION_HIGHLIGHT_PLAN.md — 6+1 Színkódolt Kiemelési Rendszerterv
"""

import os
import sys
import json
import argparse
import hashlib
from pathlib import Path
import urllib.request
import re
from datetime import datetime
from typing import Dict, List, Any, Optional, Tuple

try:
    from template_prompt_generator import TemplatePromptGenerator, ExtractionResponseValidator
except ImportError:
    from src.template_prompt_generator import TemplatePromptGenerator, ExtractionResponseValidator

WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from src.check_phase_gate import atomic_text_writer, state_write_lock
from src.utils.console import configure_utf8_console
configure_utf8_console()

# 6+1 CTM BoostR Szemantikai Színpaletta (RGB normalizált PyMuPDF formátumhoz)
COLOR_PALETTE = {
    "POPULATION_DEMO": {
        "rgb": (1.0, 0.95, 0.46),
        "hex": "#FFF275",
        "name": "Sárga (Populáció & Demográfia)",
        "badge": "🟡 POPULATION (P)"
    },
    "INTERVENTION_EXPOSURE": {
        "rgb": (0.44, 0.89, 0.59),
        "hex": "#70E496",
        "name": "Zöld (Expozíció / Intervenció)",
        "badge": "🟢 INTERVENTION (I/E)"
    },
    "COMPARATOR_CONTROL": {
        "rgb": (0.83, 0.70, 0.85),
        "hex": "#D4B2D8",
        "name": "Lila (Komparátor / Kontroll)",
        "badge": "🟣 COMPARATOR (C)"
    },
    "OUTCOME_EVENTS": {
        "rgb": (0.48, 0.87, 0.95),
        "hex": "#7BDFF2",
        "name": "Kék (Kimenetelek: n/N/%)",
        "badge": "🔵 OUTCOME (O)"
    },
    "STAT_EFFECT_ESTIMATE": {
        "rgb": (1.0, 0.69, 0.52),
        "hex": "#FFB085",
        "name": "Narancs (Statisztikai Hatásbecslés)",
        "badge": "🟠 STATISTIC (aOR/CI)"
    },
    "ROB_ATTRITION": {
        "rgb": (1.0, 0.48, 0.48),
        "hex": "#FF7B7B",
        "name": "Piros (RoB & Lemorzsolódás)",
        "badge": "🔴 ROB / ATTRITION"
    },
    "AMBIGUOUS_UNCONFIRMED": {
        "rgb": (0.75, 0.75, 0.75),
        "hex": "#B0BEC5",
        "name": "Szürke (Bizonytalan / Alacsony Konfidencia)",
        "badge": "⚪ AMBIGUOUS / CONFLICT ⚠️"
    }
}

BANNER = """
======================================================================
  GP3 EXTRACTION ASSISTANT & HIGHLIGHT ENGINE
  CTM BoostR 6+1 Semantic Highlighting & Provenance System
  [!] SLOW & STEADY PROTOCOL — VERBATIM SOURCING MANDATE
======================================================================
"""

DOSSZIÉ_TEMPLATE = """\
# Tanulmány Dosszié: {study_id}

> **Projekt:** {project}  
> **Dosszié létrehozva:** {timestamp}  
> **Státusz:** 🔴 ÜRES SABLON — Számokat az AI tölti ki teljes szöveg olvasás után  
> **Protokoll:** AGENTS.md §3.4 Rule 6 · GEMINI.md Rule 10 · EXTRACTION_HIGHLIGHT_PLAN.md

---

## ⛔ FIGYELMEZTETÉS

Ez a dosszié kizárólag emberi/AI felügyeletű kinyeréssel tölthető ki.  
**TILOS** batch-scripttel (append_batch*.py, populate_verified_extraction.py) felülírni.  
Minden cellához kötelező a Provenance Log szekció kitöltése.

---

## 1. Bibliográfiai Azonosítók

| Mező | Érték |
|---|---|
| Első Szerző | [TODO: Olvasd ki a cikkből] |
| Év | [TODO] |
| Folyóirat | [TODO] |
| DOI | [TODO] |
| PMID | [TODO] |
| PMC ID | [TODO — ha open access] |
| PDF elérési út | [TODO: pl. data/pdfs/{study_id}.pdf] |
| Pre-regisztráció | [TODO: NCT szám vagy PROSPERO ID, ha van] |

---

## 2. Vizsgálati Design & PICO Megfeleltetés

| PICO elem | A tanulmányban | Megfelel a protokollnak? |
|---|---|---|
| **Population** | [TODO: ki volt a populáció? GA, BW, diagnózis] | ☐ Igen / ☐ Nem / ☐ Részben |
| **Intervention/Exposure** | [TODO: mi volt az expozíció/beavatkozás?] | ☐ Igen / ☐ Nem / ☐ Részben |
| **Comparator** | [TODO: kontroll csoport] | ☐ Igen / ☐ Nem / ☐ N/A |
| **Outcome** | [TODO: elsődleges kimenetel és mérési időablak] | ☐ Igen / ☐ Nem / ☐ Részben |
| **Elemzési populáció** | [TODO: ITT / Per-Protocol / As-Treated] | — |

---

## 3. Kohorsz Méret & Beválogatás Auditja

> ⚠️ Kötelező: Ellenőrizd, hogy a részösszegek egyeznek-e az összlétszámmal.

| Szint | N | Forrás |
|---|---|---|
| Screened | [TODO] | [Table X, sor Y] |
| Enrolled / Included | [TODO] | [TODO] |
| Intervention group | [TODO] | [TODO] |
| Control group | [TODO] | [TODO] |
| Lost to follow-up | [TODO] | [TODO] |
| Complete-case (analyzed) | [TODO] | [TODO] |

**Sanity check:** N_intervention + N_control = N_analyzed? → [TODO: igen/nem/eltérés: X]

---

## 4. Demográfia (Table 1 adatok)

> ⚠️ KÖTELEZŐ: Jelöld meg, hogy az adat Átlag±SD vagy Medián(IQR/range)!  
> Ha medián: Wan(2014)/Higgins(2019) konverzió KÖTELEZŐ.

| Változó | Intervention | Control | Statisztika típusa |
|---|---|---|---|
| Gestational age (hét) | [TODO] | [TODO] | ☐ Átlag±SD ☐ Medián(IQR) |
| Birth weight (g) | [TODO] | [TODO] | ☐ Átlag±SD ☐ Medián(IQR) |
| Male sex (%) | [TODO] | [TODO] | Arány |
| [TODO: projekt-specifikus] | [TODO] | [TODO] | — |

---

## 5. Elsődleges Kimenetel(ek)

> ⚠️ Ha crude ÉS adjusted becslés is van: SZIGORÚAN külön sorba!

### 5.1 [TODO: Kimenetel neve és definíciója]

| Mező | Intervention | Control |
|---|---|---|
| n events | [TODO] | [TODO] |
| N total | [TODO] | [TODO] |
| % | [TODO] | [TODO] |
| Crude OR (95% CI) | [TODO] | — |
| Adjusted aOR (95% CI) | [TODO] | — |
| Adjusted kovariánsok | [TODO: list all] | — |
| Mérési időablak | [TODO: pl. 28 nap, elbocsátás] | — |

---

## 6. Másodlagos Kimenetel(ek)

[TODO: Ismételd a 5. szekció struktúráját minden másodlagos kimenetelre]

---

## 7. Risk of Bias Értékelés

> Használd a design-specifikus eszközt: RoB2 (RCT) / QUIPS (kohorsz) / QUADAS-2 (diagnosztikus)

**Eszköz:** [TODO: RoB2 / QUIPS / ROBINS-I / QUADAS-2 / JBI]

| Domén | Ítélet | Indoklás |
|---|---|---|
| [TODO: domén 1] | ☐ Alacsony ☐ Közepes ☐ Magas ☐ NI | [TODO] |
| [TODO: domén 2] | ☐ Alacsony ☐ Közepes ☐ Magas ☐ NI | [TODO] |
| **Összesített RoB** | [TODO] | — |

---

## 8. Provenance Log (KÖTELEZŐ minden numerikus adathoz)

> Ez a szekció a Verbatim Sourcing mandátum teljesítését igazolja.  
> Minden sor = egy kinyert szám + annak pontos forrása és vizuális színkódja.

*(A --highlight motor automatikusan tölti ki)*

---

## 9. Konfliktusok & Megoldatlan Kérdések

| # | Leírás | Státusz |
|---|---|---|
| [TODO] | [TODO: pl. medián vs. átlag tisztázatlan] | 🔴 Nyitott |

---

## 10. Extraction Jóváhagyás

| | R1 | R2 | Arbitrátor |
|---|---|---|---|
| Aláírás/dátum | [TODO] | [TODO] | [TODO ha kell] |
| Megjegyzés | — | — | — |

---

*Dosszié sablon generálva: {timestamp} · GP3 extraction_assistant.py v2.0*
"""


def _check_identifiers(project, study_id):
    for name in (project, study_id):
        if (not isinstance(name, str) or not name.strip() or name in (".", "..")
                or Path(name).name != name or ":" in name):
            raise ValueError("Project and study must be single path components")


def check_source_availability(pmid: Optional[str], project: str, study_id: str) -> Tuple[str, Optional[str], Optional[str]]:
    """
    1. Lépés: PMC Élő API Lekérdezés (NCBI E-utilities)
    2. Lépés: Fallback helyi PDF-re
    3. Lépés: Hiányzó forrás jelzése
    """
    _check_identifiers(project, study_id)

    def normalized(value):
        return " ".join(re.findall(r"[^\\W_]+", str(value or "").casefold()))

    base = Path(WORKSPACE_DIR)
    directories = [base / "projects" / project / "pdfs", base / "data" / "pdfs" / project]
    if project == "neonatal_antibiotics":
        directories.append(base / "data" / "pdfs" / "meta_antibiotics")
    wanted = normalized(study_id)
    candidates = set()
    for folder in directories:
        if folder.is_dir():
            for path in folder.rglob("*"):
                if path.is_file() and path.suffix.lower() == ".pdf" and normalized(path.stem) == wanted:
                    candidates.add(path.resolve())
    master = base / "results" / project / "fulltext_screening_master_325.xlsx"
    if master.is_file():
        import openpyxl
        wb = openpyxl.load_workbook(master, read_only=True, data_only=True)
        try:
            for row in wb.active.iter_rows(min_row=2, max_col=14, values_only=True):
                mid, author, year, record_pmid, filename = (str(row[i] or "").strip() for i in (0, 2, 3, 8, 13))
                ids = {normalized(mid), normalized(f"study {mid}")}
                if mid.isdecimal():
                    ids.add(normalized(f"study {int(mid):03d}"))
                if author and year:
                    ids.add(normalized(f"{author} {year}"))
                if pmid and record_pmid and record_pmid != str(pmid):
                    continue
                if wanted not in ids and not (pmid and record_pmid == str(pmid)):
                    continue
                if Path(filename).name == filename and filename.lower().endswith(".pdf"):
                    candidates.update((d / filename).resolve() for d in directories if (d / filename).is_file())
        finally:
            wb.close()
    if len(candidates) > 1:
        raise ValueError(f"Ambiguous PDF source for {study_id}: {len(candidates)} candidates")
    if candidates:
        return "PDF_FALLBACK", str(candidates.pop()), None

    pmcid = None
    if pmid:
        try:
            url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id={pmid}&retmode=json"
            req = urllib.request.Request(url, headers={"User-Agent": "GP3-Researcher/2.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                result_item = data.get("result", {}).get(pmid, {})
                for aid in result_item.get("articleids", []):
                    if aid.get("idtype") == "pmc":
                        pmcid = aid.get("value")
                        break
        except Exception:
            pmcid = None

    if pmcid:
        return "PMC_XML", pmcid, f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmcid}/"
    return ("MISSING", None, None)


def load_plausibility_ranges(project: str) -> Dict[str, Any]:
    """Betölti a projekt-specifikus fiziológiai plauzitási határokat."""
    project_ranges_file = os.path.join(WORKSPACE_DIR, "data", "wiki", project, "plausibility_ranges.json")
    template_ranges_file = os.path.join(WORKSPACE_DIR, "data", "wiki", "templates", "plausibility_ranges.template.json")

    if os.path.exists(project_ranges_file):
        try:
            with open(project_ranges_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("ranges", {})
        except Exception as e:
            print(f"  ⚠️ Hiba a plauzitási fájl olvasásakor: {e}")

    if os.path.exists(template_ranges_file):
        try:
            with open(template_ranges_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("ranges", {})
        except (OSError, json.JSONDecodeError):
            pass

    return {}


def load_resolutions(project: str, study_id: str) -> Dict[str, Any]:
    """Betölti a korábban elmentett kutatói döntéseket (_resolutions)."""
    res_dir = os.path.join(WORKSPACE_DIR, "data", "wiki", project, "studies", "_resolutions")
    res_file = os.path.join(res_dir, f"{study_id}.json")
    if os.path.exists(res_file):
        try:
            with open(res_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if (not isinstance(data, dict) or data.get("study_id") != study_id or data.get("project") != project
                    or not isinstance(data.get("resolutions"), dict)
                    or any(not isinstance(v, dict) for v in data["resolutions"].values())):
                raise ValueError("Invalid resolution ledger")
            return data
        except (OSError, ValueError) as exc:
            raise ValueError(f"Unreadable decision ledger {res_file}: {exc}") from exc
    return {"study_id": study_id, "project": project, "resolutions": {}}


def save_resolutions(project: str, study_id: str, resolutions_data: Dict[str, Any]):
    """Elmenti a kutató által meghozott döntéseket a döntésnaplóba."""
    res_dir = os.path.join(WORKSPACE_DIR, "data", "wiki", project, "studies", "_resolutions")
    os.makedirs(res_dir, exist_ok=True)
    res_file = os.path.join(res_dir, f"{study_id}.json")
    resolutions_data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with atomic_text_writer(res_file) as f:
        json.dump(resolutions_data, f, indent=2, ensure_ascii=False)
    print(f"  💾 Döntésnapló frissítve: {res_file}")


def check_value_plausibility(variable_key: str, value: float, ranges: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Ellenőrzi, hogy a numerikus érték fiziológiailag plauzibilis-e."""
    if variable_key in ranges:
        cfg = ranges[variable_key]
        min_val = cfg.get("min", float("-inf"))
        max_val = cfg.get("max", float("inf"))
        unit = cfg.get("unit", "")
        if value < min_val or value > max_val:
            return False, f"Érték ({value} {unit}) kívül esik a fiziológiai határon [{min_val} - {max_val} {unit}]"
    return True, None


def _quote_rects(doc, page_number, quote):
    if type(page_number) is not int or not 1 <= page_number <= len(doc) or not quote:
        return []
    page = doc[page_number - 1]
    normalize = lambda text: " ".join(text.casefold().split())
    text = normalize(page.get_text())
    if text.count(normalize(quote)) != 1:
        return []
    return page.search_for(quote)


def annotate_pdf_with_highlights(
    pdf_path: str,
    output_pdf_path: str,
    highlights: List[Dict[str, Any]],
    *, source_bytes: Optional[bytes] = None,
) -> int:
    """
    Vektoros PDF kiemelések hozzáadása PyMuPDF segítségével.
    6+1 színskála + lebegő sticky note metaadatok.
    """
    try:
        import fitz
    except ImportError:
        raise RuntimeError("PyMuPDF is required for PDF annotation")

    with (fitz.open(pdf_path) if source_bytes is None else fitz.open(stream=source_bytes, filetype="pdf")) as doc:
        total_annotated = 0

        for item in highlights:
            search_text = item.get("search_span")
            page_num = item.get("page", 1) - 1
            cat = item.get("category", "AMBIGUOUS_UNCONFIRMED")
            color_rgb = COLOR_PALETTE.get(cat, COLOR_PALETTE["AMBIGUOUS_UNCONFIRMED"])["rgb"]
            confidence = item.get("confidence", "HIGH")
            var_name = item.get("variable_name", "")
            extracted_val = item.get("extracted_value", "")
            location_desc = item.get("location", "")

            if page_num < 0 or page_num >= len(doc):
                continue

            page = doc[page_num]
            rects = _quote_rects(doc, page_num + 1, search_text)
            if rects:
                annot = page.add_highlight_annot(rects)
                annot.set_colors(stroke=color_rgb)
                note_content = (
                    f"[{cat}] {var_name}\n"
                    f"Extrahált érték: {extracted_val}\n"
                    f"Konfidencia: {confidence}\n"
                    f"Hely: {location_desc}\n"
                    f"CTM Mező: {item.get('ctm_field', 'N/A')}"
                )
                annot.set_info(content=note_content, title="GP3 Extraction Engine")
                annot.update()
                total_annotated += 1

        os.makedirs(os.path.dirname(os.path.abspath(output_pdf_path)), exist_ok=True)
        import tempfile
        pending = None
        try:
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(os.path.abspath(output_pdf_path)),
                                             suffix=".pdf", delete=False) as temp:
                pending = temp.name
            doc.save(pending)
            os.replace(pending, output_pdf_path)
        finally:
            if pending and os.path.exists(pending):
                os.unlink(pending)
    return total_annotated


def generate_provenance_log_markdown(
    highlights: List[Dict[str, Any]],
    source_type: str,
    source_ref: Optional[str],
    project: str = "neonatal_antibiotics"
) -> str:
    """Legenerálja a Markdown dosszié Section 8: Provenance Log tartalmát."""
    lines = []
    lines.append("## 8. Provenance Log & Vizuális Kiemelés (Verbatim Provenance)")
    lines.append("")
    lines.append(f"> **Forrás Típusa:** `[SRC: {source_type}]`  ")
    if source_ref:
        lines.append(f"> **Forrás Hivatkozás:** {source_ref}  ")
    lines.append(f"> **Annotált Vizuális PDF:** [annotated_pdfs/](file:///data/wiki/{project}/studies/annotated_pdfs/)  ")
    lines.append(f"> **Döntés-Napló:** [_resolutions/](file:///data/wiki/{project}/studies/_resolutions/)  ")
    lines.append("")
    lines.append("| CTM Változó | Kategória / Szín | Extrahált Érték | Szó Szerinti Idézet (Verbatim Span) | Hely (Oldal / Táblázat) | Konfidencia / Státusz |")
    lines.append("|---|---|---|---|---|---|")

    for h in highlights:
        cat = h.get("category", "AMBIGUOUS_UNCONFIRMED")
        badge = COLOR_PALETTE.get(cat, COLOR_PALETTE["AMBIGUOUS_UNCONFIRMED"])["badge"]
        var = h.get("variable_name", "")
        val = str(h.get("extracted_value", ""))
        span = h.get("search_span", "").replace("\n", " ").strip()
        loc = h.get("location", "")
        conf = h.get("confidence", "HIGH")
        status = h.get("status", "VERIFIED")
        
        status_badge = "✅ HIGH" if conf == "HIGH" else f"⚠️ {status}"
        lines.append(f"| **{var}** | {badge} | `{val}` | *\"{span}\"* | {loc} | {status_badge} |")

    lines.append("")
    lines.append("### 8.1 Verbatim Provenance Részletezés Mezőnként")
    lines.append("")

    for idx, h in enumerate(highlights, 1):
        cat = h.get("category", "")
        badge = COLOR_PALETTE.get(cat, COLOR_PALETTE["AMBIGUOUS_UNCONFIRMED"])["badge"]
        lines.append(f"#### {idx}. {h.get('variable_name')} ({badge})")
        lines.append(f"- **CTM Template v9 Mező:** `{h.get('ctm_field')}`")
        lines.append(f"- **Extrahált Érték:** **{h.get('extracted_value')}**")
        lines.append(f"- **Forrás Helye:** {h.get('location')}")
        lines.append(f"- **Szó Szerinti Idézet:** > *\"{h.get('search_span')}\"*")
        lines.append(f"- **Konfidencia & Döntési Állapot:** `{h.get('confidence')}` ({h.get('status', 'VERIFIED')})")
        if h.get("notes"):
            lines.append(f"- **Audit Megjegyzés:** {h.get('notes')}")
        lines.append("")

    return "\n".join(lines)


def run_highlight_pipeline(
    study_id: str,
    project: str,
    interactive: bool = True,
    auto_resolve: bool = False,
    ingest_file: Optional[str] = None,
    require_reviewed: bool = False,
):
    _check_identifiers(project, study_id)
    studies_dir = Path(WORKSPACE_DIR) / "data" / "wiki" / project / "studies"
    studies_dir.mkdir(parents=True, exist_ok=True)
    with state_write_lock(str(studies_dir / (study_id + ".md"))):
        return _run_highlights(study_id, project, interactive, auto_resolve, ingest_file, require_reviewed)


def _run_highlights(study_id, project, interactive, auto_resolve, ingest_file, require_reviewed):
    print(BANNER)
    print(f"  Projekt:   {project}")
    print(f"  Tanulmány: {study_id}")
    print("  Mód:       --highlight (6+1 Színkódolt Kiemelés & Döntésnapló)")
    print()

    # 1. Meglévő dosszié beolvasása vagy létrehozása
    studies_dir = os.path.join(WORKSPACE_DIR, "data", "wiki", project, "studies")
    dossier_path = os.path.join(studies_dir, f"{study_id}.md")
    
    pmid = None
    if os.path.exists(dossier_path):
        with open(dossier_path, "r", encoding="utf-8") as f:
            content = f.read()
            m = re.search(r"PMID[:\*\[\s]+(\d+)", content)
            if m:
                pmid = m.group(1)

    # 2. Forrás elérhetőség ellenőrzése
    source_type, source_path, source_url = check_source_availability(pmid, project, study_id)
    print(f"  🔍 Forrás Audit: [{source_type}]")
    if source_type == "PMC_XML":
        print(f"     → PMC Open Access cikk elérhető: {source_path} ({source_url})")
    elif source_type == "PDF_FALLBACK":
        print(f"     → Helyi Kiadói PDF beolvasva: {source_path}")
    else:
        print("     🔴 HIÁNYZÓ FORRÁS: Sem PMC XML, sem lokális PDF nem érhető el.")
        print("     Kézi bevitel szükséges a CTM Template v9 kitöltéséhez.")
        return False

    # 3. Plauzitási határok és Döntésnapló betöltése
    res_data = load_resolutions(project, study_id)
    saved_resolutions = res_data.get("resolutions", {})
    if saved_resolutions:
        print(f"  🧠 Korábbi Kutatói Döntésnapló: {len(saved_resolutions)} feloldott döntés betöltve")

    # 4. Tanulmány-specifikus adatkinyerési tételek összeállítása (CTM BoostR és PICO szerint)
    effective_ingest = ingest_file
    if not effective_ingest:
        auto_candidate = os.path.join(WORKSPACE_DIR, "data", "wiki", project, "studies", "_extractions", f"{study_id}.json")
        if os.path.exists(auto_candidate):
            effective_ingest = auto_candidate

    if not effective_ingest:
        raise ValueError("A study-specific extraction JSON is required")
    with open(effective_ingest, encoding="utf-8") as stream:
        payload = json.load(stream)
    if not isinstance(payload, dict) or payload.get("study_id") != study_id:
        raise ValueError("Extraction study_id does not match the requested study")
    if require_reviewed and payload.get("project") != project:
        raise ValueError("Signed-off extraction requires the requested project identifier")
    validated = ExtractionResponseValidator(project).validate(payload)
    if not validated["is_valid"]:
        raise ValueError("; ".join(validated["fatal_errors"]))
    highlights = validated["highlights"]

    # Döntésnapló összevetése (Korábbi döntések érvényesítése)
    source_bytes = Path(source_path).read_bytes() if source_type == "PDF_FALLBACK" else None
    source_digest = hashlib.sha256(source_bytes).hexdigest() if source_bytes is not None else None
    import fitz
    from contextlib import nullcontext
    with (fitz.open(stream=source_bytes, filetype="pdf") if source_digest else nullcontext(None)) as doc:
        for item in highlights:
            if doc is None or not _quote_rects(doc, item["page"], item["search_span"]):
                item.update(confidence="LOW", status="REQUIRES_VERIFICATION",
                            category="AMBIGUOUS_UNCONFIRMED")
                item.setdefault("res_key", item["ctm_field"])
                item.setdefault("question", "A szó szerinti PDF-forrás nem egyértelmű. Mi az ellenőrzött érték?")
                item.setdefault("options", [])
    open_ambiguities = []
    for h in highlights:
        if h.get("confidence") == "LOW":
            res_key = h.get("res_key")
            evidence = [project, study_id, source_digest, source_path, h["ctm_field"], h.get("page"),
                        h["location"], h["search_span"], h["extracted_value"], h.get("options")]
            h["evidence_sha256"] = hashlib.sha256(json.dumps(evidence, ensure_ascii=False).encode()).hexdigest()
            if (source_digest and res_key and res_key in saved_resolutions
                    and saved_resolutions[res_key].get("evidence_sha256") == h["evidence_sha256"]):
                res_info = saved_resolutions[res_key]
                h["confidence"] = "RESOLVED"
                h["extracted_value"] = res_info.get("resolved_value")
                h["status"] = "RESOLVED (Döntésnaplóból betöltve)"
                h["notes"] = f"Döntés rögzítve: {res_info.get('resolved_at')}"
            else:
                open_ambiguities.append(h)

    # 5. Egyszeri Összesített Döntési Jelentés (Human-in-the-Loop)
    print()
    print("═" * 74)
    print(f"  GP3 EXTRACTION AUDIT & DECISION REPORT: {study_id}")
    high_count = sum(1 for h in highlights if h.get("confidence") == "HIGH")
    resolved_count = sum(1 for h in highlights if h.get("confidence") == "RESOLVED")
    print(f"  Státusz: ✅ {high_count} Magas Konfidenciájú adat automatikusan elfogadva")
    if resolved_count > 0:
        print(f"           🧠 {resolved_count} Korábbi bizonytalanság a döntésnaplóból feloldva")
    print(f"           ⚠️ {len(open_ambiguities)} Bizonytalan / ellentmondásos adat megerősítést igényel")
    print("═" * 74)

    if open_ambiguities:
        print("\n  FIGYELEM: Az alábbi tételeknél belső ellentmondás vagy kétértelműség áll fenn:")
        for idx, item in enumerate(open_ambiguities, 1):
            print(f"\n  [{idx}/{len(open_ambiguities)}] VÁLTOZÓ: {item['variable_name']}")
            print(f"      - Helyszín: {item['location']}")
            print(f"      - Kérdés:   {item['question']}")
            for opt_idx, opt in enumerate(item.get("options", []), 1):
                print(f"        ({opt_idx}) {opt}")
            
            # Döntés feloldása
            if not interactive or auto_resolve:
                print("      → Pending human review")
                continue
            try:
                resp = input("      Válassz opciót vagy írj be értéket (Enter: függőben): ").strip()
            except EOFError:
                resp = ""
            if not resp:
                continue
            options = item.get("options", [])
            chosen = options[int(resp)-1] if resp.isdecimal() and 1 <= int(resp) <= len(options) else resp

            # Mentés az aktuális elembe és a döntésnaplóba
            res_key = item.get("res_key", item["variable_name"])
            saved_resolutions[res_key] = {
                "variable_name": item["variable_name"],
                "resolved_value": chosen,
                "evidence_sha256": item["evidence_sha256"],
                "location": item["location"],
                "resolved_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "status": "RESOLVED"
            }
            item["confidence"] = "RESOLVED"
            item["extracted_value"] = chosen
            item["status"] = "RESOLVED (Kutatói döntés)"

        # Döntésnapló perzisztálása
        res_data["resolutions"] = saved_resolutions
        if any(item.get("confidence") == "RESOLVED" for item in open_ambiguities):
            save_resolutions(project, study_id, res_data)
        print("═" * 74)

    # 6. Natív PDF Annotáció (PyMuPDF)
    annotated_pdf_dir = os.path.join(studies_dir, "annotated_pdfs")
    annotated_pdf_path = os.path.join(annotated_pdf_dir, f"{study_id}_annotated.pdf")
    
    if source_type == "PDF_FALLBACK":
        print(f"\n  🎨 PDF Vektoros Színkiemelések hozzáadása ({source_path})...")
        num_annots = annotate_pdf_with_highlights(source_path, annotated_pdf_path, highlights, source_bytes=source_bytes)
        pdf_size_bytes = os.path.getsize(annotated_pdf_path)
        print(f"  ✅ Vektoros Annotált PDF elkészült:")
        print(f"     Elérési út: {annotated_pdf_path}")
        print(f"     Fájlméret:  {pdf_size_bytes} bájt ({pdf_size_bytes / 1024:.1f} KB)")
        print(f"     Annotációk száma: {num_annots} db (6+1 színskála)")
    else:
        print(f"  ⚠️ PDF forrás nem áll rendelkezésre a fizikai annotáláshoz.")

    if not os.path.exists(dossier_path):
        dossier_path = create_dosszié(study_id, project, studies_dir)

    # 7. Markdown Dosszié Section 8 frissítése
    prov_log_md = generate_provenance_log_markdown(highlights, source_type, source_path or source_url, project=project)
    
    if os.path.exists(dossier_path):
        with open(dossier_path, "r", encoding="utf-8") as f:
            dossier_content = f.read()

        # Ha létezik Section 8, felülírjuk, ha nem, a fájl végére illesztjük
        if "## 8. Provenance Log" in dossier_content:
            # Csere a következő ## szekcióig
            pattern = r"## 8\. Provenance Log.*?(?=\n## |\Z)"
            dossier_content = re.sub(pattern, lambda _: prov_log_md, dossier_content, flags=re.DOTALL)
        else:
            dossier_content = dossier_content.rstrip() + "\n\n---\n\n" + prov_log_md + "\n"

        with atomic_text_writer(dossier_path) as f:
            f.write(dossier_content)
        print(f"\n  📝 Markdown Dosszié frissítve a Provenance Log-gal: {dossier_path}")

    pending = sum(h["status"] == "REQUIRES_VERIFICATION" for h in highlights)
    print(f"\n  Provenance log saved. Pending human review: {pending}.")
    print("═" * 74)
    if require_reviewed and pending:
        raise ValueError(f"{pending} extraction field(s) pending review; see dossier")
    return True


def create_dosszié(study_id: str, project: str, output_dir: str) -> str:
    _check_identifiers(project, study_id)
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, f"{study_id}.md")
    
    if os.path.exists(output_path):
        print(f"\n⚠️  FIGYELMEZTETÉS: A dosszié már létezik: {output_path}")
        return output_path
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    content = DOSSZIÉ_TEMPLATE.format(
        study_id=study_id,
        project=project,
        timestamp=timestamp,
    )
    
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)
    
    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="GP3 Extraction Assistant — CTM BoostR 6+1 Színkódolt Kiemelési és Provenance Rendszer"
    )
    parser.add_argument("--study", required=True, help="Study azonosító (pl. Ali_2024)")
    parser.add_argument("--project", required=True, help="Projekt slug (pl. meta_hyperglycaemia)")
    parser.add_argument("--highlight", action="store_true", help="Színkódolt PDF annotáció és Provenance Log generálás")
    parser.add_argument("--auto-resolve", action="store_true", help="Nem interaktív mód; csak azonos forráshoz mentett emberi döntés alkalmazható")
    parser.add_argument("--non-interactive", action="store_true", help="Nem interaktív futtatás")
    parser.add_argument("--generate-prompt", action="store_true", help="Template-alapú LLM prompt generálása az Excel sablonból")
    parser.add_argument("--output-prompt", default=None, help="Mentési útvonal a generált promptnak (.md)")
    parser.add_argument("--ingest-extraction", default=None, help="JSON kinyerési fájl betöltése és validálása a kiemeléshez")
    parser.add_argument("--require-reviewed", action="store_true", help="Exit with failure if the provenance log has unresolved fields")
    args = parser.parse_args()
    if (args.ingest_extraction or args.require_reviewed) and (not args.highlight or args.generate_prompt):
        parser.error("Extraction ingest and review require --highlight mode")

    if args.generate_prompt:
        print(BANNER)
        print(f"  Projekt:   {args.project}")
        print(f"  Tanulmány: {args.study}")
        print("  Mód:       --generate-prompt (Template-alapú Prompt Generálás)")
        
        # Forrás szöveg keresése
        source_type, source_path, source_url = check_source_availability(None, args.project, args.study)
        full_text = ""
        if source_type in ("PDF_FALLBACK", "PMC_XML") and source_path and os.path.exists(source_path):
            try:
                import pypdf
                reader = pypdf.PdfReader(source_path)
                pages_text = [p.extract_text() or "" for p in reader.pages]
                full_text = "\n\n--- PAGE BREAK ---\n\n".join(pages_text)
                print(f"  📄 Forrás PDF beolvasva: {len(reader.pages)} oldal ({len(full_text)} karakter)")
            except Exception as e:
                print(f"  ⚠️ Nem sikerült a PDF szövegének kinyerése: {e}")
        
        out_prompt_path = args.output_prompt
        if not out_prompt_path:
            prompts_dir = os.path.join(WORKSPACE_DIR, "projects", args.project, "prompts")
            os.makedirs(prompts_dir, exist_ok=True)
            out_prompt_path = os.path.join(prompts_dir, f"{args.study}_prompt.md")
        
        gen = TemplatePromptGenerator(args.project, args.study)
        study_meta = {
            "first_author": args.study.split("_")[0],
            "year": args.study.split("_")[-1] if "_" in args.study else ""
        }
        saved_p = gen.save_prompt_markdown(out_prompt_path, full_text or "[FULL-TEXT PLACEHOLDER]", study_meta)
        print(f"  ✅ CTM BoostR Prompt Sikeresen Elmentve:")
        print(f"     Elérési út: {saved_p}")
        print(f"     Mezők száma a sablonból: {sum(len(v) for v in gen.parsed_template.values())} db")
        return

    if args.highlight:
        try:
            completed = run_highlight_pipeline(
                args.study, args.project, interactive=not (args.non_interactive or args.auto_resolve),
                auto_resolve=args.auto_resolve, ingest_file=args.ingest_extraction,
                require_reviewed=args.require_reviewed)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Extraction failed: {exc}\n")
        if not completed:
            parser.exit(1, "Full text unavailable\n")
    else:
        print(BANNER)
        output_dir = os.path.join(WORKSPACE_DIR, "data", "wiki", args.project, "studies")
        print(f"  Projekt:  {args.project}")
        print(f"  Tanulmány: {args.study}")
        print(f"  Célkönyvtár: {output_dir}")
        print()
        print("  ⛔ FONTOS: Ez a script CSAK üres sablont hoz létre kiemelés nélkül.")
        print("     A kiemeléshez és provenance generáláshoz add meg a --highlight kapcsolót!")
        print("     A template-alapú prompt generáláshoz add meg a --generate-prompt kapcsolót!")
        output_path = create_dosszié(args.study, args.project, output_dir)
        print(f"  ✅ Dosszié sablon létrehozva: {output_path}")


if __name__ == "__main__":
    main()
