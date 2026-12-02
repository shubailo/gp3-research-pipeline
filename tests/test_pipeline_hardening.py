#!/usr/bin/env python3
"""
tests/test_pipeline_hardening.py
================================================================================
GP3 Pipeline v2 Hardening — Offline Deterministic Regression Test Suite

Covers all 7 systemic defects uncovered in the pediatric_sepsis_temperature audit:
  1. citation_verifier: italic/plain author regex, empty PubMed records, abstract
     effect-size/scope claim cross-check, multi-file --dir scan, SHA-256 receipt.
  2. validate_protocol: Gate 5 rejects background-only PMIDs, deduplicates
     overlapping cohort_database_ids, Gate 4 flags missing comparator ("fever")
     and fails on missed live-recall benchmarks.
  3. check_phase_gate v2: blocks ARCHIVED_BROKEN, blocks forged true flags
     without disk artifacts, enforces distinct mentor session_ids (P0 #4),
     enforces Phase 4 Socratic survival >= 3 cohorts, passes full v2 artifacts.
  4. prisma_trace_reporter v2: default --stage protocol never fabricates
     past-tense screening/extraction verification; --stage completed blocks
     without physical files.
  5. prospero_compiler & validate_prospero_draft v2: compiler refuses missing
     PICO (no silent placeholders); validator accepts Prognostic review type
     and blocks unfilled placeholders.
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(WORKSPACE_ROOT, "src")
for _p in (WORKSPACE_ROOT, SRC_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import src.citation_verifier as cv
import src.validate_protocol as vp
import src.check_phase_gate as cpg
import src.prisma_trace_reporter as ptr
import src.prospero_compiler as pc
import src.validate_prospero_draft as vpd


def _write_verified_fixture(receipt, files):
    hashes = {}
    results = []
    for path in files:
        source = Path(path).read_bytes()
        hashes[path] = hashlib.sha256(source).hexdigest()
        for ctx in cv.extract_pmid_contexts(path, source=source):
            meta = {"title": "Fixture", "pubdate": ctx["claimed_year"] or "",
                    "authors": [{"name": ctx["claimed_author"] or "Fixture"}]}
            results.append(cv.verify_citation(ctx, 0, False, summary_cache={ctx["pmid"]: meta}))
    cv.write_json_receipt(receipt, files, results, 0, scanned_hashes=hashes)


def _build_valid_protocol_text(include_fever_in_query: bool = True, include_poolability_sec: bool = True) -> str:
    query_d3 = '("hypothermia" OR "fever" OR "hyperthermia" OR "body temperature")' if include_fever_in_query else '("hypothermia" OR "hypothermic" OR "body temperature")'
    pool_sec = """
### 8.1 Poolability and Key Primary Studies
1. *Brown et al., 2026* (PMID: 42635485) — 13 US PICUs.
2. *Wang et al., 2023* (PMID: 37068899) — China PIC cohort.
3. *Straus et al., 2025* (PMID: 41380064) — US ED sepsis cohort.
""" if include_poolability_sec else ""

    return f"""# PROTOCOL: Investigating the effect of hypothermia versus fever and normothermia on mortality in pediatric sepsis: a systematic review and meta-analysis

## 2. Rationale & Suffering Narrative
Patient suffering includes cognitive impairment, organ failure, and 45.0% mortality.
Parent and family burden includes emotional trauma, financial strain, and daily care.
Clinical hope: 15,000 lives saved annually (Translational Stage T2/T3, avoidable mortality, clinical practice guideline).

## 3. Background
Definition and pathophysiology of systemic inflammation cascade.
Numerical incidence is 2.1 per 1,000 children; untreated mortality reaches 48.0%.
Current gold standard therapy follows Surviving Sepsis Campaign guideline [PMID: 32032273].
Associated with 5.5% prevalence of hypothermia [PMID: 38245889].
Unanswered knowledge gap / white spot remains unclear [PMID: 28081244].

## 5. Search Strategy
Population AND Exposure AND Context (zero NOT).
```text
("pediatric*" OR "child*" OR "PICU") AND ("sepsis" OR "septic") AND {query_d3}
```

