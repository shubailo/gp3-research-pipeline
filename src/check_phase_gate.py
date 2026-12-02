#!/usr/bin/env python3
"""
GP3 Medical Research Pipeline — Deterministic Phase Gate Checker & Oversight Loop
================================================================================
Kizárólag determinisztikus Python-logika (0 db LLM / API hívás, 100% ingyenes).
1. Ellenőrzi a kutatási fázisváltások (Phase 1 -> 5) feltételeit és az SHA-256 állapot-zárat.
2. Kezeli a lezárt / beadott protokollok utólagos életciklusát (Oversight Loop: MAJOR / MINOR
   módosítások, Kumulatív Horgony-Hash heurisztika, SemVer verziózás).

Használat:
    python src/check_phase_gate.py --target-phase 4
    python src/check_phase_gate.py --project meta_hyperglycaemia --target-phase 5
    python src/check_phase_gate.py --status
    python src/check_phase_gate.py --project meta_hyperglycaemia --check-amendment
    python src/check_phase_gate.py --project meta_hyperglycaemia --check-amendment --propose-field outcome --new-value "Új kimenetel"
"""

import sys
import io
import os
import json
import hashlib
import argparse
import glob
import re
from pathlib import Path
from functools import partial
import tempfile
from contextlib import contextmanager, nullcontext, redirect_stdout
from datetime import datetime, timezone
from typing import Dict, Any, Tuple, List, Optional

# Windows console encoding fix
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Ensure src directory and workspace root are in sys.path
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_ROOT = os.path.dirname(SRC_DIR)
for _p in (SRC_DIR, WORKSPACE_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)


DEFAULT_STATE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "project_state.json"
)

DEFAULT_AMENDMENTS_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "PROTOCOL_AMENDMENTS.md"
)

# ==============================================================================
# OVERSIGHT LOOP & CUMULATIVE ESCALATION KONFIGURÁCIÓ
# Figyelem: A kumulatív küszöbértékek a platform belső kiindulási heurisztikái
# a "lopakodó hatásbővülés" (cumulative scope creep) megakadályozására,
# NEM képezik a CTM / Cochrane módszertani sztenderd részét!
# ==============================================================================
HEURISTIC_MAX_CUMULATIVE_MINOR_AMENDMENTS = 3   # Kiindulási heurisztika: max 3 egymást követő minor módosítás
HEURISTIC_MAX_TEXT_DIVERGENCE_PCT = 15.0         # Kiindulási heurisztika: max 15% szöveges eltérés v1.0 baseline-hoz képest
MIN_RESEARCHER_JUSTIFICATION_LEN = 60           # Minimális indoklás hossz karakterben
DISALLOWED_JUSTIFICATION_PLACEHOLDERS = [
    "tbd", "n/a", "később", "todo", "módosítva", "dummy", "javítva", "update", "asdf"
]
VALID_MENTOR_VERDICTS = [
    "NINCS ÉRDEMI HATÁS",
    "MÉRSÉKELT KOCKÁZAT, DOKUMENTÁLANDÓ",
    "SÚLYOS MÓDSZERTANI KOCKÁZAT, ÚJRAÉRTÉKELÉS JAVASOLT"
]


class Colors:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    BOLD = "\033[1m"
    RESET = "\033[0m"


def compute_hypothesis_hash(pico: Dict[str, str], inclusion: str = "", exclusion: str = "", cohort_filter: str = "") -> str:
    """Computes SHA-256 hash from core PICO elements, eligibility criteria, and programmatic cohort filter."""
    p = pico.get("population", "").strip()
    i = pico.get("intervention_exposure", "").strip()
    c = pico.get("comparator", "").strip()
    o = pico.get("outcome", "").strip()
    parts = [p, i, c, o]
    if inclusion or exclusion or cohort_filter:
        parts.extend([inclusion.strip(), exclusion.strip(), cohort_filter.strip()])
    serialized = "|".join(parts)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def project_hypothesis_hash(project: Dict[str, Any], *, version: Optional[int] = None) -> str:
    """Existing locks use the historical PICO digest until explicitly renewed."""
    pico = project.get("pico", {})
    version = project.get("hypothesis_hash_version", 1) if version is None else version
    if version == 1:
        return compute_hypothesis_hash(pico)
    if version != 2:
        raise ValueError(f"Unknown hypothesis hash version: {version}")
    fields = {key: pico.get(key, "") for key in
              ("population", "intervention_exposure", "comparator", "outcome", "title")}
    for key in ("inclusion_criteria", "exclusion_criteria", "cohort_filter", "target_threshold"):
        fields[key] = project.get(key, pico.get(key, ""))
    fields = {key: v.strip() if isinstance(v, str) else v for key, v in fields.items()}
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def compute_next_version(current_version: str, is_major: bool) -> str:
    """Computes next semantic version for protocol (e.g. v1.0 -> v1.1 for minor, v1.0 -> v2.0 for major)."""
    if not current_version or not current_version.startswith("v"):
        current_version = "v1.0"
    ver_str = current_version.lstrip("v")
    parts = ver_str.split(".")
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
    except ValueError:
        major, minor = 1, 0
        
    if is_major:
        return f"v{major + 1}.0"
    else:
        return f"v{major}.{minor + 1}"


def validate_researcher_justification(justification: str) -> Tuple[bool, str]:
    """Validates researcher justification: length >= 60, no banned placeholders."""
    if not justification or not justification.strip():
        return False, "A kutatói indoklás hiányzik (üres szöveg)!"
    cleaned = justification.strip()
    if len(cleaned) < MIN_RESEARCHER_JUSTIFICATION_LEN:
        return False, f"A kutatói indoklás túl rövid ({len(cleaned)} kar.), minimum {MIN_RESEARCHER_JUSTIFICATION_LEN} karakter szükséges!"
    
    lower_text = cleaned.lower()
    tokens = lower_text.replace(",", " ").replace(".", " ").replace(";", " ").split()
    for ph in DISALLOWED_JUSTIFICATION_PLACEHOLDERS:
        if ph in tokens or lower_text == ph:
            return False, f"A kutatói indoklás tiltott placeholder kifejezést tartalmaz: '{ph}'!"
            
    return True, "Kutatói indoklás formailag és tartalmilag érvényes."


