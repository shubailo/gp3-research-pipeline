"""Regression cases for the GP3 phase, extraction, synthesis and reporting handoffs."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook
from src import check_phase_gate as gate
from src import prisma_trace_reporter as trace
from src import run_meta_analysis as meta
from src import validate_extraction_integrity as extraction
from src.utils import math_stats as stats

ROOT = Path(__file__).resolve().parents[1]
OUTCOME = "Necrotizing Enterocolitis (Bell >= 2)"


def command(script, *args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(ROOT / "src" / script), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40,
    )


def workbook(path, ids=("Allen", "Brown", "Chen"), adjust=None):
    book = Workbook()
    basic = book.active
    basic.title = "Basic layout"
    effects = book.create_sheet("ORs - RRs")
    for idx, name in enumerate(ids, 4):
        for col, val in {1: idx - 3, 2: name, 3: 2000, 4: "10.1234/test", 8: "Canada",
                         9: 1, 21: 40, 33: 40}.items():
            basic.cell(idx, col, val)
        cells = {1: OUTCOME, 2: "Outcome A", 3: f"{name} 2000", 4: "At discharge",
                 13: 2, 14: 40, 15: 4, 16: 40, 24: "OR", 25: 2, 27: 1, 28: 4, 29: "Age and site"}
        for col, val in cells.items():
            effects.cell(idx, col, val)
    if adjust:
        adjust(basic, effects)
    book.save(path)
    book.close()


class DeepAudit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_gate_locks_criteria_and_persists_cli_alias(self):
        path = self.folder / "state.json"
        proj = {"pico": {"population": "P", "title": "T"}, "inclusion_criteria": "A",
                "amendment_history": [], "protocol_version": "v1.0"}
        path.write_text(json.dumps({"active_project":"q","projects":{"q":proj}}), encoding="utf-8")
        args = ("--state-file", path, "--project", "q")
        self.assertEqual(command("check_phase_gate.py", *args, "--update-hash").returncode, 0)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["projects"]["q"]["inclusion_criteria"] = "B"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertNotEqual(command("check_phase_gate.py", *args, "--check-amendment").returncode, 0)
        data["projects"]["q"]["inclusion_criteria"] = "A"
        path.write_text(json.dumps(data), encoding="utf-8")
        res = command("check_phase_gate.py", *args, "--check-amendment", "--apply",
                      "--amendments-file", self.folder / "log.md", "--propose-field", "exposure", "--new-value", "E",
                      "--hegyi-verdict", gate.VALID_MENTOR_VERDICTS[0], "--garami-verdict", gate.VALID_MENTOR_VERDICTS[0],
                      "--justification", "A documented protocol revision aligns the exposure definition with the registered analysis plan.")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        proj = json.loads(path.read_text(encoding="utf-8"))["projects"]["q"]
        self.assertEqual(proj["pico"]["intervention_exposure"], "E")
        self.assertEqual(command("check_phase_gate.py", *args, "--check-amendment").returncode, 0)
        self.assertEqual(gate.classify_amendment(proj, proposed_field="title", proposed_value="T2")["classification"], "MAJOR")

    def test_legacy_pico_digest_still_readable(self):
        pico = {"population":"P", "outcome":"O"}
        self.assertEqual(gate.project_hypothesis_hash({"pico":pico}), gate.compute_hypothesis_hash(pico))

    def test_new_project_and_gate_share_the_registry_lock(self):
        from src import run_pipeline
        from argparse import Namespace
        state = self.folder / "data/project_state.json"
        state.parent.mkdir()
        state.write_text('{"projects": {"other": {}}}')
        projects = self.folder / "projects"
        with patch.object(run_pipeline, "ROOT_DIR", self.folder), patch.object(run_pipeline, "PROJECTS_DIR", projects):
            with gate.state_write_lock(str(state)):
                self.assertNotEqual(run_pipeline.command_new(Namespace(slug="sample")), 0)
                self.assertFalse((projects/"sample").exists())
            self.assertEqual(run_pipeline.command_new(Namespace(slug="sample")), 0)
        self.assertEqual(set(json.loads(state.read_text(encoding="utf-8"))["projects"]), {"other","sample"})

    def test_failed_state_serialization_preserves_original(self):
        path = self.folder / "state.json"
        path.write_bytes(b'{"before":true}')
        with self.assertRaises(TypeError):
            gate.save_state(str(path), {"bad": object()})
        self.assertEqual(path.read_bytes(), b'{"before":true}')

    def test_competing_gate_writer_cannot_overwrite(self):
        path = self.folder / "state.json"
        initial = json.dumps({"active_project":"q","projects":{"q":{"pico":{}}}}).encode()
        path.write_bytes(initial)
        with gate.state_write_lock(str(path)):
            busy = command("check_phase_gate.py", "--state-file", path, "--update-hash")
        self.assertNotEqual(busy.returncode, 0)
        self.assertEqual(path.read_bytes(), initial)
        self.assertEqual(command("check_phase_gate.py", "--state-file", path, "--update-hash").returncode, 0)

    def test_missing_journal_recovers_without_duplicate_version(self):
        path = self.folder / "state.json"
        log = self.folder / "missing" / "ledger.md"
        path.write_text(json.dumps({"active_project":"q","projects":{"q":{"pico":{},"amendment_history":[]}}}))
        args = ("--state-file", path, "--check-amendment", "--apply", "--propose-field", "editorial",
                "--new-value", "Clarified", "--amendments-file", log, "--justification",
                "Clarifying the formatting of the approved protocol without making changes to the selected primary outcome.")
        self.assertNotEqual(command("check_phase_gate.py", *args).returncode, 0)
        log.parent.mkdir()
        for _ in range(2):
            r = command("check_phase_gate.py", *args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        proj = json.loads(path.read_text(encoding="utf-8"))["projects"]["q"]
        self.assertEqual(len(proj["amendment_history"]), 1)
        self.assertNotIn("pending_amendment_log", proj)
        self.assertEqual(log.read_text(encoding="utf-8").count("<!-- gp3-amendment"), 1)

    def test_archived_project_cannot_be_relocked(self):
        path = self.folder / "state.json"
        initial = json.dumps({"active_project":"old","projects":{"old":{"status":"ARCHIVED_BROKEN","pico":{}}}}).encode()
        path.write_bytes(initial)
        self.assertNotEqual(command("check_phase_gate.py", "--state-file", path, "--update-hash").returncode, 0)
        self.assertEqual(path.read_bytes(), initial)

    def test_search_receipt_is_typed_and_project_bound(self):
        folder = self.folder / "projects/q/literature"
        folder.mkdir(parents=True)
        f = folder / "search.json"
        def result(src):
            gates = {"phase_2":{"search_result_file":str(src), "search_string":"test query"}}
            checks = gate.evaluate_phase_2(gates, "q", True, str(self.folder))
            return next(ok for ok, name, _ in checks if "keresési JSON" in name)
        f.write_text('{"duplicates_removed": 17}')
        self.assertFalse(result(f))
        payload = json.dumps({"query":"test query", "publications":[], "unique_results_count":0})
        f.write_text(payload)
        self.assertTrue(result(f))
        other = self.folder / "other.json"
        other.write_text(payload)
        self.assertFalse(result(other))

    def test_release_revalidates_protocol_despite_cached_score(self):
        proto = self.folder / "protocol.md"
        proto.write_text("# Incomplete protocol")
        gates = {"phase_5":{"protocol_file":str(proto), "protocol_file_exists":True, "linter_score":100}}
        checks = gate.evaluate_phase_5(gates, "q", True, str(self.folder))
        self.assertIn(False, [ok for ok, name, _ in checks if name == "Current protocol validation"])

    def test_no_empty_or_orphaned_extraction(self):
        path = self.folder / "extraction.xlsx"
        workbook(path, ())
        auditor = extraction.ExtractionIntegrityAuditor(str(path))
        self.assertFalse(auditor.run()["passed"])
        workbook(path, adjust=lambda _, sheet: setattr(sheet["C4"], "value", "Missing 2000"))
        self.assertTrue(any("absent" in e for e in auditor.run()["errors"]))
        workbook(path)
        self.assertTrue(auditor.run()["passed"])

    def test_malformed_workbook_cells_are_diagnostics(self):
        path = self.folder / "extraction.xlsx"
        def bad(_, sheet):
            sheet["M4"] = "invalid"
            sheet["AA5"], sheet["AB5"] = 4, 1
            sheet["AD6"] = "unknown p"
        workbook(path, adjust=bad)
        errors = extraction.ExtractionIntegrityAuditor(str(path)).run()["errors"]
        self.assertTrue(all(any(f"Row {r} " in msg for msg in errors) for r in (4,5,6)))

    def test_valid_country_and_historical_year(self):
        path = self.folder / "extraction.xlsx"
        def old(basic, effects):
            basic["C4"], basic["H4"], effects["C4"] = 1988, "Hungary", "Allen 1988"
        workbook(path, adjust=old)
        res = extraction.ExtractionIntegrityAuditor(str(path)).run()
        self.assertTrue(res["passed"], res["errors"])

    def test_kappa_constant_empty_uncertain_and_invalid(self):
        self.assertIsNone(stats.calculate_cohens_kappa(3,0,0,0)["kappa"])
        self.assertIsNone(stats.calculate_cohens_kappa(0,0,0,0)["kappa"])
        res = stats.calculate_cohens_kappa_from_lists(["INCLUDE","UNSURE","EXCLUDE"],["INCLUDE","EXCLUDE","EXCLUDE"])
        self.assertAlmostEqual(res["cohens_kappa"], 0.5)
        with self.assertRaises(ValueError):
            stats.calculate_cohens_kappa_from_lists(["TYPO"],["EXCLUDE"])
        with self.assertRaises(ValueError):
            stats.calculate_cohens_kappa_from_lists(["INCLUDE"],[])
        r = command("ctm_assistant.py","calculate-kappa","--both-inc","1","--both-exc","0","--r1-only","0","--r2-only","0")
        self.assertEqual(r.returncode, 0)
        self.assertIn("N/A", r.stdout)

    def test_numeric_inputs_and_extreme_tail(self):
        with self.assertRaises(ValueError):
            stats.calculate_or_from_ci(2, 4, 1)
        with self.assertRaises(ValueError):
            stats.calculate_odds_ratio(-1, 10, 2, 10)
        with self.assertRaises(ValueError):
            stats.calculate_odds_ratio(0, 10, 0, 200)
        for v in (0, -1, float("nan")):
            with self.assertRaises(ValueError):
                stats.pool_random_effects([{"var":v, "log_or":0}])
        res = stats.pool_random_effects([{"var":1,"log_or":6} for _ in range(3)])
        self.assertGreater(res["p"], 0)
        self.assertAlmostEqual(res["p"] / math.erfc(abs(res["z"])/math.sqrt(2)), 1)

    def test_adjusted_workbook_or_and_group_minimum(self):
        path = self.folder / "extraction.xlsx"
        workbook(path)
        with patch.object(meta, "create_forest_plot") as draw:
            meta.main(str(path), str(self.folder / "plots"))
        row, pooled = draw.call_args.args[:2]
        self.assertTrue(all(r["type"]=="aOR" for r in row))
        self.assertAlmostEqual(pooled["or"], 2)
        workbook(path, ("Allen", "Brown"))
        with self.assertRaises(ValueError):
            meta.main(str(path), str(self.folder / "plots"))

    def test_incompatible_windows_duplicate_ids_and_mixed_estimands(self):
        path = self.folder / "extraction.xlsx"
        for col, val in (("D6","Day 2"),("C6","Allen 2000")):
            workbook(path, adjust=lambda _,ws: setattr(ws[col], "value", val))
            with self.assertRaises(ValueError):
                meta.main(str(path), str(self.folder / "plots"))
        def two_adjusted(_, ws):
            for col in ("X","Y","AA","AB"):
                ws[col+"6"].value = None
        workbook(path, adjust=two_adjusted)
        with self.assertRaises(ValueError):
            meta.main(str(path), str(self.folder / "plots"))

    def test_repeated_decision_categories_are_encoded_as_valid_json(self):
        votes = stats.calculate_cohens_kappa_from_lists(["EXCLUDED"], ["EXCLUDE"])
        self.assertEqual(votes["cohens_kappa"], "N/A")
        self.assertIsNone(votes["kappa"])
        json.dumps(votes, allow_nan=False)

    def test_supported_outcomes_stream_the_worksheet_once(self):
        path = self.folder / "cohort.xlsx"
        workbook(path)
        from openpyxl import load_workbook
        from contextlib import closing
        with closing(load_workbook(path, read_only=True, data_only=True)) as book:
            sheet = book["ORs - RRs"]
            with patch.object(sheet, "iter_rows", wraps=sheet.iter_rows) as rows:
                data = meta.extract_outcomes(sheet, [OUTCOME, "Other"])
            self.assertEqual(rows.call_count, 1)
            self.assertEqual(len(data[OUTCOME]), 3)
            self.assertEqual(data["Other"], [])

    def test_unpopulated_adjusted_columns_allow_a_crude_estimate(self):
        path = self.folder / "cohort.xlsx"
        def counts_only(_, ws):
            for row in (4, 5, 6):
                for col in (25, 27, 28):
                    ws.cell(row, col).value = None
        workbook(path, adjust=counts_only)
        with patch.object(meta, "create_forest_plot") as draw:
            meta.main(str(path), str(self.folder/"plots"))
        records, pooled = draw.call_args.args[:2]
        self.assertTrue(all(r["type"] == "crude" for r in records))
        self.assertAlmostEqual(pooled["or"], (2 * 36) / (38 * 4))

    def test_q_label_comes_from_observations(self):
        recs = [dict(study=s,type="aOR",**stats.calculate_or_from_ci(2,1,4)) for s in "ABC"]
        pooled = stats.pool_random_effects(recs)
        with patch("matplotlib.axes.Axes.set_title", autospec=True) as title, patch.object(meta.plt, "savefig"):
            meta.create_forest_plot(recs, pooled, "test", "unused.png")
        self.assertIn("df = 2, P = 1", title.call_args.args[1])
        self.assertNotIn("P < 0.001", title.call_args.args[1])

    def test_missing_meta_input_is_cli_failure(self):
        r = command("run_meta_analysis.py", "--workbook", self.folder/"absent.xlsx", "--outdir", self.folder/"plots")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.folder/"plots").exists())

    def test_trace_rejects_templates_and_scopes_human_claims(self):
        doc = self.folder/"PROTOCOL.md"
        doc.write_text("# Trial\nScreening, data extraction, GRADE, risk of bias and random effects.", encoding="utf-8")
        (self.folder/"screening.csv").write_text("Title,Decision\n", encoding="utf-8")
        workbook(self.folder/"extraction_template.xlsx", ())
        with self.assertRaises(RuntimeError):
            trace.generate_prisma_trace(str(doc), "completed", str(self.folder))
        (self.folder/"screening.csv").write_text("Title,Decision\nStudy,INCLUDED\n", encoding="utf-8")
        workbook(self.folder/"extraction_template.xlsx")
        report = trace.generate_prisma_trace(str(doc), "completed", str(self.folder))
        self.assertIn("Populated records found", report)
        self.assertNotIn("Two reviewers independently rated all GRADE", report)
        self.assertIn("Human verification unconfirmed", report)

    def test_trace_append_is_idempotent(self):
        doc = self.folder/"paper.md"
        source = "# Protocol\nPICO design only.\n"
        doc.write_text(source, encoding="utf-8")
        for _ in range(2):
            proc = command("prisma_trace_reporter.py", doc, "--append")
            self.assertEqual(proc.returncode, 0, proc.stderr)
        text = doc.read_text(encoding="utf-8")
        self.assertEqual(text.count("## PRISMA-trAIce Declaration"), 1)
        self.assertIn("| GRADE Assessment | *(Not detected", text)
        self.assertTrue(text.startswith(source))


if __name__ == "__main__":
    unittest.main()
