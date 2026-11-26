import argparse
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import run_pipeline
from src.validate_manuscript import validate_manuscript


def _words(n: int, prefix: str = "evidence") -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def _build_manuscript(
    *,
    intro_words: int = 400,
    methods_words: int = 650,
    results_words: int = 650,
    discussion_words: int = 1000,
    conclusion_words: int = 100,
    abstract_words: int = 275,
    comment_methods_subheadings: bool = False,
    n_main_figs: int = 3,
    n_main_tables: int = 2,
    n_supp_figs: int = 2,
    n_supp_tables: int = 1,
    include_pmid_34312557: bool = True,
    prospero_id: str = "CRD42026123456",
    extra_methods_note: str = "",
    extra_discussion_note: str = "",
    stage_meta: str = "vD",
) -> str:
    # Structured abstract distributed across 4 parts (~275 words default)
    part_len = max(1, (abstract_words - 4) // 4)
    rem = max(0, (abstract_words - 4) - part_len * 4)

    subheadings = [
        "Eligibility criteria",
        "Information sources",
        "Search strategy",
        "Selection process",
        "Data collection process",
        "Data items",
        "Study risk of bias assessment",
        "Synthesis methods",
    ]
    sub_word_budget = len(subheadings) * 2
    remaining_methods = max(10, methods_words - sub_word_budget - 40)
    per_sub = remaining_methods // len(subheadings)
    sub_rem = remaining_methods % len(subheadings)

    methods_blocks = []
    for idx, heading in enumerate(subheadings):
        w_cnt = per_sub + (1 if idx < sub_rem else 0)
        h_line = f"<!-- ### {heading} -->" if comment_methods_subheadings else f"### {heading}"
        methods_blocks.append(f"{h_line}\n{_words(w_cnt, 'method')}.")
    methods_text = "\n\n".join(methods_blocks)

    fig_legends = [
        f"- **Figure {i}.** Main pooled result panel {i}."
        for i in range(1, n_main_figs + 1)
    ] + [
        f"- **Supplementary Figure {i}.** Additional plot {i}."
        for i in range(1, n_supp_figs + 1)
    ]

    tables_block = [
        f"### Table {i}. Baseline characteristics {i}\n\n| Author | N |\n|---|---|\n| Study 2024 | 50 |"
        for i in range(1, n_main_tables + 1)
    ] + [
        f"### Supplementary Table {i}. PRISMA checklist {i}\n\n| Item | Page |\n|---|---|\n| 1 | 1 |"
        for i in range(1, n_supp_tables + 1)
    ]

    hegyi_sentence = (
        "Translating findings into clinical practice advances patient survival (Hegyi et al., 2021; PMID: 34312557)."
        if include_pmid_34312557
        else "Translating findings into clinical practice advances patient survival."
    )
    disc_tail_words = max(10, discussion_words - 45)
    disc_lead = (
        "### Strengths and limitations\n"
        "We adhered to our prospective protocol and multivariable adjustments.\n\n"
        "### Implications for practice and research\n"
        f"{hegyi_sentence} {extra_discussion_note}\n\n"
    )

    intro_lead = _words(intro_words, "intro")
    methods_lead = (
        "This work was carried out as part of the Systems Education Program at Semmelweis University "
        "and conducted within the Translational Medicine (TM) Cycle Framework by the Academia Europaea. "
        f"We followed PRISMA 2020 and the Cochrane Handbook for Systematic Reviews of Interventions ({prospero_id}). "
        f"{extra_methods_note}"
    )
    # Trim intro/methods slightly? No, exact counts are verified closely in test assertions.
    results_body = _words(results_words, "result")
    conclusion_body = _words(conclusion_words, "conc")

    ref_line = (
        "- Hegyi P et al. Nat Med. 2021;27(8):1317-1319. PMID: 34312557"
        if include_pmid_34312557
        else "- Page MJ et al. BMJ. 2021;372:n71."
    )

    return (
        f"## Manuscript Stage & Project Metadata\n"
        f"- **Stage:** `{stage_meta}`\n\n"
        f"# Investigating the effect of intervention on outcome in patients: A Systematic Review and Meta-Analysis\n\n"
        f"**Conflict of interest:** None to declare.\n\n"
        f"**CRediT author contribution:** A.B.: conceptualisation, writing – original draft.\n"
        f"All authors certify that they have participated sufficiently in the work to take public responsibility for the content.\n\n"
        f"**Funding:** Institutional grant support.\n"
        f"Sponsors had no role in the design, data collection, analysis, interpretation, and manuscript preparation.\n\n"
        f"**Ethical approval:** No ethical approval was required for this systematic review.\n\n"
        f"# Abstract\n\n"
        f"### Introduction\n{_words(part_len, 'absintro')}\n\n"
        f"### Methods\n{_words(part_len, 'absmeth')}\n\n"
        f"### Results\n{_words(part_len, 'absres')}\n\n"
        f"### Conclusion\n{_words(part_len + rem, 'absconc')}\n\n"
        f"**Keywords:** neonatal, meta-analysis, outcome\n\n"
        f"# Key Points\n\n1. Finding one.\n2. Finding two.\n3. Finding three.\n\n"
        f"# Introduction\n\n{intro_lead}\n\n"
        f"# Methods\n\n{methods_lead}\n\n{methods_text}\n\n"
        f"# Results\n\n{results_body}\n\n"
        f"# Discussion\n\n{_words(disc_tail_words, 'disc')}\n\n{disc_lead}\n"
        f"# Conclusion\n\n{conclusion_body}\n\n"
        f"# Figure Legends\n\n" + "\n".join(fig_legends) + "\n\n"
        f"# Tables\n\n" + "\n\n".join(tables_block) + "\n\n"
        f"# References\n\n{ref_line}\n"
    )


class TestValidateManuscript(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmpdir.cleanup)

    def _write_temp(self, filename: str, content: str) -> str:
        path = os.path.join(self.tmpdir.name, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_valid_complete_vD_manuscript_passes_cleanly(self):
        # Set section counts so total body prose sits squarely around ~2800 words (GREEN <= 3000)
        text = _build_manuscript(
            intro_words=400,
            methods_words=650,
            results_words=650,
            discussion_words=1000,
            conclusion_words=100,
            abstract_words=275,
            comment_methods_subheadings=False,
            n_main_figs=3,
            n_main_tables=2,
            n_supp_figs=2,
            n_supp_tables=1,
        )
        fpath = self._write_temp("MANUSCRIPT_test_vD.md", text)
        res = validate_manuscript(fpath)
        self.assertTrue(res["passed"], msg=f"Unexpected errors: {res['errors']}")
        self.assertEqual(res["stage"], "vD")
        self.assertEqual(res["errors"], [])
        self.assertLessEqual(res["word_counts"]["body_total"], 3000)
        self.assertGreaterEqual(res["word_counts"]["body_total"], 2600)
        self.assertEqual(res["word_counts"]["main_visuals_total"], 5)
        self.assertFalse(any("YELLOW" in w or "3000" in w for w in res["warnings"]))

    def test_dual_tier_word_count_boundaries(self):
        # 3200 words in vB -> PASS with YELLOW warning
        text_3200 = _build_manuscript(
            intro_words=450,
            methods_words=750,
            results_words=750,
            discussion_words=1100,
            conclusion_words=150,
            stage_meta="vB",
        )
        p_3200 = self._write_temp("MANUSCRIPT_demo_vB-1.md", text_3200)
        res_3200 = validate_manuscript(p_3200)
        self.assertTrue(res_3200["passed"])
        self.assertGreater(res_3200["word_counts"]["body_total"], 3000)
        self.assertLessEqual(res_3200["word_counts"]["body_total"], 3500)
        self.assertTrue(any("YELLOW" in w for w in res_3200["warnings"]))

        # 3600 words in vB -> FAIL (RED)
        text_3600 = _build_manuscript(
            intro_words=500,
            methods_words=900,
            results_words=850,
            discussion_words=1200,
            conclusion_words=150,
            stage_meta="vB",
        )
        p_3600 = self._write_temp("MANUSCRIPT_demo_vB-2.md", text_3600)
        res_3600 = validate_manuscript(p_3600)
        self.assertFalse(res_3600["passed"])
        self.assertGreater(res_3600["word_counts"]["body_total"], 3500)
        self.assertTrue(any("EXCEEDS CTM 3500-word ceiling" in e for e in res_3600["errors"]))

        # 4200 words in vA -> PASS (<= 5000)
        text_4200 = _build_manuscript(
            intro_words=600,
            methods_words=1000,
            results_words=1000,
            discussion_words=1400,
            conclusion_words=200,
            stage_meta="vA",
        )
        p_4200 = self._write_temp("MANUSCRIPT_demo_vA-1.md", text_4200)
        res_4200 = validate_manuscript(p_4200)
        self.assertTrue(res_4200["passed"], msg=f"Errors: {res_4200['errors']}")
        self.assertGreater(res_4200["word_counts"]["body_total"], 3500)
        self.assertLessEqual(res_4200["word_counts"]["body_total"], 5000)

    def test_hybrid_prisma_methods_subheadings_phase_gating(self):
        commented = _build_manuscript(comment_methods_subheadings=True, stage_meta="vB")
        p_vb = self._write_temp("MANUSCRIPT_hybrid_vB-1.md", commented)
        res_vb = validate_manuscript(p_vb)
        self.assertTrue(res_vb["passed"], msg=f"Errors: {res_vb['errors']}")

        p_vd = self._write_temp("MANUSCRIPT_hybrid_vD.md", commented)
        res_vd = validate_manuscript(p_vd, stage="vD")
        self.assertFalse(res_vd["passed"])
        self.assertTrue(any("8 active PRISMA 2020 Methods subheadings" in e for e in res_vd["errors"]))

    def test_main_figures_and_tables_budget_excludes_supplementary(self):
        # 4 figs + 3 tables + 4 supplementary = 7 main -> PASS
        ok_text = _build_manuscript(n_main_figs=4, n_main_tables=3, n_supp_figs=4, n_supp_tables=2)
        p_ok = self._write_temp("MANUSCRIPT_vis_vD.md", ok_text)
        res_ok = validate_manuscript(p_ok)
        self.assertTrue(res_ok["passed"], msg=f"Errors: {res_ok['errors']}")
        self.assertEqual(res_ok["word_counts"]["main_visuals_total"], 7)

        # 5 figs + 3 tables = 8 main -> FAIL
        bad_text = _build_manuscript(n_main_figs=5, n_main_tables=3, n_supp_figs=2)
        p_bad = self._write_temp("MANUSCRIPT_vis_over_vD.md", bad_text)
        res_bad = validate_manuscript(p_bad)
        self.assertFalse(res_bad["passed"])
        self.assertEqual(res_bad["word_counts"]["main_visuals_total"], 8)
        self.assertTrue(any("Main visual budget EXCEEDED" in e for e in res_bad["errors"]))

    def test_placeholders_and_missing_pmid_warn_in_vA_fail_in_vD(self):
        text = _build_manuscript(
            include_pmid_34312557=False,
            prospero_id="CRTNXXXXXX",
            extra_discussion_note="[INSERT PENDING RESULT]",
        )
        p_va = self._write_temp("MANUSCRIPT_ph_vA-1.md", text)
        res_va = validate_manuscript(p_va, stage="vA")
        self.assertTrue(res_va["passed"])
        self.assertTrue(any("Unfilled template placeholder" in w for w in res_va["warnings"]))
        self.assertTrue(any("34312557" in w for w in res_va["warnings"]))

        res_vd = validate_manuscript(p_va, stage="vD")
        self.assertFalse(res_vd["passed"])
        self.assertTrue(any("Unfilled template placeholder" in e for e in res_vd["errors"]))
        self.assertTrue(any("34312557" in e for e in res_vd["errors"]))
        self.assertTrue(any("PROSPERO" in e for e in res_vd["errors"]))

    def test_legacy_boilerplate_and_banned_ai_cliche_warnings(self):
        text = _build_manuscript(
            extra_methods_note="Calculations ran in Stata 15.1 using the DerSimonian-Laird estimator.",
            extra_discussion_note="Implementing this finding is crucial for bedside medicine.",
        )
        fpath = self._write_temp("MANUSCRIPT_warn_vD.md", text)
        res = validate_manuscript(fpath)
        self.assertTrue(res["passed"], msg=f"Errors: {res['errors']}")
        self.assertTrue(any("Stata 15.1" in w for w in res["warnings"]))
        self.assertTrue(any("DerSimonian-Laird" in w for w in res["warnings"]))
        self.assertTrue(any("crucial" in w for w in res["warnings"]))

    def test_stage_detection_from_filename_and_explicit_override(self):
        text = _build_manuscript(intro_words=600, methods_words=1000, results_words=1000, discussion_words=1400, conclusion_words=200)
        fpath = self._write_temp("MANUSCRIPT_slug_vC-2.md", text)
        # Auto-detected vC fails >3500 ceiling
        res_auto = validate_manuscript(fpath)
        self.assertEqual(res_auto["stage"], "vC")
        self.assertFalse(res_auto["passed"])

        # Explicit --stage vA override passes <=5000 ceiling
        res_override = validate_manuscript(fpath, stage="vA")
        self.assertEqual(res_override["stage"], "vA")
        self.assertTrue(res_override["passed"])

    def test_run_pipeline_command_new_scaffolds_vA1_manuscript(self):
        fake_projects_dir = Path(self.tmpdir.name) / "projects"
        registry = fake_projects_dir.parent / "data/project_state.json"
        registry.parent.mkdir(exist_ok=True)
        registry.write_text('{"projects":{}}', encoding="utf8")
        with patch.object(run_pipeline, "ROOT_DIR", fake_projects_dir.parent), patch.object(run_pipeline, "PROJECTS_DIR", fake_projects_dir):
            rc = run_pipeline.command_new(argparse.Namespace(slug="demo_ctm_study"))

        self.assertEqual(rc, 0)
        draft_path = fake_projects_dir / "demo_ctm_study" / "manuscript" / "MANUSCRIPT_demo_ctm_study_vA-1.md"
        self.assertTrue(draft_path.is_file())
        content = draft_path.read_text(encoding="utf-8")
        self.assertIn("demo_ctm_study", content)
        self.assertNotIn("[INSERT PROJECT TITLE / SLUG]", content)
        self.assertNotIn("[YYYY-MM-DD]", content)


if __name__ == "__main__":
    unittest.main()