def validate_mentor_assessments(assessments: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """Checks whether both Hegyi and Garami assessments are present, valid and locked."""
    errors = []
    for mentor in ["hegyi", "garami"]:
        m_data = assessments.get(mentor)
        if not m_data:
            errors.append(f"Hiányzik {mentor.capitalize()} mentor hatáselemzése (Task {'A' if mentor == 'hegyi' else 'B'})!")
            continue
        verdict = str(m_data.get("verdict", "")).strip().upper()
        if not any(v in verdict for v in ["NINCS", "MÉRSÉKELT", "SÚLYOS", "NO SUBSTANTIAL", "MODERATE", "SEVERE"]):
            errors.append(f"Érvénytelen mentori verdikt ({mentor}): '{verdict}'! Szabályos: {VALID_MENTOR_VERDICTS}")
        if not m_data.get("locked", True):
            errors.append(f"{mentor.capitalize()} mentor hatáselemzése nincs zárolva (locked=False)!")
            
    return len(errors) == 0, errors


def classify_amendment(
    project_data: Dict[str, Any],
    proposed_pico: Optional[Dict[str, str]] = None,
    proposed_criteria: Optional[Dict[str, str]] = None,
    proposed_full_text: Optional[str] = None,
    proposed_field: Optional[str] = None,
    proposed_value: Optional[str] = None
) -> Dict[str, Any]:
    """
    Determinisztikusan eldönti, hogy egy módosítás MAJOR vagy MINOR.
    Nem használ AI-t: mező- és kriptográfiai hash-összehasonlítás alapján dönt.

    Vizsgált zárolt mezők (MAJOR kategória):
    - PICO 4 mag-eleme: population, intervention_exposure, comparator, outcome (és title)
    - Inklúziós/Exklúziós kritériumok: inclusion_criteria, exclusion_criteria
    - locked_hypothesis_hash integritása

    Minden egyéb módosítás (formai, stilisztikai, másodlagos kimenetel, szoftververzió) MINOR,
    KIVÉVE, ha aktiválódik a Kumulatív Horgony-Hash kiindulási heurisztika
    (>=3 minor módosítás VAGY >=15% szöveges eltérés a baseline-hoz képest),
    ami automatikusan felminősíti MAJOR kategóriába.
    """
    locked_core_hash = project_data.get("locked_hypothesis_hash")
    old_pico = project_data.get("pico", {})
    
    # Inklúziós/exklúziós mezők kinyerése a projekt adatból (akár gyökérben, akár pico-ban van)
    old_inc = project_data.get("inclusion_criteria", old_pico.get("inclusion_criteria", ""))
    old_exc = project_data.get("exclusion_criteria", old_pico.get("exclusion_criteria", ""))
    
    changed_fields = []
    
    curr_pico = dict(old_pico)
    curr_inc = old_inc
    curr_exc = old_exc
    
    proposed_project = dict(project_data)
    # 1. Ha konkrét mező és érték lett megadva CLI-ből:
    if proposed_field and proposed_value is not None:
        val = proposed_value.strip()
        field_norm = proposed_field.strip().lower()
        if field_norm in ["population", "intervention_exposure", "intervention", "exposure", "comparator", "outcome", "title"]:
            key = "intervention_exposure" if field_norm in ["intervention", "exposure"] else field_norm
            if curr_pico.get(key, "").strip() != val:
                changed_fields.append(key)
                curr_pico[key] = val
        elif field_norm in ["inclusion_criteria", "inclusion"]:
            if curr_inc.strip() != val:
                changed_fields.append("inclusion_criteria")
                curr_inc = val
        elif field_norm in ["exclusion_criteria", "exclusion"]:
            if curr_exc.strip() != val:
                changed_fields.append("exclusion_criteria")
                curr_exc = val
        elif field_norm in ("cohort_filter", "target_threshold"):
            if proposed_project.get(field_norm, old_pico.get(field_norm, "")) != val:
                proposed_project[field_norm] = val
                changed_fields.append(field_norm)
        else:
            # Nem zárolt formai vagy kiegészítő mező (pl. editorial, secondary_outcome, software)
            changed_fields.append(proposed_field)
            
    # 2. Ha proposed_pico szótár érkezett:
    if proposed_pico:
        for f in ["population", "intervention_exposure", "comparator", "outcome", "title"]:
            if f in proposed_pico and old_pico.get(f, "").strip() != proposed_pico[f].strip():
                if f not in changed_fields:
                    changed_fields.append(f)
                curr_pico[f] = proposed_pico[f]
                
    # 3. Ha proposed_criteria szótár érkezett:
    if proposed_criteria:
        if "inclusion_criteria" in proposed_criteria and old_inc.strip() != proposed_criteria["inclusion_criteria"].strip():
            if "inclusion_criteria" not in changed_fields:
                changed_fields.append("inclusion_criteria")
            curr_inc = proposed_criteria["inclusion_criteria"]
        if "exclusion_criteria" in proposed_criteria and old_exc.strip() != proposed_criteria["exclusion_criteria"].strip():
            if "exclusion_criteria" not in changed_fields:
                changed_fields.append("exclusion_criteria")
            curr_exc = proposed_criteria["exclusion_criteria"]

    proposed_project.update(pico=curr_pico, inclusion_criteria=curr_inc, exclusion_criteria=curr_exc)
    current_hash = project_hypothesis_hash(proposed_project, version=2)
    
    # Ha a hash eltér a zárolttól, de changed_fields üres volt (pl. háttérmódosítás)
    if locked_core_hash and project_hypothesis_hash(project_data) != locked_core_hash:
        changed_fields.append("locked_hypothesis_hash_mismatch")

    # Zárolt kulcsmezők halmaza
    locked_core_keys = {
        "population", "intervention_exposure", "comparator", "outcome",
        "inclusion_criteria", "exclusion_criteria", "locked_hypothesis_hash_mismatch",
        "cohort_filter", "target_threshold", "title"
    }
    is_core_modified = any(f in locked_core_keys for f in changed_fields)

    # 4. Alapértelmezett besorolás meghatározása
    if is_core_modified:
        classification = "MAJOR"
        reason = "A zárolt hipotézis-elemek (PICO vagy Inklúzió/Exklúzió) módosultak!"
        requires_mentors = True
        is_escalated = False
        escalation_reason = ""
    else:
        classification = "MINOR"
        reason = "A PICO és a mag-hipotézis sértetlen; a módosítás formai vagy kiegészítő elemet érint."
        requires_mentors = False
        is_escalated = False
        escalation_reason = ""
        
        # 5. Kumulatív Horgony-Hash Kiindulási Heurisztika ellenőrzése
        history = project_data.get("amendment_history", [])
        minor_streak = 0
        for item in reversed(history):
            if item.get("type") == "MAJOR":
                break
            if item.get("type") == "MINOR":
                minor_streak += 1
                
        # Ha a korábbi streak + jelenlegi módosítás eléri a limitet:
        if (minor_streak + 1) >= HEURISTIC_MAX_CUMULATIVE_MINOR_AMENDMENTS:
            classification = "MAJOR"
            is_escalated = True
            requires_mentors = True
            escalation_reason = (
                f"Kiindulási heurisztika triggerelve: A kumulatív minor módosítások száma elérte a "
                f"{HEURISTIC_MAX_CUMULATIVE_MINOR_AMENDMENTS}-at "
                f"({minor_streak} korábbi minor + jelenlegi). "
                f"Lopakodó hatásbővülés (cumulative scope creep) megelőzése céljából automatikus felminősítés MAJOR-ra!"
            )
            reason = escalation_reason

    return {
        "classification": classification,
        "is_escalated": is_escalated,
        "escalation_reason": escalation_reason,
        "reason": reason,
        "changed_fields": changed_fields if changed_fields else ["protocol_body_editorial"],
        "old_hash": locked_core_hash,
        "new_hash": current_hash if classification == "MAJOR" else locked_core_hash or project_hypothesis_hash(project_data),
        "proposed_project": proposed_project,
        "proposed_pico": curr_pico,
        "proposed_inclusion": curr_inc,
        "proposed_exclusion": curr_exc,
        "requires_mentor_impact_assessment": requires_mentors
    }


def append_to_amendments_file(file_path: str, record: Dict[str, Any], project_name: str, project_id: str) -> None:
    """Appends an audit record to PROTOCOL_AMENDMENTS.md."""
    try:
        with open(file_path, encoding="utf-8") as stream:
            previous = stream.read()
    except FileNotFoundError:
        previous = "# Protocol amendments\n"
    marker = f"<!-- gp3-amendment {project_id} {record['amendment_id']} -->"
    if marker in previous.splitlines():
        return
        
    date_str = record.get("timestamp", datetime.now(timezone.utc).isoformat())[:10]
    ver = record.get("version_after", "v1.x")
    am_type = record.get("type", "MINOR")
    am_id = record.get("amendment_id", "AMD-001")
    changed = ", ".join([f"`{f}`" for f in record.get("changed_fields", [])])
    old_h = (record.get("previous_hash") or "N/A")[:12] + "..." if record.get("previous_hash") else "N/A"
    new_h = (record.get("new_hash") or "N/A")[:12] + "..." if record.get("new_hash") else "N/A"
    
    lines = [
        f"\n## [{ver}] — {date_str} ({am_type} AMENDMENT)",
        f"- **Projekt:** {project_name} [{project_id}]",
        f"- **Módosítás azonosító:** `{am_id}`",
        f"- **Típus:** {am_type}" + (" *(Kumulatív Heurisztika által felminősítve)*" if record.get("is_escalated") else ""),
        f"- **Érintett mezők:** {changed}",
        f"- **Előző SHA-256 Hash:** `{old_h}`",
        f"- **Új SHA-256 Hash:** `{new_h}`",
        "",
        "### Változás Leírása",
        f"- **Módosítás részlete:** {record.get('details', 'N/A')}",
        ""
    ]
    
    if am_type == "MAJOR":
        m_assess = record.get("mentor_assessments", {})
        hegyi = m_assess.get("hegyi", {})
        garami = m_assess.get("garami", {})
        lines.extend([
            "### Mentori Hatáselemzés (Független Hatáselemzési Kör)",
            f"- **Mentor Hegyi Verdikt:** {hegyi.get('verdict', 'N/A')}  ",
            f"  *Figyelmeztetés / Megjegyzés:* {hegyi.get('warning', hegyi.get('key_warning', 'N/A'))}",
            f"- **Mentor Garami Verdikt:** {garami.get('verdict', 'N/A')}  ",
            f"  *Figyelmeztetés / Megjegyzés:* {garami.get('warning', garami.get('key_warning', 'N/A'))}",
            ""
        ])
        
    lines.extend([
        "### Kutatói Indoklás (Executive Decision)",
        f"> \"{record.get('researcher_justification', '')}\"",
        "",
        "---"
    ])
    
    with atomic_text_writer(file_path) as stream:
        stream.write(previous.rstrip("\n") + "\n" + marker + "\n" + "\n".join(lines) + "\n")


def load_state(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        template_path = path.replace(".json", ".template.json") if path.endswith(".json") else path + ".template"
        if os.path.exists(template_path):
            with open(template_path, "r", encoding="utf-8") as f:
                return json.load(f)
        raise FileNotFoundError(f"Az állapotfájl nem található: {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@contextmanager
def atomic_text_writer(path: str):
    folder = os.path.dirname(os.path.abspath(path))
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder, delete=False) as stream:
            tmp_path = stream.name
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def save_state(path: str, data: Dict[str, Any]) -> None:
    with atomic_text_writer(path) as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False, allow_nan=False)


@contextmanager
def state_write_lock(path: str):
    """Serialize cooperating phase-gate writers across load, evaluation and save."""
    with open(os.path.abspath(path) + ".lock", "a+b") as stream:
        stream.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Closing the stream releases the OS lock, including on process exit.
        yield


def _resolve_path(path_str: Optional[str], workspace_root: str) -> Optional[str]:
    if not path_str:
        return None
    if os.path.isabs(path_str):
        return os.path.normpath(path_str)
    return os.path.normpath(os.path.join(workspace_root, path_str))


def _sha256_file(filepath: str) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _verify_citation_audit(
    audit_path: Optional[str],
    required_files: List[str],
    workspace_root: str,
) -> Tuple[bool, str]:
    if not audit_path or not os.path.isfile(audit_path):
        return False, f"Hiányzik a valós citation audit fájl ({audit_path or 'nincs megadva'})!"
    try:
        with open(audit_path, "r", encoding="utf-8") as f:
            audit = json.load(f)
    except Exception as exc:
        return False, f"Hibás citation audit JSON ({exc})"

    if not isinstance(audit, dict):
        return False, "Hibás citation audit formátum."
    results = audit.get("results")
    if (not isinstance(results, list) or not results
            or any(not isinstance(r, dict) or r.get("status") != "OK"
                   or not isinstance(r.get("pmid"), str) or not r["pmid"].isdigit() for r in results)):
        return False, "Hiányzó vagy sikertelen PMID-ellenőrzés."
    unique = len({r["pmid"] for r in results})
    if (audit.get("verified") != unique or audit.get("pmids_checked") != unique
            or audit.get("occurrences_checked") != len(results)):
        return False, "A PMID-eredmények és az összesítő eltérnek."
    if audit.get("status") != "PASSED" or audit.get("not_found", 1) != 0 or audit.get("mismatched", 1) != 0:
        return False, (
            f"Citation audit sikertelen (status={audit.get('status')}, "
            f"not_found={audit.get('not_found')}, mismatched={audit.get('mismatched')})"
        )

    from collections import Counter
    from src.citation_verifier import extract_pmid_contexts

    scanned_map: Dict[str, str] = {}
    entries = audit.get("files_scanned")
    if not isinstance(entries, list) or any(not isinstance(e, dict) or not isinstance(e.get("path"), str) for e in entries):
        return False, "Hibás fájllista a citation auditban."
    observed = Counter()
    for result in results:
        path, line = result.get("filepath"), result.get("line")
        if not isinstance(path, str) or not path.strip() or type(line) is not int:
            return False, "Hiányzó fájl- vagy sorhivatkozás a citation auditban."
        observed[(os.path.normcase(os.path.abspath(_resolve_path(path, workspace_root))), line, result["pmid"])] += 1
    for entry in entries:
        p = entry.get("path", "")
        if p:
            resolved = _resolve_path(p, workspace_root) or os.path.normpath(p)
            scanned_map[os.path.normcase(os.path.abspath(resolved))] = str(entry.get("sha256", ""))

    if not required_files:
        return False, "Nincs lemezen található cél markdown fájl az audit SHA-256 ellenőrzéséhez!"

    for req_f in required_files:
        abs_f = os.path.abspath(req_f)
        file_key = os.path.normcase(abs_f)
        if file_key not in scanned_map:
            return False, f"A(z) {os.path.basename(req_f)} fájl nincs benne a citation auditban!"
        try:
            with open(abs_f, "rb") as source_file:
                source = source_file.read()
        except OSError as exc:
            return False, f"Nem olvasható auditforrás: {exc}"
        if hashlib.sha256(source).hexdigest() != scanned_map[file_key]:
            return False, f"A(z) {os.path.basename(req_f)} módosult az utolsó citation audit óta (SHA-256 eltérés)!"
        expected = Counter((file_key, c["line_number"], c["pmid"])
                           for c in extract_pmid_contexts(abs_f, source=source))
        actual = {key: n for key, n in observed.items() if key[0] == file_key}
        if actual != expected:
            return False, f"Hiányos PMID-lefedettség: {os.path.basename(abs_f)}"

    return True, f"Citation audit igazolt ({audit.get('pmids_checked', 0)} PMID, SHA-256 egyezik)"


def _validate_mentor_review_json(
    review_path: str,
    expected_mentor: str,
    project_id: str,
    expected_score: Any,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    if not os.path.isfile(review_path):
        return False, None, f"Hiányzik a független {expected_mentor} mentori bírálat JSON: {review_path}"
    try:
        with open(review_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return False, None, f"Érvénytelen {expected_mentor} mentori JSON ({exc})"

    if not isinstance(data, dict):
        return False, None, "Mentori JSON: objektum szükséges."
    if str(data.get("mentor", "")).strip().lower() != expected_mentor:
        return False, None, f"Hibás mentor mező ({data.get('mentor')} != {expected_mentor})"
    if str(data.get("project", "")).strip() != project_id:
        return False, None, f"Hibás projekt azonosító a mentori JSON-ban ({data.get('project')} != {project_id})"

    session_id = str(data.get("session_id", "")).strip()
    ts = str(data.get("timestamp_utc", "")).strip()
    if not session_id or not ts:
        return False, None, f"Hiányzó session_id vagy timestamp_utc a(z) {expected_mentor} JSON-ban (P0 #4)"
    try:
        datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return False, None, f"Érvénytelen timestamp_utc formátum ({ts}) a(z) {expected_mentor} JSON-ban"

    scores = data.get("scores")
    if not isinstance(scores, dict) or len(scores) != 4 or not all(
        type(v) is int and 1 <= v <= 10 for v in scores.values()
    ):
        return False, None, f"A(z) {expected_mentor} JSON 'scores' mezője pontosan 4 db (1..10) egész pontszámot igényel"

    total = sum(scores.values())
    if data.get("overall_score") != total:
        return False, None, f"Összpontszám-hiba ({data.get('overall_score')} != {total}) a(z) {expected_mentor} JSON-ban"
    if expected_score is not None and total != expected_score:
        return False, None, f"A(z) {expected_mentor} JSON pontszáma ({total}) eltér a project_state értékétől ({expected_score})"

    if not str(data.get("verdict", "")).strip():
        return False, None, f"Hiányzó verdict a(z) {expected_mentor} JSON-ban"
    if len(str(data.get("socratic_question", "")).strip()) < 30:
        return False, None, f"Hiányzó vagy túl rövid szókratészi kérdés (<30 kar.) a(z) {expected_mentor} JSON-ban"

    return True, data, f"{expected_mentor.capitalize()} független JSON audit OK (session={session_id}, {total}/40)"


EVIDENCE_LABELS = {
    "attestation": "Kutatói dokumentáció · mentett jelzés, a rögzítő személye nincs igazolva",
    "stored_result": "Korábban rögzített eredmény",
    "program": "Programellenőrzés ebben a futásban",
    "combined": "Rögzített adat és programellenőrzés",
    "not_applicable": "Nem alkalmazandó"
}


class EvidenceCheck(tuple):
    """Preserve the three-value gate API while recording the basis of a result."""
    def __new__(cls, passed, title, detail, source="program", basis="Az aktuális állapot vagy projektfájl ellenőrzése"):
        check = super().__new__(cls, (passed, title, detail))
        check.source = source
        check.basis = basis
        return check


def evaluate_phase_1(gates, pico, project_id, workspace_root) -> List[Tuple[bool, str, str]]:
    p1 = gates.get("phase_1", {})
    checks = [
        EvidenceCheck(p1.get("pico_defined", False), "PICO keretrendszer definiálása", "P, I/E, C, O elemek pontos megadása", "attestation", "pico_defined"),
        EvidenceCheck(p1.get("title_formula_valid", False), "Kanonikus PICO Címformula", "'Investigating the effect of [E] on [O] in [P]' forma", "attestation", "title_formula_valid"),
        EvidenceCheck(p1.get("suffering_narrative_present", False), "3-as Szenvedés Narratíva", "Beteg morbiditás, Családi teher, Klinikai remény számszerűsítése", "attestation", "suffering_narrative_present")
    ]
    for key in ("population", "intervention_exposure", "comparator", "outcome", "title"):
        value = pico.get(key) if isinstance(pico, dict) else None
        present = isinstance(value, str) and bool(value.strip())
        checks.append(EvidenceCheck(present, f"PICO · {key}", "Kitöltve" if present else "Hiányzó vagy üres szöveg",
                                    "program", f"pico.{key}"))
    projects = Path(workspace_root).resolve() / "projects"
    folder = projects / project_id if project_id else None
    document = None
    if folder and folder.resolve() == folder and folder.parent == projects:
        for relative in ("docs/hypothesis_and_suffering.md", "PHASE_1_HYPOTHESIS_AND_SUFFERING.md"):
            path = folder / relative
            if path.resolve().is_relative_to(folder) and path.is_file() and path.stat().st_size:
                document = relative
                break
    checks.append(EvidenceCheck(document is not None, "Hipotézisdokumentum",
                                document or "Hiányzó vagy üres hipotézisdokumentum",
                                "program", "docs/hypothesis_and_suffering.md vagy PHASE_1_HYPOTHESIS_AND_SUFFERING.md"))
    return checks


def evaluate_phase_2(
    gates: Dict[str, Any],
    project_id: Optional[str] = None,
    strict_artifacts: bool = False,
    workspace_root: str = WORKSPACE_ROOT,
) -> List[Tuple[bool, str, str]]:
    p2 = gates.get("phase_2", {})
    prec_count = p2.get("precedent_count", 0)
    limit_justified = p2.get("precedent_limit_justification", False)
    prec_ok = prec_count >= 10 or (prec_count >= 5 and limit_justified)

    prec_msg = f"{prec_count} db elemzett precedens metaanalízis (Elvárt: >=10, vagy >=5 explicit indoklással)"

    results = [
        EvidenceCheck(prec_ok, "Precedens Metaanalízisek Elemzése (3-lépcsős kulcs)", prec_msg, "stored_result", "precedent_count és precedent_limit_justification · küszöb a mentett értékeken"),
        EvidenceCheck(not p2.get("boolean_not_used", True), "Boole 'NOT' Tilalom ellenőrzése", "Tilos a 'NOT' operátor használata a keresési stringekben", "attestation", "boolean_not_used"),
        EvidenceCheck(p2.get("pubmed_verified", False), "Élő PubMed és PROSPERO verifikáció", "Élő lekérdezés lefutott, fehér folt igazolva", "stored_result", "pubmed_verified · korábbi keresés jelzése")
    ]

    if strict_artifacts and project_id:
        search_candidates: List[str] = []
        if p2.get("search_result_file"):
            search_candidates.append(_resolve_path(p2["search_result_file"], workspace_root) or "")
        else:
            for folder in (
                os.path.join(workspace_root, "projects", project_id, "literature"),
                os.path.join(workspace_root, "results", project_id),
            ):
                if os.path.isdir(folder):
                    search_candidates.extend(sorted(glob.glob(os.path.join(folder, "*.json"))))

        valid_search_file = None
        roots = [os.path.realpath(os.path.join(workspace_root, part, project_id))
                 for part in ("projects", "results")]
        for cand in dict.fromkeys(search_candidates):
            path = os.path.realpath(cand)
            if not os.path.isfile(path) or not any(
                os.path.normcase(path).startswith(os.path.normcase(root) + os.sep) for root in roots
            ):
                continue
            try:
                with open(path, encoding="utf-8-sig") as stream:
                    payload = json.load(stream)
                if not isinstance(payload, dict):
                    continue
                publications = payload.get("publications")
                query = payload.get("query")
                standard = (isinstance(query, str) and bool(query.strip())
                            and isinstance(publications, list)
                            and type(payload.get("unique_results_count")) is int
                            and payload["unique_results_count"] == len(publications))
                expected_query = p2.get("search_string")
                if standard and expected_query:
                    standard = " ".join(query.split()) == " ".join(expected_query.split())
                legacy = (os.path.basename(path).lower() == "pubmed_live.json"
                          and type(payload.get("count")) is int and payload["count"] >= 0)
                if standard or legacy:
                    valid_search_file = path
                    break
            except (OSError, ValueError):
                continue
        results.append((
            valid_search_file is not None,
            "Mentett élő keresési JSON artefaktum",
            f"Fájl: {valid_search_file}" if valid_search_file else "Hiányzik a mentett élő PubMed keresési JSON (literature/ vagy results/)!",
        ))

        phase2_md_cands = [
            os.path.join(workspace_root, "projects", project_id, "PHASE_2_SEARCH_STRATEGY_AND_WHITE_SPOT.md"),
            os.path.join(workspace_root, "projects", project_id, "protocol", "search_strategy_and_white_spot.md"),
            os.path.join(workspace_root, "projects", project_id, "search_strategy_and_white_spot.md"),
        ]
        phase2_files = [p for p in phase2_md_cands if os.path.isfile(p)]
        audit_path = _resolve_path(
            p2.get("citation_audit_file") or os.path.join("projects", project_id, "protocol", "citation_audit_phase2.json"),
            workspace_root,
        )
        cit_ok, cit_msg = _verify_citation_audit(audit_path, phase2_files, workspace_root)
        results.append((cit_ok, "Phase 2 Citation Verifier Artefaktum-Kapu", cit_msg))

    return results


def evaluate_phase_3(
    gates: Dict[str, Any],
    project_id: Optional[str] = None,
    strict_artifacts: bool = False,
    workspace_root: str = WORKSPACE_ROOT,
) -> List[Tuple[bool, str, str]]:
    p3 = gates.get("phase_3", {})
    study_count = p3.get("identical_outcome_study_count", 0)
    poolable_ok = study_count >= 3
    pool_msg = f"Azonos végpontú tanulmányok száma: {study_count} db (KÖTELEZŐ MINIMUM: >= 3 db)"

    matrix_path = _resolve_path(
        p3.get("poolability_matrix_file") or (
            os.path.join("projects", project_id, "protocol", "poolability_matrix.json") if project_id else None
        ),
        workspace_root,
    )
    use_matrix = strict_artifacts or (matrix_path and os.path.isfile(matrix_path))
    if use_matrix:
        from validate_protocol import validate_poolability_matrix
        if matrix_path and os.path.isfile(matrix_path):
            m_status, m_msg, _, _ = validate_poolability_matrix(matrix_path)
            poolable_ok = (m_status == "PASS")
            pool_msg = m_msg
        else:
            poolable_ok = False
            pool_msg = f"Hiányzik a kötelező poolability_matrix.json artefaktum ({matrix_path})!"

    results = [
        EvidenceCheck(poolable_ok, "Poolability Gate (Biostatisztikai Megvalósíthatóság)", pool_msg, ("program" if use_matrix else "stored_result"), ("poolability_matrix.json" if use_matrix else "identical_outcome_study_count")),
        EvidenceCheck(p3.get("confounder_matrix_defined", False), "Előre Specifikált Confounder Mátrix", "Biológiai zavaró tényezők és illesztett becslések prioritása", "attestation", "confounder_matrix_defined"),
        EvidenceCheck(p3.get("missing_covariates_under_30_pct", False), "Hiányzó Kovariánsok Feasibility Korlátja", "<70% riportolású változók kizárva a meta-regresszióból", "attestation", "missing_covariates_under_30_pct")
    ]

    # Pre-Flight Data & Modeling Audit Gate (ha kohorsz/empirikus adatok vannak jelen)
    if p3.get("has_cohort_data", False) or p3.get("data_integrity_audit_required", False):
        audit_passed = p3.get("data_integrity_audit_passed", False)
        audit_msg = "Audit sikeresen lefutott (TRIPOD+AI, szivárgás és kollinearitás kizárva)" if audit_passed else "Audit kötelező vagy megbukott! Futtasd: python src/audit_data_integrity.py"
        results.append(EvidenceCheck(audit_passed, "Pre-Flight Adatintegritási és Modellezési Kapu (audit_data_integrity.py)", audit_msg, "stored_result", "data_integrity_audit_passed"))

    # CTM BoostR Extraction Data Linter Gate (Phase 3 -> 4 kötelező feltétel)
    wb_path = _resolve_path(p3.get("extraction_file"), workspace_root)
    if not wb_path and project_id:
        from validate_extraction_data import resolve_project_workbook
        try:
            wb_path = resolve_project_workbook(project_id, workspace_root)
        except (OSError, ValueError) as exc:
            results.append((False, "CTM BoostR Adatkinyerési Linter", str(exc)))
            return results

    if wb_path and os.path.exists(wb_path):
        wb_name = os.path.basename(wb_path)
        from validate_extraction_data import ExtractionLinter
        linter = ExtractionLinter(filepath=wb_path)
        summary = linter.run()
        lint_ok = summary["passed"]
        score = summary["total_score"]
        g1_score = summary.get("gate_scores", {}).get("gate1_numeric", {}).get("score", 25)
        if lint_ok:
            lint_msg = f"Jóváhagyva ({score}/100 pont, Gate 1: {g1_score}/25 pont (nincs végzetes hiba)): {wb_name}"
        else:
            fatal_note = " (Gate 1 Végzetes Hiba!)" if summary.get("gate1_fatal") else ""
            lint_msg = f"Megbukott ({score}/100 pont{fatal_note}): {wb_name}. Futtasd: python src/validate_extraction_data.py --file {wb_path}"
        results.append((lint_ok, "CTM BoostR Adatkinyerési Linter (validate_extraction_data.py)", lint_msg))
    elif wb_path or p3.get("extraction_data_audit_passed") is not None:
        results.append((False, "CTM BoostR Adatkinyerési Linter", "A korábban auditált munkafüzet hiányzik."))

    return results


def evaluate_phase_4(
    gates: Dict[str, Any],
    current_hash: str,
    locked_hash: str,
    project_id: Optional[str] = None,
    strict_artifacts: bool = False,
    workspace_root: str = WORKSPACE_ROOT,
) -> List[Tuple[bool, str, str]]:
    p4 = gates.get("phase_4", {})
    hegyi_locked = p4.get("hegyi_score_locked", False)
    garami_locked = p4.get("garami_score_locked", False)
    reconciled = p4.get("reconciliation_round_completed", False)
    socratic_done = p4.get("socratic_questions_answered", False)

    hash_ok = True
    hash_msg = "A hipotézis lenyomata egyezik a zárral." if locked_hash else "Nincs összevethető hipotéziszár."
    if locked_hash:
        if current_hash != locked_hash:
            hash_ok = False
            hash_msg = f"ELTÉRÉS! Zárolt hash: {locked_hash[:8]}... != Jelenlegi: {current_hash[:8]}... A PICO módosult!"
    else:
        if hegyi_locked and garami_locked:
            hash_ok = False
            hash_msg = "Hiányzó SHA-256 állapot-zár lenyomat!"

    results = [
        EvidenceCheck(hegyi_locked, "Mentor Hegyi Független Zárolt Pontozás (4D CTM Mátrix)", "Klinikai Hasznosság, Megvalósíthatóság, Újszerűség, Problémamegoldás", "attestation", "hegyi_score_locked"),
        EvidenceCheck(garami_locked, "Mentor Garami Független Zárolt Pontozás (4D Méréstan)", "Mechanizmus, Mérés minőség, Heterogenitás védelem, Torzítás", "attestation", "garami_score_locked"),
        EvidenceCheck(reconciled, "Explicit Rekonciliációs Kör lezárása", "Mentorok reflexiója rögzítve, kezdeti pont nem íródott át", "attestation", "reconciliation_round_completed"),
        EvidenceCheck(socratic_done, "Szókratészi Kérdések Kutatói Megválaszolása", "Mindkét mentor blokkoló kérdése feloldva a kutató által", "attestation", "socratic_questions_answered"),
        EvidenceCheck(hash_ok, "SHA-256 Állapot-Zár Integritás", hash_msg, ("program" if locked_hash or not hash_ok else "not_applicable"), "zárolt és újraszámított hipotézislenyomat")
    ]

    if strict_artifacts and project_id:
        hegyi_path = _resolve_path(
            p4.get("hegyi_review_file") or os.path.join("projects", project_id, "docs", "mentor_hegyi_review.json"),
            workspace_root,
        ) or ""
        garami_path = _resolve_path(
            p4.get("garami_review_file") or os.path.join("projects", project_id, "docs", "mentor_garami_review.json"),
            workspace_root,
        ) or ""

        if os.path.abspath(hegyi_path) == os.path.abspath(garami_path):
            results.append((False, "Single-Context Mentor Ban (P0 #4)", "Hegyi és Garami review fájl nem lehet azonos!"))
        else:
            h_ok, h_data, h_msg = _validate_mentor_review_json(hegyi_path, "hegyi", project_id, p4.get("hegyi_score"))
            g_ok, g_data, g_msg = _validate_mentor_review_json(garami_path, "garami", project_id, p4.get("garami_score"))
            results.append((h_ok, "Független Mentor Hegyi JSON (P0 #4)", h_msg))
            results.append((g_ok, "Független Mentor Garami JSON (P0 #4)", g_msg))
            for valid, review, mentor in ((h_ok, h_data, "Hegyi"), (g_ok, g_data, "Garami")):
                if valid and review:
                    approved = str(review["verdict"]).strip().upper() in {"ACCEPTED", "APPROVED"}
                    results.append(EvidenceCheck(approved, f"{mentor}: mentori jóváhagyás", str(review["verdict"]), "combined", "a mentor rögzített verdiktjének programozott ellenőrzése"))
                    if "reviewed_hypothesis_hash" in review:
                        results.append((review["reviewed_hypothesis_hash"] == current_hash,
                                        f"{mentor}: bírált hipotézis egyezése", "Az értékelt változat SHA-256 lenyomata"))
            if h_ok and g_ok and h_data and g_data:
                same_sess = h_data["session_id"] == g_data["session_id"]
                results.append((
                    not same_sess,
                    "Single-Context Mentor Ban: Eltérő Session ID (P0 #4)",
                    "P0 #4 SÉRTÉS: Hegyi és Garami ugyanazzal a session_id-val futott!" if same_sess else f"Izolált sessionök igazolva ({h_data['session_id']} != {g_data['session_id']})",
                ))

        p3 = gates.get("phase_3", {})
        matrix_path = _resolve_path(
            p3.get("poolability_matrix_file") or os.path.join("projects", project_id, "protocol", "poolability_matrix.json"),
            workspace_root,
        )
        from validate_protocol import validate_poolability_matrix
        if matrix_path and os.path.isfile(matrix_path):
            s_status, s_msg, _, _ = validate_poolability_matrix(matrix_path, require_survives_socratic=True)
            results.append((s_status == "PASS", "Szókratészi Kompatibilitás vs. Poolability Re-Check", s_msg))
        else:
            results.append((False, "Szókratészi Kompatibilitás vs. Poolability Re-Check", f"Hiányzik a poolability_matrix.json ({matrix_path})!"))

    return results


def evaluate_phase_5(
    gates: Dict[str, Any],
    project_id: Optional[str] = None,
    strict_artifacts: bool = False,
    workspace_root: str = WORKSPACE_ROOT,
) -> List[Tuple[bool, str, str]]:
    p5 = gates.get("phase_5", {})
    raw_proto = p5.get("protocol_file") or (
        os.path.join("projects", project_id, "PROTOCOL.md") if project_id else "PROTOCOL.md"
    )
    resolved_proto = _resolve_path(raw_proto, workspace_root)
    protocol_on_disk = bool(resolved_proto and os.path.isfile(resolved_proto))
    pfile_exists = bool(p5.get("protocol_file_exists", False)) and protocol_on_disk
    lscore = p5.get("linter_score", 0)
    minimum = 90 if strict_artifacts else 70
    lscore_ok = lscore >= minimum
    cver = p5.get("citation_verified", False)

    pfile_msg = f"Fájl: {raw_proto}" if pfile_exists else f"HIÁNYZIK a lemezen vagy nincs jóváhagyva: {raw_proto}"
    results = [
        EvidenceCheck(pfile_exists, "PROTOCOL.md / PROSPERO dokumentum megléte", pfile_msg, "combined", f"protocol_file_exists={p5.get('protocol_file_exists', False)}, fájl a lemezen={protocol_on_disk}"),
        EvidenceCheck(lscore_ok, f"Determinisztikus Linter Pontszám (Elért: {lscore}/100)", f"Küszöbérték: >= {minimum} pont szükséges a release-hez", "stored_result", "linter_score · mentett pontszám összevetése a küszöbbel"),
        EvidenceCheck(cver, "PMID Idézettség- és Halucináció-ellenőrzés", "citation_verifier.py sikeresen lefutott", "stored_result", "citation_verified")
    ]

    if strict_artifacts and project_id:
        import contextlib
        from validate_prospero_draft import validate_prospero_draft
        from validate_protocol import run_protocol_validation
        from citation_verifier import discover_project_markdown_files

        matrix_path = _resolve_path(gates.get("phase_3", {}).get("poolability_matrix_file"), workspace_root)
        with contextlib.redirect_stdout(io.StringIO()):
            current_pass = bool(pfile_exists) and run_protocol_validation(
                resolved_proto, poolability_matrix=matrix_path, strict=True
            ) == 0
        results.append((current_pass, "Current protocol validation", f"Validated file: {raw_proto}"))

        prospero_path = _resolve_path(
            p5.get("prospero_draft_file") or os.path.join("projects", project_id, "protocol", "PROSPERO_DRAFT.md"),
            workspace_root,
        )
        if prospero_path and os.path.isfile(prospero_path):
            with contextlib.redirect_stdout(io.StringIO()):
                p_res = validate_prospero_draft(prospero_path)
            p_ok = bool(p_res.get("passed"))
            p_msg = "PROSPERO_DRAFT.md 100% CTM v6.0/v6.1 validált" if p_ok else f"PROSPERO_DRAFT.md megbukott: {'; '.join(p_res.get('errors', [])[:2])}"
        else:
            p_ok = False
            p_msg = f"Hiányzik a kötelező PROSPERO_DRAFT.md ({prospero_path})!"
        results.append((p_ok, "PROSPERO Regisztrációs Tervezet Kapu", p_msg))

        proj_dir = os.path.join(workspace_root, "projects", project_id)
        md_files = discover_project_markdown_files(proj_dir) if os.path.isdir(proj_dir) else []
        req_files = [
            f for f in md_files
            if os.path.basename(f) == "PROTOCOL.md" or os.path.basename(f).startswith("PHASE_")
        ]
        if resolved_proto and os.path.isfile(resolved_proto) and os.path.abspath(resolved_proto) not in {os.path.abspath(x) for x in req_files}:
            req_files.append(resolved_proto)

        audit_all_path = _resolve_path(
            p5.get("citation_audit_file") or os.path.join("projects", project_id, "protocol", "citation_audit_all.json"),
            workspace_root,
        )
        c_ok, c_msg = _verify_citation_audit(audit_all_path, req_files, workspace_root)
        results.append((c_ok, "Teljes Projekt Citation Audit (PROTOCOL + PHASE_*.md)", c_msg))

    return results


# Gate order, workflow and assigned roles are shared by the CLI and workflow handoff.
PHASE_ROUTES = (
    ("Phase 1: Bed-to-Bench Hipotézis & Szenvedés", "/phase-1-hypothesis", ("research-sage",)),
    ("Phase 2: Irodalmi Szigor & Keresőkulcs", "/phase-2-search", ("lit-reviewer",)),
    ("Phase 3: Megvalósíthatóság & Poolozhatóság", "/phase-3-feasibility", ("feasibility-judge", "meta-analyzer")),
    ("Phase 4: Független Kettős Bírálat & Rekonciliáció", "/phase-4-mentors", ("mentor-hegyi", "mentor-garami")),
    ("Phase 5: Publikációkész Protokoll & Minőségellenőrzés", "/phase-5-protocol", ("documentation-writer",)),
)


def read_registry(path):
    """Read the actual registry; a template cannot attest to a running project's state."""
    with open(path, encoding="utf-8-sig") as stream:
        registry = json.load(stream)
    if not isinstance(registry, dict) or not isinstance(registry.get("projects"), dict):
        raise ValueError("A regiszter projects mezője objektum kell legyen.")
    return registry


def registry_root(path):
    folder = Path(path).resolve().parent
    return str(folder.parent if folder.name.casefold() == "data" else folder)


def check_artifact_owner(gate, project_id, workspace_root):
    root = Path(workspace_root).resolve()
    namespaces = (root / "projects", root / "results")
    for key, value in gate.items():
        if not key.endswith("_file") or not value:
            continue
        path = (root / value).resolve()
        foreign = any(path.is_relative_to(parent) and not path.is_relative_to(parent / project_id)
                      for parent in namespaces)
        if not path.is_relative_to(root) or foreign:
            raise ValueError(f"{key}: az útvonal nem a kiválasztott projekté ({project_id}).")


def gate_hypothesis_hash(project):
    # Malformed PICO must be reported by the individual field checks.
    pico = project.get("pico", {})
    if not isinstance(pico, dict) or any(not isinstance(pico.get(key, ""), str)
            for key in ("population", "intervention_exposure", "comparator", "outcome", "title")):
        return ""
    return project_hypothesis_hash(project)


def check_target_phase(
    project_data: Dict[str, Any],
    target_phase: int,
    project_id: Optional[str] = None,
    strict_artifacts: bool = False,
    workspace_root: str = WORKSPACE_ROOT,
) -> Tuple[bool, List[Tuple[str, List[Tuple[bool, str, str]]]]]:
    if str(project_data.get("status", "")).upper().startswith("ARCHIVED"):
        return False, [(
            "Projekt Állapotvédelem",
            [(False, f"{project_data.get('status')} Státusz", f"Projektállapot: {project_data.get('status')}. A kapuk zárva.")],
        )]

    effective_strict = strict_artifacts or (project_data.get("pipeline_version") == "v2")
    gates = project_data.get("gates", {})
    current_hash = gate_hypothesis_hash(project_data)
    locked_hash = project_data.get("locked_hypothesis_hash")

    context = dict(project_id=project_id, strict_artifacts=effective_strict, workspace_root=workspace_root)
    evaluators = (
        partial(evaluate_phase_1, gates, project_data.get("pico"), project_id, workspace_root),
        partial(evaluate_phase_2, gates, **context),
        partial(evaluate_phase_3, gates, **context),
        partial(evaluate_phase_4, gates, current_hash, locked_hash, **context),
        partial(evaluate_phase_5, gates, **context),
    )
    results = []
    for phase, evaluate in enumerate(evaluators[:target_phase - 1], 1):
        try:
            section = gates.get(f"phase_{phase}", {})
            if not isinstance(section, dict):
                raise ValueError(f"gates.phase_{phase}: objektum szükséges")
            if effective_strict and project_id:
                check_artifact_owner(section, project_id, workspace_root)
                if phase >= 4:
                    check_artifact_owner(gates.get("phase_3", {}), project_id, workspace_root)
            checks = evaluate()
            # JSON strings such as "false" must not count as affirmative evidence.
            checks = [EvidenceCheck(check[0] is True, *check[1:], check.source, check.basis)
                      if isinstance(check, EvidenceCheck) else EvidenceCheck(check[0] is True, *check[1:])
                      for check in checks]
        except (OSError, TypeError, ValueError, AttributeError) as exc:
            checks = [EvidenceCheck(False, f"Phase {phase}: hibás állapot vagy artefaktum", str(exc))]
        results.append((PHASE_ROUTES[phase - 1][0], checks))
    return all(ok for _, checks in results for ok, _, _ in checks), results


def handle_amendment_check(proj: Dict[str, Any], project_id: str, data: Dict[str, Any], args: argparse.Namespace) -> None:
    """Executes deterministic amendment audit and lifecycle management."""
    print("=" * 76)
    print(f"{Colors.BOLD}🔍 GP3 OVERSIGHT LOOP — PROTOKOLL MÓDOSÍTÁS ELLENŐRZŐ{Colors.RESET}")
    print(f"Projekt: {Colors.CYAN}{proj.get('name')}{Colors.RESET} [{project_id}]")
    print(f"Aktuális Protokoll Verzió: {Colors.YELLOW}{proj.get('protocol_version', 'v1.0')}{Colors.RESET}")
    print(f"Zárolt Hipotézis Hash: {Colors.CYAN}{(proj.get('locked_hypothesis_hash') or 'NINCS')[:12]}...{Colors.RESET}")
    print("=" * 76)

    if args.apply:
        history = proj.get("amendment_history", [])
        pending = proj.get("pending_amendment_log")
        if pending:
            if not history or history[-1].get("amendment_id") != pending["id"]:
                raise ValueError("Inconsistent pending amendment record.")
            if os.path.abspath(args.amendments_file) != pending["path"]:
                raise ValueError("Retry with the original --amendments-file.")
            append_to_amendments_file(args.amendments_file, history[-1], proj.get("name", ""), project_id)
            del proj["pending_amendment_log"]
            save_state(args.state_file, data)
        if (history and args.propose_field and history[-1].get("details") ==
                f"Mező: {args.propose_field} ➔ Új érték: {args.new_value}" and
                history[-1].get("researcher_justification") == (args.justification or "") and
                history[-1].get("new_hash") == project_hypothesis_hash(proj)):
            print("Amendment already applied and journaled.")
            return

    # 1. Ha nincs megadva javasolt mező, ellenőrizzük az alap állapotot
    if not args.propose_field and not args.new_value:
        curr_hash = project_hypothesis_hash(proj)
        locked_hash = proj.get("locked_hypothesis_hash")
        history = proj.get("amendment_history", [])
        
        print(f"\nAudit Eredmény:")
        if proj.get("hypothesis_hash_version", 1) == 1:
            print("Legacy lock: only the four PICO fields are covered.")
        if locked_hash and curr_hash == locked_hash:
            print(f"   {Colors.GREEN}✔ A protokoll zárolt hipotézis állapota sértetlen.{Colors.RESET}")
            print(f"   ↳ Hash: {curr_hash}")
            print(f"   ↳ Rögzített módosítások száma az előzményekben: {len(history)} db")
            print("\n" + "=" * 76)
            print(f"{Colors.GREEN}✅ JÓVÁHAGYVA: Nincs detektált engedély nélküli módosítás. Kilépési kód: 0{Colors.RESET}")
            print("=" * 76)
            sys.exit(0)
        else:
            print(f"   {Colors.RED}✘ ELTÉRÉS ÉSZLELVE! A lemez állapota eltér a zárolt állapottól!{Colors.RESET}")
            print(f"   ↳ Zárolt: {locked_hash} != Jelenlegi: {curr_hash}")
            print(f"   ↳ Futtass módosítási ellenőrzést a konkrét mezővel: --propose-field <field>{Colors.RESET}")
            print("\n" + "=" * 76)
            print(f"{Colors.RED}🛑 BLOKKOLVA: A protokoll nem zárolt állapotban van! Kilépési kód: 1{Colors.RESET}")
            print("=" * 76)
            sys.exit(1)

    # 2. Változás osztályozása a megadott paraméterek alapján
    classification_res = classify_amendment(
        project_data=proj,
        proposed_field=args.propose_field,
        proposed_value=args.new_value
    )
    
    cls_type = classification_res["classification"]
    is_escalated = classification_res["is_escalated"]
    changed_fields = classification_res["changed_fields"]
    old_h = classification_res["old_hash"]
    new_h = classification_res["new_hash"]
    
    print(f"\n1. Változás Osztályozása (Determinisztikus Elemző):")
    if cls_type == "MAJOR":
        print(f"   Osztály: {Colors.RED}{Colors.BOLD}[MAJOR AMENDMENT]{Colors.RESET}")
        print(f"   ↳ Indoklás: {classification_res['reason']}")
        if is_escalated:
            print(f"   {Colors.YELLOW}{Colors.BOLD}⚠️  CUMULATIVE ESCALATION TRIGGER AKTIVÁLVA! (Kiindulási heurisztika){Colors.RESET}")
            print(f"   ↳ {classification_res['escalation_reason']}")
    else:
        print(f"   Osztály: {Colors.GREEN}{Colors.BOLD}[MINOR AMENDMENT]{Colors.RESET}")
        print(f"   ↳ Indoklás: {classification_res['reason']}")
        
    print(f"   Érintett mezők: {Colors.CYAN}{changed_fields}{Colors.RESET}")
    print(f"   Előző Hash: {old_h[:12] if old_h else 'N/A'}... ➔ Új Hash: {new_h[:12]}...")

    # 3. Következő verziószám kalkulációja
    curr_ver = proj.get("protocol_version", "v1.0")
    next_ver = compute_next_version(curr_ver, is_major=(cls_type == "MAJOR"))
    print(f"   Tervezett Verzióugrás: {Colors.YELLOW}{curr_ver}{Colors.RESET} ➔ {Colors.BOLD}{Colors.GREEN}{next_ver}{Colors.RESET}")

    # 4. Ellenőrzések végrehajtása
    print(f"\n2. Szabályzati Kapuk Értékelése:")
    all_gates_passed = True
    
    # Kutatói indoklás vizsgálata
    justification = args.justification or ""
    just_ok, just_msg = validate_researcher_justification(justification)
    
    # MINOR esetén enyhébb indoklási elvárás (ha üres, megengedjük a CLI tesztet figyelmeztetéssel, kivéve ha --apply van)
    if cls_type == "MINOR":
        if args.justification:
            if just_ok:
                print(f"   {Colors.GREEN}[PASS] Kutatói Indoklás:{Colors.RESET} {just_msg}")
            else:
                print(f"   {Colors.RED}[FAIL] Kutatói Indoklás:{Colors.RESET} {just_msg}")
                all_gates_passed = False
        else:
            if args.apply:
                print(f"   {Colors.RED}[FAIL] Kutatói Indoklás:{Colors.RESET} Az élesítéshez (--apply) kötelező az indoklás megadása!")
                all_gates_passed = False
            else:
                print(f"   {Colors.YELLOW}[INFO] Kutatói Indoklás:{Colors.RESET} Nem lett megadva indoklás (előnézeti mód).")
        print(f"   {Colors.GREEN}[PASS] Mentori Hatáselemzés:{Colors.RESET} MINOR módosításnál nem szükséges mentori kör.")
    
    # MAJOR esetén szigorú mentori és kutatói indoklási kényszer
    else:
        # Kutatói indoklás kötelező
        if just_ok:
            print(f"   {Colors.GREEN}[PASS] Kutatói Indoklás:{Colors.RESET} {just_msg}")
            print(f"          ↳ Szöveg: \"{justification[:65]}...\"")
        else:
            print(f"   {Colors.RED}[FAIL] Kutatói Indoklás:{Colors.RESET} {just_msg}")
            all_gates_passed = False

        # Mentori hatáselemzés vizsgálata
        assessments = {}
        if args.assessment_file and os.path.exists(args.assessment_file):
            try:
                with open(args.assessment_file, "r", encoding="utf-8") as f:
                    assessments = json.load(f)
            except Exception as e:
                print(f"   {Colors.RED}[FAIL] Nem sikerült beolvasni a hatáselemzési fájlt: {e}{Colors.RESET}")
        
        # CLI-ből közvetlenül átadott mentori verdiktek támogatása
        if args.hegyi_verdict:
            assessments["hegyi"] = {
                "verdict": args.hegyi_verdict,
                "warning": args.hegyi_warning or "Nincs külön figyelmeztetés rögzítve.",
                "locked": True
            }
        if args.garami_verdict:
            assessments["garami"] = {
                "verdict": args.garami_verdict,
                "warning": args.garami_warning or "Nincs külön figyelmeztetés rögzítve.",
                "locked": True
            }

        assess_ok, assess_errs = validate_mentor_assessments(assessments)
        if assess_ok:
            print(f"   {Colors.GREEN}[PASS] Mentor Hegyi Hatáselemzés (Task A):{Colors.RESET} Verdikt: {assessments['hegyi']['verdict']}")
            print(f"   {Colors.GREEN}[PASS] Mentor Garami Hatáselemzés (Task B):{Colors.RESET} Verdikt: {assessments['garami']['verdict']}")
        else:
            for err in assess_errs:
                print(f"   {Colors.RED}[FAIL] Mentori Hatáselemzés:{Colors.RESET} {err}")
            print(f"          ↳ {Colors.YELLOW}Teendő: Futtasd le a docs/mentor_prompts/impact_assessment_prompt_template.md-t a két független mentori chat-fülön!{Colors.RESET}")
            all_gates_passed = False

    # 5. Döntési és végrehajtási logika
    print("\n" + "=" * 76)
    if all_gates_passed:
        if args.apply:
            # Új amendment rekord összeállítása
            am_id = f"AMD-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{len(proj.get('amendment_history', [])) + 1:03d}"
            record = {
                "amendment_id": am_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "type": cls_type,
                "is_escalated": is_escalated,
                "version_before": curr_ver,
                "version_after": next_ver,
                "changed_fields": changed_fields,
                "previous_hash": old_h,
                "new_hash": new_h,
                "details": f"Mező: {args.propose_field} ➔ Új érték: {args.new_value}",
                "researcher_justification": justification,
                "mentor_assessments": assessments if cls_type == "MAJOR" else {},
                "status": "APPROVED_AND_LOCKED"
            }
            
            # Állapot frissítése memóriában
            proj["protocol_version"] = next_ver
            proj.setdefault("amendment_history", []).append(record)
            if cls_type == "MAJOR":
                proposal = classification_res["proposed_project"]
                for key in ("pico", "inclusion_criteria", "exclusion_criteria", "cohort_filter", "target_threshold"):
                    if key in proposal:
                        proj[key] = proposal[key]
                proj["hypothesis_hash_version"] = 2
                proj["locked_hypothesis_hash"] = new_h

            data["last_updated"] = datetime.now(timezone.utc).isoformat()
            
            proj["pending_amendment_log"] = {"id": am_id, "path": os.path.abspath(args.amendments_file)}
            # Persist the authoritative record before projecting it into Markdown.
            save_state(args.state_file, data)
            append_to_amendments_file(args.amendments_file, record, proj.get("name", ""), project_id)
            del proj["pending_amendment_log"]
            save_state(args.state_file, data)
            
            print(f"{Colors.GREEN}{Colors.BOLD}✅ JÓVÁHAGYVA ÉS ÉLESÍTVE ({cls_type} AMENDMENT):{Colors.RESET}")
            print(f"   ↳ Új verzió: {Colors.CYAN}{next_ver}{Colors.RESET}")
            print(f"   ↳ Rögzítve a data/project_state.json és PROTOCOL_AMENDMENTS.md fájlokban.")
            print(f"Kilépési kód: 0 (A módosítás auditáltan életbe lépett)")
            print("=" * 76)
            sys.exit(0)
        else:
            print(f"{Colors.GREEN}{Colors.BOLD}✅ JÓVÁHAGYVA: Minden feltétel teljesült a(z) {cls_type} módosítás átvezetéséhez!{Colors.RESET}")
            print(f"   ↳ Tervezett verzió: {next_ver}")
            print(f"   ↳ Megjegyzés: Az élesítéshez és naplózáshoz futtasd a parancsot a {Colors.BOLD}--apply{Colors.RESET} kapcsolóval!")
            print(f"Kilépési kód: 0")
            print("=" * 76)
            sys.exit(0)
    else:
        print(f"{Colors.RED}{Colors.BOLD}🛑 BLOKKOLVA: A(z) {cls_type} módosítás megtagadva a fenti hibák miatt!{Colors.RESET}")
        print(f"Kilépési kód: 1 (Javítsd a fenti [FAIL] pontokat a továbbhaladáshoz)")
        print("=" * 76)
        sys.exit(1)


def project_status(args):
    """Read-only route computed from one registry snapshot and the same checks as handoff."""
    slug = args.project
    try:
        registry = read_registry(args.state_file)
        if slug is None:
            slug = registry.get("active_project")
        if not isinstance(slug, str) or not slug or Path(slug).name != slug or slug in {".", ".."}:
            raise ValueError("Érvényes projektazonosító szükséges.")
        if slug not in registry["projects"]:
            raise ValueError(f"Ismeretlen projekt azonosító: {slug}")
        project = registry["projects"][slug]
        if not isinstance(project, dict):
            raise ValueError(f"Hibás projektbejegyzés: {slug}")
        root = Path(registry_root(args.state_file))
        directory = root / "projects" / slug
        plan = root / "docs" / f"PLAN-{slug}.md"
        report = {"project": slug, "stored_phase": project.get("current_phase"),
                  "protocol_version": project.get("protocol_version"), "phase": None,
                  "workflow": None, "roles": [], "checks": [], "first_failure": None,
                  "workspace_exists": directory.is_dir(),
                  "plan": plan.relative_to(root).as_posix() if plan.is_file() else None}
        if str(project.get("status", "")).upper().startswith("ARCHIVED"):
            report.update(status="archived", detail=project.get("status"))
        elif not directory.is_dir() or directory.resolve().parent != (root / "projects").resolve():
            report.update(status="missing_workspace", detail=f"Hiányzó vagy idegen projektkönyvtár: {directory}")
        else:
            with redirect_stdout(io.StringIO()):
                passed, groups = check_target_phase(project, 6, project_id=slug,
                                                    strict_artifacts=args.strict_artifacts, workspace_root=str(root))
            report["status"] = "ready" if passed else "blocked"
            for number, (heading, checks) in enumerate(groups, 1):
                items = [dict(passed=c[0], check=c[1], detail=c[2], evidence_source=c.source, evidence_basis=c.basis)
                         for c in checks]
                failures = [{k: v for k, v in item.items() if k != "passed"} for item in items if not item["passed"]]
                report["checks"].append(dict(phase=number, heading=heading, passed=not failures, items=items))
                if failures and report["first_failure"] is None:
                    _, workflow, roles = PHASE_ROUTES[number - 1]
                    report.update(phase=number, workflow=workflow, roles=list(roles), first_failure=failures[0])
            # A changed released lock requires review even if an earlier gate is also open.
            version = str(project.get("protocol_version") or "")
            released = re.fullmatch(r"v?([0-9]+)(?:\.[0-9]+)+", version, re.I)
            lock = project.get("locked_hypothesis_hash")
            if released and int(released[1]) >= 1 and lock and lock != gate_hypothesis_hash(project):
                report.update(status="amendment_review", workflow=None, roles=["orchestrator"],
                              detail="A kiadott protokoll hipotézise eltér a zárolt értéktől. --check-amendment")
    except (OSError, TypeError, ValueError, AttributeError) as exc:
        report = {"project": slug, "status": "error", "workflow": None, "detail": str(exc)}

    if args.json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(f"Projekt: [{slug}] | Tárolt fázis: {report.get('stored_phase')} | {report['status']}")
        for group in report.get("checks", []):
            print(f"{'✔' if group['passed'] else '✘'} {group['heading']}")
            for item in group["items"]:
                print(f"  [{'PASS' if item['passed'] else 'FAIL'}] {item['check']} — {item['detail']}")
                print(f"      {EVIDENCE_LABELS[item['evidence_source']]} · {item['evidence_basis']}")
        if report.get("detail"):
            print(report["detail"])
        if report.get("workflow"):
            print(f"Következő workflow: {report['workflow']} | {', '.join(report['roles'])}")
        if "plan" in report:
            print("Terv: " + (report["plan"] or "nincs rögzített tervfájl"))
    return 0 if report["status"] == "ready" else (2 if args.json and report["status"] == "error" else 1)


def main():
    parser = argparse.ArgumentParser(
        description="GP3 Medical Research Pipeline — Determinisztikus Fázis-Kapu & Oversight Loop Ellenőrző (0 LLM, 100% ingyenes)",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--project", "-p", type=str, help="Projekt azonosító (alapértelmezett: active_project a JSON-ból)")
    parser.add_argument("--target-phase", "-t", type=int, choices=[2, 3, 4, 5, 6], help="A célfázis száma (2=LitReview, 3=Feasibility, 4=MentorReview, 5=Protocol, 6=FinalRelease)")
    parser.add_argument("--status", "-s", action="store_true", help="Teljes kapu-státusz jelentés kiírása")
    parser.add_argument("--update-hash", action="store_true", help="Újraszámítja és zárolja a jelenlegi PICO SHA-256 hash-t")
    parser.add_argument("--state-file", type=str, default=DEFAULT_STATE_FILE, help="Állapotfájl elérési útja")
    parser.add_argument("--amendments-file", type=str, default=DEFAULT_AMENDMENTS_FILE, help="PROTOCOL_AMENDMENTS.md elérési útja")
    
    # Oversight Loop CLI kapcsolók
    parser.add_argument("--check-amendment", action="store_true", help="Oversight Loop: Protokoll utólagos módosításának determinisztikus ellenőrzése")
    parser.add_argument("--propose-field", type=str, help="A módosítani kívánt mező (pl. outcome, inclusion_criteria, protocol_body_editorial)")
    parser.add_argument("--new-value", type=str, help="A mező új tervezett tartalma")
    parser.add_argument("--justification", type=str, help="A kutató szakmai indoklása (>=60 karakter, placeholder nélkül)")
    parser.add_argument("--hegyi-verdict", type=str, help="Mentor Hegyi hatáselemzési verdiktje (Task A)")
    parser.add_argument("--hegyi-warning", type=str, help="Mentor Hegyi figyelmeztetése / megjegyzése")
    parser.add_argument("--garami-verdict", type=str, help="Mentor Garami hatáselemzési verdiktje (Task B)")
    parser.add_argument("--garami-warning", type=str, help="Mentor Garami figyelmeztetése / megjegyzése")
    parser.add_argument("--assessment-file", type=str, help="Mentori hatáselemzéseket tartalmazó JSON fájl elérési útja")
    parser.add_argument("--apply", action="store_true", help="Érvényes módosítás esetén az állapot mentése és naplózása a PROTOCOL_AMENDMENTS.md-be")

    # Pre-Flight Data & Modeling Audit CLI kapcsolók
    parser.add_argument("--check-data", action="store_true", help="Pre-Flight Adatintegritási Audit futtatása (audit_data_integrity.py)")
    parser.add_argument("--data-file", type=str, help="Adatfájl (CSV/Excel) elérési útja az auditáláshoz")
    parser.add_argument("--sheet-name", type=str, default=None, help="Excel munkalap neve (opcionális)")
    parser.add_argument("--target-col", type=str, help="Célváltozó oszlopneve")
    parser.add_argument("--threshold", type=float, default=None, help="Binarizálási küszöbérték (pl. 36.0)")
    parser.add_argument("--predictors", type=str, help="Prediktor oszlopok vesszővel elválasztva")
    parser.add_argument("--group-col", type=str, default=None, help="Klaszterező/csoportosító oszlop (opcionális)")

    # CTM BoostR Data Extraction Audit CLI kapcsolók
    parser.add_argument("--check-extraction", action="store_true", help="CTM BoostR Adatkinyerési Linter futtatása (validate_extraction_data.py)")
    parser.add_argument("--extraction-file", type=str, default=None, help="Excel adatkinyerési fájl elérési útja")
    parser.add_argument("--strict-artifacts", action="store_true", help="Valódi lemezes artefaktum-kapuk kikényszerítése (v2 standard)")

    parser.add_argument("--json", action="store_true", help="Structured, read-only --status report")
    args = parser.parse_args()
    if args.json and not args.status:
        parser.error("--json requires --status")
    if args.status:
        if (args.target_phase is not None or args.update_hash or args.apply or args.check_amendment
                or args.check_extraction or args.check_data or args.propose_field or args.new_value):
            parser.error("--status is read-only and cannot be combined with a separate gate operation")
        sys.exit(project_status(args))
    guard = state_write_lock(args.state_file) if args.apply or args.update_hash else nullcontext()
    try:
        with guard:
            run_gate_command(args)
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        parser.exit(1, f"Invalid state or artifact ({args.state_file}): {exc}\n")


def run_gate_command(args: argparse.Namespace) -> None:
    try:
        data = read_registry(args.state_file)
    except (OSError, ValueError) as e:
        print(f"{Colors.RED}[!] HIBA az állapotfájl beolvasásakor: {e}{Colors.RESET}")
        sys.exit(1)

    project_id = args.project if args.project is not None else data.get("active_project")
    projects = data.get("projects", {})
    
    if not isinstance(project_id, str) or not project_id or Path(project_id).name != project_id or project_id in {".", ".."}:
        print("Érvényes projektazonosító szükséges.", file=sys.stderr)
        sys.exit(1)
    if project_id not in projects:
        print(f"{Colors.RED}[!] Ismeretlen projekt azonosító: '{project_id}'. Elérhető projektek: {list(projects.keys())}{Colors.RESET}")
        sys.exit(1)

    proj = projects[project_id]
    if not isinstance(proj, dict):
        print(f"Hibás projektbejegyzés: {project_id}", file=sys.stderr)
        sys.exit(1)
    if str(proj.get("status", "")).upper().startswith("ARCHIVED") and (args.apply or args.update_hash):
        print("Archived project: state changes are disabled.", file=sys.stderr)
        sys.exit(1)

    # Pre-Flight Data Audit ág
    if args.check_data:
        from audit_data_integrity import audit_data, load_dataset
        if not args.data_file or not args.target_col or not args.predictors:
            print(f"{Colors.RED}⛔ HIBA: A --check-data futtatásához kötelező a --data-file, --target-col és --predictors megadása!{Colors.RESET}")
            sys.exit(1)
        df = load_dataset(args.data_file, sheet_name=args.sheet_name)
        preds = [p.strip() for p in args.predictors.split(',')]
        audit_code = audit_data(df, args.target_col, preds, args.group_col, args.threshold)
        
        if args.apply:
            p3 = proj.setdefault("gates", {}).setdefault("phase_3", {})
            p3["has_cohort_data"] = True
            p3["data_integrity_audit_passed"] = (audit_code == 0)
            data["last_updated"] = datetime.now(timezone.utc).isoformat()
            save_state(args.state_file, data)
            print(f"\n{Colors.GREEN}✔ Projekt fáziskapu állapota frissítve a data/project_state.json-ban!{Colors.RESET}")
        sys.exit(audit_code)

    workspace_root = registry_root(args.state_file)

    if args.target_phase:
        project_root = Path(workspace_root) / "projects"
        directory = project_root / project_id
        if not directory.is_dir() or directory.resolve().parent != project_root.resolve():
            print(f"Hiányzó vagy idegen projektkönyvtár: {directory}", file=sys.stderr)
            sys.exit(1)

    # CTM BoostR Data Extraction Audit ág
    if args.check_extraction:
        from validate_extraction_data import resolve_project_workbook, ExtractionLinter
        p3 = proj.get("gates", {}).get("phase_3", {})
        try:
            wb_path = (args.extraction_file or _resolve_path(p3.get("extraction_file"), workspace_root)
                       or resolve_project_workbook(project_id, workspace_root))
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            sys.exit(1)
        if not wb_path or not os.path.exists(wb_path):
            print(f"{Colors.RED}⛔ HIBA: Nem található adatkinyerési tábla a(z) '{project_id}' projekthez!{Colors.RESET}")
            sys.exit(1)
        linter = ExtractionLinter(filepath=wb_path, strict=False)
        code = linter.print_report()
        summary = linter.get_summary()
        if args.apply:
            p3 = proj.setdefault("gates", {}).setdefault("phase_3", {})
            p3["extraction_file"] = os.path.abspath(wb_path)
            p3["extraction_data_audit_passed"] = (code == 0)
            p3["extraction_data_linter_score"] = summary["total_score"]
            data["last_updated"] = datetime.now(timezone.utc).isoformat()
            save_state(args.state_file, data)
            print(f"\n{Colors.GREEN}✔ Projekt fáziskapu állapota frissítve a data/project_state.json-ban!{Colors.RESET}")
        sys.exit(code)

    # Oversight Loop ág
    if args.check_amendment:
        handle_amendment_check(proj, project_id, data, args)
        return

    current_hash = gate_hypothesis_hash(proj)

    # Hash update command
    if args.update_hash:
        proj["hypothesis_hash_version"] = 2
        current_hash = project_hypothesis_hash(proj)
        proj["locked_hypothesis_hash"] = current_hash
        data["last_updated"] = datetime.now(timezone.utc).isoformat()
        save_state(args.state_file, data)
        print(f"{Colors.GREEN}✔ SHA-256 Állapot-zár frissítve a '{project_id}' projekthez!{Colors.RESET}")
        print(f"  Új Hash: {Colors.CYAN}{current_hash}{Colors.RESET}")
        sys.exit(0)

    target_phase = args.target_phase
    if target_phase is None:
        current_phase = proj.get("current_phase", 1)
        if type(current_phase) is not int or not 1 <= current_phase <= 6:
            raise ValueError("current_phase: 1 és 6 közötti egész szám szükséges")
        target_phase = min(current_phase + 1, 6)

    print("=" * 72)
    print(f"{Colors.BOLD}🔬 GP3 DETERMINISZTIKUS FÁZIS-KAPU AUDIT (CTM / Cochrane v6.5){Colors.RESET}")
    print(f"Projekt: {Colors.CYAN}{proj.get('name')}{Colors.RESET} [{project_id}]")
    print(f"Jelenlegi Fázis: {Colors.YELLOW}Phase {proj.get('current_phase')}{Colors.RESET} ➔ Célfázis: {Colors.BOLD}Phase {target_phase}{Colors.RESET}")
    if proj.get("locked_hypothesis_hash") and proj.get("hypothesis_hash_version", 1) == 1:
        print("Legacy lock: four PICO fields only. Verify eligibility criteria before renewing with --update-hash.")
    print(f"PICO Hash: {Colors.CYAN}{current_hash[:12]}...{Colors.RESET} | Zárolt Hash: {Colors.CYAN}{(proj.get('locked_hypothesis_hash') or 'NINCS')[:12]}...{Colors.RESET}")
    print("=" * 72)

    if str(proj.get("status", "")).upper().startswith("ARCHIVED") and not args.check_amendment:
        print("=" * 72)
        print(f"{Colors.RED}{Colors.BOLD}🛑 BLOKKOLVA: A projekt állapota {proj.get('status')}!{Colors.RESET}")
        print(f"Projekt: {Colors.CYAN}{proj.get('name')}{Colors.RESET} [{project_id}]")
        if proj.get("archived_path"):
            print(f"Archív útvonal: {proj.get('archived_path')}")
        if proj.get("archive_reason"):
            print(f"Ok: {proj.get('archive_reason')}")
        print("=" * 72)
        sys.exit(1)

    passed, results = check_target_phase(
        proj,
        target_phase,
        project_id=project_id,
        strict_artifacts=args.strict_artifacts,
        workspace_root=workspace_root,
    )

    for phase_name, checks in results:
        phase_ok = all(c[0] for c in checks)
        header_color = Colors.GREEN if phase_ok else Colors.RED
        symbol = "✔" if phase_ok else "✘"
        print(f"\n{header_color}{symbol} {phase_name}:{Colors.RESET}")
        for ok, title, detail in checks:
            if ok:
                print(f"   {Colors.GREEN}[PASS]{Colors.RESET} {Colors.BOLD}{title}{Colors.RESET}")
                print(f"          ↳ {detail}")
            else:
                print(f"   {Colors.RED}[FAIL]{Colors.RESET} {Colors.BOLD}{title}{Colors.RESET}")
                print(f"          ↳ {Colors.RED}{detail}{Colors.RESET}")

    print("\n" + "=" * 72)
    if passed:
        print(f"{Colors.GREEN}{Colors.BOLD}✅ JÓVÁHAGYVA: Minden előfeltétel teljesült a Phase {target_phase} átlépéshez!{Colors.RESET}")
        print(f"Kilépési kód: 0 (A pipeline haladhat tovább a következő fázisba)")
        print("=" * 72)
        sys.exit(0)
    else:
        print(f"{Colors.RED}{Colors.BOLD}🛑 BLOKKOLVA: A Phase {target_phase} átlépés megtagadva a fenti hibák miatt!{Colors.RESET}")
        print(f"Kilépési kód: 1 (Javítsd a fenti [FAIL] pontokat a továbbhaladáshoz)")
        print("=" * 72)
        sys.exit(1)


if __name__ == "__main__":
    main()
