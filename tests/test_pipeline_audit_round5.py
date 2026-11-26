"""Round 5 regressions for the data gate and the registration/reporting pipeline."""
import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import fitz
import matplotlib
import pandas as pd

from src import audit_data_integrity as gate
from src import generate_prisma_flow_diagram as prisma
from src import generate_prospero_pdf as pdf
from src import prospero_compiler as compiler
from src import validate_prospero_draft as validator
from test_pipeline_hardening import _valid_prospero_draft_text


class Round5(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tmp = Path(directory.name)
        self.frame = pd.DataFrame({"y": [3, 1, 4, 2], "x": [1, 2, 4, 3]})

    def write(self, name, value):
        path = self.tmp / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf8")
        return path

    def test_release_can_track_the_model_gate(self):
        root = Path(__file__).resolve().parents[1]
        self.write(".gitignore", (root / ".gitignore").read_text(encoding="utf8"))
        self.write("src/audit_data_integrity.py", "# local source\n")
        subprocess.run(["git", "init", "-q"], cwd=self.tmp, check=True)
        check = subprocess.run(["git", "-c", f"core.excludesFile={os.devnull}", "check-ignore", "--no-index",
                                "--", "src/audit_data_integrity.py"], cwd=self.tmp, capture_output=True)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)

    def test_empty_constant_and_nonfinite_cannot_pass(self):
        for values in ([], [None] * 4, ["unknown"] * 4, [1] * 4, [1, 2, float("inf"), 3]):
            with self.subTest(values=values):
                frame = pd.DataFrame({"x": values, "y": self.frame.y[:len(values)]})
                self.assertEqual(gate.audit_data(frame, "y", ["x"]), 1)
        self.assertEqual(gate.audit_data(self.frame, "y", []), 1)

    def test_pairwise_data_without_complete_model_rows_cannot_pass(self):
        frame = pd.DataFrame({"y": [1, 2, 1, 3] * 3})
        for i, name in enumerate(("a", "b", "c")):
            frame[name] = [3, 2, 1, 2] * 3 if i == 0 else ([2, 3, 2, 1] * 3 if i == 1 else [2, 1, 3, 3] * 3)
            frame.loc[i * 4:i * 4 + 3, name] = None
        self.assertEqual(gate.audit_data(frame, "y", ["a", "b", "c"]), 1)

    def test_threshold_preserves_unmeasured_targets(self):
        frame = pd.DataFrame({"x": [.99, 1.01] * 10 + [0] * 100, "y": list(range(20)) + [None] * 100})
        self.assertEqual(gate.audit_data(frame, "y", ["x"], threshold=.5), 0)

    def test_groups_only_count_complete_measurements(self):
        frame = pd.DataFrame({"x": [1, 4, 3, 2] * 4, "y": [1, 1, 2, 2] * 4, "g": range(16)})
        frame.loc[14:, "y"] = None
        self.assertEqual(gate.audit_data(frame, "y", ["x"], group_col="g"), 2)
        frame.loc[0, "g"] = None
        self.assertEqual(gate.audit_data(frame, "y", ["x"], group_col="g"), 1)

    def test_provenance_must_cover_the_requested_variables(self):
        target = {"y": {"compartment": "scale", "timing": "concurrent"}}
        predictor = {"x": {"instrument": "chart", "timing": "prior"}}
        for prov in ({"target": {"other": target["y"]}, "predictors": predictor},
                     {"target": target, "predictors": {}}, {"target": target, "predictors": {"x": {}}}, []):
            with self.subTest(prov=prov):
                path = self.write("prov.json", json.dumps(prov))
                self.assertEqual(gate.audit_data(self.frame, "y", ["x"], provenance_file=path), 1)
        path = self.write("prov.json", json.dumps({"target": target, "predictors": predictor}))
        self.assertEqual(gate.audit_data(self.frame, "y", ["x"], provenance_file=path), 0)

    def test_malformed_provenance_has_block_exit_code(self):
        path = self.write("prov.json", "{")
        self.assertEqual(gate.audit_data(self.frame, "y", ["x"], provenance_file=path), 1)

    def test_scores_and_measured_target_have_distinct_range_checks(self):
        frame = self.frame.rename(columns={"x": "risk_score"})
        frame.loc[0, "risk_score"] = 0
        self.assertEqual(gate.audit_data(frame, "y", ["risk_score"]), 0)
        frame = frame.rename(columns={"y": "T_skin"})
        frame.loc[0, "T_skin"] = 0
        self.assertEqual(gate.audit_data(frame, "T_skin", ["risk_score"]), 1)

    def metrics(self):
        return {"database_raw": {"a": 50, "b": 23, "total_raw": 73},
                "deduplication": {"duplicates_removed": 11, "records_screened": 62},
                "screening_tiab": {"records_excluded": 59, "reports_sought_for_retrieval": 3},
                "full_text_synthesis": {"cohorts_identified": 777}}

    def test_figure_displays_measured_counts_and_unknown_final_stage(self):
        path = self.write("metrics.json", json.dumps(self.metrics()))
        result = self.tmp / "flow.svg"
        with matplotlib.rc_context({"svg.fonttype": "none"}):
            prisma.create_prisma_flow_diagram(result, path)
        text = result.read_text(encoding="utf8")
        for label in ("n = 73", "n = 62", "n = 59", "n = 3", "Not reported"):
            self.assertIn(label, text)
        self.assertNotIn("n = 777", text)
        self.assertNotIn("21,222", text)

    def test_unbalanced_counts_preserve_previous_figure(self):
        data = self.metrics()
        result = self.write("flow.svg", "previous figure")
        for value in (True, -1, 5):
            with self.subTest(value=value):
                data["screening_tiab"]["reports_sought_for_retrieval"] = value
                path = self.write("counts.json", json.dumps(data))
                with self.assertRaises(ValueError):
                    prisma.create_prisma_flow_diagram(result, path)
                self.assertEqual(result.read_text(), "previous figure")

    def test_recorded_zero_and_pending_are_distinct_in_output(self):
        data = {"prisma_2020": {"records_identified_total": 5, "duplicates_removed": 0,
                "records_screened": 5, "reports_sought_for_retrieval": "PENDING (Phase 7)"}}
        path = self.write("counts.json", json.dumps(data))
        result = self.tmp / "flow.svg"
        with matplotlib.rc_context({"svg.fonttype": "none"}):
            prisma.create_prisma_flow_diagram(result, path)
        text = result.read_text(encoding="utf8")
        self.assertIn("n = 0", text)
        self.assertIn("Not reported", text)

    def compile(self, text, state=None, output=None):
        self.write("projects/example/PROJECT.md", text)
        if state is not None:
            self.write("data/project_state.json", state)
        return compiler.compile_prospero_draft("example", str(output or self.tmp / "draft.md"), workspace_root=self.tmp)

    def test_pico_requires_whole_field_labels(self):
        body = "Population: sample A\nTitle: a review\nOutcome: result A\n"
        self.assertEqual(self.compile(body), 1)
        body += "- **I (Intervention):**\n- **O (Outcome):** repeated result\n"
        self.assertEqual(self.compile(body), 1)
        self.assertEqual(self.compile(body + "\nExposure: actual exposure\n"), 0)
        self.assertIn("actual exposure", (self.tmp / "draft.md").read_text(encoding="utf8"))

    def test_corrupt_project_state_preserves_previous_draft(self):
        old = self.write("draft.md", "manually reviewed")
        self.assertEqual(self.compile("Population: A\nExposure: B\nOutcome: C\n", "{"), 1)
        self.assertEqual(old.read_text(), "manually reviewed")

    def test_compiler_rejects_overwriting_its_source(self):
        source = self.tmp / "projects/example/PROJECT.md"
        body = "Population: A\nExposure: B\nOutcome: C\n"
        self.assertEqual(self.compile(body, output=source), 1)
        self.assertEqual(source.read_text(), body)

    def test_draft_contains_only_sourced_study_declarations(self):
        self.assertEqual(self.compile("Population: sample A\nExposure: test B\nOutcome: endpoint C\n"), 0)
        text = (self.tmp / "draft.md").read_text(encoding="utf8")
        for phrase in ("Normothermia", "No other potential conflicts", "An exhaustive preliminary search was executed",
                       "All-cause mortality", "Credentials Shared", "[x]"):
            self.assertNotIn(phrase, text)
        self.assertIn("endpoint C", text)
        self.assertEqual(text.count("### Section "), 12)
        self.assertIn("TBD_BEFORE_SUBMISSION", text.split("### Section 4:")[1].split("### Section 5:")[0])
        self.assertFalse(self.validate(text)["passed"])

    def test_draft_preserves_source_title_and_dates(self):
        body = "Population: sample A\nExposure: test B\nOutcome: endpoint C\nAnticipated start date: 2025-03-01\n"
        state = {"projects": {"example": {"pico": {"title": "Retrospective evidence review"}}}}
        self.assertEqual(self.compile(body, json.dumps(state)), 0)
        text = (self.tmp / "draft.md").read_text(encoding="utf8")
        self.assertIn("2025-03-01", text)
        self.assertNotIn("Retrospective evidence review: a systematic review and meta-analysis", text)

    def validate(self, text):
        path = self.write("check.md", text)
        with redirect_stdout(io.StringIO()):
            return validator.validate_prospero_draft(str(path))

    def test_keywords_in_other_sections_do_not_satisfy_a_missing_section(self):
        draft = _valid_prospero_draft_text()
        self.assertTrue(self.validate(draft)["passed"])
        self.assertFalse(self.validate(draft.replace("## Section 2", "## Appendix"))["passed"])

    def test_screen_type_must_be_the_actual_screen_answer(self):
        draft = _valid_prospero_draft_text("unanswered") + "\nStandard intervention review\n"
        self.assertFalse(self.validate(draft)["passed"])
        self.assertFalse(self.validate(_valid_prospero_draft_text("Standard of care"))["passed"])
        draft = _valid_prospero_draft_text().replace("- Screen 4:", "- Example:")
        self.assertFalse(self.validate(draft + "\nScreen 4\n")["passed"])

    def test_section_dates_must_be_real_ordered_and_local(self):
        valid = _valid_prospero_draft_text()
        for value in ("2026-02-31", "2028-01-01", "unspecified"):
            with self.subTest(value=value):
                draft = valid.replace("2026-11-24", value) + "\nUnrelated date 2026-01-01"
                self.assertFalse(self.validate(draft)["passed"])

    def test_synthesis_must_have_its_own_nonempty_answer(self):
        valid = _valid_prospero_draft_text()
        sentence = "Random-effects REML meta-analysis in R metafor with RVE CR2 adjustment for dependent thresholds."
        self.assertFalse(self.validate(valid.replace(sentence, ""))["passed"])
        draft = valid.replace("9a. Strategy for data synthesis", "9a. Strategy for data synthesis\n#### 9b. Other")
        self.assertFalse(self.validate(draft)["passed"])

    def test_stage_checks_exact_status_not_a_note(self):
        valid = _valid_prospero_draft_text()
        for bad in (valid.replace("| Yes | Completed |", "| Yes | Not completed |"),
                    valid.replace("| Data analysis | No | Not started |", "| Data analysis | Started | Not started in prior draft |")):
            with self.subTest():
                self.assertFalse(self.validate(bad)["passed"])
        notes = valid.replace("| Yes | Completed |", "| Completed | local notes |").replace("| No | Not started |", "| Not started | explanatory notes |")
        self.assertTrue(self.validate(notes)["passed"])

    def test_pdf_html_uses_only_the_selected_source(self):
        html = pdf.build_prospero_html("# Independent project\n\nEndpoint Z. ![Local diagram](figure.png)")
        self.assertIn("Independent project", html)
        self.assertIn("Endpoint Z", html)
        for unrelated in ("pMMR CRC", "Yashwanth", "Registration is submitted", "<img "):
            self.assertNotIn(unrelated, html)
        self.assertIn("Local diagram", html)

    def test_math_preserves_units_and_literal_code(self):
        md = "# Measurement\n\n" + r"$\le 2$ and $\le 2\%$ and $25." + "\n\n" + chr(96) + r"$\le 2$" + chr(96)
        html = pdf.build_prospero_html(md)
        self.assertIn("≤ 2 and ≤ 2% and $25.", html)
        self.assertIn("<code>" + r"$\le 2$" + "</code>", html)

    def test_failed_pdf_render_preserves_uppercase_previous_output(self):
        result = self.write("review.PDF", "existing PDF")
        with patch("fitz.Story", side_effect=RuntimeError("renderer unavailable")), patch("subprocess.run"), patch("os.path.exists", return_value=False):
            self.assertFalse(pdf.compile_pdf("<p>Current text</p>", str(result)))
        self.assertEqual(result.read_text(), "existing PDF")

    def test_custom_input_publishes_pdf_next_to_source(self):
        source = self.write("other.md", "# Source project\n\nOpening marker.\n\n" + "A project-specific paragraph.\n\n" * 170 + "Final marker.")
        default = self.tmp / "unrelated/default.pdf"
        with patch.object(pdf, "DEFAULT_OUTPUT_PDF", str(default)), patch.object(pdf, "DOCS_OUTPUT_PDF", str(self.tmp / "mirror.pdf")), \
             patch("sys.argv", ["export", "--input", str(source)]), patch("subprocess.run"):
            try:
                code = pdf.main()
            except SystemExit as exc:
                code = exc.code
        self.assertEqual(code, 0)
        self.assertFalse(default.exists())
        self.assertFalse((self.tmp / "mirror.pdf").exists())
        with fitz.open(source.with_suffix(".pdf")) as document:
            self.assertGreater(len(document), 1)
            self.assertIn("Opening marker", document[0].get_text())
            self.assertIn("Final marker", document[-1].get_text())
