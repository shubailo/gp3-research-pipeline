"""Regression tests for GP3 protocol, citation, extraction, anchor and forest gates."""
import hashlib
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import fitz
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from src import anchor_engine as anchor
from src import check_phase_gate as phase
from src import citation_verifier as citations
from src import forest_plot_builder as forest
from src import validate_extraction_data as extraction
from src import validate_protocol as protocol
from test_pipeline_hardening import _build_valid_protocol_text, _study_entry


def cli(module, *args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(ROOT / "src" / module), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
    )


class AuditRound3(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def matrix(self, studies):
        path = self.dir / "poolability_matrix.json"
        path.write_text(json.dumps({"primary_outcome": "Mortality at discharge", "studies": studies}))
        return str(path)

    def studies(self):
        rows = [_study_entry(str(11001+i), "Study", 2020, f"Cohort {i}") for i in range(3)]
        for row in rows:
            row.pop("pooling_outcome", None)
            row["primary_outcome_exact"] = "Mortality at discharge"
        return rows

    def test_protocol_mixed_endpoints_and_mapping(self):
        rows = self.studies()
        rows[2]["primary_outcome_exact"] = "Readmission"
        self.assertNotEqual(protocol.validate_poolability_matrix(self.matrix(rows))[0], "PASS")
        rows[2]["primary_outcome_exact"] = "Inpatient deaths before discharge (4/40)"
        rows[2]["pooling_outcome"] = "Mortality at discharge"
        self.assertEqual(protocol.validate_poolability_matrix(self.matrix(rows))[0], "PASS")

    def test_protocol_duplicate_publication_or_missing_evidence(self):
        for change in ({"pmid": "11001"}, {"first_author": None}, {"survives_phase4_socratic": None}):
            rows = self.studies()
            rows[2].update(change)
            if "survives_phase4_socratic" in change:
                del rows[2]["survives_phase4_socratic"]
            with self.subTest(change=change):
                self.assertNotEqual(protocol.validate_poolability_matrix(self.matrix(rows), True)[0], "PASS")

    def test_protocol_two_cohorts_cannot_release_even_with_high_score(self):
        path = self.dir / "PROTOCOL.md"
        path.write_text(_build_valid_protocol_text(), encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            self.assertNotEqual(protocol.run_protocol_validation(str(path), poolability_matrix=self.matrix(self.studies()[:2])), 0)

    def test_protocol_pubmed_unavailable_is_not_a_missed_benchmark(self):
        with patch.object(protocol.urllib.request, "urlopen", side_effect=TimeoutError("timeout")):
            status, detail, _ = protocol.check_search_syntax(_build_valid_protocol_text(), True, ["123"])
        self.assertEqual(status, "FAIL")
        self.assertIn("unavailable", detail)

    def test_citation_cli_empty_fails_and_rejects_legacy_receipt(self):
        md, receipt = self.dir / "paper.md", self.dir / "receipt.json"
        md.write_text("No references here.")
        rc = cli("citation_verifier.py", md, "--json-out", receipt)
        data = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertNotEqual(rc.returncode, 0)
        self.assertEqual(data["status"], "FAILED")
        data["status"] = "PASSED"
        receipt.write_text(json.dumps(data))
        self.assertFalse(phase._verify_citation_audit(str(receipt), [str(md)], str(self.dir))[0])

    def test_citation_receipt_uses_scan_revision(self):
        md, receipt = self.dir / "paper.md", self.dir / "receipt.json"
        md.write_text("PMID: 12345")
        digest = hashlib.sha256(md.read_bytes()).hexdigest()
        def lookup(pmid):
            md.write_text("PMID: 54321")
            return {"title": "Sample publication"}
        with patch.object(citations, "fetch_pubmed_summary", side_effect=lookup), patch.object(
                sys, "argv", ["citation_verifier.py", str(md), "--json-out", str(receipt), "--delay", "0"]):
            with self.assertRaises(SystemExit) as stop:
                citations.main()
        self.assertNotEqual(stop.exception.code, 0)
        data = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(data["files_scanned"][0]["sha256"], digest)
        self.assertEqual(data["status"], "FAILED")

    def test_citation_receipt_checks_each_occurrence(self):
        md, receipt = self.dir / "paper.md", self.dir / "receipt.json"
        md.write_text("PMID: 12345\nPMID: 12345")
        r = {"pmid": "12345", "line": 1, "filepath": str(md), "status": "OK"}
        record = {"status": "PASSED", "verified": 1, "not_found": 0, "mismatched": 0, "pmids_checked": 1,
                  "results": [r], "occurrences_checked": 1, "files_scanned": [
                      {"path": str(md), "sha256": hashlib.sha256(md.read_bytes()).hexdigest()}]}
        receipt.write_text(json.dumps(record))
        self.assertFalse(phase._verify_citation_audit(str(receipt), [str(md)], str(self.dir))[0])
        record["results"].append(dict(r, line=2))
        record["occurrences_checked"] = 2
        receipt.write_text(json.dumps(record))
        self.assertTrue(phase._verify_citation_audit(str(receipt), [str(md)], str(self.dir))[0])

    def test_citation_short_identifier_and_service_outage(self):
        md = self.dir / "paper.md"
        md.write_text("PMID: 12")
        contexts = citations.extract_pmid_contexts(str(md))
        self.assertEqual([c["pmid"] for c in contexts], ["12"])
        cache = {}
        with patch.object(citations.urllib.request, "urlopen", side_effect=TimeoutError("offline")) as client:
            results = [citations.verify_citation(contexts[0], 0, False, summary_cache=cache) for _ in range(2)]
        self.assertEqual(client.call_count, 1)
        self.assertTrue(all(r["status"] == "UNAVAILABLE" for r in results))
        self.assertEqual(citations.summarize_results(results)["missing"], [])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(citations.print_report(results, "fixture"), 1)

    def test_citation_service_failure_is_not_absence(self):
        ctx = {"pmid": "12345", "line_number": 1, "line_text": "PMID: 12345"}
        with patch.object(citations.urllib.request, "urlopen", side_effect=TimeoutError("offline")):
            self.assertEqual(citations.verify_citation(ctx, 0, False)["status"], "UNAVAILABLE")
        with patch.object(citations.urllib.request, "urlopen", return_value=io.BytesIO(b'{"result":{"uids":[]}}')):
            self.assertEqual(citations.verify_citation(ctx, 0, False)["status"], "NOT_FOUND")

    def test_citation_strict_claim_needs_abstract_and_exact_value(self):
        ctx = {"pmid": "12345", "line_number": 1, "line_text": "OR = 6.82",
               "claimed_effects": ["6.82"]}
        cache = {"12345": {"title": "Study OR = 6.82"}}
        for abstract in ("", "Reported OR = 6.8"):
            with self.subTest(abstract=abstract):
                r = citations.verify_citation(ctx, 0, False, cache, {"12345": abstract}, strict_claims=True)
                self.assertEqual(r["status"], "MISMATCH")
        ok = citations.verify_citation(ctx, 0, False, cache, {"12345": "OR = 6.820."}, strict_claims=True)
        self.assertEqual(ok["status"], "OK")

    def workbook(self, count=2, sheet="ORs - RRs", row=4):
        path = self.dir / "extraction.xlsx"
        wb = Workbook()
        basic = wb.active
        basic.title = "Basic layout"
        basic["B4"], basic["C4"] = "Smith", 2020
        odds = wb.create_sheet(sheet)
        for col, value in {1:"Outcome", 3:"Smith 2020", 13:count, 14:10, 15:2, 16:10}.items():
            odds.cell(row, col, value)
        wb.create_sheet("RoB2")
        wb.save(path)
        wb.close()
        return path

    def test_extraction_sparse_beyond_old_row_and_column_limits(self):
        book = Workbook()
        sheet = book.active
        sheet["AQ5001"] = "bad"
        count = len(sheet._cells)
        try:
            self.assertEqual(extraction.ExtractionLinter("").scan_rows(sheet), [5001])
            self.assertEqual(len(sheet._cells), count)
        finally:
            book.close()
        audit = extraction.ExtractionLinter(str(self.workbook(count="NR", row=5010))).run()
        self.assertFalse(audit["passed"])
        self.assertTrue(any(issue["cell"] == "M5010" for issue in audit["issues"]))

    def test_extraction_schema_math_and_numeric_text(self):
        path = self.dir / "empty.xlsx"
        wb = Workbook()
        wb.save(path)
        wb.close()
        self.assertFalse(extraction.ExtractionLinter(str(path)).run()["passed"])
        for value in (11, "11", "NaN", True, 1.5):
            with self.subTest(value=value):
                path = self.workbook(value, "ORs and RRs")
                self.assertFalse(extraction.ExtractionLinter(str(path)).run()["passed"])
        self.assertTrue(extraction.ExtractionLinter(str(self.workbook("2", "ORs and RRs"))).run()["passed"])

    def test_extraction_repeated_run_clears_prior_failure(self):
        linter = extraction.ExtractionLinter(str(self.workbook("NR")))
        self.assertFalse(linter.run()["passed"])
        self.workbook(2)
        result = linter.run()
        self.assertTrue(result["passed"])
        self.assertFalse(any(i["severity"] == "FATAL" for i in result["issues"]))

    def test_extraction_phase_uses_selected_workspace_and_live_workbook(self):
        project = self.dir / "projects" / "audit_fixture" / "data"
        project.mkdir(parents=True)
        book = project / "extraction.xlsx"
        self.workbook(11).replace(book)
        (project / "~$extraction.xlsx").touch()
        (project / "extraction_template.xlsx").touch()
        def lint_entries(state):
            result = phase.evaluate_phase_3({"phase_3": state}, "audit_fixture", workspace_root=str(self.dir))
            return [entry for entry in result if "CTM BoostR" in entry[1]]
        self.assertEqual([r[0] for r in lint_entries({"extraction_data_audit_passed": True})], [False])
        self.workbook(2).replace(book)
        self.assertEqual([r[0] for r in lint_entries({})], [True])
        (project / "extraction_b.xlsx").touch()
        self.assertEqual([r[0] for r in lint_entries({})], [False])
        self.assertEqual([r[0] for r in lint_entries({"extraction_file": str(book)})], [True])
        book.unlink()
        self.assertEqual([r[0] for r in lint_entries({"extraction_file": str(book), "extraction_data_audit_passed": True})], [False])

    def pdf_cell(self, raw, **options):
        with fitz.open() as doc:
            page = doc.new_page(width=500, height=350)
            page.insert_text((230, 60), "Treated")
            page.insert_text((60, 105), "Measurements")
            page.insert_text((60, 135), "Outcome")
            page.insert_text((230, 135), raw)
            spec = dict(header_page=1, target_page=1, row_query="Outcome", col_query="Treated", **options)
            return anchor.extract_tabular_datapoint(doc, spec)

    def test_anchor_requires_requested_headers(self):
        for extra, error in (({"subcol_query": "Female"}, anchor.ColumnChannelNotFoundError),
                             ({"parent_context": "Baseline"}, anchor.RowNotFoundError)):
            with self.subTest(extra=extra), self.assertRaises(error):
                self.pdf_cell("4 (20%)", **extra)

    def test_anchor_repeated_column_header_is_ambiguous(self):
        with fitz.open() as doc:
            page = doc.new_page()
            for x in (160, 360):
                page.insert_text((x, 80), "Treated")
            with self.assertRaises(anchor.ColumnChannelNotFoundError):
                anchor.detect_column_channel(doc, 1, "Treated")

    def test_anchor_continuous_cells_keep_sign_and_sd(self):
        data = self.pdf_cell("-2.5 (1.4)")
        self.assertEqual((data["value"], data.get("sd"), data["pct"]), (-2.5, 1.4, None))
        integer = self.pdf_cell("2 (1)", cell_format="mean_sd")
        self.assertEqual((integer["value"], integer["sd"]), (2.0, 1.0))
        with self.assertRaises(anchor.AmbiguousCellError):
            self.pdf_cell("2 (1)")
        with self.assertRaises(anchor.AmbiguousCellError):
            self.pdf_cell("missing")
        count = self.pdf_cell("4 (20)", group_N=20)
        self.assertEqual((count["value"], count["pct"], count["checksum"]["status"]), (4, 20.0, "PASS"))

    def test_anchor_checksum_rejects_impossible_percentages(self):
        with self.assertRaises(anchor.MathChecksumError):
            anchor.validate_math_checksum(11, 110, 10)
        with self.assertRaises(anchor.MathChecksumError):
            anchor.validate_math_checksum(5, 20, 10, tolerance=float("inf"))

    def test_anchor_confirmation_expires_after_evidence_change(self):
        data = self.pdf_cell("4 (20%)", group_N=20)
        anchor.confirm_human_verification(data, "First reviewer")
        self.assertTrue(anchor.check_human_confirmation_gate(data))
        data["value"] = 5
        with self.assertRaises(anchor.HumanConfirmationPendingError):
            anchor.check_human_confirmation_gate(data)
        data["value"] = 4
        data["row_band"].target_page = 2
        with self.assertRaises(anchor.HumanConfirmationPendingError):
            anchor.check_human_confirmation_gate(data)

    def test_forest_single_zero_uses_consistent_correction(self):
        effect, var = forest.log_odds_ratio(0, 10, 4, 16)
        self.assertAlmostEqual(effect, math.log((0.5 * 16.5) / (10.5 * 4.5)))
        self.assertAlmostEqual(var, sum(1/x for x in (0.5, 10.5, 4.5, 16.5)))
        effect, var = forest.log_risk_ratio(0, 10, 4, 20)
        self.assertAlmostEqual(effect, math.log((0.5 / 11) / (4.5 / 21)))
        self.assertAlmostEqual(var, 1/0.5 - 1/11 + 1/4.5 - 1/21)

    def test_forest_invalid_data_and_unpaired_vectors(self):
        cases = [(forest.log_odds_ratio, (0, 10, 0, 10)),
                 (forest.log_risk_ratio, (12, 10, 5, 10)),
                 (forest.mean_difference, (1, -2, 12, 3, 2, 14)),
                 (forest.random_effects_pool, ([0, 1], [0.25])),
                 (forest.random_effects_pool, ([0, float("nan")], [1, 2]))]
        for fn, args in cases:
            with self.subTest(fn=fn.__name__), self.assertRaises(ValueError):
                fn(*args)

    def csv(self, rows):
        path = self.dir / "studies.csv"
        path.write_text("author,year,n_treatment,events_treatment,n_control,events_control\n" +
                        "\n".join(rows) + "\n")
        return path

    def test_forest_cli_partial_csv_and_two_studies_blocked(self):
        rows = ["A,2010,20,2,20,4", "B,2011,10,5,10,3", "C,2012,8,2,8,1"]
        for records in (rows[:2], rows + ["D,2013,25,unknown,20,2"], rows[:2] + [rows[0]]):
            with self.subTest(records=records):
                result = cli("forest_plot_builder.py", self.csv(records))
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Pooled OR (RE)", result.stdout)
        result = cli("forest_plot_builder.py", self.csv(rows))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Pooled OR (RE)", result.stdout)

    def test_forest_cohort_and_outcome_fields_are_respected(self):
        rows = ["A,2010,20,2,20,4", "B,2011,10,5,10,3", "C,2012,8,2,8,1"]
        for column, values in (("cohort_database_id", ["X", "Y", "x"]), ("outcome", ["Death", "Death", "Readmission"])):
            path = self.csv(rows)
            lines = path.read_text().splitlines()
            path.write_text("\n".join(f"{line},{val}" for line, val in zip(lines, [column, *values])))
            with self.subTest(column=column), self.assertRaises(ValueError):
                forest.load_csv(str(path), "odds-ratio")

    def test_forest_grade_uses_measure_specific_null(self):
        output = io.StringIO()
        with redirect_stdout(output):
            forest.print_grade_table(0, 5, 0.1, 0.25, "mean-diff")
            forest.print_grade_table(0, 5, 0.1, 0.25, "risk-ratio")
        report = output.getvalue()
        self.assertIn("includes the null (0)", report)
        self.assertIn("includes the null (1)", report)
        self.assertIn("Awaiting reviewer assessment", report)

    def test_forest_rr_png_keeps_measure_label(self):
        from matplotlib.axes import Axes
        from PIL import Image

        rows = ["A,2010,20,2,20,4", "B,2011,10,5,10,3", "C,2012,8,2,8,1"]
        target = self.dir / "forest.png"
        args = ["forest_plot_builder.py", str(self.csv(rows)), "--outcome", "risk-ratio", "--plot", str(target)]
        with patch.object(sys, "argv", args), patch.object(Axes, "set_xlabel", autospec=True) as label:
            forest.main()
        self.assertIn("RR (95% CI)", [call.args[1] for call in label.call_args_list])
        with Image.open(target) as img:
            self.assertEqual(img.format, "PNG")
            img.verify()

    def test_forest_cli_plot_output_failure_sets_exit_code(self):
        rows = ["A,2010,20,2,20,4", "B,2011,10,5,10,3", "C,2012,8,2,8,1"]
        target = self.dir / "absent" / "forest.png"
        result = cli("forest_plot_builder.py", self.csv(rows), "--plot", target)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(target.exists())
        self.assertIn("could not be saved", result.stderr)


if __name__ == "__main__":
    unittest.main()