## 7. Risk of Bias & Synthesis
QUIPS tool, Confounder Matrix with adjusted odds ratio, Random-effects REML, Robust Variance Estimation (RVE) with CR2 Satterthwaite small-sample adjustment.
{pool_sec}
"""


def _study_entry(
    pmid: str,
    author: str,
    year: int,
    cohort_id: str,
    survives_socratic: bool = True,
    overlap_role: str = "primary",
) -> dict:
    return {
        "pmid": pmid,
        "first_author": author,
        "year": year,
        "population_matches_pico": True,
        "exposure_definition": "Hypothermia <36.0C vs normothermia",
        "primary_outcome_exact": "In-hospital all-cause mortality",
        "pooling_outcome": "In-hospital mortality",
        "abstract_verified": True,
        "cohort_database_id": cohort_id,
        "meets_all_eligibility_criteria": True,
        "captured_by_search_key": True,
        "overlap_role": overlap_role,
        "survives_phase4_socratic": survives_socratic,
    }


def _valid_prospero_draft_text(review_type_line: str = "Prognostic / Etiology review", include_placeholder: bool = False) -> str:
    extra = "\n- **PROSPERO Account Email:** `TBD_BEFORE_SUBMISSION`\n" if include_placeholder else "\n- **PROSPERO Account Email:** `team@semmelweis.hu`\n"
    return f"""# CTM PROSPERO Draft
{extra}
- Screen 4: This record is NOT being created as part of a student project or training course
- Screen 5: {review_type_line}

## Section 1
Review title; Condition or domain; Rationale; Review objectives; Keywords; Country.

## Section 2
Population; Intervention(s) or exposure(s); Comparator(s) or control(s); Study design; Context.

## Section 3
similar records checked in PROSPERO.

## Section 4
timeline start date 2026-11-24 completion date 2027-11-24.

## Section 5
A full protocol has not been written.

## Section 6
MEDLINE, Embase, Cochrane, Selection process. Upload your search strategy (search_strategy.pdf).

## Section 7
Data extraction; IPD will not be sought; Certainty assessment (GRADE).

## Section 8
Main outcomes; Additional outcomes; Secondary outcomes will be included if three publications reporting on them can be found.

## Section 9
#### 9a. Strategy for data synthesis
```text
Random-effects REML meta-analysis in R metafor with RVE CR2 adjustment for dependent thresholds.
```

## Section 10
| **Preliminary searches** | Yes | Completed |
| Piloting of the study selection process | No | Not started |
| Formal screening of search results | No | Not started |
| Data extraction | No | Not started |
| Risk of bias | No | Not started |
| Data analysis | No | Not started |

## Section 11
Centre for Translational Medicine, Semmelweis University; Funding source; Not peer-reviewed.

## Section 12
conflict of interest; Medical Subject Headings.
"""


class TestCitationVerifierHardening(unittest.TestCase):
    def test_italic_and_plain_author_mismatch_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = os.path.join(tmp, "doc.md")
            with open(md, "w", encoding="utf-8") as f:
                f.write("1. *Campbell et al., 2026* (*Pediatrics* / PMID: 42156016) — sepsis aOR = 6,82.\n")
            ctxs = cv.extract_pmid_contexts(md)
            self.assertEqual(len(ctxs), 1)
            self.assertEqual(ctxs[0]["claimed_author"], "Campbell")
            self.assertEqual(ctxs[0]["claimed_year"], "2026")
            self.assertIn("6.82", ctxs[0]["claimed_effects"])

            fake_summary = {
                "pubdate": "2017",
                "source": "PLoS One",
                "title": "Unrelated ALS paper",
                "authors": [{"name": "Usarek E"}],
            }
            res = cv.verify_citation(ctxs[0], delay=0, verbose=False, summary_cache={"42156016": fake_summary})
            self.assertEqual(res["status"], "MISMATCH")
            self.assertTrue(any("Author mismatch" in m for m in res["mismatches"]))

    def test_empty_summary_marked_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = os.path.join(tmp, "doc.md")
            with open(md, "w", encoding="utf-8") as f:
                f.write("Schlapbach et al., 2024 [PMID: 38245152].\n")
            ctxs = cv.extract_pmid_contexts(md)
            with patch.object(cv, "fetch_pubmed_summary", return_value=None):
                res = cv.verify_citation(ctxs[0], delay=0, verbose=False)
            self.assertEqual(res["status"], "NOT_FOUND")

    def test_claim_alignment_flags_conflated_aor_and_strict_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            md = os.path.join(tmp, "doc.md")
            with open(md, "w", encoding="utf-8") as f:
                f.write("2. *Campbell et al., 2026* (*Pediatrics* / PMID: 42156016) — szepszisben aOR = 6,82.\n")
                f.write("3. *Campbell et al., 2026* [PMID: 42156016] — aOR = 6.82 [full-text verified].\n")
            ctxs = cv.extract_pmid_contexts(md)
            summary = {
                "pubdate": "2026",
                "source": "Pediatrics",
                "title": "Hypothermia and Mortality Among Children in the Emergency Department.",
                "authors": [{"name": "Campbell L"}],
            }
            abstracts = {
                "42156016": "Hypothermia at presentation was associated with in-hospital mortality overall (OR 20.15, 95% CI 18.00-22.55) in pediatric ED encounters including trauma and sepsis."
            }
            r1 = cv.verify_citation(ctxs[0], 0, False, summary_cache={"42156016": summary}, abstracts_map=abstracts, check_claims=True)
            self.assertEqual(r1["status"], "OK")
            self.assertTrue(any("6.82" in w for w in r1["claim_warnings"]))

            r1_strict = cv.verify_citation(ctxs[0], 0, False, summary_cache={"42156016": summary}, abstracts_map=abstracts, strict_claims=True)
            self.assertEqual(r1_strict["status"], "MISMATCH")

            r2_strict = cv.verify_citation(ctxs[1], 0, False, summary_cache={"42156016": summary}, abstracts_map=abstracts, strict_claims=True)
            self.assertEqual(r2_strict["status"], "OK")
            self.assertEqual(r2_strict["claim_warnings"], [])

    def test_dir_scan_and_json_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p2 = os.path.join(tmp, "PHASE_2_SEARCH.md")
            proto = os.path.join(tmp, "PROTOCOL.md")
            trace = os.path.join(tmp, "PRISMA_trAIce_REPORT.md")
            for p, txt in [(p2, "Brown et al., 2026 [PMID: 42635485]"), (proto, "Wang et al., 2023 [PMID: 37068899]"), (trace, "PMID: 99999999")]:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(txt)
            found = cv.discover_project_markdown_files(tmp)
            names = {os.path.basename(f) for f in found}
            self.assertIn("PHASE_2_SEARCH.md", names)
            self.assertIn("PROTOCOL.md", names)
            self.assertNotIn("PRISMA_trAIce_REPORT.md", names)

            receipt = os.path.join(tmp, "receipt.json")
            _write_verified_fixture(receipt, found)
            data = json.loads(Path(receipt).read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "PASSED")
            self.assertEqual(len(data["files_scanned"]), 2)
            self.assertTrue(all(len(x["sha256"]) == 64 for x in data["files_scanned"]))


class TestValidateProtocolHardening(unittest.TestCase):
    def test_gate5_rejects_background_only_pmids(self):
        text = _build_valid_protocol_text(include_fever_in_query=True, include_poolability_sec=False)
        status, msg, pts = vp.check_poolability_rule(text)
        self.assertEqual(status, "FAIL")
        self.assertEqual(pts, 0)
        self.assertIn("background PMIDs are not counted", msg)

    def test_gate5_deduplicates_overlapping_cohort_database_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = os.path.join(tmp, "poolability_matrix.json")
            payload = {
                "primary_outcome": "In-hospital mortality",
                "studies": [
                    _study_entry("37068899", "Wang", 2023, "China_PIC_2010_2018"),
                    _study_entry("40097539", "Chang", 2025, "China_PIC_2010_2018"),
                    _study_entry("42635485", "Brown", 2026, "USA_13PICU_2012_2018"),
                ],
            }
            Path(mpath).write_text(json.dumps(payload), encoding="utf-8")
            status, msg, pts, warns = vp.validate_poolability_matrix(mpath)
            self.assertEqual(status, "WARN")
            self.assertEqual(pts, 8)
            self.assertTrue(any("Overlapping cohort_database_id" in w for w in warns))

    def test_gate4_missing_comparator_fever_warns(self):
        text = _build_valid_protocol_text(include_fever_in_query=False, include_poolability_sec=True)
        status, msg, pts = vp.check_search_syntax(text)
        self.assertEqual(status, "WARN")
        self.assertEqual(pts, 10)
        self.assertIn("fever", msg.lower())

    def test_gate4_live_recall_fails_on_missed_benchmark(self):
        text = _build_valid_protocol_text(include_fever_in_query=True, include_poolability_sec=True)
        with patch.object(vp, "check_live_pubmed_recall", return_value=(["42635485"], ["25734408", "30169202"])):
            status, msg, pts = vp.check_search_syntax(text, live_recall=True, benchmark_pmids=["42635485", "25734408", "30169202"])
        self.assertEqual(status, "FAIL")
        self.assertEqual(pts, 5)
        self.assertIn("25734408", msg)

    def test_valid_protocol_with_3_unique_cohorts_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            proto_path = os.path.join(tmp, "PROTOCOL.md")
            mpath = os.path.join(tmp, "poolability_matrix.json")
            Path(proto_path).write_text(_build_valid_protocol_text(include_fever_in_query=True), encoding="utf-8")
            payload = {
                "primary_outcome": "In-hospital mortality",
                "studies": [
                    _study_entry("42635485", "Brown", 2026, "USA_13PICU_2012_2018"),
                    _study_entry("37068899", "Wang", 2023, "China_PIC_2010_2018"),
                    _study_entry("41380064", "Straus", 2025, "USA_ED_SingleCenter"),
                ],
            }
            Path(mpath).write_text(json.dumps(payload), encoding="utf-8")
            code = vp.run_protocol_validation(proto_path, strict=True, poolability_matrix=mpath, live_recall=False)
            self.assertEqual(code, 0)


class TestCheckPhaseGateHardening(unittest.TestCase):
    def _base_v2_proj(self, slug: str) -> dict:
        pico = {
            "population": "Critically ill children",
            "intervention_exposure": "Hypothermia <36.0C",
            "comparator": "Normothermia and fever",
            "outcome": "In-hospital mortality",
            "title": "Investigating the effect of hypothermia on mortality in critically ill children",
        }
        h = cpg.compute_hypothesis_hash(pico)
        return {
            "name": "Test V2 Project",
            "pipeline_version": "v2",
            "status": "ACTIVE",
            "current_phase": 5,
            "locked_hypothesis_hash": h,
            "pico": pico,
            "gates": {
                "phase_1": {"pico_defined": True, "title_formula_valid": True, "suffering_narrative_present": True},
                "phase_2": {"precedent_count": 10, "precedent_limit_justification": True, "boolean_not_used": False, "pubmed_verified": True},
                "phase_3": {"primary_outcome_name": "In-hospital mortality", "identical_outcome_study_count": 5, "confounder_matrix_defined": True, "missing_covariates_under_30_pct": True},
                "phase_4": {
                    "hegyi_score_locked": True, "hegyi_score": 34,
                    "garami_score_locked": True, "garami_score": 32,
                    "reconciliation_round_completed": True, "socratic_questions_answered": True,
                },
                "phase_5": {
                    "protocol_file": f"projects/{slug}/PROTOCOL.md",
                    "protocol_file_exists": True, "linter_score": 95, "citation_verified": True,
                },
            },
        }

    def test_archived_broken_project_blocked(self):
        proj = self._base_v2_proj("broken_proj")
        proj["status"] = "ARCHIVED_BROKEN"
        passed, results = cpg.check_target_phase(proj, 2, project_id="broken_proj")
        self.assertFalse(passed)
        self.assertIn("ARCHIVED_BROKEN", results[0][1][0][1])

    def test_v2_forged_true_flags_without_disk_artifacts_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "forged_v2"
            os.makedirs(os.path.join(tmp, "projects", slug), exist_ok=True)
            proj = self._base_v2_proj(slug)
            passed, _ = cpg.check_target_phase(proj, 6, project_id=slug, workspace_root=tmp)
            self.assertFalse(passed)

    def test_v2_same_session_id_and_socratic_wipeout_blocked_then_valid_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "clean_v2"
            proj_dir = Path(tmp) / "projects" / slug
            (proj_dir / "protocol").mkdir(parents=True)
            (proj_dir / "docs").mkdir(parents=True)
            (proj_dir / "literature").mkdir(parents=True)

            (proj_dir / "docs/hypothesis_and_suffering.md").write_text("# Hypothesis", encoding="utf8")
            (proj_dir / "literature" / "pubmed_live.json").write_text(json.dumps({"count": 120}), encoding="utf-8")
            p2_md = proj_dir / "PHASE_2_SEARCH_STRATEGY_AND_WHITE_SPOT.md"
            p2_md.write_text("# Phase 2\nBrown et al., 2026 [PMID: 42635485]\n", encoding="utf-8")
            _write_verified_fixture(str(proj_dir / "protocol" / "citation_audit_phase2.json"), [str(p2_md)])

            matrix_file = proj_dir / "protocol" / "poolability_matrix.json"
            studies = [
                _study_entry("42635485", "Brown", 2026, "USA_13PICU", survives_socratic=True),
                _study_entry("37068899", "Wang", 2023, "China_PIC", survives_socratic=True),
                _study_entry("41380064", "Straus", 2025, "USA_ED", survives_socratic=False),
            ]
            matrix_file.write_text(json.dumps({"primary_outcome": "In-hospital mortality", "studies": studies}), encoding="utf-8")

            hegyi_doc = {
                "mentor": "hegyi", "project": slug, "session_id": "SAME-SESS",
                "timestamp_utc": "2026-11-24T12:00:00Z",
                "scores": {"clinical_utility": 9, "operational_feasibility": 8, "novelty": 9, "problem_solving_power": 8},
                "overall_score": 34, "verdict": "ACCEPTED",
                "socratic_question": "How will you separate ED triage from PICU cohorts rigorously in multivariable synthesis?",
            }
            garami_doc = {
                "mentor": "garami", "project": slug, "session_id": "SAME-SESS",
                "timestamp_utc": "2026-11-24T12:05:00Z",
                "scores": {"mechanistic_plausibility": 8, "measurement_quality": 8, "heterogeneity_mitigation": 8, "risk_of_bias_exposure": 8},
                "overall_score": 32, "verdict": "ACCEPTED",
                "socratic_question": "How will core vs peripheral temperature compartment heterogeneity be handled in subgroup analysis?",
            }
            (proj_dir / "docs" / "mentor_hegyi_review.json").write_text(json.dumps(hegyi_doc), encoding="utf-8")
            (proj_dir / "docs" / "mentor_garami_review.json").write_text(json.dumps(garami_doc), encoding="utf-8")

            proto_md = proj_dir / "PROTOCOL.md"
            proto_md.write_text(_build_valid_protocol_text(), encoding="utf-8")
            (proj_dir / "protocol" / "PROSPERO_DRAFT.md").write_text(_valid_prospero_draft_text(), encoding="utf-8")
            _write_verified_fixture(str(proj_dir / "protocol" / "citation_audit_all.json"), [str(p2_md), str(proto_md)])

            proj = self._base_v2_proj(slug)

            passed_bad, _ = cpg.check_target_phase(proj, 5, project_id=slug, workspace_root=tmp)
            self.assertFalse(passed_bad)

            garami_doc["session_id"] = "GARAMI-ISOLATED-002"
            (proj_dir / "docs" / "mentor_garami_review.json").write_text(json.dumps(garami_doc), encoding="utf-8")
            passed_socratic_bad, _ = cpg.check_target_phase(proj, 5, project_id=slug, workspace_root=tmp)
            self.assertFalse(passed_socratic_bad)

            studies[2]["survives_phase4_socratic"] = True
            matrix_file.write_text(json.dumps({"primary_outcome": "In-hospital mortality", "studies": studies}), encoding="utf-8")
            passed_ok, _ = cpg.check_target_phase(proj, 6, project_id=slug, workspace_root=tmp)
            self.assertTrue(passed_ok)


class TestPrismaTraceAndProsperoHardening(unittest.TestCase):
    def test_prisma_trace_protocol_mode_no_past_tense_fabrication(self):
        with tempfile.TemporaryDirectory() as tmp:
            proto = os.path.join(tmp, "PROTOCOL.md")
            Path(proto).write_text(_build_valid_protocol_text() + "\nScreening, full-text, QUIPS, data extraction, GRADE.\n", encoding="utf-8")
            report = ptr.generate_prisma_trace(proto, stage="protocol")
            self.assertIn("⏳ Planned (Not yet executed)", report)
            self.assertNotIn("performed manual double-screen", report)
            self.assertNotIn("independently extracted", report)

    def test_prisma_trace_completed_mode_blocks_without_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            proto = os.path.join(tmp, "PROTOCOL.md")
            Path(proto).write_text(_build_valid_protocol_text(), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                ptr.generate_prisma_trace(proto, stage="completed", project_dir=tmp)

    def test_prospero_compiler_refuses_missing_pico(self):
        with tempfile.TemporaryDirectory() as tmp:
            slug = "empty_proj"
            (Path(tmp) / "projects" / slug).mkdir(parents=True)
            (Path(tmp) / "projects" / slug / "PROJECT.md").write_text(
                "# Project\n- **P (Population):** [Target Patient Population]\n- **I/E:** [Active Intervention]\n- **O:** [Primary and Secondary]\n",
                encoding="utf-8",
            )
            code = pc.compile_prospero_draft(slug, workspace_root=Path(tmp))
            self.assertEqual(code, 1)

    def test_validate_prospero_draft_accepts_prognostic_and_rejects_placeholders(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = os.path.join(tmp, "good_prospero.md")
            bad = os.path.join(tmp, "bad_prospero.md")
            Path(good).write_text(_valid_prospero_draft_text("Prognostic / Etiology review", include_placeholder=False), encoding="utf-8")
            Path(bad).write_text(_valid_prospero_draft_text("Prognostic / Etiology review", include_placeholder=True), encoding="utf-8")
            self.assertTrue(vpd.validate_prospero_draft(good)["passed"])
            res_bad = vpd.validate_prospero_draft(bad)
            self.assertFalse(res_bad["passed"])
            self.assertTrue(any("placeholder" in e.lower() for e in res_bad["errors"]))


if __name__ == "__main__":
    unittest.main()
